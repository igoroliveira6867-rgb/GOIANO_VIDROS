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
* ``acompanhamento.json``: a página da empresa na internet (endereço e chave) e o link que cada
  cliente acompanha;
* ``sincronia.json``, ``base-*.json``, ``excluidos.json`` e ``enviando.json``: até onde este
  aparelho e a cópia da empresa na internet estão iguais (``aplicativo.sincronia``);
* ``gravando.json``: só existe no meio de uma gravação de vários arquivos. Se o aplicativo fechar
  ali, ela termina na próxima vez que ele abrir;
* ``copias/``: como estava tudo antes (``aplicativo.copias_guardadas``).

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
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from aplicativo.acompanhamento import DE_OUTRO_APARELHO, Ligacao, Link
from aplicativo.sincronia import (
    TIPOS,
    UNICO,
    UNICOS,
    VERSAO_DOS_DADOS,
    BasePerdida,
    Copia,
    Copias,
    Registros,
    por_id,
)
from motor import Empresa, Orcamento, Regras, TabelaPrecos, agenda, tabela_exemplo
from motor.agenda import Servico
from motor.estrutura import Projeto
from motor.manutencao import Lembrete, lembretes

ARQUIVO_PRECOS = "precos.json"
ARQUIVO_REGRAS = "regras.json"
ARQUIVO_EMPRESA = "empresa.json"
ARQUIVO_ORCAMENTOS = "orcamentos.json"
ARQUIVO_CONTADOR = "contador.json"
ARQUIVO_PROJETOS = "projetos.json"
ARQUIVO_AGENDA = "agenda.json"
ARQUIVO_ACOMPANHAMENTO = "acompanhamento.json"
ARQUIVO_SINCRONIA = "sincronia.json"
ARQUIVO_EXCLUIDOS = "excluidos.json"
ARQUIVO_ENVIANDO = "enviando.json"
ARQUIVO_GRAVANDO = "gravando.json"

T = TypeVar("T")


def pasta_padrao() -> Path:
    for variavel in ("GOIANO_DADOS", "FLET_APP_STORAGE_DATA"):
        valor = os.environ.get(variavel)
        if valor:
            return Path(valor)
    return Path.home() / ".goiano_vidros"


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Armazenamento:
    def __init__(self, pasta: Path | None = None):
        self.pasta = Path(pasta) if pasta else pasta_padrao()
        self.pasta.mkdir(parents=True, exist_ok=True)
        # Chamado depois de salvar o que os clientes veem na página de acompanhamento.
        self.ao_mudar_agenda: Callable[[], None] = lambda: None
        # Chamado depois de salvar qualquer coisa que os outros aparelhos também têm.
        self.ao_salvar: Callable[[], None] = lambda: None
        # Chamado antes de mudar qualquer uma dessas coisas, com os registros que vão ser excluídos
        # (por tipo).
        self.antes_de_mudar: Callable[[dict[str, Registros]], None] = lambda vao_sair: None
        # Os tipos cujo arquivo não abre mais. Quem avisa a pessoa esvazia.
        self.estragados: set[str] = set()
        # Os tipos que podem estar diferentes da cópia da internet. Ao abrir, todos.
        self.mudados: set[str] = set(TIPOS)
        # O que já foi lido (com o carimbo do arquivo) e o texto de cada registro, para gravar. Com
        # anos de orçamentos, ler e escrever tudo a cada toque travaria o celular.
        self._lidos: dict[str, tuple[tuple[int, ...], Any]] = {}
        self._linhas: dict[str, dict[int, tuple[Any, str]]] = {}
        # As manutenções, com a agenda e o prazo de onde elas saíram.
        self._lembretes: tuple[Any, int, list[Lembrete]] | None = None
        # O que falta de uma gravação de vários arquivos que parou no meio.
        self._gravando: dict[str, Any] = {}
        self._gravando = self._ler(ARQUIVO_GRAVANDO) or {}
        ate_onde = self._ler(ARQUIVO_SINCRONIA) or {}
        self.origem = str(ate_onde.get("origem", ""))  # qual cópia é; vazio: nunca recebeu
        self.desde = int(ate_onde.get("desde", 0))  # a última mudança que este aparelho tem
        # O envio que ficou sem resposta. O de outra versão do aplicativo a página não aceitaria.
        enviando = self._ler(ARQUIVO_ENVIANDO) or {}
        self.enviando = enviando if enviando.get("formato") == VERSAO_DOS_DADOS else {}

    # ---- JSON genérico ----------------------------------------------------
    def _ler(self, nome: str) -> Any | None:
        """O conteúdo do arquivo (``None``: não existe).

        Quem pede de novo recebe o mesmo objeto, então ninguém pode mudar nada nele: para mudar,
        faça outro e grave.
        """
        with suppress(OSError):  # com o disco cheio não dá para terminar, mas ler tem que dar
            self._terminar_gravacao()
        if nome in self._gravando:
            return self._gravando[nome]
        caminho = self.pasta / nome
        try:
            carimbo = _carimbo(caminho)
        except FileNotFoundError:
            return None
        if nome in self._lidos and self._lidos[nome][0] == carimbo:
            return self._lidos[nome][1]
        try:
            dados = json.loads(_insistir(lambda: caminho.read_text(encoding="utf-8")))
            self._lidos[nome] = (carimbo, dados)
            return dados
        except (OSError, ValueError):
            # Arquivo estragado: guarda uma cópia para não perder nada e segue sem ele. Se este
            # aparelho está ligado aos outros, o que havia nele volta (``aplicativo.sincronia``).
            carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
            caminho.replace(caminho.with_name(f"{caminho.stem}.corrompido-{carimbo}.json"))
            self.mudados = set(TIPOS)
            self.estragados.add(caminho.stem)
            return None

    def _gravar(self, nome: str, dados: Any) -> None:
        self._gravar_juntos({nome: dados})

    def _trocar_arquivo(self, nome: str, dados: Any) -> None:
        texto = self._para_texto(nome, dados)
        self._lidos[nome] = (gravar_inteiro(self.pasta / nome, texto.encode("utf-8")), dados)

    def _para_texto(self, nome: str, dados: Any) -> str:
        """Um registro por linha; o que não mudou desde a última vez já tem o texto pronto."""
        if nome == ARQUIVO_GRAVANDO:
            arquivos = [f"{json.dumps(n)}: {self._para_texto(n, d)}" for n, d in dados.items()]
            return "{\n" + ",\n".join(arquivos) + "\n}"
        da_base = nome.startswith("base-")
        if not da_base and not isinstance(dados, list):
            return json.dumps(dados, ensure_ascii=False, indent=2)
        antes = self._linhas.get(nome, {})
        linhas = {
            id(registro): antes.get(id(registro))
            or (registro, json.dumps(registro, ensure_ascii=False))
            for registro in (dados.values() if da_base else dados)
        }
        self._linhas[nome] = linhas
        if da_base:
            textos = [f"{json.dumps(chave)}: {linhas[id(r)][1]}" for chave, r in dados.items()]
            return "{\n" + ",\n".join(textos) + "\n}"
        return "[\n" + ",\n".join(linhas[id(registro)][1] for registro in dados) + "\n]"

    def _gravar_juntos(self, arquivos: dict[str, Any]) -> None:
        """Grava vários arquivos que só fazem sentido juntos: ou mudam todos, ou nenhum.

        Primeiro vai tudo para um arquivo só. Dali para a frente, se o aplicativo fechar (ou o
        disco encher) no meio, a gravação termina antes de qualquer outra leitura ou gravação.
        """
        self._terminar_gravacao()
        if any(f"{tipo}.json" in arquivos for tipo in TIPOS):
            self.antes_de_mudar({})
        if len(arquivos) > 1:
            self._trocar_arquivo(ARQUIVO_GRAVANDO, arquivos)
            self._gravando = arquivos
            self._terminar_gravacao()
        else:
            for nome, dados in arquivos.items():
                self._trocar_arquivo(nome, dados)

    def _terminar_gravacao(self) -> None:
        if self._gravando:
            for nome, dados in self._gravando.items():
                self._trocar_arquivo(nome, dados)
            _insistir(lambda: (self.pasta / ARQUIVO_GRAVANDO).unlink(missing_ok=True))
            self._lidos.pop(ARQUIVO_GRAVANDO, None)
            self._gravando = {}

    def _salvar(self, tipo: str, dados: Any) -> None:
        """Grava o que a pessoa mudou aqui e avisa quem leva para os outros aparelhos."""
        self._gravar(f"{tipo}.json", dados)
        self.mudou(tipo)

    def mudou(self, *tipos: str) -> None:
        """Avisa quem leva para os outros aparelhos e para as páginas dos clientes."""
        self.mudados.update(tipos)
        self.ao_salvar()
        if "agenda" in tipos or "empresa" in tipos:
            self.ao_mudar_agenda()

    def _salvar_unico(self, tipo: str, dados: dict[str, Any]) -> None:
        """Preços, regras ou empresa. Se está tudo igual, não conta como mudança."""
        salvos = self._ler(f"{tipo}.json")
        if salvos is None or {**salvos, "alterado_em": ""} != {**dados, "alterado_em": ""}:
            self._salvar(tipo, {**dados, "alterado_em": _agora()})

    # ---- preços, regras e empresa ----------------------------------------
    def precos_sao_de_exemplo(self) -> bool:
        """Verdadeiro enquanto a empresa ainda não salvou a própria tabela."""
        return not (self.pasta / ARQUIVO_PRECOS).exists()

    def carregar_tabela(self) -> TabelaPrecos:
        dados = self._ler(ARQUIVO_PRECOS)
        return TabelaPrecos.de_dict(dados) if dados else tabela_exemplo()

    def salvar_tabela(self, tabela: TabelaPrecos) -> None:
        self._salvar_unico("precos", tabela.para_dict())

    def carregar_regras(self) -> Regras:
        dados = self._ler(ARQUIVO_REGRAS)
        return Regras.de_dict(dados) if dados else Regras()

    def salvar_regras(self, regras: Regras) -> None:
        self._salvar_unico("regras", regras.para_dict())

    def carregar_empresa(self) -> Empresa:
        dados = self._ler(ARQUIVO_EMPRESA)
        return Empresa.de_dict(dados) if dados else Empresa()

    def salvar_empresa(self, empresa: Empresa) -> None:
        self._salvar_unico("empresa", empresa.para_dict())

    # ---- orçamentos -------------------------------------------------------
    def procurar_orcamentos(self, termo: str = "") -> Iterator[Orcamento]:
        """Do mais novo para o mais antigo, os que têm o ``termo`` no cliente ou no número.

        Monta um de cada vez: a lista da tela só mostra o começo.
        """
        termo = termo.strip().lower()
        achados = [
            dados
            for dados in self.registros("orcamentos").values()
            if termo in dados["cliente"]["nome"].lower()
            or termo in (str(dados["numero"]), str(dados.get("numero_antigo")))
        ]
        achados.sort(key=lambda dados: dados["numero"], reverse=True)
        return map(Orcamento.de_dict, achados)

    def listar_orcamentos(self) -> list[Orcamento]:
        """Orçamentos do mais novo para o mais antigo."""
        return list(self.procurar_orcamentos())

    def obter_orcamento(self, numero: int) -> Orcamento | None:
        """O orçamento desse número, ou ``None`` se não existe (foi excluído)."""
        return self.orcamentos_de_numero([numero]).get(numero)

    def orcamentos_de_numero(self, numeros: Iterable[int]) -> dict[int, Orcamento]:
        """Número → orçamento, só dos que existem."""
        numeros = set(numeros)
        return {
            dados["numero"]: Orcamento.de_dict(dados)
            for dados in self.registros("orcamentos").values()
            if dados["numero"] in numeros
        }

    def orcamento_de_id(self, id_orcamento: str) -> Orcamento | None:
        """O mesmo orçamento, até quando o número dele mudou ao juntar com outro aparelho."""
        dados = self.registros("orcamentos").get(id_orcamento)
        return dados and Orcamento.de_dict(dados)

    def salvar_orcamento(self, orcamento: Orcamento) -> Orcamento:
        """Salva (ou atualiza) o orçamento. Orçamento novo ganha o próximo número."""
        orcamentos = self.registros("orcamentos")
        salvo = self.orcamento_de_id(orcamento.id)
        if salvo is not None:
            # O número só muda ao juntar com outro aparelho, e aí o do arquivo é o certo.
            orcamento.numero, orcamento.numero_antigo = salvo.numero, salvo.numero_antigo
            if orcamento == salvo:
                return orcamento
        else:
            usados = {dados["numero"] for dados in orcamentos.values()}
            if not orcamento.numero or orcamento.numero in usados:
                ultimo = (self._ler(ARQUIVO_CONTADOR) or {}).get("ultimo_numero", 0)
                orcamento.numero = max([ultimo, *usados]) + 1
                self._salvar("contador", {"ultimo_numero": orcamento.numero})
        orcamento.alterado_em = _agora()
        orcamentos[orcamento.id] = orcamento.para_dict()
        self._salvar("orcamentos", list(orcamentos.values()))
        return orcamento

    def excluir_orcamento(self, numero: int) -> None:
        orcamentos = self.registros("orcamentos")
        chaves = [chave for chave, dados in orcamentos.items() if dados["numero"] == numero]
        self._excluir("orcamentos", chaves)

    # ---- projetos (estruturas) ------------------------------------------------
    def procurar_projetos(self, termo: str = "") -> Iterator[Projeto]:
        """Do alterado mais recente para o mais antigo, os que têm o ``termo`` no nome ou no
        cliente. Monta um de cada vez."""
        termo = termo.strip().lower()
        achados = [
            dados
            for dados in self.registros("projetos").values()
            if termo in str(dados.get("nome", "")).lower()
            or termo in str(dados.get("cliente", "")).lower()
        ]
        achados.sort(key=lambda dados: str(dados.get("alterado_em", "")), reverse=True)
        return map(Projeto.de_dict, achados)

    def listar_projetos(self) -> list[Projeto]:
        """Projetos do alterado mais recente para o mais antigo."""
        return list(self.procurar_projetos())

    def obter_projeto(self, id_projeto: str) -> Projeto | None:
        dados = self.registros("projetos").get(id_projeto)
        return dados and Projeto.de_dict(dados)

    def salvar_projeto(self, projeto: Projeto) -> None:
        if projeto == self.obter_projeto(projeto.id):
            return  # nada mudou (só abriu e fechou)
        projeto.alterado_em = _agora()
        outros = self.registros("projetos")
        outros.pop(projeto.id, None)
        self._salvar("projetos", [projeto.para_dict(), *outros.values()])

    def excluir_projeto(self, id_projeto: str) -> None:
        self._excluir("projetos", [id_projeto])

    # ---- agenda ---------------------------------------------------------------
    def listar_servicos(self) -> list[Servico]:
        """Todos os serviços da agenda, por dia e hora (os sem dia ficam no fim)."""
        servicos = map(Servico.de_dict, self.registros("agenda").values())
        return sorted(servicos, key=agenda.ordem)

    def obter_servico(self, id_servico: str) -> Servico | None:
        dados = self.registros("agenda").get(id_servico)
        return dados and Servico.de_dict(dados)

    def salvar_servico(self, *servicos: Servico) -> None:
        mudaram = [s for s in servicos if s != self.obter_servico(s.id)]
        if not mudaram:
            return  # só abriu e fechou
        registros = self.registros("agenda")
        for servico in mudaram:
            servico.alterado_em = datetime.now().replace(microsecond=0)
            registros[servico.id] = servico.para_dict()
        self._salvar("agenda", list(registros.values()))

    def excluir_servico(self, id_servico: str) -> None:
        self._excluir("agenda", [id_servico])

    def lembretes(self) -> list[Lembrete]:
        """As manutenções das instalações (``motor.manutencao``).

        O número na aba pede a lista a cada toque: a conta só se refaz se alguma coisa mudou.
        """
        salvos, meses = self._ler(ARQUIVO_AGENDA), self.carregar_regras().meses_manutencao
        if (
            self._lembretes is None
            or self._lembretes[0] is not salvos
            or self._lembretes[1] != meses
        ):
            self._lembretes = (salvos, meses, lembretes(self.listar_servicos(), meses))
        return self._lembretes[2]

    # ---- página que os clientes acompanham ---------------------------------------
    def carregar_ligacao(self) -> Ligacao:
        return Ligacao.de_dict(self._ler(ARQUIVO_ACOMPANHAMENTO) or {})

    def salvar_ligacao(self, ligacao: Ligacao) -> None:
        antes = self.carregar_ligacao().codigos
        self._gravar(ARQUIVO_ACOMPANHAMENTO, ligacao.para_dict())
        if ligacao.codigos != antes:
            self.mudou("links")

    def tirar_link(self, id_servico: str) -> None:
        """O serviço fica sem link, e o código entra na fila dos que saem do ar."""
        ligacao = self.carregar_ligacao()
        if id_servico in ligacao.links:
            self._anotar_exclusao("links", [id_servico])
            ligacao.a_tirar.append(ligacao.links.pop(id_servico).codigo)
            self.salvar_ligacao(ligacao)

    # ---- os mesmos dados nos outros aparelhos (aplicativo.sincronia) ----------------
    def _excluir(self, tipo: str, chaves: list[str]) -> None:
        registros = self.registros(tipo)
        self.antes_de_mudar({tipo: {c: registros[c] for c in chaves if c in registros}})
        self._anotar_exclusao(tipo, chaves)
        self._salvar(tipo, [dados for chave, dados in registros.items() if chave not in chaves])

    def _anotar_exclusao(self, tipo: str, chaves: list[str]) -> None:
        """Antes de excluir: é o que separa o excluído do que se perdeu num arquivo estragado."""
        if chaves and (self.origem or self.carregar_ligacao().copia):
            excluidos = self._ler(ARQUIVO_EXCLUIDOS) or {}
            juntos = sorted({*excluidos.get(tipo, ()), *chaves})
            self._gravar(ARQUIVO_EXCLUIDOS, {**excluidos, tipo: juntos})

    def pegar_mudados(self) -> set[str]:
        """Os tipos que mudaram desde a última vez que alguém perguntou."""
        mudados, self.mudados = self.mudados, set()
        return mudados

    def registros(self, tipo: str) -> Registros:
        """O que este aparelho tem de um tipo. Ninguém pode mudar um registro: faça outro."""
        if tipo == "links":
            codigos = self.carregar_ligacao().codigos
            return {chave: {"codigo": codigo} for chave, codigo in codigos.items()}
        return por_id(tipo, self._ler(f"{tipo}.json"))

    def arquivos_da_empresa(self) -> dict[str, bytes]:
        """Os arquivos dos registros, como estão agora. Os links ficam com a chave da página."""
        self._terminar_gravacao()
        caminhos = [self.pasta / f"{tipo}.json" for tipo in TIPOS if tipo != "links"]
        return {
            caminho.name: _insistir(caminho.read_bytes) for caminho in caminhos if caminho.exists()
        }

    def guardar_envio(self, pedido: dict[str, Any]) -> None:
        """Antes de mandar: se a resposta se perder, o mesmo pedido vai de novo."""
        self._gravar(ARQUIVO_ENVIANDO, pedido)
        self.enviando = pedido

    def _registros_da_base(self, tipo: str) -> Registros:
        if not self.origem:
            return {}
        nome = f"base-{tipo}.json"
        dados = self._ler(nome)
        if dados is None:  # sem comparar com nada: recebe tudo de novo
            self.desde, self.enviando = 0, {}
            self._gravar_juntos(
                {f"base-{tipo}.json": {} for tipo in TIPOS}
                | {ARQUIVO_SINCRONIA: {"origem": self.origem, "desde": 0}, ARQUIVO_ENVIANDO: {}}
            )
            raise BasePerdida
        # Quase tudo é igual ao que está aqui: os dois usam o mesmo registro, e a memória não dobra.
        daqui = self.registros(tipo)
        juntos = {
            chave: meu if (meu := daqui.get(chave)) == registro else registro
            for chave, registro in dados.items()
        }
        if nome in self._lidos:
            self._lidos[nome] = (self._lidos[nome][0], juntos)
        return dict(juntos)

    @contextmanager
    def copias(
        self, origem: str | None = None, desde: int | None = None, do_zero: bool = False
    ) -> Iterator[Copias]:
        """Os registros daqui e os da base, para comparar e mudar. Grava o que mudou ao sair.

        ``origem`` e ``desde``: a página respondeu, e é até ali que este aparelho está em dia.
        ``do_zero``: a base que havia era de outra cópia e não serve para comparar.
        """
        excluidos = self._ler(ARQUIVO_EXCLUIDOS) or {}
        copias = Copias(
            aparelho=Copia(self.registros),
            base=Copia(lambda tipo: {} if do_zero else self._registros_da_base(tipo)),
            excluidos={tipo: list(chaves) for tipo, chaves in excluidos.items()},
        )
        yield copias
        ate_onde = (
            self.origem if origem is None else origem,
            self.desde if desde is None else desde,
        )
        arquivos = {
            nome: dados
            for tipo in copias.aparelho.mudou
            for nome, dados in [self._arquivo(tipo, copias.aparelho[tipo])]
        }
        # Na primeira vez ficam todos: se um sumir depois, foi porque se perdeu.
        for tipo in TIPOS if ate_onde[0] != self.origem else copias.base.mudou:
            arquivos[f"base-{tipo}.json"] = copias.base[tipo]
        if ate_onde != (self.origem, self.desde):
            arquivos[ARQUIVO_SINCRONIA] = {"origem": ate_onde[0], "desde": ate_onde[1]}
        if copias.excluidos != excluidos:
            arquivos[ARQUIVO_EXCLUIDOS] = copias.excluidos
        respondeu = origem is not None and self.enviando
        if respondeu:
            arquivos[ARQUIVO_ENVIANDO] = {}
        self._gravar_juntos(arquivos)
        self.origem, self.desde = ate_onde
        if respondeu:
            self.enviando = {}

    def _arquivo(self, tipo: str, registros: Registros) -> tuple[str, Any]:
        """O nome e o conteúdo do arquivo com esses registros."""
        if tipo == "links":
            ligacao = self.carregar_ligacao()
            codigos = {chave: dados["codigo"] for chave, dados in registros.items()}
            # Quem saiu, ou foi trocado pelo do outro aparelho, não pode continuar no ar.
            ligacao.a_tirar += [
                link.codigo
                for chave, link in ligacao.links.items()
                if codigos.get(chave) != link.codigo
            ]
            ligacao.links = {
                chave: link
                if (link := ligacao.links.get(chave)) and link.codigo == codigo
                else Link(codigo, DE_OUTRO_APARELHO)
                for chave, codigo in codigos.items()
            }
            return ARQUIVO_ACOMPANHAMENTO, ligacao.para_dict()
        if tipo in UNICOS:
            return f"{tipo}.json", registros[UNICO]
        return f"{tipo}.json", list(registros.values())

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

    # ---- pastas -------------------------------------------------------------------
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


def gravar_inteiro(destino: Path, conteudo: bytes) -> tuple[int, ...]:
    """Grava num arquivo temporário e troca no fim: se o app fechar no meio, o antigo continua."""
    descritor, temporario = tempfile.mkstemp(
        dir=destino.parent, prefix=f".{destino.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(conteudo)
            arquivo.flush()
            os.fsync(arquivo.fileno())  # já no disco: a luz pode acabar logo depois da troca
        carimbo = _carimbo(temporario)
        _insistir(lambda: os.replace(temporario, destino))
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise
    return carimbo


def _carimbo(caminho: Path | str) -> tuple[int, ...]:
    """Muda sempre que o arquivo é trocado (até por outra janela do aplicativo)."""
    arquivo = _insistir(lambda: os.stat(caminho))
    return arquivo.st_mtime_ns, arquivo.st_size, arquivo.st_ino


def _insistir(mexer: Callable[[], T]) -> T:
    """No Windows, o antivírus pode estar olhando o arquivo bem na hora de ler ou trocar."""
    for tentativa in range(9):
        try:
            return mexer()
        except PermissionError:
            time.sleep(0.02 * (tentativa + 1))
    return mexer()
