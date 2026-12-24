"""Onde vai o que a pessoa coloca no desenho: perfis nas beiradas e ferragens nos vidros.

As telas passam o ponto em que a pessoa soltou (mm, com o (0, 0) no canto de baixo à
esquerda do vão) e recebem a beirada ou o lugar no vidro:

* um **perfil** vai para a beirada mais perto da peça: em cima, embaixo, uma lateral ou o
  encontro de dois vidros (onde vai a mão amiga do Light Holder);
* uma **ferragem** fica no vidro em que caiu, medida a partir das beiradas dele.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from motor.estrutura.projeto import PERFIL_TUBO, FerragemManual

if TYPE_CHECKING:
    from motor.estrutura.calculo import Painel, ResultadoEstrutura

# Perfis que só vão em pé ou deitados: solta perto do piso, a mão amiga continua em pé.
PERFIS_EM_PE = frozenset({"mao_amiga", "transpasse", "cadeirinha"})
PERFIS_DEITADOS = frozenset(
    {
        "trilho_superior",
        "trilho_inferior",
        "capa",
        "corrimao",
        "lh_superior",
        "lh_inferior",
        "lh_leito",
    }
)
PERFIS_DE_BAIXO = frozenset({"trilho_inferior", "lh_inferior", "lh_leito"})
PERFIS_COM_VIAS = frozenset({"lh_superior", "lh_inferior"})  # Light Holder: uma via por folha
PERFIL_LEITO = "lh_leito"  # Light Holder: um pedaço embaixo de cada folha

# Puxador, fechadura e trinco vão na beirada em que a folha fecha: a que distância dela
# (mm) e a que altura. É só um lugar para começar: a pessoa arrasta para o certo.
LUGAR_NO_FECHO = {"puxador": (60, 1100), "fechadura": (40, 900), "trinco": (40, 1100)}

ARREDONDAR_MM = 10  # o que se solta no desenho cai de 1 em 1 cm
ENCOSTAR_MM = 80  # o conector liga dois vidros: solto a menos disso da beirada, vai nela

NOMES_LADO_PERFIL = {
    "cima": "em cima",
    "baixo": "embaixo",
    "esquerda": "na lateral esquerda",
    "direita": "na lateral direita",
}


def familia_da_ferragem(chave: str) -> str:
    """O tipo da ferragem, para uma trocar a outra: a primeira palavra da chave.

    "fechadura_correr" e "fechadura_vidro" -> "fechadura"; um "Puxador tubular" criado
    pela empresa (chave "puxador_tubular") -> "puxador".
    """
    return chave.split("_")[0]


def fica_no_lugar(colocada: str, automatica: str) -> bool:
    """A ferragem que a pessoa põe troca esta que o aplicativo pôs? São da mesma família;
    só a guia de piso e a guia de cima do Light Holder têm nome parecido e outro serviço."""
    if {colocada, automatica} == {"guia_piso", "guia_lh"}:
        return False
    return familia_da_ferragem(colocada) == familia_da_ferragem(automatica)


# ---------------------------------------------------------------------------
# Perfis: beiradas
# ---------------------------------------------------------------------------


def onde_fica(modulo: int, lado: str, encontro: int = 0) -> str:
    """ "em cima da peça 1", "entre os vidros 2 e 3 da peça 1", "embaixo da bandeira"."""
    de_quem = "da bandeira" if modulo == -1 else f"da peça {modulo + 1}"
    if lado == "entre":
        return f"entre os vidros {encontro} e {encontro + 1} {de_quem}"
    return f"{NOMES_LADO_PERFIL[lado]} {de_quem}"


@dataclass(frozen=True)
class Beirada:
    """Uma beirada de uma peça (ou o encontro de dois vidros dela) onde cabe um perfil."""

    modulo: int  # -1 = bandeira
    lado: str
    encontro: int  # lado "entre": 1 = entre o 1º e o 2º vidro; 0 nas outras
    x: int  # o começo dela no vão
    y: int
    tamanho: int
    vertical: bool

    @property
    def nome(self) -> str:
        return onde_fica(self.modulo, self.lado, self.encontro)

    def distancia(self, x: float, y: float) -> float:
        return abs(x - self.x) if self.vertical else abs(y - self.y)


def beiradas_da_peca(r: ResultadoEstrutura, indice: int) -> list[Beirada]:
    """As quatro beiradas da peça (-1 = bandeira) e os encontros dos vidros dela."""
    x, y, largura, altura = r.retangulo(indice)
    beiradas = [
        Beirada(indice, "cima", 0, x, y + altura, largura, False),
        Beirada(indice, "baixo", 0, x, y, largura, False),
        Beirada(indice, "esquerda", 0, x, y, altura, True),
        Beirada(indice, "direita", 0, x + largura, y, altura, True),
    ]
    for encontro in r.encontros_da_peca(indice):
        beiradas.append(
            Beirada(indice, "entre", encontro.numero, encontro.x, encontro.y, encontro.altura, True)
        )
    return beiradas


@dataclass(frozen=True)
class Medida:
    """O que um perfil leva numa beirada: os pedaços, o corte de cada um e as vias."""

    quantidade: int
    comprimento: int
    vias: int = 1

    @property
    def texto(self) -> str:
        """ "3000 mm" ou, quando vão vários pedaços iguais, "4 × 787 mm"."""
        varios = f"{self.quantidade} × " if self.quantidade > 1 else ""
        return f"{varios}{self.comprimento} mm"


def medida_do_perfil(
    r: ResultadoEstrutura, perfil: str, beirada: Beirada, ajuste_mm: int = 0
) -> Medida:
    """Um pedaço do tamanho da beirada. No Light Holder, o trilho tem uma via por folha e
    o leito é um pedaço embaixo de cada folha."""
    comprimento = beirada.tamanho + ajuste_mm
    peca = next((m for m in r.modulos if m.indice == beirada.modulo), None)
    if peca and peca.tipo.chave == "light_holder":
        folhas = r.paineis_do_modulo(peca.indice)
        if perfil in PERFIS_COM_VIAS:
            return Medida(1, comprimento, len(folhas))
        if perfil == PERFIL_LEITO:
            return Medida(len(folhas), folhas[0].largura + ajuste_mm)
    return Medida(1, comprimento)


def peca_no_ponto(r: ResultadoEstrutura, x: float, y: float) -> int | None:
    """A peça em que o ponto cai (-1 = bandeira); fora do vão, a mais perto."""
    if r.estrutura.bandeira and y >= (r.altura_modulos + r.retangulo(-1)[1]) / 2:
        return -1
    if not r.modulos:
        return None
    return min(r.modulos, key=lambda m: max(m.x - x, x - (m.x + m.largura), 0)).indice


def beirada_no_ponto(r: ResultadoEstrutura, perfil: str, x: float, y: float) -> Beirada | None:
    """A beirada em que cai um perfil solto no ponto (x, y): a mais perto que serve nele."""
    indice = peca_no_ponto(r, x, y)
    if indice is None:
        return None
    beiradas = [
        b
        for b in beiradas_da_peca(r, indice)
        if not (perfil in PERFIS_EM_PE and not b.vertical)
        and not (perfil in PERFIS_DEITADOS and b.vertical)
    ]

    def longe(beirada: Beirada) -> float:
        # Solto no pé (ou no alto) de um encontro, o perfil U é o de baixo (ou o de cima).
        duvida = 60 if beirada.lado == "entre" else 0
        return beirada.distancia(x, y) + duvida

    return _na_juncao(r, perfil, min(beiradas, key=longe))


def _na_juncao(r: ResultadoEstrutura, perfil: str, beirada: Beirada) -> Beirada:
    """O tubo 5 × 5 em cima de uma peça que tem bandeira é a junção com ela: vai de
    parede a parede, embaixo da bandeira."""
    if perfil != PERFIL_TUBO or beirada.lado != "cima" or not r.estrutura.bandeira:
        return beirada
    if beirada.modulo == -1:
        return beirada
    return next(b for b in beiradas_da_peca(r, -1) if b.lado == "baixo")


def beirada_de_costume(r: ResultadoEstrutura, indice: int, perfil: str) -> Beirada:
    """Onde pôr um perfil tocado na lista (sem arrastar): a primeira beirada de costume
    da peça (-1 = bandeira) que ainda não tem um igual colocado pela pessoa.

    A mão amiga vai de encontro em encontro; o perfil U de 10 mm e a cadeirinha, onde a
    porta fecha; os trilhos, em cima ou embaixo.
    """
    beiradas = beiradas_da_peca(r, indice)
    de = {b.lado: b for b in beiradas if b.lado != "entre"}
    lados = [de["esquerda"], de["direita"]]
    entre = [b for b in beiradas if b.lado == "entre"]
    no_fecho = []
    for painel, lado in fechos(r, indice):
        vidro = r.paineis[painel]
        x = vidro.x + (vidro.largura if lado == "direita" else 0)
        no_fecho.append(min([*lados, *entre], key=lambda b, x=x: abs(b.x - x)))
    if perfil in ("perfil_u_10", "cadeirinha"):
        ordem = [*no_fecho, *lados]
    elif perfil in PERFIS_EM_PE:
        ordem = [*entre, *lados]
    elif perfil in PERFIS_DE_BAIXO:
        ordem = [de["baixo"], de["cima"]]
    elif perfil in PERFIS_DEITADOS:
        ordem = [de["cima"], de["baixo"]]
    elif indice == -1:  # o que vai na bandeira costuma ser a junção com as peças de baixo
        ordem = [de["baixo"], de["cima"], *lados]
    else:
        ordem = [de["cima"], de["baixo"], *lados]
    ocupadas = {
        (p.lado, p.encontro)
        for p in r.perfis_colocados
        if p.modulo == indice and p.perfil == perfil
    }
    livre = next((b for b in ordem if (b.lado, b.encontro) not in ocupadas), ordem[0])
    return _na_juncao(r, perfil, livre)


# ---------------------------------------------------------------------------
# Ferragens: lugar no vidro
# ---------------------------------------------------------------------------


def ponto_da_ferragem(painel: Painel, manual: FerragemManual) -> tuple[int, int]:
    """O meio da ferragem no vão (nunca fora do vidro, se ele ficou menor)."""
    dx = min(manual.distancia_mm, painel.largura)
    dy = min(manual.altura_mm, painel.altura)
    x = painel.x + (dx if manual.lado == "esquerda" else painel.largura - dx)
    y = painel.y + (dy if manual.base == "baixo" else painel.altura - dy)
    return x, y


def _vidro_no_ponto(r: ResultadoEstrutura, x: float, y: float) -> int | None:
    """O vidro em que o ponto cai: no transpasse, o da frente; fora deles, o mais perto."""

    def longe(painel: Painel) -> float:
        dx = max(painel.x - x, x - painel.x - painel.largura, 0)
        dy = max(painel.y - y, y - painel.y - painel.altura, 0)
        return math.hypot(dx, dy)

    if not r.paineis:
        return None
    return min(
        range(len(r.paineis)), key=lambda i: (longe(r.paineis[i]), not r.paineis[i].frente, i)
    )


def ferragem_no_ponto(
    r: ResultadoEstrutura, chave: str, x: float, y: float
) -> tuple[int, FerragemManual] | None:
    """A peça (-1 = bandeira) e o lugar no vidro de uma ferragem solta no ponto (x, y).

    A distância sai da beirada mais perto. A altura sai de baixo ou, no quarto de cima do
    vidro, de cima (o conector que prende o vidro na bandeira tem que ir junto com ela).
    O conector liga dois vidros: perto de uma beirada, fica bem em cima dela.
    """
    indice = _vidro_no_ponto(r, x, y)
    if indice is None:
        return None
    painel = r.paineis[indice]
    dx = min(max(x - painel.x, 0), painel.largura)
    dy = min(max(y - painel.y, 0), painel.altura)
    na_esquerda = dx <= painel.largura / 2
    em_cima = dy > painel.altura * 3 / 4

    def redondo(valor: float) -> int:
        return round(valor / ARREDONDAR_MM) * ARREDONDAR_MM

    manual = FerragemManual(
        chave,
        r.vidros_da_peca(painel.modulo).index(indice) + 1,
        "esquerda" if na_esquerda else "direita",
        redondo(dx if na_esquerda else painel.largura - dx),
        "cima" if em_cima else "baixo",
        redondo(painel.altura - dy if em_cima else dy),
    )
    if familia_da_ferragem(chave) == "conector":
        if min(manual.altura_mm, manual.distancia_mm) > ENCOSTAR_MM:
            pass  # no meio do vidro: fica onde soltou
        elif manual.altura_mm <= manual.distancia_mm:
            manual.altura_mm = 0
        else:
            manual.distancia_mm = 0
    return painel.modulo, manual


def fechos(r: ResultadoEstrutura, indice: int) -> list[tuple[int, str]]:
    """Os vidros da peça que levam puxador e fechadura e em que beirada: (painel, lado).

    É a beirada em que a folha fecha (o contrário de para onde ela abre). Com folhas
    abrindo para os dois lados, as do encontro no meio; no Light Holder que abre para um
    lado só, a folha da ponta que fecha e depois a da outra ponta.
    """
    vidros = [i for i in r.vidros_da_peca(indice) if r.paineis[i].papel in ("movel", "porta")]
    para_esquerda = [i for i in vidros if r.paineis[i].seta == "esquerda"]
    para_direita = [i for i in vidros if r.paineis[i].seta == "direita"]
    achados = []
    if para_esquerda:
        achados.append((para_esquerda[-1], "direita"))
    if para_direita:
        achados.append((para_direita[0], "esquerda"))
    if len(achados) == 1 and len(vidros) > 1:
        achados.append((vidros[0], "esquerda") if para_esquerda else (vidros[-1], "direita"))
    return achados


def ferragem_no_fecho(
    r: ResultadoEstrutura, chave: str, painel: int, lado: str, vez: int = 0
) -> FerragemManual:
    """A ferragem na beirada em que a folha fecha, na altura de costume.

    Em vidro baixo (janela) fica no meio da altura. ``vez``: quantas da mesma família já
    estão ali (cada uma vai 20 cm mais para baixo).
    """
    vidro = r.paineis[painel]
    distancia, altura = LUGAR_NO_FECHO.get(familia_da_ferragem(chave), (60, 1100))
    if vidro.altura < 1400:
        altura = vidro.altura // 2 + (altura - 1100) // 2
    return FerragemManual(
        chave,
        r.vidros_da_peca(vidro.modulo).index(painel) + 1,
        lado,
        min(distancia, vidro.largura // 2),
        "baixo",
        max(50, altura - 200 * vez),
    )


def _lugares_de_costume(
    r: ResultadoEstrutura, indice: int, chave: str
) -> Iterator[tuple[int, FerragemManual]]:
    """Os lugares em que esta ferragem costuma ir na peça, do primeiro ao último."""
    vidros = r.vidros_da_peca(indice)
    moveis = [i for i in vidros if r.paineis[i].papel in ("movel", "porta")] or vidros
    familia = familia_da_ferragem(chave)
    if familia in LUGAR_NO_FECHO:
        for vez in range(4):
            for painel, lado in fechos(r, indice):
                yield painel, ferragem_no_fecho(r, chave, painel, lado, vez)

    def nos_cantos(painel: int, base: str) -> Iterator[tuple[int, FerragemManual]]:
        numero = vidros.index(painel) + 1
        for lado in ("esquerda", "direita"):
            altura = 0 if familia == "conector" else 40
            yield painel, FerragemManual(chave, numero, lado, 100, base, altura)

    if familia == "conector":
        for painel in vidros:
            yield from nos_cantos(painel, "cima")
        for painel in vidros:  # em vidro largo vai mais um no meio
            meio = r.paineis[painel].largura // 2
            numero = vidros.index(painel) + 1
            yield painel, FerragemManual(chave, numero, "esquerda", meio, "cima", 0)
    elif familia in ("dobradica", "kit"):
        for painel in moveis:
            # No lado contrário ao que fecha: o das dobradiças ou do pivô.
            lado = r.paineis[painel].pivo or "esquerda"
            for base in ("cima", "baixo"):
                yield painel, FerragemManual(chave, vidros.index(painel) + 1, lado, 70, base, 200)
    elif familia in ("roldana", "rodizio", "guia"):
        em_cima = familia == "roldana" or chave == "guia_lh"
        for painel in moveis:
            yield from nos_cantos(painel, "cima" if em_cima else "baixo")
    for painel in moveis:
        vidro = r.paineis[painel]
        numero = vidros.index(painel) + 1
        for altura in range(vidro.altura // 2, 0, -150):
            yield (
                painel,
                FerragemManual(chave, numero, "esquerda", vidro.largura // 2, "baixo", altura),
            )


def ferragem_de_costume(r: ResultadoEstrutura, indice: int, chave: str) -> FerragemManual | None:
    """Onde pôr uma ferragem tocada na lista (sem arrastar): o primeiro lugar de costume
    que ainda está livre nesta peça (-1 = bandeira)."""
    ocupados = [(c.x, c.y) for c in r.ferragens_colocadas if c.modulo == indice]
    ultimo = None
    for painel, manual in _lugares_de_costume(r, indice, chave):
        x, y = ponto_da_ferragem(r.paineis[painel], manual)
        if all(math.hypot(x - xo, y - yo) >= 60 for xo, yo in ocupados):
            return manual
        ultimo = manual
    return ultimo
