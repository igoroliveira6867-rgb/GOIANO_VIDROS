"""Modelos de produtos em vidro temperado.

Cada modelo recebe as medidas do vão em milímetros e devolve a composição:

* as peças de vidro, com as medidas de corte para pedir na temperadora;
* os perfis de alumínio, com os comprimentos;
* as ferragens, com as quantidades.

As folgas, descontos e transpasses abaixo são VALORES INICIAIS. Cada kit e
cada fornecedor tem os seus: ajuste em ``Regras.ajustes_modelos`` (no
aplicativo: Ajustes > Medidas dos modelos) depois de conferir com a equipe.

Para criar um modelo novo: escreva a função de cálculo (veja ``_box_frontal``)
e cadastre um ``Modelo`` na lista ``_MODELOS`` no fim do arquivo.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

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
    usa_aluminio: bool = True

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
        self, medidas: Mapping[str, int], ajustes: Mapping[str, int] | None = None
    ) -> Composicao:
        """Calcula peças, perfis e ferragens para as medidas informadas."""
        composicao = self.formula(
            self.validar_medidas(medidas), self.parametros_com_ajustes(ajustes)
        )
        for peca in composicao.pecas:
            if peca.largura_mm <= 0 or peca.altura_mm <= 0:
                raise ErroDeCalculo(
                    f"{self.nome}: a {peca.nome.lower()} ficou sem medida depois das folgas. "
                    "Confira as medidas."
                )
        return composicao

    def descrever_medidas(self, medidas: Mapping[str, int]) -> str:
        """Ex.: ``"Largura 1200 × Altura 1000 mm"``."""
        partes = [f"{c.rotulo} {medidas[c.chave]}" for c in self.campos if c.chave in medidas]
        return " × ".join(partes) + " mm"


# ---------------------------------------------------------------------------
# Fórmulas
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
                ),
            ),
            perfis=(
                TrechoPerfil("trilho", "Trilho superior e inferior", largura, 2),
                TrechoPerfil("perfil_u", "Perfil U nas laterais", altura, 2),
            ),
            ferragens=(UsoFerragem("roldana", 2 * folhas_moveis), UsoFerragem("trinco", 1)),
        )

    return formula


def _box_frontal(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    largura, altura = m["largura"], m["altura"]
    folha = largura_folha_correr(largura, 1, p["transpasse"])
    return Composicao(
        pecas=(
            Peca("Folha fixa", folha, altura - p["desconto_altura_fixa"]),
            Peca(
                "Folha móvel", folha, altura - p["desconto_altura_movel"], furacao="furo do puxador"
            ),
        ),
        perfis=(
            TrechoPerfil("trilho", "Trilho superior", largura, 1),
            TrechoPerfil("perfil_u", "Perfil U nas paredes", altura, 2),
            TrechoPerfil("perfil_u", "Perfil U na base da folha fixa", folha, 1),
        ),
        ferragens=(UsoFerragem("roldana", 2), UsoFerragem("puxador", 1)),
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
            Peca("Folha móvel (lado 1)", folha1, movel, furacao="furo do puxador"),
            Peca("Folha fixa (lado 2)", folha2, fixa),
            Peca("Folha móvel (lado 2)", folha2, movel, furacao="furo do puxador"),
        ),
        perfis=(
            TrechoPerfil("trilho", "Trilho superior (lado 1)", lado1, 1),
            TrechoPerfil("trilho", "Trilho superior (lado 2)", lado2, 1),
            TrechoPerfil("perfil_u", "Perfil U nas paredes", altura, 2),
            TrechoPerfil("perfil_u", "Perfil U na base das folhas fixas", folha1 + folha2, 1),
        ),
        ferragens=(UsoFerragem("roldana", 4), UsoFerragem("puxador", 2)),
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
                ),
            ),
            perfis=(
                TrechoPerfil("trilho", "Trilho superior", largura, 1),
                TrechoPerfil("perfil_u", "Perfil U na base da folha fixa", folha, folhas_moveis),
                TrechoPerfil(
                    "perfil_u", "Perfil U na lateral da folha fixa", altura, folhas_moveis
                ),
            ),
            ferragens=(
                UsoFerragem("roldana", 2 * folhas_moveis),
                UsoFerragem("fechadura_correr", 1),
                UsoFerragem("puxador", folhas_moveis),
                UsoFerragem("guia_piso", folhas_moveis),
            ),
        )

    return formula


def _porta_giro(ferragens: tuple[UsoFerragem, ...], furacao: str) -> Formula:
    def formula(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
        return Composicao(
            pecas=(
                Peca(
                    "Folha da porta",
                    m["largura"] - p["folga_largura"],
                    m["altura"] - p["folga_altura"],
                    furacao=furacao,
                ),
            ),
            ferragens=ferragens,
        )

    return formula


def _vidro_fixo(m: Mapping[str, int], p: Mapping[str, int]) -> Composicao:
    largura, altura = m["largura"], m["altura"]
    return Composicao(
        pecas=(Peca("Vidro fixo", largura - p["folga"], altura - p["folga"]),),
        perfis=(
            TrechoPerfil("perfil_u", "Perfil U na base e no topo", largura, 2),
            TrechoPerfil("perfil_u", "Perfil U nas laterais", altura, 2),
        ),
    )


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
        pecas=(Peca("Painel", largura_painel, altura - p["desconto_altura"], paineis),),
        perfis=(
            TrechoPerfil("perfil_u", "Perfil U de base", comprimento, 1),
            TrechoPerfil("corrimao", "Corrimão", comprimento, 1),
        ),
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
    ),
    Modelo(
        chave="porta_pivotante",
        nome="Porta pivotante",
        categoria="Portas",
        descricao="Porta de vidro que gira em um pivô no piso e no alto. "
        "Muito usada em entradas e fachadas.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_giro(
            (
                UsoFerragem("kit_pivo", 1),
                UsoFerragem("fechadura_vidro", 1),
                UsoFerragem("puxador", 1),
            ),
            furacao="recortes do pivô, da fechadura e do puxador",
        ),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_GIRO,
        usa_aluminio=False,
    ),
    Modelo(
        chave="porta_abrir",
        nome="Porta de abrir (dobradiças)",
        categoria="Portas",
        descricao="Porta de vidro com dobradiças, que abre como uma porta comum.",
        campos=(LARGURA, _ALTURA_PORTA),
        formula=_porta_giro(
            (
                UsoFerragem("dobradica", 2),
                UsoFerragem("fechadura_vidro", 1),
                UsoFerragem("puxador", 1),
            ),
            furacao="recortes das dobradiças, da fechadura e do puxador",
        ),
        espessura_padrao=10,
        parametros=_PARAMETROS_PORTA_GIRO,
        usa_aluminio=False,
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
        usa_aluminio=False,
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
