"""Milhares de situações sorteadas com vários aparelhos: nada pode se perder.

Para rodar mais do que as de sempre: ``SITUACOES=2000 pytest tests/test_sincronia_sorteada.py``
(e ``PRIMEIRA=500`` começa da situação 500).
"""

import os
import random
import shutil
import uuid
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from aplicativo.acompanhamento import Ligacao, Link
from aplicativo.sincronia import DE_ESCOLHER, TIPOS, UNICO, Chegada, normalizar, sincronizar
from motor import ItemOrcamento, Orcamento
from motor.acompanhamento import novo_codigo
from motor.agenda import FASES, Servico
from motor.estrutura import Estrutura, Modulo, Projeto
from tests.aparelhos import Aparelho, Fechou, Relogio, SemInternet, relogio  # noqa: F401
from tests.pagina_falsa import DadosDaEmpresa

# Cada aparelho tem um campo "dele" em cada registro, e os itens e estruturas que ele criou. Só
# ele mexe ali. No fim, em todos os aparelhos, tem que estar o último valor que cada um escreveu:
# se sumiu ou voltou um valor antigo, as regras de juntar perderam alguma coisa.

CAMPOS = {
    "orcamentos": ("observacoes", "cliente.nome", "cliente.endereco", "cliente.telefone"),
    "projetos": ("observacoes", "nome", "cliente", "local"),
    "agenda": ("observacoes", "cliente.telefone", "pedido_tempera", "descricao"),
    "precos": ("mao_de_obra_m2", "mao_de_obra_minima", "margem_pct", "ferragens.roldana"),
    "regras": ("validade_dias", "parcelas_sem_juros", "area_minima_m2", "arredondamento_mm"),
    "empresa": ("telefone", "whatsapp", "endereco", "instagram"),
}


def _pedacos(tipo: str, dados: dict | None) -> dict[str, object]:
    """O registro em pedaços que só um aparelho muda: cada campo, item e estrutura."""
    if dados is None:
        # Preços e ajustes que ninguém salvou ainda valem o que vem de fábrica.
        return _pedacos(tipo, normalizar(tipo, {})) if tipo in DE_ESCOLHER else {}
    pedacos = {}
    for campo in CAMPOS[tipo]:
        valor = dados
        for parte in campo.split("."):
            valor = valor[parte]
        pedacos[campo] = valor
    if tipo == "agenda":
        pedacos["fase"] = (dados["fase"], dados["historico"])
        pedacos["dia"] = (dados["data"], dados["hora"])
    for lista in ("itens", "estruturas"):
        pedacos |= {item["id"]: item for item in dados.get(lista, ())}
    return pedacos


class Situacao:
    """Uma empresa com alguns aparelhos, e uma sequência sorteada do que pode acontecer."""

    def __init__(self, pasta: Path, semente: int) -> None:
        self.sorte = random.Random(semente)
        self.pasta = pasta
        self.pagina = DadosDaEmpresa(letras_por_resposta=self.sorte.choice([0, 3000, 1_000_000]))
        self.aparelhos = [
            Aparelho(pasta / f"aparelho{n}", self.pagina) for n in range(self.sorte.randint(2, 4))
        ]
        self.diferencas = [timedelta(minutes=self.sorte.randint(-90, 90)) for _ in self.aparelhos]
        # O último valor que alguém escreveu em cada pedaço (``None``: tirou o item).
        self.verdade: dict[tuple[str, str], dict[str, object]] = {}
        # No fim tem que existir? ``None``: tanto faz (excluíram, e depois só puseram e tiraram).
        self.fica: dict[tuple[str, str], bool | None] = {}
        self.excluido_com: dict[tuple[str, str], dict[str, object]] = {}  # o que se via na hora
        # O limite conhecido: quem estava atrasado e mexe num registro que outro excluiu traz ele
        # de volta como tinha. Se um terceiro mudou o mesmo campo, há disputa (e o aviso dela).
        self.atrasados: dict[tuple[str, str], set[str]] = {}
        self.vinculos: dict[str, str] = {}  # id do serviço → id do orçamento
        self.codigos: set[str] = set()  # links que já foram para o ar
        self.contagem = 0

    # ---- o que as pessoas fazem ----------------------------------------------------------------
    def texto(self) -> str:
        self.contagem += 1
        return f"valor {self.contagem}"

    def como_esta(self, quem: int, tipo: str, chave: str) -> dict | None:
        dados = self.aparelhos[quem].dados.registros(tipo).get(chave)
        return dados and normalizar(tipo, dados)

    def mexer(self, quem: int, tipo: str, chave: str, salvar) -> None:
        """Salva, e anota o que ficou no arquivo (o aplicativo pode fechar no meio)."""
        antes = _pedacos(tipo, self.como_esta(quem, tipo, chave))

        def anotar() -> None:
            agora = _pedacos(tipo, self.como_esta(quem, tipo, chave))
            mudou = {p: agora.get(p) for p in {**antes, **agora} if antes.get(p) != agora.get(p)}
            if mudou:
                self.verdade.setdefault((tipo, chave), {}).update(mudou)
                self.fica[tipo, chave] = bool(self.nao_viu(tipo, chave)) or None

        self.depois = anotar
        salvar()

    def nao_viu(self, tipo: str, chave: str) -> dict[str, object]:
        """O que os outros escreveram e quem excluiu por último não tinha visto."""
        verdade = self.verdade.get((tipo, chave), {})
        if (tipo, chave) not in self.excluido_com:
            return verdade
        via = self.excluido_com[tipo, chave]
        return {pedaco: valor for pedaco, valor in verdade.items() if via.get(pedaco) != valor}

    def mexer_no_campo(self, quem: int, tipo: str, objeto, valor=None) -> None:
        *caminho, campo = CAMPOS[tipo][quem].split(".")
        for parte in caminho:
            objeto = getattr(objeto, parte)
        valor = self.texto() if valor is None else valor
        if isinstance(objeto, dict):
            objeto[campo] = valor
        else:
            setattr(objeto, campo, valor)

    def orcamento(self, quem: int) -> None:
        dados, sorte = self.aparelhos[quem].dados, self.sorte
        lista = dados.listar_orcamentos()
        novo = not lista or sorte.random() < 0.3
        orc = Orcamento() if novo else sorte.choice(lista)
        meus = [item for item in orc.itens if item.ambiente.startswith(f"{quem}:")]
        acao = sorte.random()
        if acao < 0.4 or novo:
            self.mexer_no_campo(quem, "orcamentos", orc)
        if acao > 0.3 or novo:
            if meus and sorte.random() < 0.5:
                item = sorte.choice(meus)
                if sorte.random() < 0.5:
                    orc.itens.remove(item)
                else:
                    item.medidas = {"largura": sorte.randint(500, 3000), "altura": 2100}
                    item.quantidade += 1
            else:
                medidas = {"largura": 1200, "altura": 1000}
                orc.itens.insert(
                    sorte.randint(0, len(orc.itens)),
                    ItemOrcamento("janela_2f", medidas, ambiente=f"{quem}: {self.texto()}"),
                )
        self.mexer(quem, "orcamentos", orc.id, lambda: dados.salvar_orcamento(orc))

    def projeto(self, quem: int) -> None:
        dados, sorte = self.aparelhos[quem].dados, self.sorte
        lista = dados.listar_projetos()
        novo = not lista or sorte.random() < 0.3
        projeto = Projeto() if novo else sorte.choice(lista)
        minhas = [e for e in projeto.estruturas if e.nome.startswith(f"{quem}:")]
        if novo or sorte.random() < 0.5:
            self.mexer_no_campo(quem, "projetos", projeto)
        elif minhas and sorte.random() < 0.6:
            estrutura = sorte.choice(minhas)
            if sorte.random() < 0.4:
                projeto.estruturas.remove(estrutura)
            else:
                estrutura.largura += 10
                estrutura.modulos.append(Modulo("fixo"))
        else:
            projeto.estruturas.append(Estrutura(nome=f"{quem}: {self.texto()}"))
        self.mexer(quem, "projetos", projeto.id, lambda: dados.salvar_projeto(projeto))

    def servico(self, quem: int) -> None:
        dados, sorte = self.aparelhos[quem].dados, self.sorte
        lista = dados.listar_servicos()
        novo = not lista or sorte.random() < 0.3
        servico = Servico() if novo else sorte.choice(lista)
        if novo and (orcamentos := dados.listar_orcamentos()):
            orcamento = sorte.choice(orcamentos)
            servico.orcamento = orcamento.numero
            self.vinculos[servico.id] = orcamento.id
        self.mexer_no_campo(quem, "agenda", servico)
        if quem == 0:
            servico.mudar_fase(sorte.choice(list(FASES)), quando=Relogio.now())
        if quem == 1:
            servico.data = date(2027, 1, 1) + timedelta(days=sorte.randint(0, 40))
            servico.hora = time(sorte.randint(8, 17))
        self.mexer(quem, "agenda", servico.id, lambda: dados.salvar_servico(servico))

    def ajustes(self, quem: int) -> None:
        """Preços, regras e empresa: só depois de ligado (antes, o aplicativo pergunta)."""
        dados = self.aparelhos[quem].dados
        if not dados.origem:
            return
        self.contagem += 1
        tipo, ler, salvar, valor = self.sorte.choice(
            [
                ("precos", dados.carregar_tabela, dados.salvar_tabela, Decimal(self.contagem)),
                ("regras", dados.carregar_regras, dados.salvar_regras, self.contagem),
                ("empresa", dados.carregar_empresa, dados.salvar_empresa, None),
            ]
        )
        objeto = ler()
        self.mexer_no_campo(quem, tipo, objeto, valor)
        self.mexer(quem, tipo, UNICO, lambda: salvar(objeto))

    def excluir(self, quem: int) -> None:
        dados = self.aparelhos[quem].dados
        tipo = self.sorte.choice(["orcamentos", "projetos", "agenda"])
        registros = dados.registros(tipo)
        if not registros:
            return
        chave = self.sorte.choice(sorted(registros))
        vejo = _pedacos(tipo, self.como_esta(quem, tipo, chave))

        def depois() -> None:
            if self.como_esta(quem, tipo, chave) is None:
                ultimos = vejo | self.verdade.get((tipo, chave), {})
                for outro in range(len(self.aparelhos)):
                    tem = _pedacos(tipo, self.como_esta(outro, tipo, chave))
                    self.atrasados.setdefault((tipo, chave), set()).update(
                        pedaco
                        for pedaco in tem
                        if tem[pedaco] not in (vejo.get(pedaco), ultimos.get(pedaco))
                    )
                self.excluido_com[tipo, chave] = vejo
                self.verdade[tipo, chave] = self.nao_viu(tipo, chave)
                self.fica[tipo, chave] = bool(self.verdade[tipo, chave])

        self.depois = depois
        if tipo == "orcamentos":
            dados.excluir_orcamento(registros[chave]["numero"])
        elif tipo == "projetos":
            dados.excluir_projeto(chave)
        else:
            dados.excluir_servico(chave)
            dados.tirar_link(chave)

    def link(self, quem: int) -> None:
        """Como no aplicativo: primeiro fica em dia, depois cria."""
        aparelho = self.aparelhos[quem]
        self.sincronizar(quem)
        if aparelho.dados.mudados or not aparelho.dados.origem:
            return
        ligacao = aparelho.dados.carregar_ligacao()
        sem_link = [s.id for s in aparelho.dados.listar_servicos() if s.id not in ligacao.links]
        if sem_link:
            codigo = novo_codigo()
            ligacao.links[self.sorte.choice(sem_link)] = Link(codigo)
            aparelho.dados.salvar_ligacao(ligacao)  # só depois de salvo ele vai para o ar
            self.codigos.add(codigo)

    # ---- o que acontece com os aparelhos -----------------------------------------------------
    def sincronizar(self, quem: int, falhas: bool = True) -> None:
        aparelho = self.aparelhos[quem]

        async def pedir(pedido: dict) -> dict:
            sorte = self.sorte.random() if falhas else 1
            if sorte < 0.1:
                raise SemInternet  # nem chegou
            resposta = self.pagina.atender(pedido)
            if sorte < 0.2:
                raise SemInternet  # chegou, mas o aplicativo não ficou sabendo
            if sorte < 0.3 and quem + 1 < len(self.aparelhos):  # outro passa na frente
                await sincronizar(self.aparelhos[quem + 1].dados, self.aparelhos[quem + 1].pedir)
            elif sorte < 0.4:  # a pessoa continua trabalhando enquanto espera
                self.sorte.choice([self.orcamento, self.servico, self.ajustes])(quem)
                self.depois()
                self.depois = lambda: None
            return resposta

        try:
            aparelho.sincronizar(pedir)
        except SemInternet:
            pass

    def estragar(self, quem: int) -> None:
        """Um arquivo se estraga num aparelho que estava em dia: tudo tem que voltar."""
        aparelho = self.aparelhos[quem]
        aparelho.sincronizar()
        arquivos = [a for a in aparelho.pasta.glob("*.json") if "corrompido" not in a.name]
        arquivo = self.sorte.choice(sorted(arquivos))
        if arquivo.name == "acompanhamento.json":  # a fila dos que saem do ar estava aqui
            self.codigos -= set(aparelho.dados.carregar_ligacao().a_tirar)
        arquivo.write_text(self.sorte.choice(["", "{", "\0\0\0"]), encoding="utf-8")
        # Os de controle só são lidos ao abrir, ou quando outro aparelho mudar alguma coisa.
        if self.sorte.random() < 0.5 or arquivo.name.startswith(("base-", "sincronia")):
            aparelho.abrir()
        aparelho.tudo()  # a tela lê os arquivos
        if arquivo.name == "acompanhamento.json":  # a pessoa liga de novo
            aparelho.dados.salvar_ligacao(Ligacao("https://exemplo", "chave", copia=True))
        aparelho.sincronizar()

    def backup_do_android(self, quem: int) -> None:
        """De noite, com o celular em dia, o Google guarda a pasta do aplicativo."""
        self.aparelhos[quem].sincronizar()
        guardada = self.pasta / f"backup{quem}"
        shutil.rmtree(guardada, ignore_errors=True)
        shutil.copytree(self.aparelhos[quem].pasta, guardada)

    def celular_novo(self, quem: int) -> None:
        """Vem com o que o velho tinha naquela noite, e busca o resto na página assim que abre."""
        aparelho, guardada = self.aparelhos[quem], self.pasta / f"backup{quem}"
        if not guardada.exists():
            return
        aparelho.sincronizar()
        self.codigos -= set(aparelho.dados.carregar_ligacao().a_tirar)  # a fila se perde
        shutil.rmtree(aparelho.pasta)
        shutil.copytree(guardada, aparelho.pasta)
        aparelho.abrir()
        aparelho.sincronizar()

    def passo(self) -> None:
        sorte = self.sorte
        quem = sorte.randrange(len(self.aparelhos))
        aparelho = self.aparelhos[quem]
        Relogio.diferenca = self.diferencas[quem]
        acao = sorte.choices(
            [
                self.orcamento,
                self.projeto,
                self.servico,
                self.ajustes,
                self.excluir,
                self.link,
                self.sincronizar,
                self.estragar,
                self.backup_do_android,
                self.celular_novo,
                lambda quem: aparelho.abrir(),
            ],
            [8, 4, 6, 2, 3, 2, 14, 1, 1, 1, 1],
        )[0]
        self.depois = lambda: None
        if sorte.random() < 0.1:
            aparelho.cair_em = sorte.randint(0, 8)
        try:
            acao(quem)
        except Fechou:
            aparelho.abrir()
        aparelho.cair_em = None
        self.depois()

    # ---- no fim --------------------------------------------------------------------------------
    def conferir(self) -> None:
        for _ in range(3):
            for quem in range(len(self.aparelhos)):
                self.sincronizar(quem, falhas=False)
        versao = self.pagina.versao
        for aparelho in self.aparelhos:
            aparelho.pedidos = 0
            aparelho.abrir()
            assert aparelho.sincronizar() == Chegada()
            assert aparelho.pedidos == 1
        assert self.pagina.versao == versao, "ninguém mudou nada, e mesmo assim foi mandado"

        tudo = self.aparelhos[0].tudo()
        for aparelho in self.aparelhos[1:]:
            assert aparelho.tudo() == tudo
        na_pagina = {tipo: {} for tipo in TIPOS}
        for (tipo, chave), (_, dados) in self.pagina.registros.items():
            if dados is not None:
                na_pagina[tipo][chave] = dados
        assert na_pagina == tudo

        numeros = [dados["numero"] for dados in tudo["orcamentos"].values()]
        assert len(set(numeros)) == len(numeros)
        assert (
            max(numeros, default=0)
            <= tudo["contador"].get(UNICO, {"ultimo_numero": 0})["ultimo_numero"]
        )
        for (tipo, chave), verdade in self.verdade.items():
            dados = tudo[tipo].get(chave)
            assert self.fica[tipo, chave] in (dados is not None, None), (tipo, chave)
            if dados is not None:
                pedacos = _pedacos(tipo, dados)
                for pedaco in verdade.keys() - self.atrasados.get((tipo, chave), set()):
                    assert pedacos.get(pedaco) == verdade[pedaco], (tipo, chave, pedaco)
        for servico, orcamento in self.vinculos.items():
            if servico in tudo["agenda"] and orcamento in tudo["orcamentos"]:
                certo = tudo["orcamentos"][orcamento]["numero"]
                assert tudo["agenda"][servico]["orcamento"] == certo

        # Nenhum link fica no ar sem que alguém saiba dele.
        no_ar = {dados["codigo"] for dados in tudo["links"].values()}
        a_tirar = {c for a in self.aparelhos for c in a.dados.carregar_ligacao().a_tirar}
        assert self.codigos <= no_ar | a_tirar


SITUACOES = int(os.environ.get("SITUACOES", "25"))
PRIMEIRA = int(os.environ.get("PRIMEIRA", "0"))


@pytest.mark.parametrize("semente", range(PRIMEIRA, PRIMEIRA + SITUACOES))
def test_nada_se_perde(tmp_path, monkeypatch, semente):
    ids = random.Random(semente)
    monkeypatch.setattr("motor.ids.uuid.uuid4", lambda: uuid.UUID(int=ids.getrandbits(128)))
    situacao = Situacao(tmp_path, semente)
    for _ in range(80):
        situacao.passo()
    situacao.conferir()
