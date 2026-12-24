"""Modelos de produtos em vidro temperado.

Cada modelo recebe as medidas do vão em milímetros e devolve a composição:

* as peças de vidro, com as medidas de corte para pedir na temperadora;
* os perfis de alumínio, com os comprimentos;
* as ferragens, com as quantidades.

As folgas, descontos e transpasses abaixo são VALORES INICIAIS. Cada kit e
cada fornecedor tem os seus: ajuste em ``Regras.ajustes_modelos`` (no
aplicativo: Ajustes > Modelos) depois de conferir com a equipe.

Os perfis e as ferragens de cada modelo vêm da composição
(``motor.composicao``): a padrão está aqui, em cada ``Modelo``; a da empresa fica
em ``Regras.composicoes`` (no aplicativo: Ajustes > Modelos).

Para criar um modelo novo: escreva a função que calcula os vidros (veja
``_box_frontal``) e cadastre um ``Modelo`` na lista ``_MODELOS`` no fim do arquivo.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from motor.composicao import MEDIDAS, ComposicaoModelo, ferragem, perfil
from motor.erros import ErroDeCalculo

# ---------------------------------------------------------------------------
# Estruturas
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Campo:
    """Uma medida que o usuário informa (sempre em mm)."""

    chave: str
    rotulo: str
    padrao: int | None = None
    minimo: int = 100
    maximo: int = 6000


@dataclass(frozen=True)
class Parametro:
    """Uma folga/desconto do modelo, em mm, que a empresa pode ajustar."""

    chave: str
    rotulo: str
    padrao: int


@dataclass(frozen=True)
class Peca:
    """Uma peça de vidro com a medida de corte (o que se pede na temperadora)."""

    nome: str
    largura_mm: int
    altura_mm: int
    quantidade: int = 1
    furacao: str = ""  # lembrete de furos/recortes antes da têmpera
    movel: bool = False  # folha que corre ou abre


@dataclass(frozen=True)
class TrechoPerfil:
    """Um trecho de perfil de alumínio."""

    perfil: str  # chave em motor.precos.PERFIS
    descricao: str
    comprimento_mm: int
    quantidade: int = 1


@dataclass(frozen=True)
class UsoFerragem:
    ferragem: str  # chave em motor.precos.FERRAGENS
    quantidade: int


@dataclass(frozen=True)
class Composicao:
    pecas: tuple[Peca, ...]
    perfis: tuple[TrechoPerfil, ...] = ()
    ferragens: tuple[UsoFerragem, ...] = ()
    # Medidas extras para a composição (ex.: largura da folha do lado 2 no box de canto)
    referencias: tuple[tuple[str, int], ...] = ()


Formula = Callable[[Mapping[str, int], Mapping[str, int]], Composicao]


@dataclass(frozen=True)
class Modelo:
    chave: str
    nome: str
    categoria: str
    descricao: str
    campos: tuple[Campo, ...]
    formula: Formula
    espessura_padrao: int = 8
    parametros: tuple[Parametro, ...] = ()
    composicao: ComposicaoModelo = ComposicaoModelo()  # perfis e ferragens padrão

    @property
    def usa_aluminio(self) -> bool:
        """Se a composição padrão leva alumínio (a da empresa pode ser outra)."""
        return bool(self.composicao.perfis)

    def parametros_com_ajustes(self, ajustes: Mapping[str, int] | None = None) -> dict[str, int]:
        """Valores dos parâmetros: o padrão do modelo, trocado pelos ajustes da empresa."""
        valores = {parametro.chave: parametro.padrao for parametro in self.parametros}
        for chave, valor in (ajustes or {}).items():
            if chave in valores:
                valores[chave] = int(valor)
        return valores

    def validar_medidas(self, medidas: Mapping[str, int]) -> dict[str, int]:
        validas: dict[str, int] = {}
        for campo in self.campos:
            valor = medidas.get(campo.chave)
            if valor is None:
                raise ErroDeCalculo(f"Informe: {campo.rotulo.lower()}.")
            valor = int(valor)
            if valor < campo.minimo:
                raise ErroDeCalculo(
                    f"{campo.rotulo}: {valor} mm é pequeno demais (mínimo {campo.minimo} mm). "
                    "Lembre que as medidas são em milímetros (ex.: 1200)."
                )
            if valor > campo.maximo:
                raise ErroDeCalculo(
                    f"{campo.rotulo}: {valor} mm passa do máximo de {campo.maximo} mm."
                )
            validas[campo.chave] = valor
        return validas

    def compor(
        self,
        medidas: Mapping[str, int],
        ajustes: Mapping[str, int] | None = None,
        composicao: ComposicaoModelo | None = None,
        espessura: int = 0,
    ) -> Composicao:
        """Calcula peças, perfis e ferragens para as medidas informadas.

        ``composicao``: os perfis e ferragens da empresa (sem ela, os do modelo).
        ``espessura`` do vidro: no de 10 mm o perfil U é o de 10 mm (0 = não troca).
        """
        validas = self.validar_medidas(medidas)
        vidros = self.formula(validas, self.parametros_com_ajustes(ajustes))
        for peca in vidros.pecas:
            if peca.largura_mm <= 0 or peca.altura_mm <= 0:
                raise ErroDeCalculo(
                    f"{self.nome}: a {peca.nome.lower()} ficou sem medida depois das folgas. "
                    "Confira as medidas."
                )
        perfis, ferragens = aplicar_composicao(
            composicao or self.composicao,
            medidas_de_referencia(validas, vidros),
            contagem_de_folhas(vidros.pecas),
        )
        perfis = tuple(perfil_no_vidro(trecho, espessura) for trecho in perfis)
        return Composicao(vidros.pecas, perfis, ferragens, vidros.referencias)

    def medidas_disponiveis(self) -> list[str]:
        """Medidas de referência que este modelo tem (para montar a composição)."""
        exemplo = {campo.chave: campo.padrao or 1500 for campo in self.campos}
        try:
            vidros = self.formula(exemplo, self.parametros_com_ajustes())
            referencias = medidas_de_referencia(exemplo, vidros)
        except ErroDeCalculo:
            referencias = {}
        return [chave for chave in MEDIDAS if chave in referencias or chave == "fixa"]

    def descrever_medidas(self, medidas: Mapping[str, int]) -> str:
        """Ex.: ``"Largura 1200 × Altura 1000 mm"``."""
        partes = [f"{c.rotulo} {medidas[c.chave]}" for c in self.campos if c.chave in medidas]
        return " × ".join(partes) + " mm"


# ---------------------------------------------------------------------------
# Composição: perfis e ferragens a partir das medidas
# ---------------------------------------------------------------------------


def medidas_de_referencia(medidas: Mapping[str, int], vidros: Composicao) -> dict[str, int]:
    """Medidas de onde sai o comprimento dos perfis (chaves de ``composicao.MEDIDAS``)."""
    referencias = {chave: int(valor) for chave, valor in medidas.items()}
    pecas = vidros.pecas
    if pecas:
        fixas = [p for p in pecas if not p.movel] or list(pecas)
        moveis = [p for p in pecas if p.movel] or list(pecas)
        referencias["largura_folha"] = pecas[0].largura_mm
        referencias["altura_folha_fixa"] = fixas[0].altura_mm
        referencias["altura_folha_movel"] = moveis[0].altura_mm
    referencias.update(dict(vidros.referencias))
    return referencias


def contagem_de_folhas(pecas: tuple[Peca, ...]) -> dict[str, int]:
    """Multiplicadores das quantidades (chaves de ``composicao.POR``)."""
    folhas = sum(p.quantidade for p in pecas)
    moveis = sum(p.quantidade for p in pecas if p.movel)
    return {"un": 1, "folha": folhas, "folha_movel": moveis, "folha_fixa": folhas - moveis}


def aplicar_composicao(
    composicao: ComposicaoModelo, referencias: Mapping[str, int], contagem: Mapping[str, int]
) -> tuple[tuple[TrechoPerfil, ...], tuple[UsoFerragem, ...]]:
    """Transforma as linhas da composição em trechos de perfil e ferragens.

    Linhas que dão comprimento ou quantidade zero (ex.: "por folha móvel" num
    vidro fixo) ficam de fora.
    """
    perfis = []
    for linha in composicao.perfis:
        comprimento = linha.comprimento(referencias)
        quantidade = linha.quantidade * contagem.get(linha.por, 1)
        if comprimento > 0 and quantidade > 0:
            perfis.append(TrechoPerfil(linha.perfil, linha.descricao, comprimento, quantidade))
    ferragens = []
    for linha in composicao.ferragens:
        quantidade = linha.quantidade * contagem.get(linha.por, 1)
        if quantidade > 0:
            ferragens.append(UsoFerragem(linha.ferragem, quantidade))
    return tuple(perfis), tuple(ferragens)


# Perfil U (o "PU"): chave -> a espessura do vidro que entra nele, em mm.
PERFIS_U = {"perfil_u": 8, "perfil_u_10": 10}


def perfil_u_do_vidro(chave: str, espessura: int) -> str:
    """O vidro de 10 mm não entra no perfil U de 8 mm: nele vai o de 10 mm."""
    return "perfil_u_10" if chave == "perfil_u" and espessura >= 10 else chave


def descricao_do_perfil(descricao: str, chave: str) -> str:
    """Põe a medida certa do perfil U: "Perfil U na base" -> "Perfil U 8 mm na base"."""
    medida = PERFIS_U.get(chave)
    if not medida:
        return descricao
    return re.sub(r"^Perfil U(?: \d+ mm)?(?= |$)", f"Perfil U {medida} mm", descricao)


def perfil_no_vidro(trecho: TrechoPerfil, espessura: int) -> TrechoPerfil:
    """O trecho com o perfil U que serve no vidro e a medida dele na descrição."""
    chave = perfil_u_do_vidro(trecho.perfil, espessura)
    return replace(trecho, perfil=chave, descricao=descricao_do_perfil(trecho.descricao, chave))


# ---------------------------------------------------------------------------
# Fórmulas (os vidros de cada modelo)
# ---------------------------------------------------------------------------

LARGURA = Campo("largura", "Largura")
ALTURA = Campo("altura", "Altura")

TRANSPASSE = Parametro("transpasse", "Transpasse (sobreposição) entre folhas", 50)


def _desconto_altura(qual: str, padrao: int) -> Parametro:
    return Parametro(
        f"desconto_altura_{qual}",
        f"Desconto na altura da folha {qual.replace('movel', 'móvel')}",
        padrao,
    )


def largura_folha_correr(largura_vao: int, folhas_moveis: int, transpasse: int) -> int:
    """Largura de cada folha de um sistema de correr.

    Com 1 folha móvel são 2 folhas e 1 transpasse: (vão + transpasse) / 2.
    Com 2 móveis (abrindo no centro) são 4 folhas e 2 transpasses:
    (vão + 2 × transpasse) / 4. Arredonda para baixo, ao milímetro.
    """
    total_folhas = 2 * folhas_moveis
    return (largura_vao + folhas_moveis * transpasse) // total_folhas


def _janela_correr(folhas_moveis: int) -> Formula:
    def formula(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
        largura, altura = m["largura"], m["altura"]
        folha = largura_folha_correr(largura, folhas_moveis, p["transpasse"])
        return Composicao(
            pecas=(
                Peca("Folha fixa", folha, altura - p["desconto_altura_fixa"], folhas_moveis),
                Peca(
                    "Folha móvel",
                    folha,
                    altura - p["desconto_altura_movel"],
                    folhas_moveis,
                    furacao="furo do fecho",
                    movel=True,
                ),
            )
        )

    return formula


def _box_frontal(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    largura, altura = m["largura"], m["altura"]
    folha = largura_folha_correr(largura, 1, p["transpasse"])
    return Composicao(
        pecas=(
            Peca("Folha fixa", folha, altura - p["desconto_altura_fixa"]),
            Peca(
                "Folha móvel",
                folha,
                altura - p["desconto_altura_movel"],
                furacao="furo do puxador",
                movel=True,
            ),
        )
    )


def _box_canto(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    lado1, lado2, altura = m["largura"], m["profundidade"], m["altura"]
    folha1 = largura_folha_correr(lado1, 1, p["transpasse"])
    folha2 = largura_folha_correr(lado2, 1, p["transpasse"])
    fixa = altura - p["desconto_altura_fixa"]
    movel = altura - p["desconto_altura_movel"]
    return Composicao(
        pecas=(
            Peca("Folha fixa (lado 1)", folha1, fixa),
            Peca("Folha móvel (lado 1)", folha1, movel, furacao="furo do puxador", movel=True),
            Peca("Folha fixa (lado 2)", folha2, fixa),
            Peca("Folha móvel (lado 2)", folha2, movel, furacao="furo do puxador", movel=True),
        ),
        referencias=(("largura_folha_2", folha2),),
    )


def _porta_correr(folhas_moveis: int) -> Formula:
    def formula(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
        largura, altura = m["largura"], m["altura"]
        folha = largura_folha_correr(largura, folhas_moveis, p["transpasse"])
        return Composicao(
            pecas=(
                Peca("Folha fixa", folha, altura - p["desconto_altura_fixa"], folhas_moveis),
                Peca(
                    "Folha móvel",
                    folha,
                    altura - p["desconto_altura_movel"],
                    folhas_moveis,
                    furacao="furos da fechadura e do puxador",
                    movel=True,
                ),
            )
        )

    return formula


def _porta_giro(furacao: str) -> Formula:
    def formula(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
        return Composicao(
            pecas=(
                Peca(
                    "Folha da porta",
                    m["largura"] - p["folga_largura"],
                    m["altura"] - p["folga_altura"],
                    furacao=furacao,
                    movel=True,
                ),
            )
        )

    return formula


def _vidro_fixo(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    largura, altura = m["largura"], m["altura"]
    return Composicao(pecas=(Peca("Vidro fixo", largura - p["folga"], altura - p["folga"]),))


def _guarda_corpo(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    comprimento, altura = m["largura"], m["altura"]
    espaco = p["espaco_paineis"]
    largura_maxima = p["largura_max_painel"]
    util = comprimento - 2 * p["folga_pontas"]
    if util <= 0 or largura_maxima <= 0:
        raise ErroDeCalculo("Guarda-corpo: confira o comprimento e as folgas.")
    # Menor número de painéis em que nenhum passa da largura máxima.
    paineis = max(1, -(-(util + espaco) // (largura_maxima + espaco)))
    largura_painel = (util - (paineis - 1) * espaco) // paineis
    return Composicao(
        pecas=(Peca("Painel", largura_painel, altura - p["desconto_altura"], paineis),)
    )


def _peca_avulsa(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    return Composicao(pecas=(Peca("Vidro", m["largura"], m["altura"]),))


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------

_PARAMETROS_JANELA = (TRANSPASSE, _desconto_altura("fixa", 15), _desconto_altura("movel", 35))
_PARAMETROS_BOX = (TRANSPASSE, _desconto_altura("fixa", 0), _desconto_altura("movel", 15))
_PARAMETROS_PORTA_CORRER = (TRANSPASSE, _desconto_altura("fixa", 15), _desconto_altura("movel", 30))
_PARAMETROS_PORTA_GIRO = (
    Parametro("folga_largura", "Folga total na largura", 10),
    Parametro("folga_altura", "Folga total na altura", 15),
)
_ALTURA_BOX = Campo("altura", "Altura", padrao=1900)

# Composições padrão (perfis e ferragens). São um ponto de partida: cada empresa
# troca em Ajustes > Modelos conforme o kit e o fornecedor.
_TRILHOS_JANELA = (
    perfil("trilho_superior", "Trilho superior"),
    perfil("trilho_inferior", "Trilho inferior"),
    perfil("capa", "Capa do trilho superior"),
    perfil("perfil_u", "Perfil U nas laterais", "altura", 2),
    perfil("transpasse", "Perfil de transpasse (encontro da fixa com a móvel)",
           "altura_folha_movel", 1, "folha_movel"),
)  # fmt: skip
_CADEIRINHA = perfil(
    "cadeirinha", "Cadeirinha (onde as duas folhas móveis fecham no meio)", "altura_folha_movel"
)
_PORTA_CORRER = (
    perfil("trilho_superior", "Trilho superior"),
    perfil("capa", "Capa do trilho superior"),
    perfil("perfil_u", "Perfil U na base da folha fixa", "largura_folha", 1, "folha_fixa"),
    perfil("perfil_u", "Perfil U na lateral da folha fixa", "altura", 1, "folha_fixa"),
    perfil("transpasse", "Perfil de transpasse (encontro da fixa com a móvel)",
           "altura_folha_movel", 1, "folha_movel"),
)  # fmt: skip
# Onde a porta encosta para fechar vai o de 10 mm, mesmo com vidro de 8: sobra folga para a
# folha entrar. Ele tampa o vão em cima e embaixo da fechadura.
_PERFIL_FECHAMENTO = perfil("perfil_u_10", "Perfil U 10 mm onde a porta fecha", "altura")
_FERRAGENS_PORTA_CORRER = (
    ferragem("roldana", 2, "folha_movel"),
    ferragem("fechadura_correr", 1),
    ferragem("puxador", 1, "folha_movel"),
    ferragem("guia_piso", 1, "folha_movel"),
)
COMPOSICAO_JANELA_2F = ComposicaoModelo(
    _TRILHOS_JANELA, (ferragem("roldana", 2, "folha_movel"), ferragem("trinco", 1))
)
COMPOSICAO_JANELA_4F = ComposicaoModelo(
    (*_TRILHOS_JANELA, _CADEIRINHA),
    (ferragem("roldana", 2, "folha_movel"), ferragem("trinco", 1)),
)
_ALTURA_PORTA = Campo("altura", "Altura", padrao=2100)

_MODELOS: tuple[Modelo, ...] = (
    Modelo(
        chave="janela_2f",
        nome="Janela de correr 2 folhas",
        categoria="Janelas",
        descricao="Uma folha fixa e uma de correr, com trilho de alumínio. "
        "Ideal para cozinhas, quartos e áreas de serviço.",
        campos=(LARGURA, ALTURA),
        formula=_janela_correr(folhas_moveis=1),
        espessura_padrao=8,
        parametros=_PARAMETROS_JANELA,
        composicao=COMPOSICAO_JANELA_2F,
    ),
    Modelo(
        chave="janela_4f",
        nome="Janela de correr 4 folhas",
        categoria="Janelas",
        descricao="Duas folhas fixas nas laterais e duas de correr no centro. "
        "Mais ventilação em vãos largos.",
        campos=(LARGURA, ALTURA),
        formula=_janela_correr(folhas_moveis=2),
        espessura_padrao=8,
        parametros=_PARAMETROS_JANELA,
        composicao=COMPOSICAO_JANELA_4F,
    ),
    Modelo(
        chave="box_frontal",
        nome="Box frontal de correr",
        categoria="Box para banheiro",
        descricao="Uma folha fixa e uma de correr, para o chuveiro entre duas paredes.",
        campos=(LARGURA, _ALTURA_BOX),
        formula=_box_frontal,
        espessura_padrao=8,
        parametros=_PARAMETROS_BOX,
        composicao=ComposicaoModelo(
            (
                perfil("trilho_superior", "Trilho superior"),
                perfil("perfil_u", "Perfil U nas paredes", "altura", 2),
                perfil("perfil_u", "Perfil U na base da folha fixa", "largura_folha"),
            ),
            (ferragem("roldana", 2, "folha_movel"), ferragem("puxador", 1, "folha_movel")),
        ),
    ),
    Modelo(
        chave="box_canto",
        nome="Box de canto (em L)",
        categoria="Box para banheiro",
        descricao="Duas folhas fixas e duas de correr, abrindo no canto do banheiro.",
        campos=(
            Campo("largura", "Lado 1"),
            Campo("profundidade", "Lado 2"),
            _ALTURA_BOX,
        ),
        formula=_box_canto,
        espessura_padrao=8,
        parametros=_PARAMETROS_BOX,
        composicao=ComposicaoModelo(
            (
                perfil("trilho_superior", "Trilho superior (lado 1)"),
                perfil("trilho_superior", "Trilho superior (lado 2)", "profundidade"),
                perfil("perfil_u", "Perfil U nas paredes", "altura", 2),
                perfil("perfil_u", "Perfil U na base da folha fixa (lado 1)", "largura_folha"),
                perfil("perfil_u", "Perfil U na base da folha fixa (lado 2)", "largura_folha_2"),
            ),
            (ferragem("roldana", 2, "folha_movel"), ferragem("puxador", 1, "folha_movel")),
        ),
    ),
    Modelo(
        chave="porta_correr_2f",
        nome="Porta de correr 2 folhas",
        categoria="Portas",
        descricao="Uma folha fixa e uma de correr, para salas, varandas e áreas gourmet.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_correr(folhas_moveis=1),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_CORRER,
        composicao=ComposicaoModelo((*_PORTA_CORRER, _PERFIL_FECHAMENTO), _FERRAGENS_PORTA_CORRER),
    ),
    Modelo(
        chave="porta_correr_4f",
        nome="Porta de correr 4 folhas",
        categoria="Portas",
        descricao="Duas folhas fixas e duas de correr, abrindo no centro. Para vãos grandes.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_correr(folhas_moveis=2),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_CORRER,
        composicao=ComposicaoModelo((*_PORTA_CORRER, _CADEIRINHA), _FERRAGENS_PORTA_CORRER),
    ),
    Modelo(
        chave="porta_pivotante",
        nome="Porta pivotante",
        categoria="Portas",
        descricao="Porta de vidro que gira em um pivô no piso e no alto. "
        "Muito usada em entradas e fachadas.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_giro(furacao="recortes do pivô, da fechadura e do puxador"),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_GIRO,
        composicao=ComposicaoModelo(
            ferragens=(
                ferragem("kit_pivo"),
                ferragem("fechadura_vidro"),
                ferragem("puxador"),
            )
        ),
    ),
    Modelo(
        chave="porta_abrir",
        nome="Porta de abrir (dobradiças)",
        categoria="Portas",
        descricao="Porta de vidro com dobradiças, que abre como uma porta comum.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_giro(furacao="recortes das dobradiças, da fechadura e do puxador"),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_GIRO,
        composicao=ComposicaoModelo(
            ferragens=(
                ferragem("dobradica", 2),
                ferragem("fechadura_vidro"),
                ferragem("puxador"),
            )
        ),
    ),
    Modelo(
        chave="vidro_fixo",
        nome="Vidro fixo",
        categoria="Fixos e guarda-corpos",
        descricao="Painel fixo em perfil U de alumínio, para vitrines, divisórias e fechamentos.",
        campos=(LARGURA, ALTURA),
        formula=_vidro_fixo,
        espessura_padrao=8,
        parametros=(Parametro("folga", "Folga total na largura e na altura", 10),),
        composicao=ComposicaoModelo(
            (
                perfil("perfil_u", "Perfil U na base e no topo", "largura", 2),
                perfil("perfil_u", "Perfil U nas laterais", "altura", 2),
            )
        ),
    ),
    Modelo(
        chave="guarda_corpo",
        nome="Guarda-corpo",
        categoria="Fixos e guarda-corpos",
        descricao="Proteção em vidro para sacadas, escadas e mezaninos, "
        "com perfil de base e corrimão.",
        campos=(
            Campo("largura", "Comprimento", maximo=50_000),
            Campo("altura", "Altura", padrao=1100, minimo=300, maximo=2000),
        ),
        formula=_guarda_corpo,
        espessura_padrao=10,
        parametros=(
            Parametro("largura_max_painel", "Largura máxima de cada painel", 1200),
            Parametro("espaco_paineis", "Espaço entre painéis", 15),
            Parametro("folga_pontas", "Folga em cada ponta", 10),
            Parametro("desconto_altura", "Desconto na altura do painel", 0),
        ),
        composicao=ComposicaoModelo(
            (
                perfil("perfil_u", "Perfil U de base"),
                perfil("corrimao", "Corrimão"),
            )
        ),
    ),
    Modelo(
        chave="peca_avulsa",
        nome="Vidro sob medida (peça avulsa)",
        categoria="Vidros sob medida",
        descricao="Vidro temperado na medida, sem alumínio nem ferragens: "
        "tampos, prateleiras e reposições.",
        campos=(LARGURA, ALTURA),
        formula=_peca_avulsa,
        espessura_padrao=8,
    ),
)

CATALOGO: dict[str, Modelo] = {modelo.chave: modelo for modelo in _MODELOS}


def categorias() -> list[str]:
    """Categorias na ordem do catálogo."""
    return list(dict.fromkeys(modelo.categoria for modelo in _MODELOS))


def modelos_da_categoria(categoria: str) -> list[Modelo]:
    return [modelo for modelo in _MODELOS if modelo.categoria == categoria]


def obter_modelo(chave: str) -> Modelo:
    try:
        return CATALOGO[chave]
    except KeyError:
        raise ErroDeCalculo(f"Modelo desconhecido: {chave!r}.") from None
