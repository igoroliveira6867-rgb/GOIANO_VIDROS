"""Formulário de um item (modelo, medidas, vidro, alumínio) com o resultado ao vivo.

É o coração do aplicativo: usado na aba Calcular e na edição de itens do
orçamento. A cada alteração o preço é recalculado pelo motor.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import (
    COR_ERRO,
    COR_PRINCIPAL,
    campo_inteiro,
    linha_valor,
    texto_ajuda,
)
from motor import (
    CATALOGO,
    ErroDeCalculo,
    ItemOrcamento,
    Modelo,
    ResultadoItem,
    calcular_item,
    formatar_area,
    formatar_percentual,
    formatar_reais,
    ler_medida_mm,
    obter_modelo,
)
from motor.dinheiro import formatar_numero

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def _quantidade(valor, unidade: str) -> str:
    if unidade == "un":
        return f"{int(valor)} un"
    return f"{formatar_numero(valor, 2)} {unidade}"


class PainelResultado:
    """Cartão com o preço, as peças de vidro e a composição do preço."""

    def __init__(self) -> None:
        self.total = ft.Text("", size=30, weight=ft.FontWeight.BOLD, color=COR_PRINCIPAL)
        self.por_unidade = texto_ajuda("")
        self.erro = ft.Text("", color=COR_ERRO, visible=False)
        self.pecas = ft.Column(spacing=8)
        self.composicao = ft.Column(spacing=6)
        self.detalhes = ft.Column(
            [
                ft.Divider(),
                ft.Text("Vidros – medidas de corte", weight=ft.FontWeight.BOLD),
                self.pecas,
                ft.Divider(),
                ft.Text("Composição do preço", weight=ft.FontWeight.BOLD),
                self.composicao,
            ],
            spacing=8,
        )
        self.controle = ft.Card(
            content=ft.Container(
                ft.Column(
                    [
                        texto_ajuda("Valor do item"),
                        self.total,
                        self.por_unidade,
                        self.erro,
                        self.detalhes,
                    ],
                    spacing=4,
                ),
                padding=ft.Padding.all(16),
            )
        )

    def mostrar_erro(self, mensagem: str) -> None:
        self.total.value = "—"
        self.por_unidade.value = ""
        self.erro.value = mensagem
        self.erro.visible = True
        self.detalhes.visible = False

    def mostrar(self, r: ResultadoItem, margem_pct) -> None:
        self.erro.visible = False
        self.detalhes.visible = True
        self.total.value = formatar_reais(r.total)
        self.por_unidade.value = (
            f"{r.item.quantidade} unidades de {formatar_reais(r.preco_unitario)}"
            if r.item.quantidade > 1
            else ""
        )

        self.pecas.controls = []
        for peca in r.pecas:
            detalhe = (
                f"cobrado como {peca.largura_cobrada_mm} × {peca.altura_cobrada_mm} mm · "
                f"{formatar_area(peca.area_cobrada_total_m2)}"
            )
            if peca.furacao:
                detalhe += f" · {peca.furacao}"
            self.pecas.controls.append(
                linha_valor(
                    f"{peca.quantidade}× {peca.nome}",
                    f"{peca.largura_mm} × {peca.altura_mm} mm",
                    detalhe=detalhe,
                )
            )
        self.pecas.controls.append(
            texto_ajuda(
                f"Área cobrada {formatar_area(r.area_cobrada_m2)} "
                f"(área real {formatar_area(r.area_real_m2)})"
            )
        )

        self.composicao.controls = [
            linha_valor(
                linha.descricao,
                formatar_reais(linha.total),
                detalhe=f"{_quantidade(linha.quantidade, linha.unidade)} × "
                f"{formatar_reais(linha.preco_unitario)}",
            )
            for linha in r.linhas
        ]
        self.composicao.controls += [
            ft.Divider(height=1),
            linha_valor("Custo dos materiais", formatar_reais(r.custo_materiais)),
            linha_valor(f"Margem ({formatar_percentual(margem_pct)})", formatar_reais(r.margem)),
            linha_valor("Instalação", formatar_reais(r.mao_de_obra)),
            linha_valor("Total do item", formatar_reais(r.total), destaque=True),
        ]


class FormularioItem:
    def __init__(self, app: AppGoiano, item: ItemOrcamento | None = None) -> None:
        self.app = app
        self.resultado: ResultadoItem | None = None
        item = item or self._item_inicial()
        self._textos_medidas = {chave: str(valor) for chave, valor in item.medidas.items()}

        self.dd_modelo = ft.Dropdown(
            label="Modelo",
            value=item.modelo,
            options=[ft.DropdownOption(key=m.chave, text=m.nome) for m in CATALOGO.values()],
            on_select=self._ao_trocar_modelo,
            expand=True,
        )
        self.descricao = texto_ajuda("")
        self.linha_medidas = ft.Column(spacing=12)
        self.dd_cor = ft.Dropdown(
            label="Vidro", value=item.cor, on_select=self._ao_trocar_cor, expand=True
        )
        self.dd_espessura = ft.Dropdown(
            label="Espessura", value=str(item.espessura), on_select=self.recalcular, width=130
        )
        self.dd_acabamento = ft.Dropdown(
            label="Alumínio", value=item.acabamento, on_select=self.recalcular, expand=True
        )
        self.campo_quantidade = campo_inteiro(
            "Quantidade", str(item.quantidade), on_change=self.recalcular, width=120
        )
        self.sw_instalacao = ft.Switch(
            label="Com instalação", value=item.com_instalacao, on_change=self.recalcular
        )
        self.campo_ambiente = ft.TextField(
            label="Ambiente (ex.: Cozinha, Suíte)",
            value=item.ambiente,
            on_change=self.recalcular,
            capitalization=ft.TextCapitalization.SENTENCES,
            dense=True,
        )
        self.painel = PainelResultado()

        self.controle = ft.Column(
            [
                ft.Row([self.dd_modelo]),
                self.descricao,
                texto_ajuda("Medidas do vão em milímetros (ex.: 1200)."),
                self.linha_medidas,
                ft.Row([self.dd_cor, self.dd_espessura], spacing=10),
                ft.Row([self.dd_acabamento]),
                ft.Row(
                    [self.campo_quantidade, self.sw_instalacao],
                    spacing=16,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                self.campo_ambiente,
            ],
            spacing=12,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.atualizar_opcoes()

    # ---- montagem -----------------------------------------------------------
    def _item_inicial(self) -> ItemOrcamento:
        tabela = self.app.tabela
        modelo = CATALOGO["janela_2f"]
        return ItemOrcamento(
            modelo=modelo.chave,
            medidas={},
            cor=(tabela.cores() or ["Incolor"])[0],
            espessura=modelo.espessura_padrao,
            acabamento=(tabela.acabamentos() or ["Branco"])[0],
        )

    @property
    def modelo(self) -> Modelo:
        return obter_modelo(self.dd_modelo.value or "janela_2f")

    def _montar_medidas(self) -> None:
        modelo = self.modelo
        self.descricao.value = modelo.descricao
        self.campos_medida: dict[str, ft.TextField] = {}
        for campo in modelo.campos:
            texto = self._textos_medidas.get(campo.chave)
            if texto is None and campo.padrao:
                texto = str(campo.padrao)
            self.campos_medida[campo.chave] = campo_inteiro(
                campo.rotulo,
                texto or "",
                sufixo="mm",
                on_change=self._ao_digitar_medida,
                expand=True,
            )
        # Duas medidas por linha, para caber na tela do celular (box de canto tem 3).
        campos = list(self.campos_medida.values())
        self.linha_medidas.controls = [
            ft.Row(campos[inicio : inicio + 2], spacing=10) for inicio in range(0, len(campos), 2)
        ]

    def atualizar_opcoes(self) -> None:
        """Recarrega cores, espessuras e acabamentos da tabela de preços atual."""
        tabela = self.app.tabela
        cores = tabela.cores()
        self.dd_cor.options = [ft.DropdownOption(key=cor, text=cor) for cor in cores]
        if self.dd_cor.value not in cores:
            self.dd_cor.value = cores[0] if cores else None
        acabamentos = tabela.acabamentos()
        self.dd_acabamento.options = [ft.DropdownOption(key=a, text=a) for a in acabamentos]
        if self.dd_acabamento.value not in acabamentos:
            self.dd_acabamento.value = acabamentos[0] if acabamentos else None
        self._montar_medidas()
        self._atualizar_espessuras()
        self.recalcular()

    def _atualizar_espessuras(self, preferida: int | None = None) -> None:
        espessuras = self.app.tabela.espessuras(self.dd_cor.value) if self.dd_cor.value else []
        self.dd_espessura.options = [
            ft.DropdownOption(key=str(esp), text=f"{esp} mm") for esp in espessuras
        ]
        validas = [str(esp) for esp in espessuras]
        if preferida is not None and str(preferida) in validas:
            self.dd_espessura.value = str(preferida)
        elif self.dd_espessura.value not in validas:
            self.dd_espessura.value = validas[0] if validas else None
        composicao = self.app.regras.composicao_do_modelo(self.modelo.chave)
        self.dd_acabamento.visible = bool(composicao.perfis)

    # ---- eventos ------------------------------------------------------------
    def _ao_digitar_medida(self, e=None) -> None:
        for chave, campo in self.campos_medida.items():
            self._textos_medidas[chave] = campo.value
        self.recalcular()

    def _ao_trocar_modelo(self, e=None) -> None:
        # Medidas com valor padrão (altura do box, da porta...) voltam ao padrão.
        for campo in self.modelo.campos:
            if campo.padrao:
                self._textos_medidas.pop(campo.chave, None)
        self._montar_medidas()
        self._atualizar_espessuras(preferida=self.modelo.espessura_padrao)
        self.recalcular()

    def _ao_trocar_cor(self, e=None) -> None:
        self._atualizar_espessuras()
        self.recalcular()

    # ---- leitura e cálculo -----------------------------------------------------
    def ler_item(self) -> ItemOrcamento:
        """Monta o item com o que está na tela. Dá ``ValueError`` se algo estiver errado."""
        modelo = self.modelo
        medidas: dict[str, int] = {}
        for campo in modelo.campos:
            texto = (self.campos_medida[campo.chave].value or "").strip()
            if not texto:
                raise ErroDeCalculo(f"Informe: {campo.rotulo.lower()} (em mm).")
            medidas[campo.chave] = ler_medida_mm(texto)
        if not self.dd_espessura.value:
            raise ErroDeCalculo(f"Nenhuma espessura com preço para o vidro {self.dd_cor.value}.")
        return ItemOrcamento(
            modelo=modelo.chave,
            medidas=medidas,
            cor=self.dd_cor.value or "",
            espessura=int(self.dd_espessura.value),
            acabamento=self.dd_acabamento.value or "",
            quantidade=int(self.campo_quantidade.value or "1"),
            ambiente=(self.campo_ambiente.value or "").strip(),
            com_instalacao=bool(self.sw_instalacao.value),
        )

    def recalcular(self, e=None) -> None:
        try:
            item = self.ler_item()
            self.resultado = calcular_item(item, self.app.tabela, self.app.regras)
        except ValueError as erro:
            self.resultado = None
            self.painel.mostrar_erro(str(erro))
        else:
            self.painel.mostrar(self.resultado, self.app.tabela.margem_pct)
