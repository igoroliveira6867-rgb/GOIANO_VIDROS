"""Calendário próprio do aplicativo: o mês em quadro, em português, com os dias marcados.

Usado na aba Agenda e para escolher o dia de um serviço (assim dá para ver o que já está
marcado antes de escolher).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import COR_PRINCIPAL, COR_SECUNDARIA
from motor.datas import DIAS_CURTOS, feriados, mudar_mes, nome_do_mes, semanas_do_mes

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

MAXIMO_DE_BOLINHAS = 3


@dataclass(frozen=True)
class Marca:
    """Uma bolinha embaixo do dia: cheia (serviço marcado) ou vazada (previsão)."""

    cor: str
    cheia: bool = True


Marcas = Callable[[], dict[date, list[Marca]]]


def bolinha(marca: Marca) -> ft.Container:
    return ft.Container(
        width=7,
        height=7,
        border_radius=ft.BorderRadius.all(4),
        bgcolor=marca.cor if marca.cheia else None,
        border=None if marca.cheia else ft.Border.all(1.5, marca.cor),
    )


class Calendario:
    """O quadro do mês. ``ao_escolher`` recebe o dia tocado; ``marcas``, as bolinhas."""

    def __init__(
        self,
        ao_escolher: Callable[[date], None],
        marcas: Marcas = dict,
        dia: date | None = None,
    ) -> None:
        self.ao_escolher = ao_escolher
        self.marcas = marcas
        self.dia = dia
        inicio = dia or date.today()
        self.ano, self.mes = inicio.year, inicio.month
        self.titulo = ft.Text(size=16, weight=ft.FontWeight.BOLD, expand=True)
        self.semanas = ft.Column(spacing=2)
        self.controle = ft.Column(
            [
                ft.Row(
                    [
                        self.titulo,
                        ft.TextButton("Hoje", on_click=lambda e: self.escolher(date.today())),
                        ft.IconButton(
                            ft.Icons.CHEVRON_LEFT,
                            tooltip="Mês anterior",
                            on_click=lambda e: self._mudar_mes(-1),
                        ),
                        ft.IconButton(
                            ft.Icons.CHEVRON_RIGHT,
                            tooltip="Próximo mês",
                            on_click=lambda e: self._mudar_mes(1),
                        ),
                    ],
                    spacing=0,
                ),
                ft.Row(
                    [
                        ft.Text(
                            DIAS_CURTOS[(posicao + 6) % 7],  # começa no domingo
                            size=12,
                            color=COR_SECUNDARIA,
                            text_align=ft.TextAlign.CENTER,
                            expand=True,
                        )
                        for posicao in range(7)
                    ],
                    spacing=0,
                ),
                self.semanas,
            ],
            spacing=6,
            tight=True,
        )
        self.atualizar()

    def escolher(self, dia: date) -> None:
        self.dia = dia
        self.ano, self.mes = dia.year, dia.month
        self.atualizar()
        self.ao_escolher(dia)

    def _mudar_mes(self, passos: int) -> None:
        self.ano, self.mes = mudar_mes(self.ano, self.mes, passos)
        self.atualizar()

    def atualizar(self) -> None:
        """Desenha o mês de novo (mudou o mês, o dia escolhido ou os serviços)."""
        hoje = date.today()
        marcas = self.marcas()
        semanas = semanas_do_mes(self.ano, self.mes)
        folgas = feriados(semanas[0][0].year) | feriados(semanas[-1][-1].year)
        self.titulo.value = nome_do_mes(self.ano, self.mes)
        self.semanas.controls = [
            ft.Row(
                [self._celula(dia, marcas.get(dia, []), folgas.get(dia), hoje) for dia in semana],
                spacing=0,
            )
            for semana in semanas
        ]

    def _celula(
        self, dia: date, marcas: list[Marca], feriado: str | None, hoje: date
    ) -> ft.Container:
        escolhido = dia == self.dia
        if escolhido:
            cor = ft.Colors.WHITE
        elif dia.month != self.mes:
            cor = ft.Colors.OUTLINE
        elif feriado or dia.weekday() == 6:
            cor = ft.Colors.RED_700
        else:
            cor = None
        numero = ft.Container(
            ft.Text(
                str(dia.day),
                color=cor,
                weight=ft.FontWeight.BOLD if escolhido or dia == hoje else None,
            ),
            width=30,
            height=30,
            alignment=ft.Alignment.CENTER,
            border_radius=ft.BorderRadius.all(15),
            bgcolor=COR_PRINCIPAL if escolhido else None,
            border=ft.Border.all(1.5, COR_PRINCIPAL) if dia == hoje else None,
        )
        bolinhas: list[ft.Control] = [bolinha(marca) for marca in marcas[:MAXIMO_DE_BOLINHAS]]
        if len(marcas) > MAXIMO_DE_BOLINHAS:
            bolinhas.append(
                ft.Text(f"+{len(marcas) - MAXIMO_DE_BOLINHAS}", size=9, color=COR_SECUNDARIA)
            )
        return ft.Container(
            ft.Column(
                [
                    numero,
                    ft.Container(
                        ft.Row(bolinhas, spacing=2, alignment=ft.MainAxisAlignment.CENTER),
                        height=11,
                    ),
                ],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            expand=True,
            padding=ft.Padding.only(top=2),
            border_radius=ft.BorderRadius.all(8),
            ink=True,
            tooltip=feriado,
            on_click=lambda e: self.escolher(dia),
        )


def escolher_dia(
    app: AppGoiano,
    titulo: str,
    dia: date | None,
    ao_escolher: Callable[[date], None],
    marcas: Marcas = dict,
) -> None:
    """Abre o calendário numa janelinha; tocar num dia escolhe e fecha."""

    def escolheu(novo: date) -> None:
        ao_escolher(novo)
        app.fechar_dialogo(dialogo)

    dialogo = ft.AlertDialog(
        title=ft.Text(titulo, size=18),
        content=ft.Container(Calendario(escolheu, marcas, dia).controle, width=360),
        content_padding=ft.Padding.only(left=16, right=16, top=8),
        inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
        actions=[ft.TextButton("Cancelar", on_click=lambda e: app.fechar_dialogo(dialogo))],
    )
    app.abrir_dialogo(dialogo)
