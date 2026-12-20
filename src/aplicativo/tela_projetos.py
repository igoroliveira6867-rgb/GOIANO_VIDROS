"""Aba Projetos: montar estruturas de vidro arrastando peças para o vão.

A aba lista os projetos salvos. O editor abre por cima (no computador, com a
janela maximizada):

* à esquerda, as peças (Light Holder, portas, janelas, vidro fixo, bandeira):
  arraste para o vão, ou clique para pôr no fim;
* no meio, o desenho do vão com os vidros e os parafusos (pontos vermelhos).
  Clique numa peça do desenho para escolher; solte outra na metade esquerda ou
  direita de uma peça para pôr antes ou depois; arraste uma peça do desenho para
  mudar de lugar;
* à direita, a peça escolhida, o resultado (parafusos e verificações), o vão,
  as paredes e os dados do projeto.

Tudo é salvo sozinho a cada mudança. "Prancha (PDF)" gera a prancha com o
desenho, as medidas de corte e a memória de cálculo.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo.estilo import (
    COR_ERRO,
    COR_SECUNDARIA,
    campo_decimal,
    campo_inteiro,
    texto_ajuda,
    titulo_secao,
)
from motor import ErroDeCalculo, ler_numero
from motor.estrutura import (
    ATENCAO,
    ESPESSURAS,
    NAO_PASSA,
    OK,
    PERFIS_TRILHO,
    ROTULOS_PARAMETROS,
    SUBSTRATOS,
    TIPOS_MODULO,
    Bandeira,
    Estrutura,
    Modulo,
    Painel,
    Parametros,
    ResultadoEstrutura,
    calcular_estrutura,
    distribuir_larguras,
    numero,
)
from motor.estrutura.calculo import centimetros
from motor.estrutura.prancha import gerar_prancha, nome_arquivo_prancha

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

VIDRO = "#D9EDF8"
VIDRO_FRENTE = "#B5D8F0"
LINHA = "#1C5288"
PAREDE = "#BDBDBD"
PARAFUSO = "#D32F2F"
SELECAO = "#FF8F00"
FUNDO_ERRO = "#FDECEA"

COR_SITUACAO = {OK: "#2E7D32", ATENCAO: "#E65100", NAO_PASSA: "#C62828"}
TEXTO_SITUACAO = {OK: "OK", ATENCAO: "ATENÇÃO", NAO_PASSA: "NÃO PASSA"}
ICONE_SITUACAO = {
    OK: ft.Icons.CHECK_CIRCLE,
    ATENCAO: ft.Icons.WARNING_AMBER_ROUNDED,
    NAO_PASSA: ft.Icons.CANCEL,
}

GRUPO_MODULO = "modulo"
GRUPO_BANDEIRA = "bandeira"

# Peças da paleta: chave, nome curto e explicação.
PALETA = (
    ("light_holder", "Light Holder", "Folhas correm embaixo; 2 a 8 folhas"),
    ("correr_2f", "Porta 2 folhas", "1 fixa + 1 de correr"),
    ("correr_4f", "Porta 4 folhas", "2 fixas + 2 de correr"),
    ("pivotante", "Porta pivotante", "Gira no pivô"),
    ("janela_2f", "Janela 2 folhas", "1 fixa + 1 de correr"),
    ("janela_4f", "Janela 4 folhas", "2 fixas + 2 de correr"),
    ("fixo", "Vidro fixo", "1 a 6 vidros lado a lado"),
    ("bandeira", "Bandeira", "Vidro fixo em cima das portas"),
)

NOMES_APOIO = {
    "auto": "Automático",
    "teto": "Preso no teto/verga",
    "bandeira": "Preso no vidro da bandeira",
    "pontas": "Só nas pontas (vão livre)",
}
NOMES_LADO = {"esquerda": "Esquerda", "direita": "Direita"}
NOMES_ABERTURA = {"esquerda": "Esquerda", "direita": "Direita", "centro": "Centro (abre no meio)"}


def _inteiro(texto: str | None) -> int | None:
    limpo = "".join(c for c in (texto or "") if c.isdigit())
    return int(limpo) if limpo else None


def _opcoes(itens: dict[str, str]) -> list[ft.DropdownOption]:
    return [ft.DropdownOption(key=chave, text=texto) for chave, texto in itens.items()]


def largura_toda(campo: ft.Control) -> ft.Row:
    """Faz o campo ocupar a largura do painel.

    No Flet, o Dropdown só estica com ``expand`` dentro de uma Row (numa Column,
    ``expand`` estica para baixo).
    """
    campo.expand = True
    return ft.Row([campo])


def resumo_projeto(projeto: Estrutura) -> str:
    """ "2000 × 2100 mm · Porta 2 folhas + bandeira"."""
    nomes = {chave: nome for chave, nome, _ in PALETA}
    pecas = [nomes.get(m.tipo, m.tipo) for m in projeto.modulos]
    if projeto.bandeira:
        pecas.append("bandeira")
    texto = f"{projeto.largura} × {projeto.altura} mm"
    return texto + (" · " + " + ".join(pecas) if pecas else " · vazio")


# ---------------------------------------------------------------------------
# Miniaturas das peças (paleta e arrasto)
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


# ---------------------------------------------------------------------------
# Aba: lista de projetos
# ---------------------------------------------------------------------------


class TelaProjetos:
    titulo = "Projetos"

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.busca = ft.TextField(
            hint_text="Buscar por nome ou cliente",
            prefix_icon=ft.Icons.SEARCH,
            on_change=lambda e: self._preencher(),
            dense=True,
        )
        self.lista = ft.Column(spacing=8)

    def botao_flutuante(self) -> ft.FloatingActionButton:
        return ft.FloatingActionButton(
            icon=ft.Icons.ADD,
            content="Novo",
            tooltip="Novo projeto",
            on_click=lambda e: self.novo(),
        )

    def construir(self) -> ft.Control:
        self._preencher()
        return ft.ListView(
            [
                texto_ajuda(
                    "Monte portas, janelas, Light Holder e bandeira arrastando as peças para o "
                    "vão. O aplicativo conta os parafusos, confere se a estrutura aguenta e "
                    "gera a prancha em PDF. Melhor no computador (tela grande)."
                ),
                self.busca,
                self.lista,
                ft.Container(height=80),
            ],
            padding=ft.Padding.all(16),
            spacing=12,
            expand=True,
        )

    def novo(self) -> None:
        quantidade = len(self.app.dados.listar_projetos())
        projeto = Estrutura(nome=f"Projeto {quantidade + 1}")
        self.app.dados.salvar_projeto(projeto)
        self.app.abrir_projeto(projeto)

    def _preencher(self) -> None:
        termo = (self.busca.value or "").strip().lower()
        projetos = self.app.dados.listar_projetos()
        if termo:
            projetos = [
                p for p in projetos if termo in p.nome.lower() or termo in p.cliente.lower()
            ]
        if not projetos:
            mensagem = (
                "Nenhum projeto encontrado."
                if termo
                else "Nenhum projeto ainda.\nToque em “Novo” para montar o primeiro."
            )
            self.lista.controls = [
                ft.Container(
                    ft.Column(
                        [
                            ft.Icon(ft.Icons.ARCHITECTURE, size=48, color=ft.Colors.OUTLINE),
                            ft.Text(mensagem, text_align=ft.TextAlign.CENTER),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding.all(32),
                    alignment=ft.Alignment.CENTER,
                )
            ]
            return
        self.lista.controls = [self._cartao(p) for p in projetos]

    def _cartao(self, projeto: Estrutura) -> ft.Control:
        try:
            alterado = datetime.fromisoformat(projeto.alterado_em).strftime("%d/%m/%Y")
        except ValueError:
            alterado = ""
        cliente = f"{projeto.cliente} · " if projeto.cliente else ""
        return ft.Card(
            content=ft.ListTile(
                leading=miniatura(projeto.modulos[0].tipo if projeto.modulos else "fixo", 40, 32),
                title=ft.Text(projeto.nome, weight=ft.FontWeight.W_600),
                subtitle=ft.Text(f"{cliente}{resumo_projeto(projeto)}\n{alterado}", size=12),
                is_three_line=True,
                trailing=ft.PopupMenuButton(
                    items=[
                        ft.PopupMenuItem(
                            content="Abrir",
                            icon=ft.Icons.EDIT,
                            on_click=lambda e, p=projeto: self.app.abrir_projeto(p),
                        ),
                        ft.PopupMenuItem(
                            content="Duplicar",
                            icon=ft.Icons.COPY,
                            on_click=lambda e, p=projeto: self._duplicar(p),
                        ),
                        ft.PopupMenuItem(
                            content="Excluir",
                            icon=ft.Icons.DELETE_OUTLINE,
                            on_click=lambda e, p=projeto: self._confirmar_exclusao(p),
                        ),
                    ]
                ),
                on_click=lambda e, p=projeto: self.app.abrir_projeto(p),
            )
        )

    def _duplicar(self, projeto: Estrutura) -> None:
        self.app.dados.salvar_projeto(projeto.copiar())
        self._preencher()
        self.app.avisar("Projeto duplicado.")

    def _confirmar_exclusao(self, projeto: Estrutura) -> None:
        def excluir(e) -> None:
            self.app.page.pop_dialog()
            self.app.dados.excluir_projeto(projeto.id)
            self._preencher()
            self.app.avisar("Projeto excluído.")

        self.app.page.show_dialog(
            ft.AlertDialog(
                title="Excluir projeto?",
                content=ft.Text(f"“{projeto.nome}” será apagado. Isso não pode ser desfeito."),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda e: self.app.page.pop_dialog()),
                    ft.TextButton(
                        "Excluir", on_click=excluir, style=ft.ButtonStyle(color=COR_ERRO)
                    ),
                ],
            )
        )


# ---------------------------------------------------------------------------
# Editor: arrastar e montar
# ---------------------------------------------------------------------------


class EditorProjeto:
    LARGURA_PALETA = 230
    LARGURA_PAINEL = 380
    LARGURA_MINIMA_LADO_A_LADO = 1100

    def __init__(self, app: AppGoiano, projeto: Estrutura) -> None:
        self.app = app
        self.page = app.page
        self.e = projeto
        self.selecionado: int | None = None  # índice do módulo; -1 = bandeira
        self.resultado: ResultadoEstrutura | None = None
        self.erro = ""
        self.larguras: list[int] = []
        self.historico: list[dict[str, Any]] = []
        self.indicadores: dict[int, dict[str, ft.Container]] = {}
        self._indicador_ativo: tuple[int, str] | None = None
        self._antigo_ao_redimensionar = None
        self._largo = self._tela_larga()

        self.titulo = ft.Text(self.e.nome)
        self.botao_desfazer = ft.IconButton(
            ft.Icons.UNDO, tooltip="Desfazer", on_click=self._desfazer, disabled=True
        )
        self.situacao = ft.Container()
        self.area_desenho = ft.Container(alignment=ft.Alignment.CENTER)
        self.secao_peca = ft.Column(spacing=10)
        self.secao_resultado = ft.Column(spacing=8)
        self.corpo = ft.Container(expand=True)
        self._criar_campos()
        self._calcular()
        self._preencher_peca()

    # ---- abrir e fechar ------------------------------------------------------------
    def view(self) -> ft.View:
        self._montar_corpo()
        return ft.View(
            route=f"/projeto/{self.e.id}",
            appbar=ft.AppBar(
                title=self.titulo,
                actions=[
                    self.botao_desfazer,
                    ft.Container(
                        ft.FilledButton(
                            "Prancha (PDF)",
                            icon=ft.Icons.PICTURE_AS_PDF,
                            on_click=self._gerar_pdf,
                            tooltip="Gerar a prancha com o desenho, as medidas e os parafusos",
                        ),
                        padding=ft.Padding.only(right=12),
                    ),
                ],
            ),
            padding=0,
            controls=[self.corpo],
        )

    def depois_de_abrir(self) -> None:
        self._antigo_ao_redimensionar = self.page.on_resize
        self.page.on_resize = self._ao_redimensionar
        if self._no_computador():
            self.page.window.maximized = True
            self.page.update()

    def ao_fechar(self) -> None:
        self.page.on_resize = self._antigo_ao_redimensionar
        self.app.dados.salvar_projeto(self.e)
        if self._no_computador():
            self.page.window.maximized = False

    def _no_computador(self) -> bool:
        return not self.page.web and self.page.platform.is_desktop()

    def _tela_larga(self) -> bool:
        return (self.page.width or 1280) >= self.LARGURA_MINIMA_LADO_A_LADO

    def _ao_redimensionar(self, e) -> None:
        largo = self._tela_larga()
        if largo != self._largo:
            self._largo = largo
            self._montar_corpo()
        else:
            self._redesenhar()
        self.page.update()

    # ---- montagem da tela ------------------------------------------------------------
    def _montar_corpo(self) -> None:
        paleta = self._paleta()
        barra = self._barra_do_vao()
        self._redesenhar()
        painel = [
            self._cartao(self.secao_peca),
            self._cartao(self.secao_resultado),
            self._cartao(self.secao_vao, titulo="Vão, vidro e paredes"),
            self._cartao(self.secao_aluminio, titulo="Alumínio"),
            self._cartao(self.secao_projeto, titulo="Projeto"),
        ]
        if self._largo:
            self.corpo.content = ft.Row(
                [
                    ft.Container(paleta, width=self.LARGURA_PALETA, padding=ft.Padding.all(12)),
                    ft.VerticalDivider(width=1),
                    ft.Column(
                        [barra, self.area_desenho],
                        expand=True,
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    ft.VerticalDivider(width=1),
                    ft.Container(
                        ft.ListView(painel, spacing=10, padding=ft.Padding.all(12)),
                        width=self.LARGURA_PAINEL,
                    ),
                ],
                expand=True,
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        else:
            self.corpo.content = ft.ListView(
                [paleta, barra, self.area_desenho, *painel, ft.Container(height=40)],
                spacing=10,
                padding=ft.Padding.all(12),
            )

    @staticmethod
    def _cartao(conteudo: ft.Control, titulo: str | None = None) -> ft.Control:
        controles = [titulo_secao(titulo), conteudo] if titulo else [conteudo]
        return ft.Card(
            content=ft.Container(
                ft.Column(
                    controles, spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH
                ),
                padding=ft.Padding.all(14),
            )
        )

    def _paleta(self) -> ft.Control:
        pecas = [self._peca_da_paleta(chave, nome, descricao) for chave, nome, descricao in PALETA]
        if not self._largo:
            return ft.Column(
                [
                    texto_ajuda("Arraste uma peça para o desenho, ou toque para pôr no fim."),
                    ft.Row(pecas, scroll=ft.ScrollMode.AUTO, spacing=8),
                ],
                spacing=6,
            )
        return ft.Column(
            [
                titulo_secao("Peças"),
                texto_ajuda("Arraste para o vão, ou clique para pôr no fim."),
                *pecas,
                texto_ajuda(
                    "Porta 4 folhas que correm todas: use o Light Holder com 4 folhas.",
                    italic=True,
                ),
            ],
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
        )

    def _peca_da_paleta(self, chave: str, nome: str, descricao: str) -> ft.Control:
        largo = self._largo
        cartao = ft.Container(
            ft.Row(
                [
                    miniatura(chave, 50, 38),
                    ft.Column(
                        [
                            ft.Text(nome, size=13, weight=ft.FontWeight.W_600),
                            ft.Text(descricao, size=11, color=COR_SECUNDARIA),
                        ],
                        spacing=0,
                        tight=True,
                        expand=largo,
                    ),
                ],
                spacing=8,
                tight=not largo,
            ),
            padding=ft.Padding.all(8),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(10),
            bgcolor=ft.Colors.SURFACE,
            ink=True,
            tooltip=f"Arraste para o vão ou clique: {nome}",
            on_click=lambda e, c=chave: self._clicar_peca(c),
            width=None if largo else 190,
        )
        return ft.Draggable(
            group=GRUPO_BANDEIRA if chave == "bandeira" else GRUPO_MODULO,
            content=cartao,
            content_feedback=ft.Container(miniatura(chave, 80, 60), opacity=0.85),
            data=chave,
            affinity=ft.Axis.HORIZONTAL if largo else ft.Axis.VERTICAL,
        )

    def _barra_do_vao(self) -> ft.Control:
        medidas = [self.campo_largura, ft.Text("×"), self.campo_altura]
        if not self._largo:  # celular: em duas linhas, sem espaço que estica
            return ft.Column(
                [
                    ft.Row(medidas, spacing=8),
                    ft.Row([self.campo_espessura, self.situacao], spacing=12),
                ],
                spacing=10,
            )
        return ft.Container(
            ft.Row(
                [*medidas, self.campo_espessura, ft.Container(expand=True), self.situacao],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.only(left=12, right=12, top=10),
        )

    # ---- campos (criados uma vez, para não perder o foco) ---------------------------
    def _criar_campos(self) -> None:
        e = self.e
        self.campo_largura = self._campo_mm(
            "Largura do vão", e.largura, lambda v: self._mudar_vao(largura=v), largura=150
        )
        self.campo_altura = self._campo_mm(
            "Altura do vão", e.altura, lambda v: self._mudar_vao(altura=v), largura=150
        )
        self.campo_espessura = ft.Dropdown(
            label="Vidro",
            value=str(e.espessura),
            options=[ft.DropdownOption(key=str(x), text=f"{x} mm") for x in ESPESSURAS],
            on_select=lambda ev: self._mudar(
                lambda: setattr(self.e, "espessura", int(ev.control.value))
            ),
            width=130,
            dense=True,
        )
        substratos = {s.chave: s.nome for s in SUBSTRATOS.values()}
        self.campo_cima = ft.Dropdown(
            label="Em cima, os parafusos entram em",
            value=e.fixacao_cima,
            options=_opcoes(substratos),
            on_select=lambda ev: self._mudar(
                lambda: setattr(self.e, "fixacao_cima", ev.control.value)
            ),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        self.campo_lateral = ft.Dropdown(
            label="Nas laterais, os parafusos entram em",
            value=e.fixacao_lateral,
            options=_opcoes({k: v for k, v in substratos.items() if k != "forro"}),
            on_select=lambda ev: self._mudar(
                lambda: setattr(self.e, "fixacao_lateral", ev.control.value)
            ),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        self.campo_perfil = ft.Dropdown(
            label="Perfil do trilho no vão livre",
            value=e.perfil_trilho,
            options=_opcoes({p.chave: p.nome for p in PERFIS_TRILHO.values()}),
            on_select=lambda ev: self._mudar(
                lambda: setattr(self.e, "perfil_trilho", ev.control.value)
            ),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        self.campo_cor_vidro = self._campo_texto("Cor do vidro", e.cor_vidro, "cor_vidro")
        self.campo_cor_perfis = self._campo_texto("Cor dos perfis", e.cor_perfis, "cor_perfis")
        self.campos_parametros: dict[str, ft.TextField] = {}
        padroes = Parametros()
        for chave, (rotulo, unidade) in ROTULOS_PARAMETROS.items():
            valor = self.e.parametros.get(chave, getattr(padroes, chave))
            campo = campo_decimal(rotulo, numero(valor, 2).rstrip("0").rstrip(","), sufixo=unidade)
            campo.on_blur = campo.on_submit = lambda ev, c=chave: self._mudar_parametro(c)
            self.campos_parametros[chave] = campo
        self.parametros_visiveis = ft.Column(
            [
                texto_ajuda(
                    "Valores de referência. Mude só se souber o valor do fabricante "
                    "(bucha, kit, perfil)."
                ),
                *self.campos_parametros.values(),
                ft.TextButton(
                    "Voltar aos padrões", icon=ft.Icons.RESTART_ALT, on_click=self._padroes
                ),
            ],
            spacing=10,
            visible=False,
        )
        self.secao_vao = ft.Column(
            [
                largura_toda(self.campo_cima),
                largura_toda(self.campo_lateral),
                ft.Row([self.campo_cor_vidro, self.campo_cor_perfis], spacing=10),
                largura_toda(self.campo_perfil),
                ft.TextButton(
                    "Parâmetros do cálculo",
                    icon=ft.Icons.TUNE,
                    on_click=self._mostrar_parametros,
                ),
                self.parametros_visiveis,
            ],
            spacing=10,
        )
        self.campo_corte = ft.Dropdown(
            label="Alumínio na prancha",
            value=e.corte_aluminio,
            options=_opcoes(
                {
                    "medidas": "Lista de medidas (kit ou já cortado)",
                    "barras": "Otimizar o corte em barras",
                }
            ),
            on_select=lambda ev: self._mudar_projeto(corte_aluminio=ev.control.value),
            dense=True,
            text_size=14,
        )
        self.campo_barra = self._campo_mm(
            "Barra de",
            e.barra_mm,
            lambda v: self._mudar_projeto(barra_mm=v or 6000),
            dica="6000",
        )
        self.campo_serra = self._campo_mm(
            "Corte da serra",
            e.serra_mm,
            lambda v: self._mudar_projeto(serra_mm=4 if v is None else v),
            dica="4",
        )
        self.campo_barra.expand = self.campo_serra.expand = True
        self.linha_barra = ft.Row(
            [self.campo_barra, self.campo_serra],
            spacing=10,
            visible=e.corte_aluminio == "barras",
        )
        self.secao_aluminio = ft.Column(
            [
                largura_toda(self.campo_corte),
                self.linha_barra,
                texto_ajuda(
                    "Lista de medidas: cada perfil com o tamanho certo (para comprar em kit "
                    "ou cortado). Otimizar: diz quantas barras comprar e como cortar cada uma "
                    "para sobrar menos."
                ),
            ],
            spacing=10,
        )
        self.campo_nome = self._campo_texto("Nome do projeto", e.nome, "nome")
        self.campo_cliente = self._campo_texto("Cliente", e.cliente, "cliente")
        self.campo_local = self._campo_texto("Local (obra, cômodo)", e.local, "local")
        self.campo_observacoes = self._campo_texto(
            "Observações (saem na prancha)", e.observacoes, "observacoes", linhas=3
        )
        self.secao_projeto = ft.Column(
            [self.campo_nome, self.campo_cliente, self.campo_local, self.campo_observacoes],
            spacing=10,
        )

    def _campo_mm(
        self,
        rotulo: str,
        valor: int | None,
        ao_mudar: Callable[[int | None], None],
        *,
        largura: float | None = None,
        dica: str | None = None,
        ajuda: str | None = None,
    ) -> ft.TextField:
        campo = campo_inteiro(
            rotulo, "" if valor is None else str(valor), sufixo="mm", width=largura, ajuda=ajuda
        )
        campo.hint_text = dica

        def aplicar(ev) -> None:
            ao_mudar(_inteiro(campo.value))

        campo.on_blur = aplicar
        campo.on_submit = aplicar
        return campo

    def _campo_texto(self, rotulo: str, valor: str, atributo: str, linhas: int = 1):
        def mudou(ev) -> None:
            setattr(self.e, atributo, ev.control.value or "")
            if atributo == "nome":
                self.titulo.value = self.e.nome or "Projeto"
            self.app.dados.salvar_projeto(self.e)

        return ft.TextField(
            label=rotulo,
            value=valor,
            on_change=mudou,
            dense=True,
            expand=atributo.startswith("cor"),
            multiline=linhas > 1,
            min_lines=linhas,
            max_lines=max(linhas, 1) + 2 if linhas > 1 else 1,
        )

    def _atualizar_campos(self) -> None:
        """Depois de desfazer: os campos mostram o projeto de novo."""
        e = self.e
        self.campo_largura.value = str(e.largura)
        self.campo_altura.value = str(e.altura)
        self.campo_espessura.value = str(e.espessura)
        self.campo_cima.value = e.fixacao_cima
        self.campo_lateral.value = e.fixacao_lateral
        self.campo_perfil.value = e.perfil_trilho
        self.campo_cor_vidro.value = e.cor_vidro
        self.campo_cor_perfis.value = e.cor_perfis
        self.campo_nome.value = e.nome
        self.campo_cliente.value = e.cliente
        self.campo_local.value = e.local
        self.campo_observacoes.value = e.observacoes
        self.campo_corte.value = e.corte_aluminio
        self.campo_barra.value = str(e.barra_mm)
        self.campo_serra.value = str(e.serra_mm)
        self.titulo.value = e.nome
        padroes = Parametros()
        for chave, campo in self.campos_parametros.items():
            valor = e.parametros.get(chave, getattr(padroes, chave))
            campo.value = numero(valor, 2).rstrip("0").rstrip(",")

    # ---- mudanças -----------------------------------------------------------------
    def _mudar(self, acao: Callable[[], None], selecionar: int | None | str = "manter") -> None:
        """Guarda para desfazer, aplica, recalcula, redesenha e salva."""
        self.historico.append(self.e.para_dict())
        del self.historico[:-60]
        acao()
        if selecionar != "manter":
            self.selecionado = selecionar  # type: ignore[assignment]
        self._depois_de_mudar()

    def _depois_de_mudar(self, peca: bool = True) -> None:
        self.botao_desfazer.disabled = not self.historico
        self.linha_barra.visible = self.e.corte_aluminio == "barras"
        self._calcular()
        if peca:
            self._preencher_peca()
        self._redesenhar()
        self.app.dados.salvar_projeto(self.e)

    def _desfazer(self, e=None) -> None:
        if not self.historico:
            return
        self.e = Estrutura.de_dict(self.historico.pop())
        if self.selecionado is not None and self.selecionado >= len(self.e.modulos):
            self.selecionado = None
        if self.selecionado == -1 and not self.e.bandeira:
            self.selecionado = None
        self._atualizar_campos()
        self._depois_de_mudar()

    def _mudar_vao(self, largura: int | None = None, altura: int | None = None) -> None:
        if largura is not None and largura != self.e.largura:
            self._mudar(lambda: setattr(self.e, "largura", largura))
        elif altura is not None and altura != self.e.altura:
            self._mudar(lambda: setattr(self.e, "altura", altura))

    def _mudar_parametro(self, chave: str) -> None:
        campo = self.campos_parametros[chave]
        padrao = getattr(Parametros(), chave)
        try:
            valor = float(ler_numero(campo.value or ""))
        except ValueError:
            valor = None
        atual = self.e.parametros.get(chave, padrao)
        if valor is None or valor <= 0:
            campo.value = numero(atual, 2).rstrip("0").rstrip(",")
            return
        if valor == atual:
            return

        def aplicar() -> None:
            if valor == padrao:
                self.e.parametros.pop(chave, None)
            else:
                self.e.parametros[chave] = valor

        self._mudar(aplicar)

    def _padroes(self, e=None) -> None:
        self._mudar(self.e.parametros.clear)
        self._atualizar_campos()

    def _mostrar_parametros(self, e=None) -> None:
        self.parametros_visiveis.visible = not self.parametros_visiveis.visible

    # módulos
    def _clicar_peca(self, chave: str) -> None:
        if chave == "bandeira":
            self._adicionar_bandeira()
        else:
            self._inserir(chave, len(self.e.modulos))

    def _inserir(self, chave: Any, posicao: int) -> None:
        if not isinstance(chave, str):
            return
        if chave.startswith("mover:"):
            self._mover(int(chave.split(":")[1]), posicao)
            return
        if chave == "bandeira":
            self._adicionar_bandeira()
            return
        if chave not in TIPOS_MODULO:
            return
        self._mudar(lambda: self.e.modulos.insert(posicao, Modulo(chave)), posicao)

    def _mover(self, origem: int, destino: int) -> None:
        if destino in (origem, origem + 1) or not 0 <= origem < len(self.e.modulos):
            self.selecionado = origem
            self._preencher_peca()
            self._redesenhar()
            return
        final = destino - 1 if destino > origem else destino

        def aplicar() -> None:
            modulo = self.e.modulos.pop(origem)
            self.e.modulos.insert(final, modulo)

        self._mudar(aplicar, final)

    def _remover(self, indice: int) -> None:
        self._mudar(lambda: self.e.modulos.pop(indice), None)

    def _adicionar_bandeira(self) -> None:
        if self.e.bandeira:
            self.selecionado = -1
            self._preencher_peca()
            self._redesenhar()
            return
        altura = max(150, min(500, self.e.altura // 5))
        self._mudar(lambda: setattr(self.e, "bandeira", Bandeira(altura=altura)), -1)

    def _remover_bandeira(self, e=None) -> None:
        self._mudar(lambda: setattr(self.e, "bandeira", None), None)

    def _selecionar(self, indice: int | None) -> None:
        self.selecionado = None if self.selecionado == indice else indice
        self._preencher_peca()
        self._redesenhar()

    def _mudar_modulo(self, indice: int, **valores: Any) -> None:
        modulo = self.e.modulos[indice]
        if all(getattr(modulo, chave) == valor for chave, valor in valores.items()):
            return

        def aplicar() -> None:
            for chave, valor in valores.items():
                setattr(modulo, chave, valor)

        self._mudar(aplicar)

    def _mudar_projeto(self, **valores: Any) -> None:
        if all(getattr(self.e, chave) == valor for chave, valor in valores.items()):
            return
        self._mudar(lambda: [setattr(self.e, k, v) for k, v in valores.items()])

    def _mudar_bandeira(self, **valores: Any) -> None:
        bandeira = self.e.bandeira
        if not bandeira or all(getattr(bandeira, k) == v for k, v in valores.items()):
            return
        self._mudar(lambda: [setattr(bandeira, k, v) for k, v in valores.items()])

    # ---- cálculo -------------------------------------------------------------------
    def _calcular(self) -> None:
        self.larguras, _ = distribuir_larguras(self.e.largura, self.e.modulos)
        try:
            self.resultado = calcular_estrutura(
                self.e,
                self.app.regras.ajustes_modelos,
                composicoes=self.app.regras.composicoes,
                tabela=self.app.tabela,
            )
            self.erro = ""
        except ErroDeCalculo as erro:
            self.resultado, self.erro = None, str(erro)
        self._preencher_resultado()

    # ---- painel: peça escolhida -------------------------------------------------------
    def _preencher_peca(self) -> None:
        indice = self.selecionado
        if indice == -1 and self.e.bandeira:
            self.secao_peca.controls = self._campos_bandeira()
        elif indice is not None and 0 <= indice < len(self.e.modulos):
            self.secao_peca.controls = self._campos_modulo(indice)
        else:
            self.selecionado = None
            self.secao_peca.controls = [
                titulo_secao("Peça escolhida"),
                texto_ajuda(
                    "Clique numa peça do desenho para mudar a largura, o lado, as folhas e "
                    "onde o trilho fica preso. Arraste uma peça do desenho para mudar de lugar."
                ),
            ]

    def _campos_modulo(self, indice: int) -> list[ft.Control]:
        modulo = self.e.modulos[indice]
        tipo = modulo.tipo_modulo
        automatica = self.larguras[indice] if indice < len(self.larguras) else 0
        controles: list[ft.Control] = [
            ft.Row(
                [
                    ft.Text(
                        f"Peça {indice + 1}: {tipo.nome}",
                        size=16,
                        weight=ft.FontWeight.BOLD,
                        expand=True,
                    ),
                    ft.IconButton(
                        ft.Icons.ARROW_BACK,
                        tooltip="Passar para a esquerda",
                        disabled=indice == 0,
                        on_click=lambda e: self._mover(indice, indice - 1),
                    ),
                    ft.IconButton(
                        ft.Icons.ARROW_FORWARD,
                        tooltip="Passar para a direita",
                        disabled=indice == len(self.e.modulos) - 1,
                        on_click=lambda e: self._mover(indice, indice + 2),
                    ),
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        tooltip="Tirar esta peça",
                        icon_color=COR_ERRO,
                        on_click=lambda e: self._remover(indice),
                    ),
                ],
                spacing=0,
            ),
            texto_ajuda(tipo.descricao),
            largura_toda(
                ft.Dropdown(
                    label="Tipo",
                    value=modulo.tipo,
                    options=_opcoes({k: t.nome for k, t in TIPOS_MODULO.items()}),
                    on_select=lambda ev: self._mudar_modulo(
                        indice, tipo=ev.control.value, folhas=0
                    ),
                    dense=True,
                )
            ),
            self._campo_mm(
                "Largura",
                modulo.largura,
                lambda v: self._mudar_modulo(indice, largura=v or None),
                dica=f"automática: {automatica}",
                ajuda=(
                    f"Agora: {automatica} mm. Deixe vazio para dividir sozinho o que sobra do vão."
                    if modulo.largura is None
                    else "Apague para voltar a dividir sozinho o que sobra do vão."
                ),
            ),
        ]
        if tipo.folhas_max > tipo.folhas_min:
            rotulo = "Vidros lado a lado" if tipo.chave == "fixo" else "Folhas"
            controles.append(
                largura_toda(
                    ft.Dropdown(
                        label=rotulo,
                        value=str(modulo.numero_de_folhas()),
                        options=[
                            ft.DropdownOption(key=str(n), text=str(n))
                            for n in range(tipo.folhas_min, tipo.folhas_max + 1)
                        ],
                        on_select=lambda ev: self._mudar_modulo(
                            indice, folhas=int(ev.control.value)
                        ),
                        dense=True,
                    )
                )
            )
        if tipo.chave in ("correr_2f", "janela_2f", "pivotante"):
            rotulo = "Lado do pivô" if tipo.chave == "pivotante" else "Folha que corre fica na"
            controles.append(
                largura_toda(
                    ft.Dropdown(
                        label=rotulo,
                        value=modulo.lado,
                        options=_opcoes(NOMES_LADO),
                        on_select=lambda ev: self._mudar_modulo(indice, lado=ev.control.value),
                        dense=True,
                    )
                )
            )
        if tipo.chave == "light_holder":
            controles.append(
                largura_toda(
                    ft.Dropdown(
                        label="As folhas juntam na",
                        value=modulo.abertura,
                        options=_opcoes(NOMES_ABERTURA),
                        on_select=lambda ev: self._mudar_modulo(indice, abertura=ev.control.value),
                        dense=True,
                    )
                )
            )
        if "transpasse" in tipo.valores_parametros():
            chave = tipo.catalogo or tipo.chave
            padrao = tipo.valores_parametros(self.app.regras.ajustes_modelos.get(chave))[
                "transpasse"
            ]
            controles.append(
                self._campo_mm(
                    "Transpasse entre as folhas",
                    modulo.transpasse,
                    lambda v: self._mudar_modulo(indice, transpasse=v),
                    dica=f"padrão: {padrao}",
                    ajuda=(
                        f"Quanto uma folha passa por cima da outra. Vazio = padrão ({padrao} mm, "
                        "muda em Ajustes > Modelos)."
                    ),
                )
            )
        if tipo.correr:
            apoios = dict(NOMES_APOIO)
            if not self.e.bandeira:
                apoios.pop("bandeira")
            controles.append(
                largura_toda(
                    ft.Dropdown(
                        label="Trilho de cima",
                        value=modulo.apoio if modulo.apoio in apoios else "auto",
                        options=_opcoes(apoios),
                        on_select=lambda ev: self._mudar_modulo(indice, apoio=ev.control.value),
                        dense=True,
                    )
                )
            )
            controles.append(
                texto_ajuda(
                    "Automático: no vidro da bandeira se houver bandeira; senão, no teto. "
                    "Vão livre: o trilho fica só preso nas paredes das pontas."
                )
            )
        if self.resultado:
            for verificacao in self.resultado.verificacoes_do_modulo(indice):
                controles.append(self._linha_verificacao(verificacao))
        return controles

    def _campos_bandeira(self) -> list[ft.Control]:
        bandeira = self.e.bandeira
        divisoes = {"0": "Um vidro em cima de cada peça"}
        divisoes.update({str(n): f"{n} vidro{'s' if n > 1 else ''} iguais" for n in range(1, 7)})
        return [
            ft.Row(
                [
                    ft.Text("Bandeira", size=16, weight=ft.FontWeight.BOLD, expand=True),
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        tooltip="Tirar a bandeira",
                        icon_color=COR_ERRO,
                        on_click=self._remover_bandeira,
                    ),
                ]
            ),
            texto_ajuda(
                "Vidro fixo em cima das portas. O trilho das portas de correr pode ficar "
                "preso nele (parafusos passantes) e o peso vai para as paredes."
            ),
            self._campo_mm(
                "Altura da bandeira",
                bandeira.altura,
                lambda v: self._mudar_bandeira(altura=v) if v else None,
            ),
            largura_toda(
                ft.Dropdown(
                    label="Vidros da bandeira",
                    value=str(bandeira.divisoes),
                    options=_opcoes(divisoes),
                    on_select=lambda ev: self._mudar_bandeira(divisoes=int(ev.control.value)),
                    dense=True,
                )
            ),
        ]

    # ---- painel: resultado -----------------------------------------------------------
    def _preencher_resultado(self) -> None:
        controles: list[ft.Control] = [titulo_secao("Resultado")]
        r = self.resultado
        if r is None:
            controles.append(ft.Text(self.erro, color=COR_ERRO))
            self.secao_resultado.controls = controles
            self.situacao.content = self._selo(NAO_PASSA, "Medida inválida")
            return
        situacao = r.situacao
        quantidade_vidros = sum(p.quantidade for p in r.pecas)
        totais = (
            f"{quantidade_vidros} vidros · {numero(r.area_total_m2, 2)} m² · "
            f"{numero(r.peso_total_kg)} kg · {r.parafusos_total} parafusos"
        )
        if r.paineis:
            self.situacao.content = self._selo(situacao, f"{r.parafusos_total} parafusos")
        else:
            self.situacao.content = ft.Text("Vão vazio", color=COR_SECUNDARIA)
        if r.paineis:
            controles.append(self._selo(situacao, totais, grande=True))
        if r.fixacoes:
            controles.append(ft.Text("Parafusos", weight=ft.FontWeight.W_600))
            for i, fixacao in enumerate(r.fixacoes):
                onde = fixacao.local + (
                    f" (peça {fixacao.modulo + 1})" if fixacao.modulo >= 0 else ""
                )
                quanto = f"{fixacao.quantidade} parafusos"
                if fixacao.quantidade > 1 and fixacao.espacamento:
                    quanto += f" a cada {centimetros(fixacao.espacamento)}"
                controles.append(
                    ft.Row(
                        [
                            ft.Text(
                                f"P{i + 1}", color=PARAFUSO, weight=ft.FontWeight.BOLD, width=28
                            ),
                            ft.Column(
                                [
                                    ft.Text(onde, size=13),
                                    ft.Text(
                                        f"{quanto} · {fixacao.substrato.nome_curto}",
                                        size=12,
                                        color=COR_SECUNDARIA,
                                    ),
                                ],
                                spacing=0,
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    )
                )
        if r.verificacoes:
            controles.append(ft.Text("Verificações", weight=ft.FontWeight.W_600))
            controles.extend(self._linha_verificacao(v) for v in r.verificacoes)
        if r.avisos:
            controles.append(ft.Text("Avisos", weight=ft.FontWeight.W_600))
            cores = {"erro": COR_ERRO, "atencao": "#E65100", "info": COR_SECUNDARIA}
            for aviso in r.avisos:
                controles.append(ft.Text(f"• {aviso.texto}", size=12, color=cores[aviso.nivel]))
        if r.planos_de_corte:
            barras = sum(len(plano.barras) for plano in r.planos_de_corte)
            metros = numero(self.e.barra_mm / 1000, 2).rstrip("0").rstrip(",")
            controles.append(
                ft.Text(
                    f"Alumínio: {barras} barra{'s' if barras != 1 else ''} de {metros} m",
                    weight=ft.FontWeight.W_600,
                )
            )
            for plano in r.planos_de_corte:
                controles.append(
                    ft.Text(
                        f"{plano.nome}: {len(plano.barras)} "
                        f"barra{'s' if len(plano.barras) != 1 else ''} · "
                        f"aproveita {round(plano.aproveitamento * 100)}%",
                        size=12,
                    )
                )
        if r.pecas:
            controles.append(ft.Text("Vidros (medida de corte)", weight=ft.FontWeight.W_600))
            for peca in r.pecas:
                controles.append(
                    ft.Text(
                        f"{peca.codigo} · {peca.nome}: {peca.quantidade}× "
                        f"{peca.largura} × {peca.altura} mm",
                        size=12,
                    )
                )
        self.secao_resultado.controls = controles

    def _selo(self, situacao: str, texto: str, grande: bool = False) -> ft.Control:
        cor = COR_SITUACAO[situacao]
        return ft.Container(
            ft.Row(
                [
                    ft.Icon(ICONE_SITUACAO[situacao], color=ft.Colors.WHITE, size=18),
                    ft.Text(
                        TEXTO_SITUACAO[situacao],
                        color=ft.Colors.WHITE,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.Text(texto, color=ft.Colors.WHITE, size=12, expand=grande),
                ],
                spacing=6,
                tight=not grande,
            ),
            bgcolor=cor,
            border_radius=ft.BorderRadius.all(8),
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        )

    def _linha_verificacao(self, verificacao) -> ft.Control:
        cor = COR_SITUACAO[verificacao.situacao]
        return ft.Container(
            ft.Row(
                [
                    ft.Icon(ICONE_SITUACAO[verificacao.situacao], color=cor, size=20),
                    ft.Column(
                        [
                            ft.Text(verificacao.titulo, size=13, weight=ft.FontWeight.W_600),
                            ft.Text(verificacao.resumo, size=12, color=cor),
                        ],
                        spacing=0,
                        expand=True,
                    ),
                    ft.Icon(ft.Icons.INFO_OUTLINE, size=18, color=COR_SECUNDARIA),
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            on_click=lambda e, v=verificacao: self._mostrar_conta(v),
            ink=True,
            border_radius=ft.BorderRadius.all(6),
            padding=ft.Padding.all(4),
            tooltip="Ver a conta",
        )

    def _mostrar_conta(self, verificacao) -> None:
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(verificacao.titulo, size=16),
                content=ft.Column(
                    [ft.Text(verificacao.resumo, weight=ft.FontWeight.BOLD)]
                    + [ft.Text(f"• {linha}", size=13) for linha in verificacao.linhas],
                    tight=True,
                    spacing=6,
                    width=520,
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[ft.TextButton("Fechar", on_click=lambda e: self.page.pop_dialog())],
            )
        )

    # ---- desenho -------------------------------------------------------------------
    def _tamanho_desenho(self) -> tuple[float, float]:
        largura_tela = self.page.width or 1280
        altura_tela = self.page.height or 800
        if self._largo:
            largura = largura_tela - self.LARGURA_PALETA - self.LARGURA_PAINEL - 40
            altura = altura_tela - 56 - 80 - 16
        else:
            largura = largura_tela - 28
            altura = min(max(340, altura_tela * 0.6), largura * 1.2)
        return max(largura, 280), max(altura, 300)

    def _redesenhar(self) -> None:
        largura_area, altura_area = self._tamanho_desenho()
        e = self.e
        esquerda, direita, cima, baixo = 56, 56, 46, 60
        total = max([e.largura, sum(self.larguras)])
        k = min(
            (largura_area - esquerda - direita) / total, (altura_area - cima - baixo) / e.altura
        )
        largura_px, altura_px = total * k, e.altura * k
        ox = esquerda + (largura_area - esquerda - direita - largura_px) / 2
        oy = cima
        if not self._largo:  # celular: a altura acompanha o desenho, sem espaço vazio embaixo
            altura_area = min(altura_area, cima + altura_px + baixo)

        def px(x: float) -> float:
            return ox + x * k

        def py(y: float) -> float:
            return oy + (e.altura - y) * k

        altura_modulos = e.altura - (e.bandeira.altura if e.bandeira else 0)
        controles: list[ft.Control] = []
        # paredes, teto e piso
        controles += [
            ft.Container(
                left=ox - 10, top=oy - 10, width=10, height=altura_px + 10, bgcolor=PAREDE
            ),
            ft.Container(
                left=ox + largura_px, top=oy - 10, width=10, height=altura_px + 10, bgcolor=PAREDE
            ),
            ft.Container(
                left=ox - 10,
                top=oy - 10,
                width=largura_px + 20,
                height=10,
                bgcolor="#E0E0E0" if e.fixacao_cima == "forro" else PAREDE,
            ),
            ft.Container(
                left=ox - 24, top=py(0), width=largura_px + 48, height=2, bgcolor=ft.Colors.BLACK_87
            ),
            ft.Container(
                left=ox,
                top=oy,
                width=largura_px,
                height=altura_px,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            ),
        ]
        # módulos
        self.indicadores = {}
        situacoes = self._situacao_por_modulo()
        x_mm = 0
        if not e.modulos:
            controles.append(
                self._vao_vazio(ox, py(altura_modulos), largura_px, altura_modulos * k)
            )
        for indice, largura_mm in enumerate(self.larguras):
            controles.append(
                self._regiao_modulo(
                    indice,
                    x_mm,
                    largura_mm,
                    px(x_mm),
                    py(altura_modulos),
                    k,
                    altura_modulos,
                    situacoes.get(indice, OK),
                )
            )
            x_mm += largura_mm
        # bandeira
        if e.bandeira:
            controles.append(self._regiao_bandeira(ox, oy, largura_px, e.bandeira.altura * k, k))
        else:
            controles.append(self._alvo_bandeira(ox, oy - 10 - 30, largura_px))
        # parafusos
        if self.resultado:
            for fixacao in self.resultado.fixacoes:
                for posicao in fixacao.posicoes:
                    if fixacao.vertical:
                        x, y = px(fixacao.x), py(fixacao.y + posicao)
                    else:
                        x, y = px(fixacao.x + posicao), py(fixacao.y)
                    controles.append(
                        ft.TransparentPointer(
                            ft.Container(
                                width=7,
                                height=7,
                                bgcolor=PARAFUSO,
                                border=ft.Border.all(1, ft.Colors.WHITE),
                                border_radius=ft.BorderRadius.all(4),
                            ),
                            left=x - 3.5,
                            top=y - 3.5,
                        )
                    )
        controles += self._cotas(px, py, k, largura_px, altura_px, altura_modulos)
        pilha = ft.Stack(controles, width=largura_area, height=altura_area)
        self.area_desenho.content = ft.DragTarget(
            group=GRUPO_BANDEIRA,
            content=pilha,
            on_accept=lambda ev: self._adicionar_bandeira(),
        )

    def _situacao_por_modulo(self) -> dict[int, str]:
        ordem = {OK: 0, ATENCAO: 1, NAO_PASSA: 2}
        situacoes: dict[int, str] = {}
        if self.resultado:
            for verificacao in self.resultado.verificacoes:
                atual = situacoes.get(verificacao.modulo, OK)
                if ordem[verificacao.situacao] > ordem[atual]:
                    situacoes[verificacao.modulo] = verificacao.situacao
        for indice, largura in enumerate(self.larguras):
            if largura < self.e.modulos[indice].tipo_modulo.largura_minima:
                situacoes[indice] = NAO_PASSA
        return situacoes

    def _vidro(self, painel: Painel, left: float, top: float, k: float) -> ft.Control:
        largura, altura = painel.largura * k, painel.altura * k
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
            if largura > 74:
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
            alignment=ft.Alignment.CENTER,
        )

    def _regiao_modulo(
        self,
        indice: int,
        x_mm: int,
        largura_mm: int,
        left: float,
        top: float,
        k: float,
        altura_modulos: int,
        situacao: str,
    ) -> ft.Control:
        modulo = self.e.modulos[indice]
        largura, altura = max(largura_mm * k, 12), altura_modulos * k
        filhos: list[ft.Control] = []
        if self.resultado:
            paineis = sorted(self.resultado.paineis_do_modulo(indice), key=lambda p: p.frente)
            for painel in paineis:
                filhos.append(
                    self._vidro(
                        painel,
                        (painel.x - x_mm) * k,
                        (altura_modulos - painel.y - painel.altura) * k,
                        k,
                    )
                )
        if largura > 60:
            filhos.append(
                ft.Container(
                    ft.Text(
                        f"{indice + 1}. {modulo.tipo_modulo.nome}",
                        size=11,
                        weight=ft.FontWeight.W_600,
                        color=LINHA,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                    left=4,
                    top=4,
                    right=4,
                    padding=ft.Padding.symmetric(horizontal=4, vertical=1),
                    bgcolor="#E6FFFFFF",
                    border_radius=ft.BorderRadius.all(4),
                )
            )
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
        indicador_esquerda = ft.Container(
            left=0, top=0, width=8, height=altura, bgcolor=SELECAO, visible=False
        )
        indicador_direita = ft.Container(
            right=0, top=0, width=8, height=altura, bgcolor=SELECAO, visible=False
        )
        filhos += [indicador_esquerda, indicador_direita]
        self.indicadores[indice] = {"esquerda": indicador_esquerda, "direita": indicador_direita}

        selecionado = self.selecionado == indice
        caixa = ft.Container(
            ft.Stack(filhos, width=largura, height=altura),
            width=largura,
            height=altura,
            bgcolor=FUNDO_ERRO if situacao == NAO_PASSA and not filhos[:-2] else None,
            border=ft.Border.all(3, SELECAO) if selecionado else None,
        )
        gesto = ft.GestureDetector(
            content=caixa,
            on_tap=lambda e: self._selecionar(indice),
            mouse_cursor=ft.MouseCursor.CLICK,
        )
        arrastavel = ft.Draggable(
            group=GRUPO_MODULO,
            content=gesto,
            content_feedback=ft.Container(miniatura(modulo.tipo, 80, 60), opacity=0.85),
            data=f"mover:{indice}",
        )
        alvo = ft.DragTarget(
            group=GRUPO_MODULO,
            content=arrastavel,
            on_accept=lambda ev: self._soltar(ev, indice, largura),
            on_move=lambda ev: self._passando(ev, indice, largura),
            on_leave=lambda ev: self._esconder_indicador(),
        )
        return ft.Container(alvo, left=left, top=top, width=largura, height=altura)

    def _lado(self, evento, largura: float) -> str:
        posicao = getattr(evento, "local_position", None)
        x = posicao.x if posicao is not None else 0
        return "direita" if x > largura / 2 else "esquerda"

    def _passando(self, evento, indice: int, largura: float) -> None:
        lado = self._lado(evento, largura)
        if self._indicador_ativo == (indice, lado):
            return
        self._esconder_indicador()
        indicador = self.indicadores.get(indice, {}).get(lado)
        if indicador:
            indicador.visible = True
            self._indicador_ativo = (indice, lado)

    def _esconder_indicador(self) -> None:
        if self._indicador_ativo:
            indice, lado = self._indicador_ativo
            indicador = self.indicadores.get(indice, {}).get(lado)
            if indicador:
                indicador.visible = False
        self._indicador_ativo = None

    def _soltar(self, evento, indice: int, largura: float) -> None:
        self._esconder_indicador()
        posicao = indice + 1 if self._lado(evento, largura) == "direita" else indice
        self._inserir(getattr(evento.src, "data", None), posicao)

    def _vao_vazio(self, left: float, top: float, largura: float, altura: float) -> ft.Control:
        conteudo = ft.Container(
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
            width=largura,
            height=altura,
            bgcolor="#F3F9FD",
            alignment=ft.Alignment.CENTER,
        )
        alvo = ft.DragTarget(
            group=GRUPO_MODULO,
            content=conteudo,
            on_accept=lambda ev: self._inserir(getattr(ev.src, "data", None), 0),
        )
        return ft.Container(alvo, left=left, top=top, width=largura, height=altura)

    def _regiao_bandeira(
        self, left: float, top: float, largura: float, altura: float, k: float
    ) -> ft.Control:
        filhos: list[ft.Control] = []
        topo_bandeira = self.e.altura
        if self.resultado:
            for painel in self.resultado.paineis:
                if painel.papel == "bandeira":
                    filhos.append(
                        self._vidro(
                            painel, painel.x * k, (topo_bandeira - painel.y - painel.altura) * k, k
                        )
                    )
        selecionado = self.selecionado == -1
        caixa = ft.Container(
            ft.Stack(filhos, width=largura, height=altura),
            width=largura,
            height=altura,
            border=ft.Border.all(3, SELECAO) if selecionado else None,
            tooltip="Bandeira: clique para mudar a altura",
        )
        return ft.Container(
            ft.GestureDetector(
                content=caixa,
                on_tap=lambda e: self._selecionar(-1),
                mouse_cursor=ft.MouseCursor.CLICK,
            ),
            left=left,
            top=top,
            width=largura,
            height=altura,
        )

    def _alvo_bandeira(self, left: float, top: float, largura: float) -> ft.Control:
        return ft.Container(
            ft.Text("+ Bandeira: arraste para cá ou clique", size=11, color=COR_SECUNDARIA),
            left=left,
            top=top,
            width=largura,
            height=26,
            alignment=ft.Alignment.CENTER,
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(6),
            on_click=lambda e: self._adicionar_bandeira(),
            ink=True,
        )

    def _cotas(self, px, py, k, largura_px, altura_px, altura_modulos) -> list[ft.Control]:
        e = self.e
        preto = ft.Colors.BLACK_54
        controles: list[ft.Control] = []
        base = py(0)
        x0 = px(0)
        # larguras das peças e do vão
        x_mm = 0
        if len(self.larguras) > 1:
            for largura_mm in self.larguras:
                controles.append(
                    ft.Container(
                        ft.Text(str(largura_mm), size=11, color=preto),
                        left=px(x_mm),
                        top=base + 6,
                        width=largura_mm * k,
                        alignment=ft.Alignment.TOP_CENTER,
                    )
                )
                controles.append(
                    ft.Container(
                        left=px(x_mm + largura_mm) - 0.5,
                        top=base + 4,
                        width=1,
                        height=12,
                        bgcolor=preto,
                    )
                )
                x_mm += largura_mm
        controles += [
            ft.Container(left=x0, top=base + 32, width=largura_px, height=1, bgcolor=preto),
            ft.Container(left=x0, top=base + 26, width=1, height=12, bgcolor=preto),
            ft.Container(
                left=x0 + largura_px - 1, top=base + 26, width=1, height=12, bgcolor=preto
            ),
            ft.Container(
                ft.Text(f"{e.largura} mm", size=12, weight=ft.FontWeight.W_600),
                left=x0,
                top=base + 35,
                width=largura_px,
                alignment=ft.Alignment.TOP_CENTER,
            ),
        ]
        # altura do vão (esquerda) e da bandeira (direita)
        topo = py(e.altura)
        controles += [
            ft.Container(left=x0 - 34, top=topo, width=1, height=altura_px, bgcolor=preto),
            ft.Container(
                ft.RotatedBox(
                    content=ft.Text(f"{e.altura} mm", size=12, weight=ft.FontWeight.W_600),
                    quarter_turns=3,
                ),
                left=x0 - 58,
                top=topo,
                width=24,
                height=altura_px,
                alignment=ft.Alignment.CENTER,
            ),
        ]
        if e.bandeira:
            direita = px(max(e.largura, sum(self.larguras))) + 26
            meio_bandeira = py(e.altura - e.bandeira.altura / 2)
            meio_modulos = py(altura_modulos / 2)
            cotas = ((str(e.bandeira.altura), meio_bandeira), (str(altura_modulos), meio_modulos))
            for texto, y in cotas:
                controles.append(
                    ft.Container(
                        ft.RotatedBox(
                            content=ft.Text(texto, size=11, color=preto), quarter_turns=3
                        ),
                        left=direita - 6,
                        top=y - 30,
                        width=24,
                        height=60,
                        alignment=ft.Alignment.CENTER,
                    )
                )
        return controles

    # ---- prancha ---------------------------------------------------------------
    async def _gerar_pdf(self, e=None) -> None:
        if self.resultado is None:
            self.app.avisar(self.erro or "Arrume as medidas antes de gerar a prancha.", erro=True)
            return
        if not self.resultado.paineis:
            self.app.avisar("O vão está vazio: arraste uma peça antes.", erro=True)
            return
        dados = gerar_prancha(self.resultado, self.app.empresa)
        nome = nome_arquivo_prancha(self.e.nome)
        page = self.page
        try:
            if page.web:
                await self.app.servico_arquivos.save_file(file_name=nome, src_bytes=dados)
                return
            if page.platform.is_mobile():
                await self.app.servico_compartilhar.share_files(
                    [ft.ShareFile.from_bytes(dados, mime_type="application/pdf", name=nome)],
                    title=nome,
                )
                return
        except Exception as erro:  # noqa: BLE001
            self.app.avisar(f"Não deu para salvar a prancha: {erro}", erro=True)
            return
        caminho = self.app.dados.pasta_pranchas() / nome
        try:
            caminho.write_bytes(dados)
        except OSError as erro:
            self.app.avisar(f"Não deu para salvar a prancha: {erro}", erro=True)
            return
        abrir_arquivo(caminho)
        page.show_dialog(
            ft.SnackBar(
                ft.Text(f"Prancha salva em {caminho}"),
                action="Abrir pasta",
                on_action=lambda ev: abrir_arquivo(caminho.parent),
                duration=8000,
            )
        )


def abrir_arquivo(caminho) -> None:
    """Abre o arquivo ou a pasta no programa padrão do computador."""
    try:
        if sys.platform == "win32":
            os.startfile(caminho)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(caminho)])  # noqa: S603, S607
        else:
            subprocess.Popen(["xdg-open", str(caminho)])  # noqa: S603, S607
    except OSError:
        pass
