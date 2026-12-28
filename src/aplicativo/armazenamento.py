"""Gravação dos dados do aplicativo em arquivos JSON no próprio celular.

Arquivos na pasta de dados:

* ``precos.json``: tabela de preços;
* ``regras.json``: regras de medida, pagamento e ajustes dos modelos;
* ``empresa.json``: dados da empresa;
* ``orcamentos.json``: todos os orçamentos salvos;
* ``contador.json``: o último número de orçamento usado (números não se repetem);
* ``projetos.json``: os projetos montados na aba Projetos (cada um com uma ou mais
  estruturas de vidro; os antigos, de uma estrutura só, são lidos do mesmo jeito);
* ``agenda.json``: os serviços da aba Agenda, com a fase e o histórico de cada um;
* ``acompanhamento.json``: a página que os clientes acompanham (endereço e chave) e o link
  de cada serviço.

As pranchas em PDF vão para ``Documentos/Goiano Vidros/Pranchas`` no computador
(ou para a pasta ``pranchas`` dentro da pasta de dados, se não houver Documentos).

A pasta é, nesta ordem: a variável ``GOIANO_DADOS``; a pasta de dados que o
Flet dá ao aplicativo instalado (``FLET_APP_STORAGE_DATA``); ou
``~/.goiano_vidros`` no computador.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from aplicativo.acompanhamento import Ligacao
from motor import Empresa, Orcamento, Regras, TabelaPrecos, agenda, tabela_exemplo
from motor.agenda import Servico
from motor.estrutura import Projeto

ARQUIVO_PRECOS = "precos.json"
ARQUIVO_REGRAS = "regras.json"
ARQUIVO_EMPRESA = "empresa.json"
ARQUIVO_ORCAMENTOS = "orcamentos.json"
ARQUIVO_CONTADOR = "contador.json"
ARQUIVO_PROJETOS = "projetos.json"
ARQUIVO_AGENDA = "agenda.json"
ARQUIVO_ACOMPANHAMENTO = "acompanhamento.json"


def pasta_padrao() -> Path:
    for variavel in ("GOIANO_DADOS", "FLET_APP_STORAGE_DATA"):
        valor = os.environ.get(variavel)
        if valor:
            return Path(valor)
    return Path.home() / ".goiano_vidros"


class Armazenamento:
    def __init__(self, pasta: Path | None = None):
        self.pasta = Path(pasta) if pasta else pasta_padrao()
        self.pasta.mkdir(parents=True, exist_ok=True)
        # Chamado depois de salvar o que os clientes veem na página de acompanhamento.
        self.ao_mudar_agenda: Callable[[], None] = lambda: None

    # ---- JSON genérico ----------------------------------------------------
    def _ler(self, nome: str) -> Any | None:
        caminho = self.pasta / nome
        if not caminho.exists():
            return None
        try:
            return json.loads(caminho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # Arquivo estragado: guarda uma cópia para não perder nada e segue sem ele.
            carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
            caminho.replace(caminho.with_name(f"{caminho.stem}.corrompido-{carimbo}.json"))
            return None

    def _gravar(self, nome: str, dados: Any) -> None:
        # Grava num arquivo temporário e troca no fim: se o app fechar no meio,
        # o arquivo antigo continua inteiro.
        destino = self.pasta / nome
        descritor, temporario = tempfile.mkstemp(dir=self.pasta, prefix=f".{nome}.", suffix=".tmp")
        try:
            with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
                json.dump(dados, arquivo, ensure_ascii=False, indent=2)
            os.replace(temporario, destino)
        except BaseException:
            Path(temporario).unlink(missing_ok=True)
            raise

    # ---- preços, regras e empresa ----------------------------------------
    def precos_sao_de_exemplo(self) -> bool:
        """Verdadeiro enquanto a empresa ainda não salvou a própria tabela."""
        return not (self.pasta / ARQUIVO_PRECOS).exists()

    def carregar_tabela(self) -> TabelaPrecos:
        dados = self._ler(ARQUIVO_PRECOS)
        return TabelaPrecos.de_dict(dados) if dados else tabela_exemplo()

    def salvar_tabela(self, tabela: TabelaPrecos) -> None:
        self._gravar(ARQUIVO_PRECOS, tabela.para_dict())

    def carregar_regras(self) -> Regras:
        dados = self._ler(ARQUIVO_REGRAS)
        return Regras.de_dict(dados) if dados else Regras()

    def salvar_regras(self, regras: Regras) -> None:
        self._gravar(ARQUIVO_REGRAS, regras.para_dict())

    def carregar_empresa(self) -> Empresa:
        dados = self._ler(ARQUIVO_EMPRESA)
        return Empresa.de_dict(dados) if dados else Empresa()

    def salvar_empresa(self, empresa: Empresa) -> None:
        self._gravar(ARQUIVO_EMPRESA, empresa.para_dict())
        self.ao_mudar_agenda()

    # ---- orçamentos -------------------------------------------------------
    def listar_orcamentos(self) -> list[Orcamento]:
        """Orçamentos do mais novo para o mais antigo."""
        dados = self._ler(ARQUIVO_ORCAMENTOS) or []
        orcamentos = [Orcamento.de_dict(item) for item in dados]
        return sorted(orcamentos, key=lambda o: o.numero, reverse=True)

    def obter_orcamento(self, numero: int) -> Orcamento | None:
        """O orçamento desse número, ou ``None`` se não existe (foi excluído)."""
        return next((o for o in self.listar_orcamentos() if o.numero == numero), None)

    def _gravar_orcamentos(self, orcamentos: list[Orcamento]) -> None:
        ordenados = sorted(orcamentos, key=lambda o: o.numero)
        self._gravar(ARQUIVO_ORCAMENTOS, [o.para_dict() for o in ordenados])

    def salvar_orcamento(self, orcamento: Orcamento) -> Orcamento:
        """Salva (ou atualiza) o orçamento. Orçamento novo ganha o próximo número."""
        orcamentos = self.listar_orcamentos()
        if not orcamento.numero:
            ultimo = (self._ler(ARQUIVO_CONTADOR) or {}).get("ultimo_numero", 0)
            orcamento.numero = max([ultimo, *(o.numero for o in orcamentos)]) + 1
            self._gravar(ARQUIVO_CONTADOR, {"ultimo_numero": orcamento.numero})
        outros = [o for o in orcamentos if o.numero != orcamento.numero]
        self._gravar_orcamentos([*outros, orcamento])
        return orcamento

    def excluir_orcamento(self, numero: int) -> None:
        restantes = [o for o in self.listar_orcamentos() if o.numero != numero]
        self._gravar_orcamentos(restantes)

    # ---- projetos (estruturas) ------------------------------------------------
    def listar_projetos(self) -> list[Projeto]:
        """Projetos do alterado mais recente para o mais antigo."""
        dados = self._ler(ARQUIVO_PROJETOS) or []
        projetos = [Projeto.de_dict(item) for item in dados if isinstance(item, dict)]
        return sorted(projetos, key=lambda p: p.alterado_em, reverse=True)

    def obter_projeto(self, id_projeto: str) -> Projeto | None:
        return next((p for p in self.listar_projetos() if p.id == id_projeto), None)

    def salvar_projeto(self, projeto: Projeto) -> None:
        projeto.alterado_em = datetime.now().isoformat(timespec="seconds")
        outros = [p for p in self.listar_projetos() if p.id != projeto.id]
        self._gravar(ARQUIVO_PROJETOS, [p.para_dict() for p in [projeto, *outros]])

    def excluir_projeto(self, id_projeto: str) -> None:
        restantes = [p for p in self.listar_projetos() if p.id != id_projeto]
        self._gravar(ARQUIVO_PROJETOS, [p.para_dict() for p in restantes])

    # ---- agenda ---------------------------------------------------------------
    def listar_servicos(self) -> list[Servico]:
        """Todos os serviços da agenda, por dia e hora (os sem dia ficam no fim)."""
        dados = self._ler(ARQUIVO_AGENDA) or []
        servicos = [Servico.de_dict(item) for item in dados if isinstance(item, dict)]
        return sorted(servicos, key=agenda.ordem)

    def obter_servico(self, id_servico: str) -> Servico | None:
        return next((s for s in self.listar_servicos() if s.id == id_servico), None)

    def salvar_servico(self, servico: Servico) -> None:
        servico.alterado_em = datetime.now().replace(microsecond=0)
        outros = [s for s in self.listar_servicos() if s.id != servico.id]
        ordenados = sorted([*outros, servico], key=agenda.ordem)
        self._gravar(ARQUIVO_AGENDA, [s.para_dict() for s in ordenados])
        self.ao_mudar_agenda()

    def excluir_servico(self, id_servico: str) -> None:
        restantes = [s for s in self.listar_servicos() if s.id != id_servico]
        self._gravar(ARQUIVO_AGENDA, [s.para_dict() for s in restantes])

    # ---- página que os clientes acompanham ---------------------------------------
    def carregar_ligacao(self) -> Ligacao:
        return Ligacao.de_dict(self._ler(ARQUIVO_ACOMPANHAMENTO) or {})

    def salvar_ligacao(self, ligacao: Ligacao) -> None:
        self._gravar(ARQUIVO_ACOMPANHAMENTO, ligacao.para_dict())

    # ---- orçamento e agenda juntos -----------------------------------------------
    def acertar_orcamento(self, numero: int) -> str:
        """Deixa a situação do orçamento de acordo com os serviços dele na agenda.

        Para chamar depois de mudar a fase de um serviço. Devolve a situação nova, ou
        vazio se ela não mudou.
        """
        orcamento = self.obter_orcamento(numero)
        if orcamento is None:
            return ""
        servicos = agenda.do_orcamento(self.listar_servicos(), numero)
        situacao = agenda.situacao_do_orcamento(orcamento.situacao, servicos)
        if situacao == orcamento.situacao:
            return ""
        orcamento.situacao = situacao
        self.salvar_orcamento(orcamento)
        return situacao

    def pasta_pranchas(self) -> Path:
        """Onde salvar os PDFs: Documentos/Goiano Vidros/Pranchas, se existir."""
        casa = Path.home()
        for documentos in (
            casa / "Documents",
            casa / "Documentos",
            casa / "OneDrive" / "Documents",
            casa / "OneDrive" / "Documentos",
        ):
            if documentos.is_dir():
                pasta = documentos / "Goiano Vidros" / "Pranchas"
                break
        else:
            pasta = self.pasta / "pranchas"
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta
