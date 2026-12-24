"""Aba Projetos: montar estruturas de vidro arrastando peças para o vão.

A aba lista os projetos salvos. Um projeto tem uma ou mais estruturas (a sala,
a cozinha...), escolhidas nas abas em cima do desenho. O editor abre por cima
(no computador, com a janela maximizada):

* à esquerda, as peças (Light Holder, portas, janelas, vidro fixo, bandeira):
  arraste para o vão, ou clique para pôr no fim; e os alumínios: arraste até a
  beirada de uma peça ou da bandeira (em cima, embaixo ou dos lados);
* no meio, o desenho do vão com os vidros, os parafusos (pontos vermelhos), os
  alumínios arrastados (roxo, A1, A2...), o tubo 5 × 5 e as ferragens da
  bandeira. Clique numa peça do desenho para escolher; solte outra na metade
  esquerda ou direita de uma peça para pôr antes ou depois; arraste uma peça do
  desenho para mudar de lugar;
* à direita, a peça escolhida, o resultado (parafusos e verificações), a
  estrutura (vão, vidro e paredes), o alumínio e os dados do projeto.

Tudo é salvo sozinho a cada mudança. "Prancha (PDF)" gera a prancha com o
desenho, as medidas de corte e a memória de cálculo; "Orçamento" gera um
orçamento com uma linha para cada estrutura (alumínio em kit ou em barra).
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
from aplicativo.tela_orcamentos import situacao_colorida
from motor import ErroDeCalculo, Orcamento, calcular_orcamento, formatar_reais, ler_numero
from motor.agenda import Servico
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
    PerfilColocado,
    PerfilManual,
    Projeto,
    ResultadoEstrutura,
    ResultadoProjeto,
    calcular_projeto,
    distribuir_larguras,
    numero,
    orcamento_do_projeto,
)
from motor.estrutura.calculo import centimetros, quantos_conectores
from motor.estrutura.prancha import gerar_prancha, nome_arquivo_prancha
from motor.estrutura.tipos import TUBO_BANDEIRA
from motor.precos import FERRAGENS, PERFIS

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

VIDRO = "#D9EDF8"
VIDRO_FRENTE = "#B5D8F0"
LINHA = "#1C5288"
PAREDE = "#BDBDBD"
PARAFUSO = "#D32F2F"
SELECAO = "#FF8F00"
FUNDO_ERRO = "#FDECEA"
ARRASTADO = "#8E24AA"  # alumínio arrastado (A1, A2...), roxo: o laranja é a peça escolhida
TUBO = "#90A4AE"  # tubo 5 × 5 da bandeira
CONECTOR = "#37474F"  # ferragem entre o vidro fixo e a bandeira

COR_SITUACAO = {OK: "#2E7D32", ATENCAO: "#E65100", NAO_PASSA: "#C62828"}
TEXTO_SITUACAO = {OK: "OK", ATENCAO: "ATENÇÃO", NAO_PASSA: "NÃO PASSA"}
ICONE_SITUACAO = {
    OK: ft.Icons.CHECK_CIRCLE,
    ATENCAO: ft.Icons.WARNING_AMBER_ROUNDED,
    NAO_PASSA: ft.Icons.CANCEL,
}

GRUPO_MODULO = "modulo"
GRUPO_BANDEIRA = "bandeira"
GRUPO_ALUMINIO = "aluminio"
FAIXAS_ALUMINIO = 3  # faixas (alvos) por beirada, para saber a beirada mais perto do dedo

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
    "tubo": "Preso no tubo 5 × 5",
    "pontas": "Só nas pontas (vão livre)",
}
NOMES_JUNCAO = {
    "perfil_u": "Perfil U (como sempre)",
    "ferragens": "Ferragens (conectores)",
    "tubo": "Tubo 5 × 5 em cima das peças",
}
NOMES_LADO_ALUMINIO = {
    "cima": "Em cima",
    "baixo": "Embaixo",
    "esquerda": "Na esquerda",
    "direita": "Na direita",
}
NOMES_MODO_ALUMINIO = {
    "auto": "Automático + os que eu arrastar",
    "manual": "Só os que eu arrastar",
}
NOMES_CORTE = {
    "medidas": "Lista de medidas (kit ou já cortado)",
    "barras": "Otimizar o corte em barras",
}
# Os mais usados primeiro na lista de alumínios para arrastar.
PRIMEIROS_PERFIS = ("tubo_50x50", "perfil_u")
NOMES_LADO = {"esquerda": "Esquerda", "direita": "Direita"}
NOMES_ABERTURA = {"esquerda": "Esquerda", "direita": "Direita", "centro": "Centro (abre no meio)"}


def _inteiro(texto: str | None) -> int | None:
    limpo = "".join(c for c in (texto or "") if c.isdigit())
    return int(limpo) if limpo else None


def _inteiro_com_sinal(texto: str | None) -> int | None:
    """ "-10" -> -10 (o ajuste do alumínio pode ser para menos)."""
    limpo = (texto or "").strip()
    negativo = limpo.startswith("-")
    numero_lido = _inteiro(limpo)
    if numero_lido is None:
        return None
    return -numero_lido if negativo else numero_lido


def _opcoes(itens: dict[str, str]) -> list[ft.DropdownOption]:
    return [ft.DropdownOption(key=chave, text=texto) for chave, texto in itens.items()]


def largura_toda(campo: ft.Control) -> ft.Row:
    """Faz o campo ocupar a largura do painel.

    No Flet, o Dropdown só estica com ``expand`` dentro de uma Row (numa Column,
    ``expand`` estica para baixo).
    """
    campo.expand = True
    return ft.Row([campo])


def _opcoes_dict_com_atual(itens: dict[str, str], atual: str) -> list[ft.DropdownOption]:
    """Opções (chave -> nome), com a chave atual mesmo que tenha sido apagada."""
    opcoes = dict(itens)
    if atual and atual not in opcoes:
        opcoes[atual] = atual
    return _opcoes(opcoes)


def _opcoes_lista(itens: list[str], atual: str) -> list[ft.DropdownOption]:
    """Opções de uma lista, com o valor atual mesmo que não esteja nela."""
    nomes = list(dict.fromkeys([*itens, atual] if atual else itens))
    return [ft.DropdownOption(key=nome, text=nome) for nome in nomes]


def resumo_estrutura(estrutura: Estrutura) -> str:
    """ "2000 × 2100 mm · Porta 2 folhas + bandeira"."""
    nomes = {chave: nome for chave, nome, _ in PALETA}
    pecas = [nomes.get(m.tipo, m.tipo) for m in estrutura.modulos]
    if estrutura.bandeira:
        pecas.append("bandeira")
    texto = f"{estrutura.largura} × {estrutura.altura} mm"
    return texto + (" · " + " + ".join(pecas) if pecas else " · vazio")


def resumo_projeto(projeto: Projeto) -> str:
    """Uma estrutura: as medidas e as peças; várias: quantas e os nomes."""
    if len(projeto.estruturas) == 1:
        return resumo_estrutura(projeto.estruturas[0])
    nomes = ", ".join(e.nome for e in projeto.estruturas)
    return f"{len(projeto.estruturas)} estruturas: {nomes}"


def miniatura_aluminio(nome: str, largura: float = 34) -> ft.Control:
    """Um pedaço de alumínio (para a lista de arrastar)."""
    return ft.Container(
        width=largura,
        height=8,
        bgcolor=ARRASTADO,
        border_radius=ft.BorderRadius.all(2),
        tooltip=nome,
    )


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
        projeto = Projeto(nome=f"Projeto {quantidade + 1}")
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
        orcamentos = {o.numero: o for o in self.app.dados.listar_orcamentos()}
        servicos = self.app.dados.listar_servicos()
        self.lista.controls = [
            self._cartao(p, orcamentos.get(p.orcamento), servicos) for p in projetos
        ]

    def _cartao(
        self, projeto: Projeto, orcamento: Orcamento | None, servicos: list[Servico]
    ) -> ft.Control:
        try:
            alterado = datetime.fromisoformat(projeto.alterado_em).strftime("%d/%m/%Y")
        except ValueError:
            alterado = ""
        cliente = f"{projeto.cliente} · " if projeto.cliente else ""
        rodape = [ft.TextSpan(alterado)]
        if orcamento is not None:
            rodape += [
                ft.TextSpan(f" · orçamento nº {orcamento.numero}: "),
                *situacao_colorida(orcamento, servicos),
            ]
        primeira = next((e for e in projeto.estruturas if e.modulos), None)
        return ft.Card(
            content=ft.ListTile(
                leading=miniatura(primeira.modulos[0].tipo if primeira else "fixo", 40, 32),
                title=ft.Text(projeto.nome, weight=ft.FontWeight.W_600),
                subtitle=ft.Text(
                    size=12, spans=[ft.TextSpan(f"{cliente}{resumo_projeto(projeto)}\n"), *rodape]
                ),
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

    def _duplicar(self, projeto: Projeto) -> None:
        self.app.dados.salvar_projeto(projeto.copiar())
        self._preencher()
        self.app.avisar("Projeto duplicado.")

    def _confirmar_exclusao(self, projeto: Projeto) -> None:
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

    def __init__(self, app: AppGoiano, projeto: Projeto) -> None:
        self.app = app
        self.page = app.page
        self.projeto = projeto
        self.indice = 0  # a estrutura escolhida (aba em cima do desenho)
        self.selecionado: int | None = None  # índice do módulo; -1 = bandeira
        self.resultado_projeto: ResultadoProjeto | None = None
        self.resultado: ResultadoEstrutura | None = None
        self.erro = ""
        self.larguras: list[int] = []
        self.historico: list[tuple[dict[str, Any], int]] = []
        self.indicadores: dict[int, dict[str, ft.Container]] = {}
        self._indicador_ativo: tuple[int, str] | None = None
        self.beiradas: dict[int, dict[str, ft.Container]] = {}  # -1 = bandeira
        self._beirada_ativa: tuple[int, str] | None = None
        self._antigo_ao_redimensionar = None
        self._largo = self._tela_larga()

        self.titulo = ft.Text(self.projeto.nome)
        self.botao_desfazer = ft.IconButton(
            ft.Icons.UNDO, tooltip="Desfazer", on_click=self._desfazer, disabled=True
        )
        self.situacao = ft.Container()
        self.barra_estruturas = ft.Row(
            spacing=6, scroll=ft.ScrollMode.AUTO, vertical_alignment=ft.CrossAxisAlignment.CENTER
        )
        self.area_desenho = ft.Container(alignment=ft.Alignment.CENTER)
        self.secao_peca = ft.Column(spacing=10)
        self.secao_resultado = ft.Column(spacing=8)
        self.corpo = ft.Container(expand=True)
        self._criar_campos()
        self._calcular()
        self._preencher_peca()
        self._preencher_estruturas()

    @property
    def e(self) -> Estrutura:
        """A estrutura escolhida."""
        return self.projeto.estruturas[self.indice]

    # ---- abrir e fechar ------------------------------------------------------------
    def view(self) -> ft.View:
        self._montar_corpo()
        return ft.View(
            route=f"/projeto/{self.projeto.id}",
            appbar=ft.AppBar(
                title=self.titulo,
                actions=[self.botao_desfazer, *self._botoes_de_cima()],
            ),
            padding=0,
            controls=[self.corpo],
        )

    def _botoes_de_cima(self) -> list[ft.Control]:
        """Orçamento e prancha: com texto na tela larga, só o ícone no celular."""
        dica_orcamento = "Gerar um orçamento com as estruturas do projeto"
        dica_prancha = "Gerar a prancha com o desenho, as medidas e os parafusos"
        if not self._largo:
            return [
                ft.IconButton(
                    ft.Icons.REQUEST_QUOTE,
                    tooltip=dica_orcamento,
                    on_click=self._abrir_dialogo_orcamento,
                ),
                ft.IconButton(
                    ft.Icons.PICTURE_AS_PDF, tooltip=dica_prancha, on_click=self._gerar_pdf
                ),
            ]
        return [
            ft.OutlinedButton(
                "Orçamento",
                icon=ft.Icons.REQUEST_QUOTE,
                on_click=self._abrir_dialogo_orcamento,
                tooltip=dica_orcamento,
            ),
            ft.Container(
                ft.FilledButton(
                    "Prancha (PDF)",
                    icon=ft.Icons.PICTURE_AS_PDF,
                    on_click=self._gerar_pdf,
                    tooltip=dica_prancha,
                ),
                padding=ft.Padding.only(left=8, right=12),
            ),
        ]

    def depois_de_abrir(self) -> None:
        self._antigo_ao_redimensionar = self.page.on_resize
        self.page.on_resize = self._ao_redimensionar
        if self._no_computador():
            self.page.window.maximized = True
            self.page.update()

    def ao_fechar(self) -> None:
        self.page.on_resize = self._antigo_ao_redimensionar
        self.app.dados.salvar_projeto(self.projeto)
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
            self._cartao(self.secao_vao, titulo="Estrutura: vão, vidro e paredes"),
            self._cartao(self.secao_aluminio, titulo="Alumínio"),
            self._cartao(self.secao_projeto, titulo="Projeto"),
        ]
        estruturas = ft.Container(
            self.barra_estruturas, padding=ft.Padding.only(left=12, right=12, top=8)
        )
        if self._largo:
            self.corpo.content = ft.Row(
                [
                    ft.Container(paleta, width=self.LARGURA_PALETA, padding=ft.Padding.all(12)),
                    ft.VerticalDivider(width=1),
                    ft.Column(
                        [estruturas, barra, self.area_desenho],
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
                [
                    paleta,
                    self.barra_estruturas,
                    barra,
                    self.area_desenho,
                    *painel,
                    ft.Container(height=40),
                ],  # fmt: skip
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
        aluminios = [
            self._aluminio_da_paleta(chave, nome) for chave, nome in self._perfis().items()
        ]
        if not self._largo:
            return ft.Column(
                [
                    texto_ajuda("Arraste uma peça para o desenho, ou toque para pôr no fim."),
                    ft.Row(pecas, scroll=ft.ScrollMode.AUTO, spacing=8),
                    texto_ajuda(
                        "Alumínio: arraste até a beirada de uma peça, ou escolha a peça e toque."
                    ),
                    ft.Row(aluminios, scroll=ft.ScrollMode.AUTO, spacing=8),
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
                ft.Divider(height=12),
                titulo_secao("Alumínio"),
                texto_ajuda(
                    "Arraste até a beirada de uma peça ou da bandeira (em cima, embaixo ou "
                    "dos lados) para mostrar onde vai. Os automáticos continuam (mude em "
                    "Alumínio, à direita)."
                ),
                *aluminios,
            ],
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
        )

    def _perfis(self) -> dict[str, str]:
        """Os alumínios que dá para arrastar: os cadastrados e os criados pela empresa."""
        tabela = self.app.tabela
        chaves = [*PERFIS, *tabela.aluminio, *tabela.nomes_perfis]
        primeiros = [chave for chave in PRIMEIROS_PERFIS if chave in chaves]
        return {chave: tabela.nome_perfil(chave) for chave in dict.fromkeys(primeiros + chaves)}

    def _aluminio_da_paleta(self, chave: str, nome: str) -> ft.Control:
        largo = self._largo
        cartao = ft.Container(
            ft.Row(
                [
                    miniatura_aluminio(nome),
                    ft.Text(
                        nome,
                        size=12,
                        expand=largo,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
                spacing=8,
                tight=not largo,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=7),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(8),
            bgcolor=ft.Colors.SURFACE,
            ink=True,
            tooltip=f"Arraste até a beirada de uma peça: {nome}",
            on_click=lambda e, c=chave: self._clicar_aluminio(c),
            width=None if largo else 200,
        )
        return ft.Draggable(
            group=GRUPO_ALUMINIO,
            content=cartao,
            content_feedback=ft.Container(
                ft.Text(nome, size=12, color=ft.Colors.WHITE, weight=ft.FontWeight.W_600),
                bgcolor=ARRASTADO,
                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                border_radius=ft.BorderRadius.all(6),
                opacity=0.9,
            ),
            data=f"perfil:{chave}",
            affinity=ft.Axis.HORIZONTAL if largo else ft.Axis.VERTICAL,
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
        tabela = self.app.tabela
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
            on_select=lambda ev: self._mudar_estrutura(espessura=int(ev.control.value)),
            width=130,
            dense=True,
        )
        self.campo_nome_estrutura = self._campo_texto(
            "Nome da estrutura (ex.: Sala, Box do banheiro)",
            e.nome,
            lambda valor: self._mudar_estrutura(nome=valor.strip() or self.e.nome),
            ao_sair=True,
        )
        substratos = {s.chave: s.nome for s in SUBSTRATOS.values()}
        self.campo_cima = ft.Dropdown(
            label="Em cima, os parafusos entram em",
            value=e.fixacao_cima,
            options=_opcoes(substratos),
            on_select=lambda ev: self._mudar_estrutura(fixacao_cima=ev.control.value),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        self.campo_lateral = ft.Dropdown(
            label="Nas laterais, os parafusos entram em",
            value=e.fixacao_lateral,
            options=_opcoes({k: v for k, v in substratos.items() if k != "forro"}),
            on_select=lambda ev: self._mudar_estrutura(fixacao_lateral=ev.control.value),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        self.campo_perfil = ft.Dropdown(
            label="Perfil do trilho no vão livre",
            value=e.perfil_trilho,
            options=_opcoes({p.chave: p.nome for p in PERFIS_TRILHO.values()}),
            on_select=lambda ev: self._mudar_estrutura(perfil_trilho=ev.control.value),
            dense=True,
            text_size=14,  # os nomes são compridos
        )
        # As cores vêm da tabela de preços (o orçamento procura o preço por elas).
        self.campo_cor_vidro = ft.Dropdown(
            label="Cor do vidro",
            value=e.cor_vidro,
            options=_opcoes_lista(tabela.cores(), e.cor_vidro),
            on_select=lambda ev: self._mudar_estrutura(cor_vidro=ev.control.value),
            dense=True,
            expand=True,
        )
        self.campo_cor_perfis = ft.Dropdown(
            label="Cor dos perfis",
            value=e.cor_perfis,
            options=_opcoes_lista(tabela.acabamentos(), e.cor_perfis),
            on_select=lambda ev: self._mudar_estrutura(cor_perfis=ev.control.value),
            dense=True,
            expand=True,
        )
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
                self.campo_nome_estrutura,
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
        projeto = self.projeto
        self.campo_modo_aluminio = ft.Dropdown(
            label="Perfis desta estrutura",
            value=e.aluminio,
            options=_opcoes(NOMES_MODO_ALUMINIO),
            on_select=lambda ev: self._mudar_estrutura(aluminio=ev.control.value),
            dense=True,
            text_size=14,
        )
        self.campo_corte = ft.Dropdown(
            label="Alumínio na prancha (projeto todo)",
            value=projeto.corte_aluminio,
            options=_opcoes(NOMES_CORTE),
            on_select=lambda ev: self._mudar_projeto(corte_aluminio=ev.control.value),
            dense=True,
            text_size=14,
        )
        self.campo_barra = self._campo_mm(
            "Barra de",
            projeto.barra_mm,
            lambda v: self._mudar_projeto(barra_mm=v or 6000),
            dica="6000",
        )
        self.campo_serra = self._campo_mm(
            "Corte da serra",
            projeto.serra_mm,
            lambda v: self._mudar_projeto(serra_mm=4 if v is None else v),
            dica="4",
        )
        self.campo_barra.expand = self.campo_serra.expand = True
        self.linha_barra = ft.Row(
            [self.campo_barra, self.campo_serra],
            spacing=10,
            visible=projeto.corte_aluminio == "barras",
        )
        self.secao_aluminio = ft.Column(
            [
                largura_toda(self.campo_modo_aluminio),
                texto_ajuda(
                    "Automático: o aplicativo põe os perfis de cada peça (trilhos, perfil U, "
                    "capa...) e soma os que você arrastar. Só os que eu arrastar: a lista de "
                    "alumínio fica só com os arrastados (A1, A2...)."
                ),
                largura_toda(self.campo_corte),
                self.linha_barra,
                texto_ajuda(
                    "Lista de medidas: cada perfil com o tamanho certo (para comprar em kit "
                    "ou cortado). Otimizar: diz quantas barras comprar e como cortar cada uma "
                    "para sobrar menos, juntando os pedaços de todas as estruturas."
                ),
            ],
            spacing=10,
        )
        self.campo_nome = self._campo_texto(
            "Nome do projeto", projeto.nome, lambda valor: self._mudar_dado_projeto("nome", valor)
        )
        self.campo_cliente = self._campo_texto(
            "Cliente", projeto.cliente, lambda valor: self._mudar_dado_projeto("cliente", valor)
        )
        self.campo_local = self._campo_texto(
            "Local (obra, endereço)",
            projeto.local,
            lambda valor: self._mudar_dado_projeto("local", valor),
        )
        self.campo_observacoes = self._campo_texto(
            "Observações (saem na prancha)",
            projeto.observacoes,
            lambda valor: self._mudar_dado_projeto("observacoes", valor),
            linhas=3,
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

    def _campo_texto(
        self,
        rotulo: str,
        valor: str,
        ao_mudar: Callable[[str], None],
        linhas: int = 1,
        ao_sair: bool = False,
    ) -> ft.TextField:
        """Campo de texto. ``ao_sair``: aplica ao sair do campo (e não a cada letra)."""

        def mudou(ev) -> None:
            ao_mudar(ev.control.value or "")

        campo = ft.TextField(
            label=rotulo,
            value=valor,
            dense=True,
            multiline=linhas > 1,
            min_lines=linhas,
            max_lines=max(linhas, 1) + 2 if linhas > 1 else 1,
        )
        if ao_sair:
            campo.on_blur = campo.on_submit = mudou
        else:
            campo.on_change = mudou
        return campo

    def _mudar_dado_projeto(self, atributo: str, valor: str) -> None:
        """Nome, cliente, local e observações: salva sem recalcular."""
        setattr(self.projeto, atributo, valor)
        if atributo == "nome":
            self.titulo.value = valor or "Projeto"
        self.app.dados.salvar_projeto(self.projeto)

    def _atualizar_campos(self) -> None:
        """Depois de desfazer ou de trocar de estrutura: os campos mostram a estrutura."""
        e, projeto, tabela = self.e, self.projeto, self.app.tabela
        self.campo_largura.value = str(e.largura)
        self.campo_altura.value = str(e.altura)
        self.campo_espessura.value = str(e.espessura)
        self.campo_nome_estrutura.value = e.nome
        self.campo_cima.value = e.fixacao_cima
        self.campo_lateral.value = e.fixacao_lateral
        self.campo_perfil.value = e.perfil_trilho
        self.campo_cor_vidro.options = _opcoes_lista(tabela.cores(), e.cor_vidro)
        self.campo_cor_vidro.value = e.cor_vidro
        self.campo_cor_perfis.options = _opcoes_lista(tabela.acabamentos(), e.cor_perfis)
        self.campo_cor_perfis.value = e.cor_perfis
        self.campo_modo_aluminio.value = e.aluminio
        self.campo_nome.value = projeto.nome
        self.campo_cliente.value = projeto.cliente
        self.campo_local.value = projeto.local
        self.campo_observacoes.value = projeto.observacoes
        self.campo_corte.value = projeto.corte_aluminio
        self.campo_barra.value = str(projeto.barra_mm)
        self.campo_serra.value = str(projeto.serra_mm)
        self.titulo.value = projeto.nome
        padroes = Parametros()
        for chave, campo in self.campos_parametros.items():
            valor = e.parametros.get(chave, getattr(padroes, chave))
            campo.value = numero(valor, 2).rstrip("0").rstrip(",")

    # ---- mudanças -----------------------------------------------------------------
    def _mudar(self, acao: Callable[[], None], selecionar: int | None | str = "manter") -> None:
        """Guarda para desfazer, aplica, recalcula, redesenha e salva."""
        self.historico.append((self.projeto.para_dict(), self.indice))
        del self.historico[:-60]
        acao()
        if selecionar != "manter":
            self.selecionado = selecionar  # type: ignore[assignment]
        self._depois_de_mudar()

    def _depois_de_mudar(self, peca: bool = True) -> None:
        self.botao_desfazer.disabled = not self.historico
        self.linha_barra.visible = self.projeto.corte_aluminio == "barras"
        self._calcular()
        if peca:
            self._preencher_peca()
        self._preencher_estruturas()
        self._redesenhar()
        self.app.dados.salvar_projeto(self.projeto)

    def _desfazer(self, e=None) -> None:
        if not self.historico:
            return
        dados, indice = self.historico.pop()
        self.projeto = Projeto.de_dict(dados)
        self.indice = min(indice, len(self.projeto.estruturas) - 1)
        if self.selecionado is not None and self.selecionado >= len(self.e.modulos):
            self.selecionado = None
        if self.selecionado == -1 and not self.e.bandeira:
            self.selecionado = None
        self._atualizar_campos()
        self._depois_de_mudar()

    # estruturas do projeto
    def _preencher_estruturas(self) -> None:
        abas: list[ft.Control] = []
        for indice, estrutura in enumerate(self.projeto.estruturas):
            escolhida = indice == self.indice
            situacao = self._situacao_da_estrutura(indice)
            cor_texto = ft.Colors.WHITE if escolhida else LINHA
            partes: list[ft.Control] = []
            if situacao:
                partes.append(
                    ft.Icon(
                        ICONE_SITUACAO[situacao],
                        size=16,
                        color=ft.Colors.WHITE if escolhida else COR_SITUACAO[situacao],
                    )
                )
            partes.append(
                ft.Text(
                    f"{indice + 1}. {estrutura.nome}",
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=cor_texto,
                    no_wrap=True,
                )
            )
            abas.append(
                ft.Container(
                    ft.Row(partes, spacing=4, tight=True),
                    padding=ft.Padding.symmetric(horizontal=12, vertical=7),
                    border_radius=ft.BorderRadius.all(18),
                    bgcolor=LINHA if escolhida else ft.Colors.SURFACE,
                    border=ft.Border.all(1, LINHA),
                    ink=True,
                    on_click=lambda ev, i=indice: self._escolher_estrutura(i),
                    tooltip=f"{estrutura.nome}: {resumo_estrutura(estrutura)}",
                )
            )
        abas.append(
            ft.TextButton(
                "Nova estrutura",
                icon=ft.Icons.ADD,
                on_click=self._nova_estrutura,
                tooltip="Outra estrutura no mesmo projeto (outro vão da obra)",
            )
        )
        abas.append(
            ft.PopupMenuButton(
                icon=ft.Icons.MORE_VERT,
                tooltip="Esta estrutura",
                items=[
                    ft.PopupMenuItem(
                        content="Renomear", icon=ft.Icons.EDIT, on_click=self._renomear_estrutura
                    ),
                    ft.PopupMenuItem(
                        content="Duplicar", icon=ft.Icons.COPY, on_click=self._duplicar_estrutura
                    ),
                    ft.PopupMenuItem(
                        content="Excluir",
                        icon=ft.Icons.DELETE_OUTLINE,
                        on_click=self._confirmar_exclusao_estrutura,
                    ),
                ],
            )
        )
        self.barra_estruturas.controls = abas

    def _situacao_da_estrutura(self, indice: int) -> str | None:
        """OK, atenção ou não passa (None: estrutura vazia)."""
        rp = self.resultado_projeto
        if rp is None or indice >= len(rp.resultados):
            return None
        resultado = rp.resultados[indice]
        if resultado is None:
            return NAO_PASSA
        return resultado.situacao if resultado.paineis else None

    def _escolher_estrutura(self, indice: int) -> None:
        if indice == self.indice or not 0 <= indice < len(self.projeto.estruturas):
            return
        self.indice = indice
        self.selecionado = None
        self._usar_resultado()
        self._atualizar_campos()
        self._preencher_peca()
        self._preencher_estruturas()
        self._redesenhar()

    def _nova_estrutura(self, e=None) -> None:
        atual = self.e
        nova = Estrutura(
            nome=self.projeto.nome_nova_estrutura(),
            espessura=atual.espessura,
            cor_vidro=atual.cor_vidro,
            cor_perfis=atual.cor_perfis,
            fixacao_cima=atual.fixacao_cima,
            fixacao_lateral=atual.fixacao_lateral,
        )

        def aplicar() -> None:
            self.projeto.estruturas.append(nova)
            self.indice = len(self.projeto.estruturas) - 1

        self._mudar(aplicar, None)
        self._atualizar_campos()

    def _duplicar_estrutura(self, e=None) -> None:
        copia = self.e.copiar()

        def aplicar() -> None:
            self.projeto.estruturas.insert(self.indice + 1, copia)
            self.indice += 1

        self._mudar(aplicar, None)
        self._atualizar_campos()
        self.app.avisar("Estrutura duplicada.")

    def _renomear_estrutura(self, e=None) -> None:
        campo = ft.TextField(label="Nome da estrutura", value=self.e.nome, autofocus=True)

        def salvar(ev=None) -> None:
            nome = (campo.value or "").strip()
            if nome and nome != self.e.nome:
                self._mudar_estrutura(nome=nome)
            self.app.fechar_dialogo(dialogo)

        campo.on_submit = salvar
        dialogo = ft.AlertDialog(
            title="Renomear estrutura",
            content=ft.Container(campo, width=360),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda ev: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Salvar", on_click=salvar),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _confirmar_exclusao_estrutura(self, e=None) -> None:
        if len(self.projeto.estruturas) == 1:
            self.app.avisar("O projeto precisa de pelo menos uma estrutura.", erro=True)
            return

        def excluir(ev=None) -> None:
            self.page.pop_dialog()

            def aplicar() -> None:
                del self.projeto.estruturas[self.indice]
                self.indice = max(0, self.indice - 1)

            self._mudar(aplicar, None)
            self._atualizar_campos()
            self.app.avisar("Estrutura excluída (dá para desfazer).")

        self.page.show_dialog(
            ft.AlertDialog(
                title="Excluir estrutura?",
                content=ft.Text(f"“{self.e.nome}” sai do projeto."),
                actions=[
                    ft.TextButton("Cancelar", on_click=lambda ev: self.page.pop_dialog()),
                    ft.TextButton(
                        "Excluir", on_click=excluir, style=ft.ButtonStyle(color=COR_ERRO)
                    ),
                ],
            )
        )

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
        """O que vale para o projeto todo (alumínio em barras, barra, serra)."""
        projeto = self.projeto
        if all(getattr(projeto, chave) == valor for chave, valor in valores.items()):
            return
        self._mudar(lambda: [setattr(projeto, k, v) for k, v in valores.items()])

    def _mudar_estrutura(self, **valores: Any) -> None:
        estrutura = self.e
        if all(getattr(estrutura, chave) == valor for chave, valor in valores.items()):
            return
        self._mudar(lambda: [setattr(estrutura, k, v) for k, v in valores.items()])
        if "nome" in valores:
            self.campo_nome_estrutura.value = estrutura.nome

    def _mudar_bandeira(self, **valores: Any) -> None:
        bandeira = self.e.bandeira
        if not bandeira or all(getattr(bandeira, k) == v for k, v in valores.items()):
            return
        self._mudar(lambda: [setattr(bandeira, k, v) for k, v in valores.items()])

    # ---- cálculo -------------------------------------------------------------------
    def _calcular(self) -> None:
        """Calcula todas as estruturas (e o plano de corte do projeto todo)."""
        self.resultado_projeto = calcular_projeto(
            self.projeto,
            self.app.regras.ajustes_modelos,
            composicoes=self.app.regras.composicoes,
            tabela=self.app.tabela,
        )
        self._usar_resultado()

    def _usar_resultado(self) -> None:
        """Pega o resultado da estrutura escolhida."""
        self.larguras, _ = distribuir_larguras(self.e.largura, self.e.modulos)
        rp = self.resultado_projeto
        self.resultado = rp.resultados[self.indice] if rp else None
        self.erro = rp.erros[self.indice] if rp else ""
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
            juncao = self.e.bandeira.juncao if self.e.bandeira else ""
            if juncao == "tubo":
                apoios.pop("bandeira")
            else:
                apoios.pop("tubo")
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
                    "Automático: no tubo 5 × 5 se a bandeira tiver tubo; no vidro da bandeira "
                    "se houver bandeira; senão, no teto. Vão livre: o trilho fica só preso "
                    "nas paredes das pontas."
                )
            )
        if self.resultado:
            for verificacao in self.resultado.verificacoes_do_modulo(indice):
                controles.append(self._linha_verificacao(verificacao))
        controles += self._secao_aluminio_da_peca(indice)
        return controles

    def _campos_bandeira(self) -> list[ft.Control]:
        bandeira = self.e.bandeira
        divisoes = {"0": "Um vidro em cima de cada peça"}
        divisoes.update({str(n): f"{n} vidro{'s' if n > 1 else ''} iguais" for n in range(1, 7)})
        controles: list[ft.Control] = [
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
                "preso nele (parafusos passantes) ou no tubo 5 × 5, e o peso vai para as "
                "paredes."
            ),
            self._campo_mm(
                "Altura da bandeira",
                bandeira.altura,
                lambda v: self._mudar_bandeira(altura=v) if v else None,
                ajuda="Do alto do vão até o vidro de baixo (com o tubo, se tiver).",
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
            largura_toda(
                ft.Dropdown(
                    label="Junção com as peças de baixo",
                    value=bandeira.juncao,
                    options=_opcoes(NOMES_JUNCAO),
                    on_select=lambda ev: self._mudar_bandeira(juncao=ev.control.value),
                    dense=True,
                )
            ),
        ]
        if bandeira.juncao == "perfil_u":
            controles.append(
                texto_ajuda(
                    "Perfil U: o vidro fixo de baixo e a bandeira encaixam num perfil U "
                    "(como sempre foi)."
                )
            )
        elif bandeira.juncao == "tubo":
            controles.append(
                texto_ajuda(
                    f"Tubo 5 × 5 ({TUBO_BANDEIRA.nome}) de parede a parede, entre a bandeira e "
                    "as peças de baixo. A bandeira fica em cima dele; o trilho das portas e o "
                    "perfil U dos vidros fixos são parafusados nele. O aplicativo confere se o "
                    "tubo aguenta (flecha) e conta os parafusos das pontas."
                )
            )
        else:
            ferragens = self._ferragens()
            quantos = {"0": "Automático (2 até 1 m, mais 1 a cada metro)"}
            quantos.update({str(n): f"{n} por vidro" for n in range(1, 7)})
            controles += [
                texto_ajuda(
                    "Ferragens: conectores de vidro prendem cada vidro fixo de baixo na "
                    "bandeira (sem perfil entre eles). As portas de correr continuam com o "
                    "trilho preso na bandeira."
                ),
                largura_toda(
                    ft.Dropdown(
                        label="Ferragem",
                        value=bandeira.ferragem,
                        options=_opcoes_dict_com_atual(ferragens, bandeira.ferragem),
                        on_select=lambda ev: self._mudar_bandeira(ferragem=ev.control.value),
                        dense=True,
                        text_size=14,
                    )
                ),
                largura_toda(
                    ft.Dropdown(
                        label="Quantas em cada vidro fixo",
                        value=str(bandeira.ferragens_por_vidro),
                        options=_opcoes(quantos),
                        on_select=lambda ev: self._mudar_bandeira(
                            ferragens_por_vidro=int(ev.control.value)
                        ),
                        dense=True,
                    )
                ),
            ]
            if self.resultado and self.resultado.conectores:
                total = len(self.resultado.conectores)
                controles.append(
                    texto_ajuda(
                        f"{total} ferrage{'ns' if total != 1 else 'm'} no desenho (quadradinhos "
                        f"escuros). Ex.: vidro de 1,5 m leva {quantos_conectores(1500)} no "
                        "automático."
                    )
                )
        if self.resultado:
            for verificacao in self.resultado.verificacoes_do_modulo(-1):
                controles.append(self._linha_verificacao(verificacao))
        controles += self._secao_aluminio_da_peca(-1)
        return controles

    def _ferragens(self) -> dict[str, str]:
        tabela = self.app.tabela
        chaves = dict.fromkeys(["conector_bandeira", *FERRAGENS, *tabela.ferragens,
                                *tabela.nomes_ferragens])  # fmt: skip
        return {chave: tabela.nome_ferragem(chave) for chave in chaves}

    # alumínio arrastado (peça escolhida ou bandeira)
    def _secao_aluminio_da_peca(self, alvo: int) -> list[ft.Control]:
        lista = self._lista_perfis(alvo)
        if lista is None:
            return []
        colocados: dict[int, PerfilColocado] = {}
        if self.resultado:
            colocados = {p.posicao: p for p in self.resultado.perfis_colocados if p.modulo == alvo}
        onde = "da bandeira" if alvo == -1 else "desta peça"
        controles: list[ft.Control] = [
            ft.Divider(height=8),
            ft.Text("Alumínio arrastado", weight=ft.FontWeight.W_600),
        ]
        if not lista:
            controles.append(
                texto_ajuda(
                    f"Nenhum. Arraste um alumínio da lista até a beirada {onde}, ou escolha abaixo."
                )
            )
        perfis = self._perfis()
        for posicao, manual in enumerate(lista):
            colocado = colocados.get(posicao)
            etiqueta = colocado.etiqueta if colocado else "–"
            medida = f"{colocado.comprimento} mm" if colocado else "sem medida (ajuste demais)"
            controles.append(
                ft.Row(
                    [
                        ft.Text(etiqueta, color=ARRASTADO, weight=ft.FontWeight.BOLD, width=28),
                        ft.Column(
                            [
                                ft.Text(perfis.get(manual.perfil, manual.perfil), size=13),
                                ft.Text(
                                    f"{NOMES_LADO_ALUMINIO[manual.lado].lower()} · {medida}",
                                    size=12,
                                    color=COR_SECUNDARIA,
                                ),
                            ],
                            spacing=0,
                            expand=True,
                        ),
                        ft.IconButton(
                            ft.Icons.DELETE_OUTLINE,
                            tooltip="Tirar este alumínio",
                            icon_color=COR_ERRO,
                            on_click=lambda ev, p=posicao: self._remover_perfil(alvo, p),
                        ),
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
            )
            lado = ft.Dropdown(
                label="Lado",
                value=manual.lado,
                options=_opcoes(NOMES_LADO_ALUMINIO),
                on_select=lambda ev, p=posicao: self._mudar_perfil(alvo, p, lado=ev.control.value),
                dense=True,
                expand=True,
            )
            ajuste = ft.TextField(
                label="Ajuste",
                value=str(manual.ajuste_mm) if manual.ajuste_mm else "",
                hint_text="0",
                suffix="mm",
                tooltip="Para mais ou para menos (ex.: -10) na medida da beirada",
                input_filter=ft.InputFilter(
                    regex_string=r"^-?[0-9]*$", allow=True, replacement_string=""
                ),
                dense=True,
                width=110,
            )

            def ajustar(ev, p=posicao) -> None:
                self._mudar_perfil(alvo, p, ajuste_mm=_inteiro_com_sinal(ev.control.value) or 0)

            ajuste.on_blur = ajuste.on_submit = ajustar
            controles.append(ft.Row([lado, ajuste], spacing=8))
        novo_perfil = ft.Dropdown(
            label="Alumínio",
            value=next(iter(perfis)),
            options=_opcoes(perfis),
            dense=True,
            expand=True,
            text_size=14,
        )
        novo_lado = ft.Dropdown(
            label="Lado",
            value="baixo" if alvo == -1 else "cima",
            options=_opcoes(NOMES_LADO_ALUMINIO),
            dense=True,
            width=140,
        )
        controles += [
            ft.Row([novo_perfil, novo_lado], spacing=8),
            ft.TextButton(
                "Pôr este alumínio",
                icon=ft.Icons.ADD,
                on_click=lambda ev: self._adicionar_perfil(
                    alvo, novo_perfil.value, novo_lado.value
                ),
            ),
        ]
        return controles

    def _lista_perfis(self, alvo: int) -> list[PerfilManual] | None:
        if alvo == -1:
            return self.e.bandeira.perfis if self.e.bandeira else None
        if 0 <= alvo < len(self.e.modulos):
            return self.e.modulos[alvo].perfis
        return None

    def _adicionar_perfil(self, alvo: int, perfil: str | None, lado: str | None) -> None:
        lista = self._lista_perfis(alvo)
        if lista is None or not perfil or not lado:
            return
        self._mudar(lambda: lista.append(PerfilManual(perfil, lado)), alvo)

    def _remover_perfil(self, alvo: int, posicao: int) -> None:
        lista = self._lista_perfis(alvo)
        if lista is None or not 0 <= posicao < len(lista):
            return
        self._mudar(lambda: lista.pop(posicao), alvo)

    def _mudar_perfil(self, alvo: int, posicao: int, **valores: Any) -> None:
        lista = self._lista_perfis(alvo)
        if lista is None or not 0 <= posicao < len(lista):
            return
        manual = lista[posicao]
        if all(getattr(manual, chave) == valor for chave, valor in valores.items()):
            return
        self._mudar(lambda: [setattr(manual, k, v) for k, v in valores.items()], alvo)

    def _clicar_aluminio(self, perfil: str) -> None:
        """Clique (ou toque) num alumínio da lista: vai para a peça escolhida."""
        alvo = self.selecionado
        if alvo is None or self._lista_perfis(alvo) is None:
            self.app.avisar(
                "Arraste o alumínio até a beirada de uma peça, ou escolha a peça no desenho "
                "(clique nela) e toque no alumínio."
            )
            return
        self._adicionar_perfil(alvo, perfil, "baixo" if alvo == -1 else "cima")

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
        if r.perfis:
            controles.append(ft.Text("Alumínio desta estrutura", weight=ft.FontWeight.W_600))
            for perfil in r.perfis:
                controles.append(
                    ft.Text(
                        f"{perfil.descricao}: {perfil.quantidade}× {perfil.comprimento} mm",
                        size=12,
                        color=ARRASTADO if perfil.manual else None,
                    )
                )
        elif self.e.aluminio == "manual" and r.paineis:
            controles.append(
                texto_ajuda("Alumínio: só os arrastados, e nenhum foi arrastado ainda.")
            )
        rp = self.resultado_projeto
        if rp and rp.erro_aluminio:
            controles.append(ft.Text(rp.erro_aluminio, color=COR_ERRO, size=12))
        elif rp and rp.planos_de_corte:
            barras = sum(len(plano.barras) for plano in rp.planos_de_corte)
            metros = numero(self.projeto.barra_mm / 1000, 2).rstrip("0").rstrip(",")
            todas = " (todas as estruturas)" if len(self.projeto.estruturas) > 1 else ""
            controles.append(
                ft.Text(
                    f"Barras: {barras} de {metros} m{todas}",
                    weight=ft.FontWeight.W_600,
                )
            )
            for plano in rp.planos_de_corte:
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
            altura = altura_tela - 56 - 80 - 16 - 46  # barra de cima, medidas, abas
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
        self.beiradas = {}
        self._beirada_ativa = None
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
        if self.resultado:
            for x, y in self.resultado.conectores:
                controles.append(
                    ft.TransparentPointer(
                        ft.Container(
                            width=9,
                            height=9,
                            bgcolor=CONECTOR,
                            border=ft.Border.all(1, ft.Colors.WHITE),
                            tooltip="Ferragem (conector de vidro)",
                        ),
                        left=px(x) - 4.5,
                        top=py(y) - 4.5,
                    )
                )
            for perfil in self.resultado.perfis_colocados:
                controles += self._perfil_no_desenho(perfil, px, py, k)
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
        paineis = []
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
        filhos += self._alvos_aluminio(indice, largura, altura)
        filhos += self._alvos_modulo(indice, largura, altura)

        selecionado = self.selecionado == indice
        caixa = ft.Container(
            ft.Stack(filhos, width=largura, height=altura),
            width=largura,
            height=altura,
            bgcolor=FUNDO_ERRO if situacao == NAO_PASSA and not paineis else None,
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
        return ft.Container(arrastavel, left=left, top=top, width=largura, height=altura)

    def _perfil_no_desenho(self, perfil: PerfilColocado, px, py, k: float) -> list[ft.Control]:
        """Alumínio arrastado: barra roxa por dentro da beirada, com a etiqueta (A1...)."""
        grossura = 6
        if perfil.vertical:
            largura, altura = grossura, max(perfil.tamanho * k, 4)
            left = px(perfil.x) - (grossura if perfil.lado == "direita" else 0)
            top = py(perfil.y + perfil.tamanho)
        else:
            largura, altura = max(perfil.tamanho * k, 4), grossura
            left = px(perfil.x)
            top = py(perfil.y) - (grossura if perfil.lado == "baixo" else 0)
        barra = ft.Container(
            width=largura,
            height=altura,
            bgcolor=ARRASTADO,
            tooltip=f"{perfil.etiqueta}: {perfil.descricao} ({perfil.comprimento} mm)",
        )
        etiqueta = ft.Container(
            ft.Text(perfil.etiqueta, size=10, weight=ft.FontWeight.BOLD, color=ARRASTADO),
            width=26,
            height=16,
            bgcolor=ft.Colors.WHITE,
            border=ft.Border.all(1.2, ARRASTADO),
            border_radius=ft.BorderRadius.all(4),
            alignment=ft.Alignment.CENTER,
        )
        meio_x, meio_y = left + largura / 2, top + altura / 2
        return [
            ft.TransparentPointer(barra, left=left, top=top),
            ft.TransparentPointer(etiqueta, left=meio_x - 13, top=meio_y - 8),
        ]

    def _alvos_aluminio(self, alvo: int, largura: float, altura: float) -> list[ft.Control]:
        """Onde soltar o alumínio: faixas invisíveis junto de cada beirada.

        A beirada sai da faixa que está embaixo do dedo (o Flutter acha o alvo pela
        posição do ponteiro), então não importa onde a pessoa pegou o alumínio.
        Mostra uma barra roxa na beirada enquanto o alumínio passa por cima.
        """
        controles: list[ft.Control] = []
        marcas: dict[str, ft.Container] = {}
        grossura = 6
        for lado in ("cima", "baixo", "esquerda", "direita"):
            marca = ft.Container(bgcolor=ARRASTADO, visible=False)
            if lado in ("cima", "baixo"):
                marca.left, marca.width, marca.height = 0, largura, grossura
                marca.top = 0 if lado == "cima" else altura - grossura
            else:
                marca.top, marca.height, marca.width = 0, altura, grossura
                marca.left = 0 if lado == "esquerda" else largura - grossura
            marcas[lado] = marca
            controles.append(marca)
        self.beiradas[alvo] = marcas
        fundo = min(largura, altura) / 2
        passo = fundo / FAIXAS_ALUMINIO
        if passo < 1:
            return controles
        for faixa in range(FAIXAS_ALUMINIO):
            perto, longe = faixa * passo, (faixa + 1) * passo
            for lado in ("cima", "baixo", "esquerda", "direita"):
                if lado in ("cima", "baixo"):
                    w, h = largura - 2 * perto, passo
                    left = perto
                    top = perto if lado == "cima" else altura - longe
                else:
                    w, h = passo, altura - 2 * perto
                    top = perto
                    left = perto if lado == "esquerda" else largura - longe
                if w <= 0 or h <= 0:
                    continue
                controles.append(
                    ft.TransparentPointer(
                        ft.DragTarget(
                            group=GRUPO_ALUMINIO,
                            content=ft.Container(width=w, height=h),
                            on_will_accept=lambda ev, a=alvo, b=lado: self._passando_aluminio(
                                ev, a, b
                            ),
                            on_leave=lambda ev: self._esconder_beirada(),
                            on_accept=lambda ev, a=alvo, b=lado: self._soltar_aluminio(ev, a, b),
                        ),
                        left=left,
                        top=top,
                    )
                )
        return controles

    def _alvos_modulo(self, indice: int, largura: float, altura: float) -> list[ft.Control]:
        """Onde soltar uma peça: na metade esquerda entra antes, na direita entra depois.

        Como no alumínio, a metade sai do alvo que está embaixo do ponteiro. A posição
        que o Flet manda no evento é o canto da miniatura arrastada, não o ponteiro: com
        ela, quem pegava a peça pelo meio do cartão via a peça entrar do lado errado.
        """
        metade = largura / 2
        return [
            ft.TransparentPointer(
                ft.DragTarget(
                    group=GRUPO_MODULO,
                    content=ft.Container(width=metade, height=altura),
                    on_will_accept=lambda ev, b=lado: self._passando(ev, indice, b),
                    on_leave=lambda ev, b=lado: self._saindo(indice, b),
                    on_accept=lambda ev, b=lado: self._soltar(ev, indice, b),
                ),
                left=left,
                top=0,
            )
            for lado, left in (("esquerda", 0), ("direita", metade))
        ]

    @staticmethod
    def _perfil_arrastado(evento) -> str | None:
        dados = getattr(getattr(evento, "src", None), "data", None)
        if isinstance(dados, str) and dados.startswith("perfil:"):
            return dados.split(":", 1)[1]
        return None

    def _passando_aluminio(self, evento, alvo: int, lado: str) -> None:
        if getattr(evento, "accept", True) is False or self._perfil_arrastado(evento) is None:
            return
        if self._beirada_ativa == (alvo, lado):
            return
        self._esconder_beirada()
        marca = self.beiradas.get(alvo, {}).get(lado)
        if marca:
            marca.visible = True
            self._beirada_ativa = (alvo, lado)

    def _esconder_beirada(self) -> None:
        if self._beirada_ativa:
            alvo, lado = self._beirada_ativa
            marca = self.beiradas.get(alvo, {}).get(lado)
            if marca:
                marca.visible = False
        self._beirada_ativa = None

    def _soltar_aluminio(self, evento, alvo: int, lado: str) -> None:
        self._esconder_beirada()
        perfil = self._perfil_arrastado(evento)
        if perfil:
            self._adicionar_perfil(alvo, perfil, lado)

    def _passando(self, evento, indice: int, lado: str) -> None:
        if getattr(evento, "accept", True) is False:  # alumínio ou bandeira passando
            return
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

    def _saindo(self, indice: int, lado: str) -> None:
        # só apaga se for a marca desta metade: a saída de uma metade pode chegar
        # depois da entrada na outra
        if self._indicador_ativo == (indice, lado):
            self._esconder_indicador()

    def _soltar(self, evento, indice: int, lado: str) -> None:
        self._esconder_indicador()
        posicao = indice + 1 if lado == "direita" else indice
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
        bandeira = self.e.bandeira
        if bandeira and bandeira.juncao == "tubo":
            altura_tubo = TUBO_BANDEIRA.altura_mm * k
            filhos.append(
                ft.Container(
                    ft.Text(
                        "Tubo 5 × 5",
                        size=min(10, max(7, altura_tubo * 0.7)),
                        color=ft.Colors.WHITE,
                        weight=ft.FontWeight.W_600,
                    )
                    if altura_tubo >= 9
                    else None,
                    left=0,
                    top=altura - altura_tubo,
                    width=largura,
                    height=altura_tubo,
                    bgcolor=TUBO,
                    border=ft.Border.all(1, ft.Colors.BLUE_GREY_700),
                    alignment=ft.Alignment.CENTER,
                    tooltip="Tubo 5 × 5 entre a bandeira e as peças de baixo",
                )
            )
        if self.resultado:
            for painel in self.resultado.paineis:
                if painel.papel == "bandeira":
                    filhos.append(
                        self._vidro(
                            painel, painel.x * k, (topo_bandeira - painel.y - painel.altura) * k, k
                        )
                    )
        filhos += self._alvos_aluminio(-1, largura, altura)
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
    def _conferir_projeto(self) -> bool:
        """Avisa (e devolve False) se alguma estrutura tem medida errada ou está tudo vazio."""
        rp = self.resultado_projeto
        if rp is None:
            return False
        try:
            rp.conferir()
        except ErroDeCalculo as erro:
            self.app.avisar(str(erro), erro=True)
            return False
        if not any(r.paineis for _, r in rp.validos):
            self.app.avisar("O projeto está vazio: arraste uma peça para o vão antes.", erro=True)
            return False
        return True

    async def _gerar_pdf(self, e=None) -> None:
        if not self._conferir_projeto():
            return
        try:
            dados = gerar_prancha(self.resultado_projeto, self.app.empresa)
        except ErroDeCalculo as erro:
            self.app.avisar(str(erro), erro=True)
            return
        nome = nome_arquivo_prancha(self.projeto.nome)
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
                persist=False,  # some sozinho mesmo tendo botão
            )
        )

    # ---- orçamento ----------------------------------------------------------------
    def _abrir_dialogo_orcamento(self, e=None) -> None:
        """Escolher alumínio em kit ou em barra e gerar o orçamento do projeto."""
        if not self._conferir_projeto():
            return
        projeto = self.projeto
        metros = numero(projeto.barra_mm / 1000, 2).rstrip("0").rstrip(",")
        escolha = ft.RadioGroup(
            value="barra" if projeto.corte_aluminio == "barras" else "kit",
            content=ft.Column(
                [
                    ft.Radio(value="kit", label="Kit: cobra os metros de cada pedaço"),
                    ft.Radio(
                        value="barra",
                        label=f"Barra: cobra as barras inteiras de {metros} m (com a sobra)",
                    ),
                ],
                spacing=2,
                tight=True,
            ),
        )
        instalacao = ft.Switch(label="Com instalação", value=True)
        vazias = [
            estrutura.nome
            for estrutura, resultado in zip(
                projeto.estruturas, self.resultado_projeto.resultados, strict=True
            )
            if resultado is not None and not resultado.paineis
        ]
        conteudo: list[ft.Control] = [
            texto_ajuda(
                "Um item para cada estrutura, com os vidros, o alumínio e as ferragens do "
                "projeto. Os preços vêm da tabela de Preços. Depois dá para mudar o cliente, "
                "o desconto e a forma de pagamento no orçamento."
            ),
            ft.Text("Alumínio", weight=ft.FontWeight.W_600),
            escolha,
            texto_ajuda(
                "Na barra, o plano de corte junta os pedaços de todas as estruturas; o valor "
                "das barras é dividido entre elas."
            ),
            instalacao,
        ]
        if vazias:
            conteudo.append(texto_ajuda("Ficam de fora (vazias): " + ", ".join(vazias)))
        existente = None
        if projeto.orcamento:
            existente = self.app.dados.obter_orcamento(projeto.orcamento)
        acoes: list[ft.Control] = [
            ft.TextButton("Cancelar", on_click=lambda ev: self.app.fechar_dialogo(dialogo))
        ]
        if existente is not None:
            conteudo.append(
                texto_ajuda(
                    f"Este projeto já gerou o orçamento nº {existente.numero}. Gerar de novo "
                    "faz um orçamento novo (o antigo continua salvo)."
                )
            )
            acoes.append(
                ft.TextButton(
                    f"Abrir o nº {existente.numero}",
                    on_click=lambda ev: self.app.fechar_dialogo(
                        dialogo, lambda: self.app.abrir_orcamento(existente)
                    ),
                )
            )
        acoes.append(
            ft.FilledButton(
                "Gerar orçamento",
                icon=ft.Icons.REQUEST_QUOTE,
                on_click=lambda ev: self.app.fechar_dialogo(
                    dialogo,
                    lambda: self._gerar_orcamento(escolha.value or "kit", bool(instalacao.value)),
                ),
            )
        )
        dialogo = ft.AlertDialog(
            title="Orçamento do projeto",
            content=ft.Column(conteudo, tight=True, spacing=8, width=460),
            actions=acoes,
        )
        self.app.abrir_dialogo(dialogo)

    def _gerar_orcamento(self, aluminio: str, com_instalacao: bool) -> None:
        try:
            orcamento = orcamento_do_projeto(self.resultado_projeto, aluminio, com_instalacao)
        except ErroDeCalculo as erro:
            self.app.avisar(str(erro), erro=True)
            return
        orcamento = self.app.dados.salvar_orcamento(orcamento)
        self.projeto.orcamento = orcamento.numero
        self.app.dados.salvar_projeto(self.projeto)
        try:
            total = calcular_orcamento(orcamento, self.app.tabela, self.app.regras).total
            self.app.avisar(f"Orçamento nº {orcamento.numero} gerado: {formatar_reais(total)}.")
        except ErroDeCalculo as erro:
            self.app.avisar(
                f"Orçamento nº {orcamento.numero} gerado, mas falta preço: {erro}", erro=True
            )
        self.app.abrir_orcamento(orcamento)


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
