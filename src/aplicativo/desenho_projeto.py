"""O vão desenhado na tela de montar projetos, e tudo o que se arrasta para ele.

``DesenhoDoVao`` desenha a estrutura escolhida no ``EditorProjeto`` (vidros com o
transpasse, parafusos, silicone PU, perfis e ferragens) e recebe o que a pessoa solta:

* uma **peça** (porta, Light Holder...) entra entre duas peças do vão;
* um **alumínio** vai para a beirada mais perto ou para o encontro de dois vidros;
* uma **ferragem** fica no vidro, no ponto em que foi solta.

O clique numa peça escolhe; num alumínio (A1...) ou numa ferragem (F1...), abre a
janelinha com a medida certa e o "Tirar".

O ponto é sempre o **meio da miniatura** que acompanha o dedo. A posição que o Flet manda
é o canto dela, e o canto muda com o lugar em que a pessoa pegou o cartão: por isso a
miniatura tem o mesmo tamanho do cartão (``Arrastado``), e uma prévia mostra onde vai cair
antes de soltar. O alvo é o desenho inteiro, com as margens, para as beiradas do vão
ficarem longe do fim dele.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo.estilo import COR_SECUNDARIA
from motor.estrutura import (
    ATENCAO,
    NAO_PASSA,
    OK,
    Beirada,
    Encontro,
    FerragemColocada,
    FerragemManual,
    Painel,
    PerfilColocado,
    beirada_no_ponto,
    ferragem_no_ponto,
    ponto_da_ferragem,
)
from motor.estrutura.lugares import familia_da_ferragem
from motor.estrutura.tipos import TUBO_BANDEIRA

if TYPE_CHECKING:
    from aplicativo.tela_projetos import EditorProjeto

VIDRO = "#D9EDF8"
VIDRO_FRENTE = "#B5D8F0"
TRANSPASSE = "#78AFD8"  # onde um vidro passa por cima do outro
LINHA = "#1C5288"
PAREDE = "#BDBDBD"
PARAFUSO = "#D32F2F"
COLA = "#EF6C00"  # silicone PU
DESTINO = "#FF8F00"  # onde vai cair a peça que está sendo arrastada
FUNDO_ERRO = "#FDECEA"
ALUMINIO = "#78909C"  # perfis que o aplicativo põe
ARRASTADO = "#8E24AA"  # alumínio arrastado (A1, A2...), roxo: o laranja é a peça escolhida
FERRAGEM = "#00695C"  # ferragem colocada (F1, F2...)
APAGADA = "#607D8B"  # ferragem automática, no lugar de costume
TUBO = "#90A4AE"  # tubo 5 × 5 da bandeira
CONECTOR = "#37474F"  # ferragem entre o vidro fixo e a bandeira

COR_SITUACAO = {OK: "#2E7D32", ATENCAO: "#E65100", NAO_PASSA: "#C62828"}
TEXTO_SITUACAO = {OK: "OK", ATENCAO: "ATENÇÃO", NAO_PASSA: "NÃO PASSA"}
ICONE_SITUACAO = {
    OK: ft.Icons.CHECK_CIRCLE,
    ATENCAO: ft.Icons.WARNING_AMBER_ROUNDED,
    NAO_PASSA: ft.Icons.CANCEL,
}

GRUPO = "projeto"  # tudo o que se arrasta nesta tela
GROSSURA = 6  # das barras de alumínio que a pessoa pôs, em pixels
LARGURA_CARTAO = 99  # os cartões da lista (dois por linha no computador)
ALTURA_CARTAO = {"peca": 100, "perfil": 78, "ferragem": 78}

ICONES_FERRAGEM = {
    "fechadura": ft.Icons.LOCK,
    "trinco": ft.Icons.KEY,
    "conector": ft.Icons.LINK,
    "dobradica": ft.Icons.DOOR_FRONT_DOOR,
    "roldana": ft.Icons.TRIP_ORIGIN,
    "rodizio": ft.Icons.TRIP_ORIGIN,
    "guia": ft.Icons.SWAP_HORIZ,
    "kit": ft.Icons.SYNC,
}


@dataclass(frozen=True)
class Arrastado:
    """O que está sendo arrastado e o tamanho da miniatura (o ponto é o meio dela)."""

    o_que: str  # "peca", "perfil" ou "ferragem"
    chave: str  # o tipo da peça, o perfil ou a ferragem
    largura: float = LARGURA_CARTAO
    altura: float = ALTURA_CARTAO["ferragem"]
    de: tuple[int, int] | None = None  # já estava no desenho: (peça, posição na lista)


def arrastavel(
    arrastado: Arrastado,
    conteudo: ft.Control,
    miniatura_: ft.Control,
    affinity: ft.Axis | None = None,
) -> ft.Draggable:
    """O controle que se arrasta, com a miniatura no meio de um espaço do tamanho dele."""
    return ft.Draggable(
        group=GRUPO,
        content=conteudo,
        content_feedback=ft.Container(
            miniatura_,
            width=arrastado.largura,
            height=arrastado.altura,
            alignment=ft.Alignment.CENTER,
        ),
        data=arrastado,
        affinity=affinity,
    )


# ---------------------------------------------------------------------------
# Miniaturas das peças, dos perfis e das ferragens
# ---------------------------------------------------------------------------


def _folha(left, top, largura, altura, frente=False, seta: str = "") -> ft.Control:
    icone = None
    if seta:
        icone = ft.Icon(
            ft.Icons.ARROW_BACK if seta == "esquerda" else ft.Icons.ARROW_FORWARD,
            size=min(12, largura * 0.7),
            color=LINHA,
        )
    return ft.Container(
        icone,
        left=left,
        top=top,
        width=largura,
        height=altura,
        bgcolor=VIDRO_FRENTE if frente else VIDRO,
        border=ft.Border.all(1, LINHA),
        alignment=ft.Alignment.CENTER,
    )


def miniatura(chave: str, largura: float = 54, altura: float = 40) -> ft.Control:
    """O desenho pequeno de uma peça (Light Holder, porta, vidro fixo, bandeira...)."""
    l, a = largura, altura  # noqa: E741
    partes: list[ft.Control] = []
    if chave == "light_holder":
        cada = l * 0.3
        passo = (l - cada) / 3
        for i in range(4):
            partes.append(_folha(i * passo, 0, cada, a, i % 2 == 1, "esquerda"))
    elif chave in ("correr_2f", "janela_2f"):
        topo, alto = (0, a) if chave == "correr_2f" else (a * 0.2, a * 0.6)
        partes.append(_folha(0, topo, l * 0.55, alto))
        partes.append(_folha(l * 0.45, topo, l * 0.55, alto, True, "esquerda"))
    elif chave in ("correr_4f", "janela_4f"):
        topo, alto = (0, a) if chave == "correr_4f" else (a * 0.2, a * 0.6)
        cada = l * 0.29
        partes.append(_folha(0, topo, cada, alto))
        partes.append(_folha(l - cada, topo, cada, alto))
        partes.append(_folha(cada * 0.85, topo, cada, alto, True, "esquerda"))
        partes.append(_folha(l - cada * 1.85, topo, cada, alto, True, "direita"))
    elif chave == "pivotante":
        partes.append(_folha(l * 0.25, 0, l * 0.5, a, True))
        partes.append(
            ft.Container(
                left=l * 0.25 + 3,
                top=a - 7,
                width=5,
                height=5,
                bgcolor=ft.Colors.WHITE,
                border=ft.Border.all(1.2, LINHA),
                border_radius=ft.BorderRadius.all(3),
            )
        )
        partes.append(
            ft.Container(
                ft.Icon(ft.Icons.SYNC, size=12, color=LINHA),
                left=l * 0.25,
                top=a * 0.35,
                width=l * 0.5,
                alignment=ft.Alignment.CENTER,
            )
        )
    elif chave == "fixo":
        partes.append(_folha(0, 0, l, a))
    elif chave == "bandeira":
        partes.append(_folha(0, 0, l, a * 0.32))
        partes.append(
            ft.Container(
                left=0,
                top=a * 0.32,
                width=l,
                height=a * 0.68,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            )
        )
    return ft.Container(ft.Stack(partes, width=l, height=a), width=l, height=a)


def _contorno(largura: float, altura: float, lados: str, cor: str, **onde) -> ft.Container:
    """Um pedaço de alumínio visto de ponta. ``lados``: quais existem (ex.: "edb" = U)."""
    traco = ft.BorderSide(3, cor)
    return ft.Container(
        width=largura,
        height=altura,
        border=ft.Border(
            left=traco if "e" in lados else None,
            right=traco if "d" in lados else None,
            top=traco if "c" in lados else None,
            bottom=traco if "b" in lados else None,
        ),
        **onde,
    )


def icone_do_perfil(chave: str, cor: str = ARRASTADO) -> ft.Control:
    """O perfil visto de ponta (U, tubo, trilho...); os outros, uma barra."""
    if chave in ("perfil_u", "perfil_u_10"):
        medida = "10" if chave == "perfil_u_10" else "8"
        desenho = _contorno(26 if medida == "10" else 20, 24, "edb", cor)
        desenho.content = ft.Text(medida, size=11, weight=ft.FontWeight.BOLD, color=cor)
        desenho.alignment = ft.Alignment.CENTER
        return desenho
    if chave == "tubo_50x50":
        return _contorno(24, 24, "edcb", cor)
    if chave == "lh_leito":
        return _contorno(16, 22, "edb", cor)
    if chave == "capa":
        return _contorno(32, 11, "edc", cor)
    partes = {
        "mao_amiga": [(14, 20, "ec", 0, 6), (14, 20, "db", 9, 0)],
        "cadeirinha": [(14, 16, "edb", 0, 0), (14, 24, "ed", 11, 0)],
        "transpasse": [(16, 11, "ec", 0, 0), (16, 11, "db", 13, 11)],
        "trilho_superior": [(17, 14, "edc", 0, 0), (17, 14, "edc", 14, 0)],
        "lh_superior": [(17, 14, "edc", 0, 0), (17, 14, "edc", 14, 0)],
        "trilho_inferior": [(17, 14, "edb", 0, 0), (17, 14, "edb", 14, 0)],
        "lh_inferior": [(17, 14, "edb", 0, 0), (17, 14, "edb", 14, 0)],
    }.get(chave)
    if partes is None:
        return ft.Container(width=34, height=9, bgcolor=cor, border_radius=ft.BorderRadius.all(2))
    return ft.Stack(
        [_contorno(w, h, lados, cor, left=x, top=y) for w, h, lados, x, y in partes],
        width=max(x + w for w, _, _, x, _ in partes),
        height=max(y + h for _, h, _, _, y in partes),
    )


def icone_da_ferragem(chave: str, cor: str = FERRAGEM, tamanho: float = 26) -> ft.Control:
    familia = familia_da_ferragem(chave)
    if familia == "puxador":
        return ft.Container(
            width=max(6, tamanho * 0.26),
            height=tamanho * 1.1,
            bgcolor=cor,
            border_radius=ft.BorderRadius.all(4),
        )
    return ft.Icon(ICONES_FERRAGEM.get(familia, ft.Icons.HARDWARE), size=tamanho, color=cor)


def _etiqueta(texto: str, cor: str) -> ft.Container:
    """A1, F1, PU..."""
    return ft.Container(
        ft.Text(texto, size=10, weight=ft.FontWeight.BOLD, color=cor),
        width=26,
        height=16,
        bgcolor=ft.Colors.WHITE,
        border=ft.Border.all(1.2, cor),
        border_radius=ft.BorderRadius.all(4),
        alignment=ft.Alignment.CENTER,
    )


# ---------------------------------------------------------------------------
# O desenho
# ---------------------------------------------------------------------------


class DesenhoDoVao:
    MARGENS = (56, 56, 46, 60)  # esquerda, direita, cima e baixo: as cotas

    def __init__(self, editor: EditorProjeto) -> None:
        self.editor = editor
        self.area = ft.Container(alignment=ft.Alignment.CENTER)
        self.legenda = ft.Row(wrap=True, spacing=14, run_spacing=2)
        self._k = 1.0  # pixels por mm
        self._ox = self._oy = 0.0  # o canto de cima, à esquerda, do vão
        self._largura = self._altura = 0.0  # do vão, em pixels
        self._altura_modulos = 0  # mm
        self._movimentos = 0
        self._ultimo: tuple | None = None  # o último destino mostrado na prévia

    # ---- medidas ---------------------------------------------------------------
    def px(self, x_mm: float) -> float:
        return self._ox + x_mm * self._k

    def py(self, y_mm: float) -> float:
        """No vão o zero é o piso; na tela, o alto."""
        return self._oy + (max(1, self.editor.e.altura) - y_mm) * self._k

    def _ponto_mm(self, arrastado: Arrastado, evento) -> tuple[float, float]:
        """O ponto do vão embaixo do meio da miniatura."""
        x = evento.local_position.x + arrastado.largura / 2
        y = evento.local_position.y + arrastado.altura / 2
        altura = max(1, self.editor.e.altura)
        return (x - self._ox) / self._k, altura - (y - self._oy) / self._k

    # ---- desenhar tudo ----------------------------------------------------------
    def redesenhar(self) -> None:
        editor, e = self.editor, self.editor.e
        largura_area, altura_area = editor.tamanho_do_desenho()
        esquerda, direita, cima, baixo = self.MARGENS
        total = max(e.largura, sum(editor.larguras), 1)
        altura_vao = max(e.altura, 1)
        self._k = k = min(
            (largura_area - esquerda - direita) / total, (altura_area - cima - baixo) / altura_vao
        )
        self._largura, self._altura = total * k, altura_vao * k
        self._ox = esquerda + (largura_area - esquerda - direita - self._largura) / 2
        self._oy = cima
        if not editor.largo:  # celular: a altura acompanha o desenho, sem espaço vazio embaixo
            altura_area = min(altura_area, cima + self._altura + baixo)
        self._altura_modulos = e.altura - (e.bandeira.altura if e.bandeira else 0)
        self._preencher_legenda()
        controles = [
            *self._paredes(),
            *self._pecas(),
            self._bandeira() if e.bandeira else self._alvo_bandeira(),
            *self._automaticos(),
            *self._parafusos(),
            *self._conectores(),
            *self._barras_arrastadas(),
            *self._nomes_das_pecas(),
            *self._medidas_do_transpasse(),
            *self._etiquetas_do_aluminio(),
            *self._ferragens(),
            *self._cotas(),
            self._criar_previa(largura_area, altura_area),
        ]
        self.area.content = ft.DragTarget(
            group=GRUPO,
            content=ft.Stack(controles, width=largura_area, height=altura_area),
            on_move=self._arrastando,
            on_accept=self._soltar,
            on_leave=self._saiu,
        )

    def _preencher_legenda(self) -> None:
        """O que quer dizer cada cor: só do que aparece no desenho."""
        r = self.editor.resultado
        itens: list[ft.Control] = []

        def item(marca: ft.Control, texto: str) -> None:
            nome = ft.Text(texto, size=11, color=COR_SECUNDARIA)
            itens.append(ft.Row([marca, nome], spacing=4, tight=True))

        def quadrinho(cor: str, largura: float, altura: float, raio: float = 0) -> ft.Control:
            return ft.Container(
                width=largura, height=altura, bgcolor=cor, border_radius=ft.BorderRadius.all(raio)
            )

        if r and r.paineis:
            if any(e.transpasse for m in r.modulos for e in r.encontros_da_peca(m.indice)):
                item(quadrinho(TRANSPASSE, 12, 12), "transpasse")
            if r.parafusos_total:
                item(quadrinho(PARAFUSO, 7, 7, 4), "parafuso")
            if r.colagens:
                item(quadrinho(COLA, 16, 4), "silicone PU")
            if r.conectores:
                item(quadrinho(CONECTOR, 9, 9), "conector de vidro")
            if r.perfis_automaticos:
                item(quadrinho(ALUMINIO, 16, 4), "alumínio automático")
            if r.perfis_colocados:
                item(_etiqueta("A1", ARRASTADO), "alumínio que você colocou")
            if r.ferragens_automaticas:
                item(ft.Icon(ft.Icons.LOCK, size=14, color=APAGADA), "ferragem automática")
            if r.ferragens_colocadas:
                item(_etiqueta("F1", FERRAGEM), "ferragem que você colocou")
        self.legenda.controls = itens

    def _paredes(self) -> list[ft.Control]:
        ox, oy, largura, altura = self._ox, self._oy, self._largura, self._altura
        cima = "#E0E0E0" if self.editor.e.fixacao_cima == "forro" else PAREDE
        return [
            ft.Container(left=ox - 10, top=oy - 10, width=10, height=altura + 10, bgcolor=PAREDE),
            ft.Container(
                left=ox + largura, top=oy - 10, width=10, height=altura + 10, bgcolor=PAREDE
            ),
            ft.Container(left=ox - 10, top=oy - 10, width=largura + 20, height=10, bgcolor=cima),
            ft.Container(
                left=ox - 24,
                top=oy + altura,
                width=largura + 48,
                height=2,
                bgcolor=ft.Colors.BLACK_87,
            ),
            ft.Container(
                left=ox,
                top=oy,
                width=largura,
                height=altura,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            ),
        ]

    # ---- peças e vidros ------------------------------------------------------------
    def _pecas(self) -> list[ft.Control]:
        if not self.editor.e.modulos:
            return [self._vao_vazio()]
        situacoes = self._situacao_das_pecas()
        regioes = []
        x_mm = 0
        for indice, largura_mm in enumerate(self.editor.larguras):
            regioes.append(self._peca(indice, x_mm, largura_mm, situacoes.get(indice, OK)))
            x_mm += largura_mm
        return regioes

    def _situacao_das_pecas(self) -> dict[int, str]:
        editor = self.editor
        ordem = {OK: 0, ATENCAO: 1, NAO_PASSA: 2}
        situacoes: dict[int, str] = {}
        if editor.resultado:
            for verificacao in editor.resultado.verificacoes:
                atual = situacoes.get(verificacao.modulo, OK)
                if ordem[verificacao.situacao] > ordem[atual]:
                    situacoes[verificacao.modulo] = verificacao.situacao
        for indice, largura in enumerate(editor.larguras):
            if largura < editor.e.modulos[indice].tipo_modulo.largura_minima:
                situacoes[indice] = NAO_PASSA
        return situacoes

    def _peca(self, indice: int, x_mm: int, largura_mm: int, situacao: str) -> ft.Control:
        """Uma peça do vão: os vidros, o transpasse e o nome. Dá para arrastar."""
        editor, k = self.editor, self._k
        modulo = editor.e.modulos[indice]
        largura, altura = max(largura_mm * k, 12), max(self._altura_modulos * k, 1)
        filhos: list[ft.Control] = []
        paineis: list[Painel] = []
        if editor.resultado:
            r = editor.resultado
            paineis = sorted(r.paineis_do_modulo(indice), key=lambda p: p.frente)
            for painel in paineis:
                topo = (self._altura_modulos - painel.y - painel.altura) * k
                filhos.append(self._vidro(painel, (painel.x - x_mm) * k, topo))
            vidros = r.vidros_da_peca(indice)
            for encontro in r.encontros_da_peca(indice):
                if encontro.transpasse:
                    frente = r.paineis[vidros[encontro.numero]].frente
                    filhos.append(self._transpasse(encontro, x_mm, frente))
        if situacao != OK:
            filhos.append(
                ft.Container(
                    ft.Icon(ICONE_SITUACAO[situacao], color=COR_SITUACAO[situacao], size=22),
                    right=4,
                    bottom=4,
                    bgcolor=ft.Colors.WHITE,
                    border_radius=ft.BorderRadius.all(12),
                )
            )
        if editor.selecionado == indice:
            filhos.append(self._contorno_da_escolhida(largura, altura))
        caixa = ft.Container(
            ft.Stack(filhos, width=largura, height=altura),
            width=largura,
            height=altura,
            bgcolor=FUNDO_ERRO if situacao == NAO_PASSA and not paineis else None,
        )
        gesto = ft.GestureDetector(
            content=caixa,
            on_tap=lambda e: editor.selecionar(indice),
            mouse_cursor=ft.MouseCursor.CLICK,
        )
        fantasma = ft.Container(
            miniatura(modulo.tipo, 80, 60),
            width=largura,
            height=altura,
            alignment=ft.Alignment.CENTER,
            bgcolor="#441C5288",
            border=ft.Border.all(2, LINHA),
        )
        arrastado = Arrastado("peca", modulo.tipo, largura, altura, (indice, 0))
        # No celular, só para o lado: para cima e para baixo, o dedo rola a página.
        direcao = None if editor.largo else ft.Axis.HORIZONTAL
        return ft.Container(
            arrastavel(arrastado, gesto, fantasma, direcao),
            left=self.px(x_mm),
            top=self.py(self._altura_modulos),
            width=largura,
            height=altura,
        )

    def _nomes_das_pecas(self) -> list[ft.Control]:
        """O nome no canto de cima da peça, por cima do alumínio; o da escolhida fica azul."""
        editor = self.editor
        nomes: list[ft.Control] = []
        x_mm = 0
        for indice, largura_mm in enumerate(editor.larguras):
            largura = largura_mm * self._k
            if largura > 60:
                texto = f"{indice + 1}. {editor.e.modulos[indice].tipo_modulo.nome}"
                escolhida = editor.selecionado == indice
                tamanho = min(len(texto) * 5.6 + 12, largura - 16)
                nome = ft.Container(
                    ft.Text(
                        texto,
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.WHITE if escolhida else LINHA,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    width=tamanho,
                    padding=ft.Padding.symmetric(horizontal=5, vertical=1),
                    bgcolor=LINHA if escolhida else "#E6FFFFFF",
                    border_radius=ft.BorderRadius.all(4),
                )
                left = self.px(x_mm) + 8
                top = self._topo_do_nome(left, self.py(self._altura_modulos) + 8, tamanho)
                nomes.append(ft.TransparentPointer(nome, left=left, top=top))
            x_mm += largura_mm
        return nomes

    def _topo_do_nome(self, left: float, top: float, largura: float) -> float:
        """O nome desce se a pessoa pôs uma ferragem no canto dele (o conector da bandeira)."""
        r = self.editor.resultado
        livre = top
        for ferragem in r.ferragens_colocadas if r else []:
            x, y = self.px(ferragem.x), self.py(ferragem.y)
            # a ferragem com a etiqueta dela, que fica para o lado de dentro do vidro
            antes, depois = (11, 40) if ferragem.lado == "esquerda" else (40, 11)
            na_frente = x - antes < left + largura and x + depois > left
            if na_frente and abs(y - top - 9) < 20:
                livre = max(livre, y + 14)
        return livre

    @staticmethod
    def _contorno_da_escolhida(largura: float, altura: float) -> ft.Control:
        return ft.Container(
            left=0, top=0, width=largura, height=altura, border=ft.Border.all(3, LINHA)
        )

    def _vidro(self, painel: Painel, left: float, top: float) -> ft.Control:
        largura, altura = painel.largura * self._k, painel.altura * self._k
        linhas: list[ft.Control] = []
        if painel.papel == "bandeira" or altura < 50:
            if largura > 30:
                texto = painel.codigo
                if largura > 120:
                    texto += f" · {painel.largura} × {painel.altura}"
                linhas.append(ft.Text(texto, size=11, weight=ft.FontWeight.BOLD, color=LINHA))
        elif largura > 26:
            linhas.append(
                ft.Text(
                    painel.codigo,
                    size=14 if largura > 50 else 11,
                    weight=ft.FontWeight.BOLD,
                    color=LINHA,
                )
            )
            if largura > 90:  # em folha estreita não cabe: a medida fica no Resultado
                linhas.append(ft.Text(f"{painel.largura} × {painel.altura}", size=11, color=LINHA))
            if painel.papel == "movel" and painel.seta:
                seta = ft.Icons.ARROW_BACK if painel.seta == "esquerda" else ft.Icons.ARROW_FORWARD
                linhas.append(ft.Icon(seta, size=20, color=LINHA))
            if painel.papel == "porta":
                linhas.append(ft.Icon(ft.Icons.SYNC, size=18, color=LINHA))
                if largura > 74:
                    linhas.append(ft.Text(f"pivô à {painel.pivo}", size=10, color=LINHA))
        return ft.Container(
            ft.Column(
                linhas,
                spacing=0,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
            if linhas
            else None,
            left=left,
            top=top,
            width=largura,
            height=altura,
            bgcolor=VIDRO_FRENTE if painel.frente or painel.papel == "porta" else VIDRO,
            border=ft.Border.all(1.2, LINHA),
            # acima do meio: a 1 m do chão ficam o puxador e a fechadura
            alignment=ft.Alignment(0, -0.3) if altura > 150 else ft.Alignment.CENTER,
        )

    def _transpasse(self, encontro: Encontro, x_mm: int, frente_na_direita: bool) -> ft.Control:
        """A faixa em que um vidro passa por cima do outro."""
        k = self._k
        # a beirada do vidro da frente é forte; a do de trás fica apagada
        forte, fraca = ft.BorderSide(1.4, LINHA), ft.BorderSide(1, "#881C5288")
        return ft.Container(
            left=(encontro.inicio - x_mm) * k,
            top=(self._altura_modulos - encontro.y - encontro.altura) * k,
            width=max(encontro.transpasse * k, 1.5),
            height=encontro.altura * k,
            bgcolor=TRANSPASSE,
            border=ft.Border(
                left=forte if frente_na_direita else fraca,
                right=fraca if frente_na_direita else forte,
            ),
            tooltip=f"Transpasse: um vidro passa {encontro.transpasse} mm por cima do outro",
        )

    def _medidas_do_transpasse(self) -> list[ft.Control]:
        """A medida em cada faixa, por cima do alumínio que estiver nela."""
        r = self.editor.resultado
        etiquetas: list[ft.Control] = []
        for modulo in r.modulos if r else []:
            for encontro in r.encontros_da_peca(modulo.indice):
                altura = encontro.altura * self._k
                if not encontro.transpasse or altura < 60:
                    continue
                folha = r.paineis[r.vidros_da_peca(modulo.indice)[0]].largura * self._k
                com_nome = folha > 100
                largura = 92 if com_nome else 30
                texto = (
                    f"transpasse {encontro.transpasse}" if com_nome else f"{encontro.transpasse}"
                )
                etiquetas.append(
                    ft.TransparentPointer(
                        ft.Container(
                            ft.Text(
                                texto,
                                size=10,
                                color=LINHA,
                                weight=ft.FontWeight.W_600,
                                no_wrap=True,
                            ),
                            width=largura,
                            height=17,
                            bgcolor=ft.Colors.WHITE,
                            border=ft.Border.all(1, LINHA),
                            border_radius=ft.BorderRadius.all(4),
                            alignment=ft.Alignment.CENTER,
                        ),
                        left=self.px(encontro.x) - largura / 2,
                        top=self.py(encontro.y + encontro.altura) + altura * 0.2 - 8,
                    )
                )
        return etiquetas

    def _vao_vazio(self) -> ft.Control:
        return ft.Container(
            ft.Column(
                [
                    ft.Icon(ft.Icons.ADD_BOX_OUTLINED, size=44, color=LINHA),
                    ft.Text(
                        "Arraste uma peça para cá",
                        size=16,
                        weight=ft.FontWeight.W_600,
                        color=LINHA,
                        text_align=ft.TextAlign.CENTER,
                    ),
                    ft.Text(
                        "(ou clique numa peça da lista)",
                        size=12,
                        color=COR_SECUNDARIA,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            left=self._ox,
            top=self.py(self._altura_modulos),
            width=self._largura,
            height=max(self._altura_modulos * self._k, 1),
            bgcolor="#F3F9FD",
            alignment=ft.Alignment.CENTER,
        )

    # ---- bandeira -----------------------------------------------------------------
    def _bandeira(self) -> ft.Control:
        editor, k = self.editor, self._k
        bandeira = editor.e.bandeira
        largura, altura = self._largura, max(bandeira.altura * k, 1)
        filhos: list[ft.Control] = []
        if bandeira.juncao_usada == "tubo":
            altura_tubo = TUBO_BANDEIRA.altura_mm * k
            nome = ft.Text(
                "Tubo 5 × 5",
                size=min(10, max(7, altura_tubo * 0.7)),
                color=ft.Colors.WHITE,
                weight=ft.FontWeight.W_600,
            )
            filhos.append(
                ft.Container(
                    nome if altura_tubo >= 9 else None,
                    left=0,
                    top=altura - altura_tubo,
                    width=largura,
                    height=altura_tubo,
                    bgcolor=ARRASTADO if bandeira.tubo_arrastado else TUBO,
                    border=ft.Border.all(1, ft.Colors.BLUE_GREY_700),
                    alignment=ft.Alignment.CENTER,
                    tooltip="Tubo 5 × 5 entre a bandeira e as peças de baixo",
                )
            )
        if editor.resultado:
            for painel in editor.resultado.paineis_do_modulo(-1):
                topo = (editor.e.altura - painel.y - painel.altura) * k
                filhos.append(self._vidro(painel, painel.x * k, topo))
        if editor.selecionado == -1:
            filhos.append(self._contorno_da_escolhida(largura, altura))
        caixa = ft.Container(
            ft.Stack(filhos, width=largura, height=altura),
            width=largura,
            height=altura,
            tooltip="Bandeira: clique para mudar a altura",
        )
        return ft.Container(
            ft.GestureDetector(
                content=caixa,
                on_tap=lambda e: editor.selecionar(-1),
                mouse_cursor=ft.MouseCursor.CLICK,
            ),
            left=self._ox,
            top=self._oy,
            width=largura,
            height=altura,
        )

    def _alvo_bandeira(self) -> ft.Control:
        toque = "clique" if self.editor.largo else "toque"
        return ft.Container(
            ft.Text(f"+ Bandeira: arraste para cá ou {toque}", size=11, color=COR_SECUNDARIA),
            left=self._ox,
            top=self._oy - 40,
            width=self._largura,
            height=26,
            alignment=ft.Alignment.CENTER,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(6),
            on_click=lambda e: self.editor.adicionar_bandeira(),
            ink=True,
        )

    # ---- o que o aplicativo põe -----------------------------------------------------
    def _automaticos(self) -> list[ft.Control]:
        """Os perfis das beiradas (cinza) e onde vai só silicone PU (laranja)."""
        r = self.editor.resultado
        if not r:
            return []
        controles: list[ft.Control] = []
        for perfil in r.perfis_automaticos:
            left, top, largura, altura = self._barra(perfil, 4)
            controles.append(
                ft.TransparentPointer(
                    ft.Container(
                        width=largura,
                        height=altura,
                        bgcolor=ALUMINIO,
                        tooltip=f"{perfil.descricao} ({perfil.comprimento} mm)",
                    ),
                    left=left,
                    top=top,
                )
            )
        for cola in r.colagens:
            tamanho = max(cola.comprimento * self._k, 4)
            dica = f"{cola.local}: só com silicone PU"
            x, y = self.px(cola.x), self.py(cola.y)
            if cola.vertical:
                na_esquerda = cola.x <= self.editor.e.largura / 2
                faixa = ft.Container(width=4, height=tamanho, bgcolor=COLA, tooltip=dica)
                left, top = x - 5 if na_esquerda else x + 1, y - tamanho
                etiqueta = (x + 8 if na_esquerda else x - 34, top + tamanho * 0.32)
            else:
                faixa = ft.Container(width=tamanho, height=4, bgcolor=COLA, tooltip=dica)
                left, top = x, y + 2
                vidros = [p.largura for p in r.paineis if p.modulo == cola.modulo]
                meio = min([tamanho, *(v * self._k for v in vidros)]) / 2
                etiqueta = (x + meio - 13, y - 22)
            controles += [
                ft.TransparentPointer(faixa, left=left, top=top),
                ft.TransparentPointer(_etiqueta("PU", COLA), left=etiqueta[0], top=etiqueta[1]),
            ]
        return controles

    def _parafusos(self) -> list[ft.Control]:
        if not self.editor.resultado:
            return []
        pontos = [
            (fixacao.x, fixacao.y + posicao)
            if fixacao.vertical
            else (fixacao.x + posicao, fixacao.y)
            for fixacao in self.editor.resultado.fixacoes
            for posicao in fixacao.posicoes
        ]
        return [
            ft.TransparentPointer(
                ft.Container(
                    width=7,
                    height=7,
                    bgcolor=PARAFUSO,
                    border=ft.Border.all(1, ft.Colors.WHITE),
                    border_radius=ft.BorderRadius.all(4),
                ),
                left=self.px(x) - 3.5,
                top=self.py(y) - 3.5,
            )
            for x, y in pontos
        ]

    def _conectores(self) -> list[ft.Control]:
        if not self.editor.resultado:
            return []
        return [
            ft.TransparentPointer(
                ft.Container(
                    width=9,
                    height=9,
                    bgcolor=CONECTOR,
                    border=ft.Border.all(1, ft.Colors.WHITE),
                    tooltip="Ferragem (conector de vidro)",
                ),
                left=self.px(x) - 4.5,
                top=self.py(y) - 4.5,
            )
            for x, y in self.editor.resultado.conectores
        ]

    # ---- o que a pessoa pôs ------------------------------------------------------------
    def _barra(
        self, perfil: PerfilColocado | Beirada, grossura: float
    ) -> tuple[float, float, float, float]:
        """left, top, largura e altura de um perfil, por dentro da beirada.

        Os arrastados para a mesma beirada ficam lado a lado (``ordem``).
        """
        tamanho = max(perfil.tamanho * self._k, 4)
        ordem = getattr(perfil, "ordem", 0)
        x, y = self.px(perfil.x), self.py(perfil.y)
        passo = grossura + 1
        if perfil.lado == "entre":  # em cima do encontro, um de cada lado
            desvio = (ordem + 1) // 2 * (passo if ordem % 2 else -passo)
            return x - grossura / 2 + desvio, y - tamanho, grossura, tamanho
        if perfil.vertical:
            para_dentro = ordem * passo if perfil.lado == "esquerda" else -(ordem + 1) * passo
            return x + para_dentro, y - tamanho, grossura, tamanho
        para_dentro = ordem * passo if perfil.lado == "cima" else -(ordem + 1) * passo
        return x, y + para_dentro, tamanho, grossura

    def _barras_arrastadas(self) -> list[ft.Control]:
        """O alumínio que a pessoa pôs: uma barra roxa na beirada."""
        r = self.editor.resultado
        barras: list[ft.Control] = []
        for perfil in r.perfis_colocados if r else []:
            if perfil.grossura:  # o tubo da junção já aparece com a bandeira
                continue
            left, top, largura, altura = self._barra(perfil, GROSSURA)
            barra = ft.Container(
                width=largura, height=altura, bgcolor=ARRASTADO, tooltip=self._dica(perfil)
            )
            barras.append(ft.TransparentPointer(barra, left=left, top=top))
        return barras

    @staticmethod
    def _dica(perfil: PerfilColocado) -> str:
        return f"{perfil.etiqueta}: {perfil.descricao} ({perfil.comprimento} mm)"

    def _etiquetas_do_aluminio(self) -> list[ft.Control]:
        """A1, A2...: por elas o alumínio se move ou abre a janelinha."""
        r = self.editor.resultado
        etiquetas: list[ft.Control] = []
        for perfil in r.perfis_colocados if r else []:
            left, top, largura, altura = self._barra(perfil, GROSSURA)
            if perfil.grossura:  # no começo do tubo: o nome dele fica no meio
                x, y = left + 24, self.py(perfil.y + perfil.grossura / 2)
            elif perfil.vertical:  # as da mesma beirada, uma embaixo da outra
                x, y = left + largura / 2, top + altura * 0.42 + 20 * perfil.ordem
            else:
                x, y = left + largura / 2 + 30 * perfil.ordem, top + altura / 2
            etiquetas.append(
                self._pegavel(
                    Arrastado("perfil", perfil.perfil, de=(perfil.modulo, perfil.posicao)),
                    x,
                    y,
                    lambda p=perfil: _etiqueta(p.etiqueta, ARRASTADO),
                    f"{self._dica(perfil)}. Arraste para outro lugar ou clique para mudar",
                    lambda e, p=perfil: self.editor.abrir_perfil(p.modulo, p.posicao),
                )
            )
        return etiquetas

    def _pegavel(
        self,
        arrastado: Arrastado,
        x: float,
        y: float,
        desenho: Callable[[], ft.Control],
        dica: str,
        ao_clicar: Callable[[Any], None],
        opacidade: float = 1,
    ) -> ft.Control:
        """Um alumínio ou uma ferragem do desenho, com o meio em (x, y): dá para arrastar e
        clicar. O espaço em volta é maior que o desenho, para o dedo acertar."""
        if arrastado.o_que == "perfil":
            largura, altura = (30, 20) if self.editor.largo else (36, 30)
        else:
            largura = altura = 32 if self.editor.largo else 38
        arrastado = replace(arrastado, largura=largura, altura=altura)
        marca = ft.GestureDetector(
            content=ft.Container(
                desenho(),
                width=largura,
                height=altura,
                alignment=ft.Alignment.CENTER,
                opacity=opacidade,
                tooltip=dica,
            ),
            on_tap=ao_clicar,
            mouse_cursor=ft.MouseCursor.GRAB,
        )
        return ft.Container(
            arrastavel(arrastado, marca, desenho()), left=x - largura / 2, top=y - altura / 2
        )

    def _ferragens(self) -> list[ft.Control]:
        """As colocadas (F1, F2...) e, apagadas, as automáticas que têm lugar de costume."""
        r = self.editor.resultado
        if not r:
            return []
        controles: list[ft.Control] = []
        for ferragem in [*r.ferragens_automaticas, *r.ferragens_colocadas]:
            controles += self._ferragem(ferragem)
        return controles

    def _ferragem(self, ferragem: FerragemColocada) -> list[ft.Control]:
        automatica = not ferragem.etiqueta
        cor = APAGADA if automatica else FERRAGEM
        if automatica:
            de = None  # ao soltar, a colocada toma o lugar dela
            dica = f"{ferragem.nome}, no lugar de costume: arraste para o lugar certo"
        else:
            de = (ferragem.modulo, ferragem.posicao)
            dica = f"{ferragem.etiqueta}: {ferragem.nome}, {ferragem.lugar}"

        def desenho() -> ft.Control:
            return ft.Container(
                icone_da_ferragem(ferragem.ferragem, cor, 18 if self.editor.largo else 14),
                padding=ft.Padding.all(2),
                bgcolor="#CCFFFFFF",
                border=ft.Border.all(1.2, cor),
                border_radius=ft.BorderRadius.all(6),
            )

        def abrir(e) -> None:
            if automatica:
                self.editor.abrir_automatica(ferragem)
            else:
                self.editor.abrir_ferragem(ferragem.modulo, ferragem.posicao)

        x, y = self.px(ferragem.x), self.py(ferragem.y)
        controles = [
            self._pegavel(
                Arrastado("ferragem", ferragem.ferragem, de=de),
                x,
                y,
                desenho,
                dica,
                abrir,
                0.6 if automatica else 1,
            )
        ]
        if not automatica:  # a etiqueta fica para o lado de dentro do vidro
            left = x + 14 if ferragem.lado == "esquerda" else x - 40
            controles.append(
                ft.TransparentPointer(_etiqueta(ferragem.etiqueta, FERRAGEM), left=left, top=y - 8)
            )
        return controles

    # ---- cotas ---------------------------------------------------------------------
    def _cotas(self) -> list[ft.Control]:
        editor, e = self.editor, self.editor.e
        preto = ft.Colors.BLACK_54
        controles: list[ft.Control] = []
        x0, topo, base = self._ox, self._oy, self._oy + self._altura
        x_mm = 0
        if len(editor.larguras) > 1:  # a largura de cada peça
            for largura_mm in editor.larguras:
                controles.append(
                    ft.Container(
                        ft.Text(str(largura_mm), size=11, color=preto),
                        left=self.px(x_mm),
                        top=base + 6,
                        width=largura_mm * self._k,
                        alignment=ft.Alignment.TOP_CENTER,
                    )
                )
                x_mm += largura_mm
                controles.append(
                    ft.Container(
                        left=self.px(x_mm) - 0.5, top=base + 4, width=1, height=12, bgcolor=preto
                    )
                )
        controles += [
            ft.Container(left=x0, top=base + 32, width=self._largura, height=1, bgcolor=preto),
            ft.Container(left=x0, top=base + 26, width=1, height=12, bgcolor=preto),
            ft.Container(
                left=x0 + self._largura - 1, top=base + 26, width=1, height=12, bgcolor=preto
            ),
            ft.Container(
                ft.Text(f"{e.largura} mm", size=12, weight=ft.FontWeight.W_600),
                left=x0,
                top=base + 35,
                width=self._largura,
                alignment=ft.Alignment.TOP_CENTER,
            ),
            # altura do vão, na esquerda
            ft.Container(left=x0 - 34, top=topo, width=1, height=self._altura, bgcolor=preto),
            ft.Container(
                ft.RotatedBox(
                    content=ft.Text(f"{e.altura} mm", size=12, weight=ft.FontWeight.W_600),
                    quarter_turns=3,
                ),
                left=x0 - 58,
                top=topo,
                width=24,
                height=self._altura,
                alignment=ft.Alignment.CENTER,
            ),
        ]
        if e.bandeira:  # na direita, a bandeira e as peças de baixo
            for medida, meio in (
                (e.bandeira.altura, e.altura - e.bandeira.altura / 2),
                (self._altura_modulos, self._altura_modulos / 2),
            ):
                controles.append(
                    ft.Container(
                        ft.RotatedBox(
                            content=ft.Text(str(medida), size=11, color=preto), quarter_turns=3
                        ),
                        left=x0 + self._largura + 20,
                        top=self.py(meio) - 30,
                        width=24,
                        height=60,
                        alignment=ft.Alignment.CENTER,
                    )
                )
        return controles

    # ---- arrastar e soltar --------------------------------------------------------------
    def _criar_previa(self, largura_area: float, altura_area: float) -> ft.Control:
        """Mostra onde vai cair o que está sendo arrastado. Fica por cima de tudo."""
        self._ultimo = None
        self._barra_previa = ft.Container(border_radius=ft.BorderRadius.all(2), visible=False)
        self._anel = ft.Container(
            width=24,
            height=24,
            border=ft.Border.all(3, FERRAGEM),
            border_radius=ft.BorderRadius.all(12),
            bgcolor="#88FFFFFF",
            visible=False,
        )
        self._guias = [ft.Container(bgcolor=FERRAGEM, visible=False) for _ in range(2)]
        self._texto_previa = ft.Text(
            "", size=13, color=ft.Colors.WHITE, weight=ft.FontWeight.W_600, no_wrap=False
        )
        self._balao = ft.Container(
            ft.Container(
                self._texto_previa,
                bgcolor="#EE263238",
                padding=ft.Padding.symmetric(horizontal=12, vertical=6),
                border_radius=ft.BorderRadius.all(8),
            ),
            left=self._ox - 40,
            width=self._largura + 80,
            alignment=ft.Alignment.CENTER,
            visible=False,
        )
        self._previa = ft.Stack(
            [self._barra_previa, *self._guias, self._anel, self._balao],
            left=0,
            top=0,
            width=largura_area,
            height=altura_area,
            visible=False,
        )
        return self._previa

    def _destino(self, arrastado: Arrastado, x: float, y: float):
        """Onde cai no ponto (x, y): a posição entre as peças, a ``Beirada`` ou
        (peça, ``FerragemManual``). None: não há onde pôr."""
        if arrastado.o_que == "peca":
            if arrastado.chave == "bandeira":
                return "bandeira"
            if arrastado.de is not None:
                return self._destino_da_peca(arrastado.de[0], x)
            fronteiras = self._fronteiras()
            return min(range(len(fronteiras)), key=lambda i: abs(fronteiras[i] - x))
        if self.editor.resultado is None:
            return None
        if arrastado.o_que == "perfil":
            return beirada_no_ponto(self.editor.resultado, arrastado.chave, x, y)
        return ferragem_no_ponto(self.editor.resultado, arrastado.chave, x, y)

    def _fronteiras(self) -> list[int]:
        """Onde cada peça começa e a última termina (mm)."""
        fronteiras = [0]
        for largura in self.editor.larguras:
            fronteiras.append(fronteiras[-1] + largura)
        return fronteiras

    def _destino_da_peca(self, origem: int, meio: float) -> int:
        """Para antes de qual peça vai a que está sendo levada, com o meio dela em ``meio``.

        Vale a beirada da frente: passou do meio da vizinha, troca de lugar com ela. (Pelo
        meio da peça, uma larga pega pela ponta teria que sair do desenho.)
        """
        f = self._fronteiras()
        largura = f[origem + 1] - f[origem]
        meios = [(a + b) / 2 for a, b in zip(f, f[1:], strict=False)]
        if meio >= meios[origem]:
            frente = meio + largura / 2
            return origem + 1 + sum(m < frente for m in meios[origem + 1 :])
        frente = meio - largura / 2
        return origem - sum(m > frente for m in meios[:origem])

    @staticmethod
    def _arrastado(evento) -> Arrastado | None:
        dados = getattr(getattr(evento, "src", None), "data", None)
        return dados if isinstance(dados, Arrastado) else None

    def _arrastando(self, evento) -> None:
        """A cada movimento por cima do desenho: a prévia acompanha."""
        self._movimentos += 1
        arrastado = self._arrastado(evento)
        if arrastado is None:
            ft.context.disable_auto_update()
            return
        destino = self._destino(arrastado, *self._ponto_mm(arrastado, evento))
        if self._previa.visible and self._ultimo == (arrastado, destino):
            ft.context.disable_auto_update()  # nada mudou: não refaz a tela à toa
            return
        self._ultimo = (arrastado, destino)
        self._mostrar_previa(arrastado, destino)
        self.editor.page.update(self._previa)

    def _mostrar_previa(self, arrastado: Arrastado, destino) -> None:
        barra, balao = self._barra_previa, self._balao
        barra.visible = self._anel.visible = balao.visible = False
        for guia in self._guias:
            guia.visible = False
        self._previa.visible = True
        texto, em_cima = "", True
        if destino is None:
            texto = "Ponha uma porta, janela ou vidro no vão primeiro"
        elif destino == "bandeira":
            altura = self.editor.e.bandeira.altura if self.editor.e.bandeira else 0
            barra.bgcolor, barra.opacity = DESTINO, 0.45
            barra.left, barra.top, barra.width = self._ox, self._oy, self._largura
            barra.height = max(24, (altura or self.editor.e.altura / 5) * self._k)
            barra.visible = True
        elif destino == 0 and not self.editor.larguras:  # a primeira peça ocupa o vão todo
            barra.bgcolor, barra.opacity = DESTINO, 0.3
            barra.left, barra.top = self._ox, self.py(self._altura_modulos)
            barra.width, barra.height = self._largura, max(self._altura_modulos * self._k, 1)
            barra.visible = True
        elif isinstance(destino, int):
            if arrastado.de and destino in (arrastado.de[0], arrastado.de[0] + 1):
                return  # solta aqui, a peça fica onde estava
            fronteira = self._fronteiras()[destino]
            barra.bgcolor, barra.opacity = DESTINO, 1
            barra.left, barra.top = self.px(fronteira) - 5, self.py(self._altura_modulos)
            barra.width, barra.height = 10, max(self._altura_modulos * self._k, 1)
            barra.visible = True
        elif isinstance(destino, Beirada):
            barra.bgcolor, barra.opacity = ARRASTADO, 0.75
            barra.left, barra.top, barra.width, barra.height = self._barra(destino, 9)
            barra.visible = True
            texto = f"{self.editor.nome_do_perfil(arrastado.chave)}: {destino.nome}"
            em_cima = destino.lado != "cima"
        else:
            texto, em_cima = self._previa_da_ferragem(arrastado, *destino)
        if texto:
            self._texto_previa.value = texto
            balao.top = self._oy + 8 if em_cima else self._oy + self._altura - 48
            balao.visible = True

    def _previa_da_ferragem(
        self, arrastado: Arrastado, alvo: int, manual: FerragemManual
    ) -> tuple[str, bool]:
        """O anel no lugar e as duas guias até as beiradas de onde saem as medidas."""
        r = self.editor.resultado
        painel = r.paineis[r.vidros_da_peca(alvo)[manual.vidro - 1]]
        x, y = ponto_da_ferragem(painel, manual)
        px, py = self.px(x), self.py(y)
        self._anel.left, self._anel.top, self._anel.visible = px - 12, py - 12, True
        beirada_x = self.px(painel.x if manual.lado == "esquerda" else painel.x + painel.largura)
        beirada_y = self.py(painel.y if manual.base == "baixo" else painel.y + painel.altura)
        deitada, em_pe = self._guias
        deitada.left, deitada.top = min(px, beirada_x), py - 0.75
        deitada.width, deitada.height = abs(px - beirada_x), 1.5
        em_pe.left, em_pe.top = px - 0.75, min(py, beirada_y)
        em_pe.width, em_pe.height = 1.5, abs(py - beirada_y)
        deitada.visible = em_pe.visible = True
        nome = self.editor.nome_da_ferragem(arrastado.chave)
        texto = f"{nome}: {manual.lugar} (vidro {painel.codigo})"
        return texto, y < r.estrutura.altura * 0.7

    async def _saiu(self, evento) -> None:
        """Saiu do desenho: apaga a prévia. Trocar de uma peça para outra também avisa que
        "saiu", mas logo vem outro movimento: por isso espera um pouco."""
        ft.context.disable_auto_update()
        movimentos = self._movimentos
        await asyncio.sleep(0.15)
        if movimentos == self._movimentos and self._previa.visible:
            self._previa.visible = False
            self.editor.page.update(self._previa)

    def _soltar(self, evento) -> None:
        self._movimentos += 1
        self._previa.visible = False
        arrastado = self._arrastado(evento)
        if arrastado is None:
            return
        destino = self._destino(arrastado, *self._ponto_mm(arrastado, evento))
        editor = self.editor
        if arrastado.o_que == "peca":
            editor.soltar_peca(arrastado, 0 if destino == "bandeira" else destino)
        elif destino is None:
            editor.avisar_sem_vidro()
        elif arrastado.o_que == "perfil":
            editor.soltar_perfil(arrastado, destino)
        else:
            editor.soltar_ferragem(arrastado, *destino)
