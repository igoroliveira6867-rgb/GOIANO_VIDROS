"""Os desenhos do site, em SVG: um por produto e a comparação dos vidros quebrados.

Os produtos são traço fino, na cor do texto da página; as ferragens e o sentido em que as folhas
andam têm a classe ``ferragem`` (vermelho). Cada um cabe num quadro de 240 x 180, com o piso em
``PISO``. O que abre de verdade fica num grupo ``corre`` ou ``gira``, que o ``estilo.css`` põe para
andar.
"""

from __future__ import annotations

import math
import random

PISO = 152


# ---- peças ------------------------------------------------------------------
def _vidro(x: float, y: float, largura: float, altura: float, corre: bool = False) -> str:
    """Uma folha de vidro com o reflexo. A que corre fica na frente, mais escura."""
    brilho = (
        f"M{x + largura * 0.2:.0f} {y + altura * 0.36:.0f}l{largura * 0.34:.0f}-{altura * 0.2:.0f}"
        f"M{x + largura * 0.34:.0f} {y + altura * 0.42:.0f}l{largura * 0.34:.0f}-{altura * 0.2:.0f}"
    )
    return (
        f'<rect x="{x}" y="{y}" width="{largura}" height="{altura}" fill="currentColor"'
        f' fill-opacity="{0.16 if corre else 0.06}"/>'
        f'<path d="{brilho}" stroke-width="1.2" stroke-opacity=".6"/>'
    )


def _placa(*pontos: tuple[float, float], corre: bool = False) -> str:
    """Uma folha vista de lado (em perspectiva)."""
    lista = " ".join(f"{x},{y}" for x, y in pontos)
    opaco = 0.16 if corre else 0.06
    return f'<polygon points="{lista}" fill="currentColor" fill-opacity="{opaco}"/>'


def _corre(para: str, conteudo: str) -> str:
    """O que anda junto quando a folha abre. ``para``: esquerda, direita ou fundo."""
    return f'<g class="corre corre--{para}">{conteudo}</g>'


def _gira(conteudo: str) -> str:
    return f'<g class="gira">{conteudo}</g>'


def _trilho(x: float, y: float, largura: float) -> str:
    return f'<path d="M{x} {y}h{largura}" stroke-width="6"/>'


def _piso(de: float = 14, ate: float = 226) -> str:
    return f'<path d="M{de} {PISO}H{ate}" stroke-opacity=".45"/>'


def _ferragem(conteudo: str, grossura: float = 3) -> str:
    return f'<g class="ferragem" stroke-width="{grossura}">{conteudo}</g>'


def _seta(x: float, y: float, anda: float) -> str:
    """Para onde a folha corre: ``anda`` positivo é para a direita."""
    ponta = 6 if anda > 0 else -6
    return f'<path d="M{x} {y}h{anda}m{-ponta}-6l{ponta} 6l{-ponta} 6"/>'


def _puxador(x: float, y: float, altura: float) -> str:
    return f'<path d="M{x} {y}v{altura}" stroke-width="5"/>'


def _cota(x1: float, y1: float, x2: float, y2: float) -> str:
    """Linha de medida, com os risquinhos nas pontas."""
    riscos = "".join(f"M{x - 4} {y + 4}l8-8" for x, y in ((x1, y1), (x2, y2)))
    return f'<path d="M{x1} {y1}L{x2} {y2}{riscos}"/>'


# ---- produtos ---------------------------------------------------------------
def _janela_2f() -> str:
    folha = _vidro(115, 42, 76, 95, corre=True)
    return (
        '<rect x="46" y="38" width="148" height="100"/>'
        + '<path d="M36 144h168" stroke-width="4"/>'
        + _vidro(49, 42, 76, 95)
        + _corre("esquerda", folha + _ferragem(_puxador(122, 80, 18) + _seta(174, 118, -36)))
        + _trilho(46, 38, 148)
    )


def _janela_4f() -> str:
    esquerda = _vidro(67, 50, 53, 83, corre=True)
    direita = _vidro(120, 50, 53, 83, corre=True)
    return (
        '<rect x="18" y="46" width="204" height="88"/>'
        + '<path d="M10 140h220" stroke-width="4"/>'
        + _vidro(21, 50, 54, 83)
        + _vidro(165, 50, 54, 83)
        + _corre("esquerda", esquerda + _ferragem(_puxador(114, 82, 16) + _seta(106, 118, -26)))
        + _corre("direita", direita + _ferragem(_puxador(126, 82, 16) + _seta(134, 118, 26)))
        + _trilho(18, 46, 204)
    )


def _box_frontal() -> str:
    folha = _vidro(115, 32, 56, 119, corre=True)
    return (
        _piso()
        + '<path d="M66 20v132M174 20v132" stroke-opacity=".45"/>'
        + '<path d="M66 34h14q8 0 8 8M80 44h16"/>'
        + '<path d="M83 54v10M88 60v10M93 54v10" stroke-opacity=".6" stroke-width="1.5"/>'
        + _vidro(69, 32, 56, 119)
        + _corre(
            "esquerda",
            folha + _ferragem('<circle cx="123" cy="94" r="4"/>' + _seta(160, 126, -30)),
        )
        + _trilho(66, 28, 108)
    )


def _box_canto() -> str:
    # A frente é vista de frente; o outro lado do L vai para o fundo.
    lado = _placa((136, 50), (170, 38), (170, 148), (136, 160), corre=True)
    frente = _vidro(86, 52, 50, 110, corre=True)
    return (
        '<path d="M42 162l62-24h94M104 138V30" stroke-opacity=".35" stroke-dasharray="4 5"/>'
        + '<path d="M118 18v10M109 30h18"/>'
        + '<path d="M112 38v10M118 42v10M124 38v10" stroke-opacity=".6" stroke-width="1.5"/>'
        + _placa((164, 40), (198, 28), (198, 138), (164, 150))
        + _corre("fundo", lado + _ferragem('<circle cx="146" cy="100" r="3.5"/>'))
        + _vidro(42, 52, 50, 110)
        + _corre(
            "esquerda",
            frente + _ferragem('<circle cx="127" cy="104" r="4"/>' + _seta(124, 146, -26)),
        )
        + '<path d="M42 52h94l62-24" stroke-width="6"/>'
    )


def _porta_correr_2f() -> str:
    folha = _vidro(115, 30, 66, 121, corre=True)
    return (
        _piso()
        + _vidro(59, 30, 66, 121)
        + _corre("esquerda", folha + _ferragem(_puxador(124, 72, 40) + _seta(170, 130, -32)))
        + _trilho(56, 26, 128)
    )


def _porta_correr_4f() -> str:
    esquerda = _vidro(65, 36, 55, 115, corre=True)
    direita = _vidro(120, 36, 55, 115, corre=True)
    return (
        _piso(6, 234)
        + _vidro(17, 36, 56, 115)
        + _vidro(167, 36, 56, 115)
        + _corre("esquerda", esquerda + _ferragem(_puxador(112, 76, 36) + _seta(104, 132, -26)))
        + _corre("direita", direita + _ferragem(_puxador(128, 76, 36) + _seta(136, 132, 26)))
        + _trilho(14, 32, 212)
    )


def _porta_pivotante() -> str:
    folha = _placa((77, 28), (148, 12), (148, 168), (77, 148), corre=True)
    brilho = '<path d="M92 76l24-20M98 90l24-20" stroke-width="1.2" stroke-opacity=".6"/>'
    return (
        _piso()
        + '<path d="M72 152V24h96v128" stroke-width="4"/>'
        + '<path d="M168 152q-2 12-20 16" stroke-dasharray="4 5" stroke-opacity=".7"/>'
        + _gira(folha + brilho + _ferragem(_puxador(136, 56, 66)))
        + _ferragem('<circle cx="90" cy="26" r="4"/><circle cx="90" cy="151" r="4"/>')
    )


def _porta_abrir() -> str:
    folha = _placa((82, 28), (142, 12), (142, 168), (82, 151), corre=True)
    brilho = '<path d="M92 82l22-18M98 95l22-18" stroke-width="1.2" stroke-opacity=".6"/>'
    return (
        _piso()
        + '<path d="M80 152V26h80v126" stroke-width="4"/>'
        + '<path d="M160 152q-3 12-18 16" stroke-dasharray="4 5" stroke-opacity=".7"/>'
        + _gira(folha + brilho + _ferragem(_puxador(131, 82, 22)))
        + _ferragem('<path d="M84 46v12M84 122v12" stroke-width="9"/>')
    )


def _vidro_fixo() -> str:
    return (
        _piso()
        + _vidro(30, 34, 90, 116)
        + _vidro(120, 34, 90, 116)
        + f'<path d="M30 {PISO - 2}V34h180v{PISO - 36}z" stroke-width="6"/>'
        + _ferragem('<path d="M120 58v10M120 118v10" stroke-width="9"/>')
    )


def _guarda_corpo() -> str:
    folhas = "".join(_vidro(x, 72, 60, 72) for x in (24, 90, 156))
    return (
        folhas
        + '<rect x="12" y="144" width="216" height="16" fill="currentColor" fill-opacity=".16"/>'
        + _ferragem('<path d="M14 66h212"/>', 7)
    )


def _peca_avulsa() -> str:
    return (
        _placa((44, 98), (138, 52), (214, 84), (120, 134), corre=True)
        + '<path d="M44 98v9l76 36v-9M120 143l94-50v-9"/>'
        + '<path d="M92 92l34-17M106 98l34-17" stroke-width="1.2" stroke-opacity=".6"/>'
        + _ferragem(_cota(32, 86, 126, 40) + _cota(34, 116, 110, 153), 2.5)
    )


def _outro() -> str:
    return (
        '<rect x="70" y="50" width="126" height="96" stroke-dasharray="7 7"/>'
        + _ferragem(_cota(70, 34, 196, 34) + _cota(54, 50, 54, 146), 2.5)
        + '<path d="M133 84v28M119 98h28" stroke-width="4"/>'
    )


PRODUTOS = {
    "janela_2f": _janela_2f,
    "janela_4f": _janela_4f,
    "box_frontal": _box_frontal,
    "box_canto": _box_canto,
    "porta_correr_2f": _porta_correr_2f,
    "porta_correr_4f": _porta_correr_4f,
    "porta_pivotante": _porta_pivotante,
    "porta_abrir": _porta_abrir,
    "vidro_fixo": _vidro_fixo,
    "guarda_corpo": _guarda_corpo,
    "peca_avulsa": _peca_avulsa,
}


def desenho_do_produto(chave: str) -> str:
    """O desenho de um modelo do catálogo. Sem desenho próprio, vale o de "outro projeto"."""
    return (
        '<svg viewBox="0 0 240 180" fill="none" stroke="currentColor" stroke-width="2"'
        f' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{PRODUTOS.get(chave, _outro)()}</svg>"
    )


# ---- vidro quebrado ---------------------------------------------------------
LADO = 220


def _quebra(trincas: str) -> str:
    """O vidro inteiro e, por cima, as trincas: a página mostra uma se espalhando sobre o outro."""
    quadro = f'<svg viewBox="0 0 {LADO} {LADO}" aria-hidden="true"'
    return (
        f'<div class="quebra">{quadro}><path class="quebra__vidro" d="M0 0h{LADO}v{LADO}H0z"/>'
        f'<path fill="#fff" fill-opacity=".5" d="M0 150L150 0h30L0 180zM0 200L200 0h10L0 210z"/>'
        f'</svg>{quadro} class="trincas" fill="none" stroke="currentColor"'
        f' stroke-linejoin="round">{trincas}</svg></div>'
    )


def vidro_comum_quebrado() -> str:
    """Pedaços grandes e pontudos, que saem de onde bateu."""
    centro = (128, 92)
    borda = [(28, 0), (112, 0), (196, 0), (220, 62), (220, 148), (176, 220), (104, 220)]
    borda += [(30, 220), (0, 150), (0, 58)]
    cantos = {2: (220, 0), 4: (220, 220), 7: (0, 220), 9: (0, 0)}
    claros = (0.1, 0.6, 0.25, 0.75, 0.15, 0.55, 0.3, 0.7, 0.2, 0.5)
    pedacos = []

    def no_raio(i: int, quanto: float) -> str:
        """Um ponto da trinca que vai do centro até a borda ``i``."""
        x, y = (c + (b - c) * quanto for c, b in zip(centro, borda[i], strict=True))
        return f"{x:.0f} {y:.0f}"

    for i, ponto in enumerate(borda):
        pontos = [centro, ponto, *([cantos[i]] if i in cantos else []), borda[(i + 1) % len(borda)]]
        lista = " ".join(f"{x},{y}" for x, y in pontos)
        pedacos.append(f'<polygon points="{lista}" fill="#fff" fill-opacity="{claros[i]}"/>')
    # Trincas de um raio ao outro: (raio, distância do centro nele, distância no seguinte).
    entre = [(0, 0.62, 0.45), (2, 0.5, 0.66), (4, 0.7, 0.5), (6, 0.42, 0.56), (8, 0.6, 0.72)]
    trincas = "".join(f"M{no_raio(i, a)}L{no_raio(i + 1, b)}" for i, a, b in entre)
    return _quebra(f'<g stroke-width="2.2">{"".join(pedacos)}<path d="{trincas}"/></g>')


def vidro_temperado_quebrado() -> str:
    """Grãos pequenos e parecidos: uma colmeia com os cantos fora do lugar."""
    raio = 9.0
    sorte = random.Random(5)  # sempre o mesmo desenho
    cantos: dict[tuple[int, int], str] = {}

    def canto(x: float, y: float) -> str:
        chave = (round(x), round(y))
        if chave not in cantos:
            desvio = [sorte.uniform(-0.36, 0.36) * raio for _ in range(2)]
            cantos[chave] = f"{x + desvio[0]:.0f} {y + desvio[1]:.0f}"
        return cantos[chave]

    passo, traco = raio * math.sqrt(3), []
    for linha in range(math.ceil(LADO / (raio * 1.5)) + 1):
        for coluna in range(math.ceil(LADO / passo) + 1):
            cx, cy = (coluna + linha % 2 / 2) * passo, linha * raio * 1.5
            lados = [math.radians(30 + 60 * i) for i in range(4)]  # os outros são dos vizinhos
            pontos = [canto(cx + raio * math.cos(a), cy + raio * math.sin(a)) for a in lados]
            traco.append("M" + "L".join(pontos))
    return _quebra(f'<path d="{"".join(traco)}" stroke-width="1.4"/>')
