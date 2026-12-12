"""Aba Preços: tabela de custos (vidro, alumínio, ferragens), margem e instalação."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import (
    FILTRO_INTEIRO,
    aviso,
    campo_decimal,
    cartao,
    numero_para_campo,
    texto_ajuda,
)
from motor import TabelaPrecos, ler_numero
from motor.precos import nome_ferragem, nome_perfil

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def ler_preco(campo: ft.TextField, obrigatorio: bool = False) -> Decimal | None:
    """Lê um campo de preço. Vazio devolve ``None`` (ou erro, se obrigatório)."""
    texto = (campo.value or "").strip()
    if not texto:
        campo.error = "Obrigatório" if obrigatorio else None
        if obrigatorio:
            raise ValueError
        return None
    try:
        valor = ler_numero(texto)
    except ValueError:
        campo.error = "Valor inválido"
        raise
    if valor < 0:
        campo.error = "Não pode ser negativo"
        raise ValueError
    campo.error = None
    return valor


class TelaPrecos:
    titulo = "Preços"

    def __init__(self, app: AppGoiano) -> None:
        self.app = app

    def acoes(self) -> list[ft.Control]:
        return [ft.IconButton(ft.Icons.SAVE, tooltip="Salvar preços", on_click=self.salvar)]

    # ---- montagem -------------------------------------------------------------
    def construir(self) -> ft.Control:
        t = self.app.tabela
        self.cores = t.cores()
        self.espessuras = t.espessuras()
        self.valores_vidro = {
            (cor, esp): numero_para_campo(preco)
            for cor, precos in t.vidros.items()
            for esp, preco in precos.items()
        }
        self.perfis = list(t.aluminio)
        self.acabamentos = t.acabamentos()
        self.valores_aluminio = {
            (perfil, acab): numero_para_campo(preco)
            for perfil, precos in t.aluminio.items()
            for acab, preco in precos.items()
        }
        self.campos_vidro: dict[tuple[str, int], ft.TextField] = {}
        self.campos_aluminio: dict[tuple[str, str], ft.TextField] = {}
        self.area_vidros = ft.Column(spacing=14)
        self.area_aluminio = ft.Column(spacing=14)
        self._montar_vidros()
        self._montar_aluminio()

        self.campos_ferragem = {
            chave: campo_decimal(
                nome_ferragem(chave), numero_para_campo(preco), prefixo="R$ ", width=200
            )
            for chave, preco in t.ferragens.items()
        }
        self.margem = campo_decimal(
            "Margem sobre os materiais",
            numero_para_campo(t.margem_pct),
            sufixo="%",
            ajuda="Somada ao custo do vidro, alumínio e ferragens.",
        )
        self.mao_m2 = campo_decimal(
            "Instalação por m²", numero_para_campo(t.mao_de_obra_m2), prefixo="R$ "
        )
        self.mao_minima = campo_decimal(
            "Instalação mínima por peça",
            numero_para_campo(t.mao_de_obra_minima),
            prefixo="R$ ",
            ajuda="Vale quando a área for pequena.",
        )

        conteudo: list[ft.Control] = []
        if self.app.dados.precos_sao_de_exemplo():
            conteudo.append(
                aviso(
                    "Estes preços são EXEMPLOS. Coloque quanto vocês pagam em cada material "
                    "e toque em Salvar.",
                    ft.Icons.WARNING_AMBER,
                )
            )
        conteudo += [
            cartao(
                texto_ajuda(
                    "Quanto vocês pagam no m² do vidro temperado. "
                    "Deixe em branco o que não trabalham."
                ),
                self.area_vidros,
                ft.Row(
                    [
                        ft.OutlinedButton("Nova cor", icon=ft.Icons.ADD, on_click=self._nova_cor),
                        ft.OutlinedButton(
                            "Nova espessura", icon=ft.Icons.ADD, on_click=self._nova_espessura
                        ),
                    ],
                    wrap=True,
                ),
                titulo="Vidro temperado (R$ por m²)",
            ),
            cartao(
                texto_ajuda("Custo por metro de cada perfil, em cada cor de alumínio."),
                self.area_aluminio,
                ft.OutlinedButton(
                    "Nova cor de alumínio", icon=ft.Icons.ADD, on_click=self._novo_acabamento
                ),
                titulo="Alumínio (R$ por metro)",
            ),
            cartao(
                ft.Row(list(self.campos_ferragem.values()), wrap=True, spacing=10, run_spacing=14),
                titulo="Ferragens (R$ por unidade)",
            ),
            cartao(self.margem, self.mao_m2, self.mao_minima, titulo="Margem e instalação"),
            ft.FilledButton("Salvar preços", icon=ft.Icons.SAVE, on_click=self.salvar),
            ft.Container(height=24),
        ]
        return ft.ListView(conteudo, padding=ft.Padding.all(16), spacing=12, expand=True)

    def _capturar(self) -> None:
        """Guarda o que foi digitado antes de remontar os campos."""
        for chave, campo in self.campos_vidro.items():
            self.valores_vidro[chave] = campo.value or ""
        for chave, campo in self.campos_aluminio.items():
            self.valores_aluminio[chave] = campo.value or ""

    def _montar_vidros(self) -> None:
        self.campos_vidro = {}
        linhas: list[ft.Control] = []
        for cor in self.cores:
            campos = []
            for esp in self.espessuras:
                campo = campo_decimal(
                    f"{esp} mm", self.valores_vidro.get((cor, esp), ""), width=100
                )
                self.campos_vidro[(cor, esp)] = campo
                campos.append(campo)
            linhas.append(
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(cor, weight=ft.FontWeight.W_600, expand=True),
                                ft.IconButton(
                                    ft.Icons.DELETE_OUTLINE,
                                    tooltip=f"Remover {cor}",
                                    on_click=lambda e, c=cor: self._remover_cor(c),
                                ),
                            ]
                        ),
                        ft.Row(campos, wrap=True, spacing=8, run_spacing=8),
                    ],
                    spacing=4,
                )
            )
        self.area_vidros.controls = linhas

    def _montar_aluminio(self) -> None:
        self.campos_aluminio = {}
        linhas: list[ft.Control] = []
        for perfil in self.perfis:
            campos = []
            for acab in self.acabamentos:
                campo = campo_decimal(
                    acab, self.valores_aluminio.get((perfil, acab), ""), width=100
                )
                self.campos_aluminio[(perfil, acab)] = campo
                campos.append(campo)
            linhas.append(
                ft.Column(
                    [
                        ft.Text(nome_perfil(perfil), weight=ft.FontWeight.W_600),
                        ft.Row(campos, wrap=True, spacing=8, run_spacing=8),
                    ],
                    spacing=6,
                )
            )
        self.area_aluminio.controls = linhas

    # ---- adicionar e remover ----------------------------------------------
    def _pedir_texto(
        self, titulo: str, rotulo: str, ao_confirmar: Callable[[str], None], numerico: bool = False
    ) -> None:
        campo = ft.TextField(
            label=rotulo,
            autofocus=True,
            keyboard_type=ft.KeyboardType.NUMBER if numerico else ft.KeyboardType.TEXT,
            input_filter=FILTRO_INTEIRO if numerico else None,
            capitalization=ft.TextCapitalization.WORDS,
        )

        def confirmar(e=None):
            valor = (campo.value or "").strip()
            if not valor:
                campo.error = "Preencha este campo"
                return
            self.app.page.pop_dialog()
            ao_confirmar(valor)
            self.app.page.update()

        campo.on_submit = confirmar
        self.app.page.show_dialog(
            ft.AlertDialog(
                title=titulo,
                content=campo,
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: self.app.page.pop_dialog()),
                    ft.TextButton("Adicionar", on_click=confirmar),
                ],
            )
        )

    def _nova_cor(self, e=None) -> None:
        def adicionar(cor: str) -> None:
            if cor in self.cores:
                self.app.avisar(f"A cor {cor} já existe.", erro=True)
                return
            self._capturar()
            self.cores.append(cor)
            self._montar_vidros()

        self._pedir_texto("Nova cor de vidro", "Nome (ex.: Jateado)", adicionar)

    def _nova_espessura(self, e=None) -> None:
        def adicionar(texto: str) -> None:
            espessura = int(texto)
            if espessura in self.espessuras or espessura <= 0:
                self.app.avisar(f"A espessura {espessura} mm já existe.", erro=True)
                return
            self._capturar()
            self.espessuras = sorted([*self.espessuras, espessura])
            self._montar_vidros()

        self._pedir_texto("Nova espessura", "Espessura em mm (ex.: 12)", adicionar, numerico=True)

    def _novo_acabamento(self, e=None) -> None:
        def adicionar(acabamento: str) -> None:
            if acabamento in self.acabamentos:
                self.app.avisar(f"A cor {acabamento} já existe.", erro=True)
                return
            self._capturar()
            self.acabamentos.append(acabamento)
            self._montar_aluminio()

        self._pedir_texto("Nova cor de alumínio", "Nome (ex.: Champanhe)", adicionar)

    def _remover_cor(self, cor: str) -> None:
        self._capturar()
        self.cores.remove(cor)
        self._montar_vidros()
        self.app.avisar(f"{cor} removida. Toque em Salvar para confirmar.")

    # ---- salvar -----------------------------------------------------------------
    def salvar(self, e=None) -> None:
        erros = 0

        def ler(campo: ft.TextField, obrigatorio: bool = False) -> Decimal | None:
            nonlocal erros
            try:
                return ler_preco(campo, obrigatorio)
            except ValueError:
                erros += 1
                return None

        vidros: dict[str, dict[int, Decimal]] = {}
        for (cor, esp), campo in self.campos_vidro.items():
            valor = ler(campo)
            if valor is not None:
                vidros.setdefault(cor, {})[esp] = valor
        aluminio: dict[str, dict[str, Decimal]] = {perfil: {} for perfil in self.perfis}
        for (perfil, acab), campo in self.campos_aluminio.items():
            valor = ler(campo)
            if valor is not None:
                aluminio[perfil][acab] = valor
        ferragens = {
            chave: ler(campo) or Decimal(0) for chave, campo in self.campos_ferragem.items()
        }
        margem = ler(self.margem) or Decimal(0)
        mao_m2 = ler(self.mao_m2) or Decimal(0)
        mao_minima = ler(self.mao_minima) or Decimal(0)

        if erros:
            self.app.avisar("Há valores inválidos (marcados em vermelho).", erro=True)
            return
        if not vidros:
            self.app.avisar("Cadastre o preço de pelo menos um vidro.", erro=True)
            return
        self.app.atualizar_tabela(
            TabelaPrecos(
                vidros=vidros,
                aluminio=aluminio,
                ferragens=ferragens,
                mao_de_obra_m2=mao_m2,
                mao_de_obra_minima=mao_minima,
                margem_pct=margem,
            )
        )
        self.app.avisar("Preços salvos.")
        self.app.mostrar_aba(self.app.aba_atual)  # tira o aviso de "preços de exemplo"
