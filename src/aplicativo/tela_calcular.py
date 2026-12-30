"""Aba Calcular: cálculo rápido de um item, sem precisar abrir um orçamento."""

from __future__ import annotations

from itertools import islice
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.formulario_item import FormularioItem
from motor import Orcamento, texto_item_rapido

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


class TelaCalcular:
    titulo = "Calcular"
    mostra = ("precos", "regras")

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.form: FormularioItem | None = None

    def reler(self) -> None:
        """Os preços podem ter mudado. O que a pessoa escolheu continua."""
        if self.form is None:
            self.form = FormularioItem(self.app)
        else:
            self.form.atualizar_opcoes()

    def construir(self) -> ft.Control:
        self.reler()
        botoes = ft.Row(
            [
                ft.FilledButton(
                    "Adicionar a um orçamento",
                    icon=ft.Icons.ADD_SHOPPING_CART,
                    on_click=self._adicionar,
                    expand=True,
                ),
                ft.IconButton(
                    ft.Icons.SHARE,
                    tooltip="Compartilhar este cálculo",
                    on_click=self._compartilhar,
                ),
            ]
        )
        return ft.ListView(
            [self.form.controle, botoes, self.form.painel.controle, ft.Container(height=24)],
            padding=ft.Padding.all(16),
            spacing=12,
            expand=True,
        )

    async def _compartilhar(self, e=None) -> None:
        if not self.form or self.form.resultado is None:
            self.app.avisar("Corrija as medidas antes de compartilhar.", erro=True)
            return
        await self.app.compartilhar(texto_item_rapido(self.form.resultado, self.app.empresa))

    def _adicionar(self, e=None) -> None:
        if not self.form or self.form.resultado is None:
            self.app.avisar("Corrija as medidas antes de adicionar.", erro=True)
            return
        item = self.form.resultado.item
        orcamentos = self.app.dados.procurar_orcamentos()
        abertos = list(islice((o for o in orcamentos if o.situacao == "Em aberto"), 6))
        if not abertos:
            self._colocar_no_orcamento(Orcamento(), item)
            return

        def escolher(orcamento: Orcamento):
            return lambda e: self.app.fechar_dialogo(
                dialogo, lambda: self._colocar_no_orcamento(orcamento, item)
            )

        opcoes: list[ft.Control] = [
            ft.ListTile(
                leading=ft.Icon(ft.Icons.NOTE_ADD),
                title=ft.Text("Novo orçamento"),
                on_click=escolher(Orcamento()),
            )
        ]
        for orcamento in abertos:
            opcoes.append(
                ft.ListTile(
                    leading=ft.Icon(ft.Icons.RECEIPT_LONG),
                    title=ft.Text(
                        f"Nº {orcamento.numero} · {orcamento.cliente.nome or 'Sem nome'}"
                    ),
                    subtitle=ft.Text(f"{len(orcamento.itens)} item(ns)"),
                    on_click=escolher(orcamento),
                )
            )
        dialogo = ft.AlertDialog(
            title="Adicionar em qual orçamento?",
            content=ft.Column(opcoes, tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.app.fechar_dialogo(dialogo))
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _colocar_no_orcamento(self, orcamento: Orcamento, item) -> None:
        # Pode ter chegado alguma mudança dele depois que a lista abriu.
        orcamento = self.app.dados.orcamento_de_id(orcamento.id) or orcamento
        orcamento.itens.append(item.copiar())
        self.app.dados.salvar_orcamento(orcamento)
        self.app.abrir_orcamento(orcamento)
        self.app.avisar(f"Item adicionado ao orçamento nº {orcamento.numero}.")
