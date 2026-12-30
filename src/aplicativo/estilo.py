"""Cores e pequenos componentes visuais usados em todas as telas."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

import flet as ft

COR_PRINCIPAL = "#0B6E99"  # azul "vidro"
COR_ERRO = ft.Colors.RED_700
COR_AVISO = ft.Colors.AMBER_100
COR_SECUNDARIA = ft.Colors.ON_SURFACE_VARIANT

FILTRO_INTEIRO = ft.NumbersOnlyInputFilter()
FILTRO_DECIMAL = ft.InputFilter(
    regex_string=r"^[0-9]*[.,]?[0-9]*$", allow=True, replacement_string=""
)

Handler = Callable[..., Any] | None

POR_VEZ = 40  # cartões numa lista comprida; os outros aparecem em "Mostrar mais"
SE_FOR_ENGANO = (
    "Se for engano, dá para trazer de volta por 30 dias, neste mesmo aparelho, em Ajustes > "
    "Cópias de segurança."
)


def numero_para_campo(valor: Decimal | int) -> str:
    """Valor para mostrar num campo editável: 140 → "140", 0.25 → "0,25"."""
    numero = Decimal(valor)
    if numero == numero.to_integral_value():
        return str(int(numero))
    return f"{numero.normalize():f}".replace(".", ",")


def campo_inteiro(
    rotulo: str,
    valor: str = "",
    *,
    sufixo: str | None = None,
    ajuda: str | None = None,
    on_change: Handler = None,
    on_blur: Handler = None,
    expand: bool | int | None = None,
    width: float | None = None,
) -> ft.TextField:
    return ft.TextField(
        label=rotulo,
        value=valor,
        suffix=sufixo,
        helper=ajuda,
        helper_max_lines=3,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=FILTRO_INTEIRO,
        on_change=on_change,
        on_blur=on_blur,
        expand=expand,
        width=width,
        dense=True,
    )


def campo_decimal(
    rotulo: str,
    valor: str = "",
    *,
    prefixo: str | None = None,
    sufixo: str | None = None,
    ajuda: str | None = None,
    on_change: Handler = None,
    on_blur: Handler = None,
    expand: bool | int | None = None,
    width: float | None = None,
) -> ft.TextField:
    return ft.TextField(
        label=rotulo,
        value=valor,
        prefix=prefixo,
        suffix=sufixo,
        helper=ajuda,
        helper_max_lines=3,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=FILTRO_DECIMAL,
        on_change=on_change,
        on_blur=on_blur,
        expand=expand,
        width=width,
        dense=True,
    )


def mostrar_o_que_mudou(
    campos: Iterable[tuple[ft.TextField, Callable[[Any], str]]], antes: Any, agora: Any
) -> None:
    """Põe nos campos o que é diferente entre dois registros (``antes=None``: põe tudo).

    Nos outros campos não mexe: pode ter alguém digitando neles.
    """
    for campo, texto in campos:
        if antes is None or texto(antes) != texto(agora):
            campo.value = texto(agora)
            campo.error = None


def titulo_secao(texto: str) -> ft.Text:
    return ft.Text(texto, size=16, weight=ft.FontWeight.BOLD)


def texto_ajuda(texto: str, **kwargs: Any) -> ft.Text:
    return ft.Text(texto, size=12, color=COR_SECUNDARIA, **kwargs)


def cartao(*controles: ft.Control, titulo: str | None = None, visible: bool = True) -> ft.Card:
    conteudo: list[ft.Control] = [titulo_secao(titulo)] if titulo else []
    conteudo.extend(controles)
    return ft.Card(
        content=ft.Container(
            ft.Column(conteudo, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            padding=ft.Padding.all(16),
        ),
        visible=visible,
    )


def linha_valor(
    rotulo: str,
    valor: str,
    *,
    detalhe: str | None = None,
    destaque: bool = False,
    cor: str | None = None,
) -> ft.Control:
    """Uma linha "rótulo ........ valor", com detalhe opcional embaixo do rótulo."""
    peso = ft.FontWeight.BOLD if destaque else None
    tamanho = 16 if destaque else 14
    esquerda: ft.Control = ft.Text(rotulo, weight=peso, size=tamanho, color=cor)
    if detalhe:
        esquerda = ft.Column([esquerda, texto_ajuda(detalhe)], spacing=0)
    return ft.Row(
        [
            ft.Container(esquerda, expand=True),
            ft.Text(valor, weight=peso, size=tamanho, color=cor, text_align=ft.TextAlign.RIGHT),
        ],
        vertical_alignment=ft.CrossAxisAlignment.START,
    )


def linha_de_aviso(texto: str) -> ft.Control:
    """Uma linha pequena de atenção, para dentro de um cartão."""
    return ft.Row(
        [
            ft.Icon(ft.Icons.WARNING_AMBER, size=16, color=ft.Colors.DEEP_ORANGE_900),
            ft.Text(texto, size=12, color=ft.Colors.DEEP_ORANGE_900, expand=True),
        ],
        spacing=6,
    )


def botao_mostrar_mais(ao_tocar: Callable[[], None]) -> ft.Control:
    """No fim de uma lista: com todos de uma vez, a tela ficaria cada ano mais lenta."""
    botao = ft.OutlinedButton(
        "Mostrar mais", icon=ft.Icons.EXPAND_MORE, on_click=lambda e: ao_tocar()
    )
    return ft.Row([botao], alignment=ft.MainAxisAlignment.CENTER)


def aviso(texto: str, icone: ft.IconData = ft.Icons.INFO_OUTLINE) -> ft.Container:
    return ft.Container(
        ft.Row(
            [ft.Icon(icone, color=ft.Colors.AMBER_900), ft.Text(texto, expand=True, size=13)],
            spacing=10,
        ),
        bgcolor=COR_AVISO,
        border_radius=ft.BorderRadius.all(10),
        padding=ft.Padding.all(12),
    )
