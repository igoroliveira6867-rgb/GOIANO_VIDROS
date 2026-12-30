"""Aba Projetos: montar estruturas de vidro arrastando peças para o vão.

A aba lista os projetos salvos. Um projeto tem uma ou mais estruturas (a sala,
a cozinha...), escolhidas nas abas em cima do desenho. O editor abre por cima
(no computador, com a janela maximizada):

* à esquerda, o que dá para arrastar, em três listas: as peças (Light Holder,
  portas, janelas, vidro fixo, bandeira), os alumínios (até uma beirada ou entre
  dois vidros) e as ferragens (até o lugar delas no vidro). Um clique, sem
  arrastar, põe no lugar de costume;
* no meio, o desenho do vão (``desenho_projeto.DesenhoDoVao``). Clique numa peça
  para escolher; arraste para mudar de lugar. Num alumínio (A1...) ou numa
  ferragem (F1...), o clique abre a janelinha com a medida certa e o "Tirar";
* à direita, a peça escolhida (com o transpasse, que muda o desenho na hora), a
  fixação (parafuso, silicone ou nada, com a conta dos três), o resultado, a
  estrutura, o alumínio e as ferragens, e os dados do projeto.

Tudo é salvo sozinho a cada mudança. "Prancha (PDF)" gera a prancha com o
desenho, as medidas de corte e a memória de cálculo; "Orçamento" gera um
orçamento com uma linha para cada estrutura (alumínio em kit ou em barra).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo.desenho_projeto import (
    ALTURA_CARTAO,
    ARRASTADO,
    COLA,
    COR_SITUACAO,
    FERRAGEM,
    ICONE_SITUACAO,
    LARGURA_CARTAO,
    LINHA,
    PARAFUSO,
    TEXTO_SITUACAO,
    Arrastado,
    DesenhoDoVao,
    arrastavel,
    icone_da_ferragem,
    icone_do_perfil,
    miniatura,
)
from aplicativo.estilo import (
    COR_ERRO,
    COR_SECUNDARIA,
    campo_decimal,
    campo_inteiro,
    texto_ajuda,
    titulo_secao,
)
from aplicativo.sincronia import nome_do_registro
from aplicativo.tela_orcamentos import situacao_colorida
from motor import ErroDeCalculo, Orcamento, calcular_orcamento, formatar_reais, ler_numero
from motor.agenda import Servico
from motor.estrutura import (
    ESPESSURAS,
    FIXAR,
    LIMITES_PARAMETROS,
    NAO_PASSA,
    OK,
    PERFIS_TRILHO,
    ROTULOS_PARAMETROS,
    SUBSTRATOS,
    TIPOS_MODULO,
    Bandeira,
    Beirada,
    Estrutura,
    FerragemColocada,
    FerragemManual,
    Modulo,
    OpcaoFixacao,
    Parametros,
    PerfilManual,
    Projeto,
    ResultadoEstrutura,
    ResultadoProjeto,
    beirada_de_costume,
    beiradas_da_peca,
    calcular_projeto,
    distribuir_larguras,
    ferragem_de_costume,
    medida_do_perfil,
    numero,
    orcamento_do_projeto,
)
from motor.estrutura.calculo import (
    FERRAGEM_PU,
    centimetros,
    nome_com_vias,
    quantos_conectores,
)
from motor.estrutura.prancha import gerar_prancha, nome_arquivo_prancha
from motor.estrutura.projeto import PERFIL_TUBO
from motor.estrutura.tipos import TUBO_BANDEIRA
from motor.precos import FERRAGENS, PERFIS

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

# As três listas do que se arrasta para o desenho.
LISTAS = {"peca": "Peças", "perfil": "Alumínio", "ferragem": "Ferragens"}

# Peças: chave, nome curto e explicação.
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
# Os mais usados primeiro (depois, os que a empresa criou e o resto).
PRIMEIROS_PERFIS = (
    "perfil_u",
    "perfil_u_10",
    "mao_amiga",
    "tubo_50x50",
    "cadeirinha",
    "transpasse",
)
PRIMEIRAS_FERRAGENS = (
    "puxador",
    "fechadura_correr",
    "fechadura_vidro",
    "conector_bandeira",
    "dobradica",
    "trinco",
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
NOMES_LADO_PERFIL = {
    "cima": "Em cima",
    "baixo": "Embaixo",
    "esquerda": "Na lateral esquerda",
    "direita": "Na lateral direita",
}
NOMES_MODO_ALUMINIO = {
    "auto": "Automático + os que eu colocar",
    "manual": "Só os que eu colocar",
}
NOMES_MODO_FERRAGENS = {
    "auto": "Automáticas + as que eu colocar",
    "manual": "Só as que eu colocar",
}
NOMES_FIXACAO = {"parafuso": "Parafusos", "pu": "Silicone", "nada": "Nada"}
# Onde se escolhe a fixação: chave da comparação, título e atributo da ``Estrutura``.
FIXACOES = (
    ("baixo", "Embaixo", "fixar_baixo"),
    ("laterais", "Nas laterais", "fixar_laterais"),
)
NOMES_CORTE = {
    "medidas": "Lista de medidas (kit ou já cortado)",
    "barras": "Otimizar o corte em barras",
}
NOMES_LADO = {"esquerda": "Esquerda", "direita": "Direita"}
NOMES_ABERTURA = {"esquerda": "Esquerda", "direita": "Direita", "centro": "Centro (abre no meio)"}

PASSO_TRANSPASSE = 5  # mm: o que o transpasse muda a cada passo ao deslizar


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


def _curto(valor: float) -> str:
    """Para um campo: até duas casas e sem o ponto de milhar, que seria lido como decimal."""
    return numero(valor, 2).replace(".", "").rstrip("0").rstrip(",")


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


def nome_curto(nome: str, criado: bool) -> str:
    """O nome que cabe no cartão: sem o que está entre parênteses no fim ("Kit pivô").

    O que a empresa criou fica inteiro: "Puxador (preto)" não é o "Puxador (branco)".
    """
    return nome if criado else re.sub(r" \(.*\)$", "", nome)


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
            on_change=lambda e: self.reler(),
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
        self.reler()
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

    def reler(self) -> None:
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
        self.reler()
        self.app.avisar("Projeto duplicado.")

    def _confirmar_exclusao(self, projeto: Projeto) -> None:
        def excluir(e) -> None:
            self.app.dados.excluir_projeto(projeto.id)
            self.reler()
            self.app.avisar("Projeto excluído.")
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title="Excluir projeto?",
            content=ft.Text(f"“{projeto.nome}” será apagado. Isso não pode ser desfeito."),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Excluir", on_click=excluir, style=ft.ButtonStyle(color=COR_ERRO)),
            ],
        )
        self.app.abrir_dialogo(dialogo)


# ---------------------------------------------------------------------------
# Editor: arrastar e montar
# ---------------------------------------------------------------------------


class EditorProjeto:
    LARGURA_PALETA = 2 * LARGURA_CARTAO + 8 + 24  # dois cartões por linha
    LARGURA_PAINEL = 380
    LARGURA_MINIMA_LADO_A_LADO = 1100

    def __init__(self, app: AppGoiano, projeto: Projeto) -> None:
        self.app = app
        self.page = app.page
        self.projeto = projeto
        self.excluido = False
        self.indice = 0  # a estrutura escolhida (aba em cima do desenho)
        self.selecionado: int | None = None  # índice do módulo; -1 = bandeira
        self.resultado_projeto: ResultadoProjeto | None = None
        self.resultado: ResultadoEstrutura | None = None
        self.erro = ""
        self.larguras: list[int] = []
        self.historico: list[tuple[dict[str, Any], int]] = []
        self._antes_de_deslizar: tuple[dict[str, Any], int] | None = None
        self._antigo_ao_redimensionar = None
        self.largo = self._tela_larga()

        self.titulo = ft.Text(self.projeto.nome)
        self.botao_desfazer = ft.IconButton(
            ft.Icons.UNDO, tooltip="Desfazer", on_click=self._desfazer, disabled=True
        )
        self.situacao = ft.Container()
        self.barra_estruturas = ft.Row(
            spacing=6, scroll=ft.ScrollMode.AUTO, vertical_alignment=ft.CrossAxisAlignment.CENTER
        )
        self.lista_aberta = "peca"  # qual das ``LISTAS`` aparece
        self.paleta = ft.Column(spacing=8)
        self.desenho = DesenhoDoVao(self)
        self.secao_peca = ft.Column(spacing=10)
        self.secao_fixacao = ft.Column(spacing=2)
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
        if not self.largo:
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
        self.guardar()
        if self._no_computador():
            self.page.window.maximized = False

    def guardar(self) -> None:
        if not self.excluido:
            self.app.dados.salvar_projeto(self.projeto)

    @property
    def o_que_e(self) -> str:
        return nome_do_registro("projetos", self.projeto.para_dict())

    def reler(self) -> bool:
        """Pega o que mudou fora desta tela: o projeto, os preços ou os ajustes.

        Devolve se o projeto ainda existe.
        """
        agora = self.app.dados.obter_projeto(self.projeto.id)
        if agora is None:
            self.excluido = True
            return False
        if agora != self.projeto:
            aberta = self.e.id
            ids = [estrutura.id for estrutura in agora.estruturas]
            self.projeto = agora
            self.indice = ids.index(aberta) if aberta in ids else 0
            # Desfazer voltaria também o que a outra pessoa fez.
            self.historico.clear()
            self._antes_de_deslizar = None
            self._conferir_escolhida()
            self._atualizar_campos()
        elif self._calculado_com == (self.app.tabela, self.app.regras):
            return True  # nada mudou: não mexe no desenho
        self._preencher_paleta()
        self._mostrar()
        return True

    def _no_computador(self) -> bool:
        return not self.page.web and self.page.platform.is_desktop()

    def _tela_larga(self) -> bool:
        return (self.page.width or 1280) >= self.LARGURA_MINIMA_LADO_A_LADO

    def _ao_redimensionar(self, e) -> None:
        largo = self._tela_larga()
        if largo != self.largo:
            self.largo = largo
            self._montar_corpo()
        else:
            self.desenho.redesenhar()
        self.page.update()

    # ---- montagem da tela ------------------------------------------------------------
    def _montar_corpo(self) -> None:
        self._preencher_paleta()
        barra = self._barra_do_vao()
        self.desenho.redesenhar()
        painel = [
            self._cartao(self.secao_peca),
            self._cartao(self.secao_fixacao, titulo="Fixação: com e sem parafuso"),
            self._cartao(self.secao_resultado),
            self._cartao(self.secao_vao, titulo="Estrutura: vão, vidro e paredes"),
            self._cartao(self.secao_materiais, titulo="Alumínio e ferragens"),
            self._cartao(self.secao_projeto, titulo="Projeto"),
        ]
        if self.largo:
            # O selo (OK, NÃO PASSA) fica com as abas, que rolam: assim ele sempre cabe.
            estruturas = ft.Container(
                ft.Row(
                    [ft.Container(self.barra_estruturas, expand=True), self.situacao], spacing=10
                ),
                padding=ft.Padding.only(left=12, right=12, top=8),
            )
            self.corpo.content = ft.Row(
                [
                    ft.Container(
                        self.paleta, width=self.LARGURA_PALETA, padding=ft.Padding.all(12)
                    ),
                    ft.VerticalDivider(width=1),
                    ft.Column(
                        [
                            estruturas,
                            barra,
                            self.desenho.area,
                            ft.Container(
                                self.desenho.legenda,
                                padding=ft.Padding.symmetric(horizontal=12),
                            ),
                        ],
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
                    self.paleta,
                    self.barra_estruturas,
                    barra,
                    self.desenho.area,
                    self.desenho.legenda,
                    *painel,
                    ft.Container(height=40),
                ],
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

    # ---- as listas do que se arrasta ---------------------------------------------------
    def _preencher_paleta(self) -> None:
        """Peças, alumínio ou ferragens: uma lista de cada vez."""
        toque = "clique" if self.largo else "toque"
        dica_final = None
        if self.lista_aberta == "peca":
            ajuda = f"Arraste para o vão, ou {toque} para pôr no fim."
            cartoes = [
                self._cartao_da_paleta("peca", chave, nome, f"{nome}: {descricao}")
                for chave, nome, descricao in PALETA
            ]
            dica_final = "Porta 4 folhas que correm todas: use o Light Holder com 4 folhas."
        elif self.lista_aberta == "perfil":
            ajuda = (
                "Arraste até uma beirada, ou para o meio de dois vidros. "
                f"Com um {toque}, vai para a peça escolhida."
            )
            criados = self.app.tabela.nomes_perfis
            cartoes = [
                self._cartao_da_paleta("perfil", chave, nome_curto(nome, chave in criados), nome)
                for chave, nome in self._perfis().items()
            ]
        else:
            ajuda = (
                "Arraste até o lugar no vidro. "
                f"Com um {toque}, vai para a peça escolhida, no lugar de costume."
            )
            criadas = self.app.tabela.nomes_ferragens
            cartoes = [
                self._cartao_da_paleta("ferragem", chave, nome_curto(nome, chave in criadas), nome)
                for chave, nome in self._ferragens().items()
            ]
        topo = [self._abas_da_paleta(), texto_ajuda(ajuda)]
        if self.largo:
            final = [texto_ajuda(dica_final, italic=True)] if dica_final else []
            self.paleta.controls = [
                *topo,
                ft.Column(
                    [ft.Row(cartoes, wrap=True, spacing=8, run_spacing=8), *final],
                    spacing=10,
                    scroll=ft.ScrollMode.AUTO,
                    expand=True,
                ),
            ]
        else:
            self.paleta.controls = [*topo, ft.Row(cartoes, scroll=ft.ScrollMode.AUTO, spacing=8)]

    def _abas_da_paleta(self) -> ft.Control:
        def aba(chave: str, nome: str) -> ft.Control:
            aberta = chave == self.lista_aberta
            return ft.Container(
                ft.Text(
                    nome,
                    size=12,
                    weight=ft.FontWeight.W_600,
                    color=ft.Colors.WHITE if aberta else LINHA,
                    no_wrap=True,
                ),
                bgcolor=LINHA if aberta else None,
                border_radius=ft.BorderRadius.all(6),
                padding=ft.Padding.symmetric(vertical=8 if self.largo else 10),
                alignment=ft.Alignment.CENTER,
                expand=True,
                ink=True,
                on_click=lambda e: self._abrir_lista(chave),
            )

        return ft.Container(
            ft.Row([aba(chave, nome) for chave, nome in LISTAS.items()], spacing=0),
            border=ft.Border.all(1, LINHA),
            border_radius=ft.BorderRadius.all(7),
        )

    def _abrir_lista(self, chave: str) -> None:
        self.lista_aberta = chave
        self._preencher_paleta()

    def _cartao_da_paleta(self, o_que: str, chave: str, nome: str, dica: str) -> ft.Control:
        altura = ALTURA_CARTAO[o_que]

        def figura() -> ft.Control:
            if o_que == "peca":
                return miniatura(chave)
            return icone_do_perfil(chave) if o_que == "perfil" else icone_da_ferragem(chave)

        cartao = ft.Container(
            ft.Column(
                [
                    ft.Container(figura(), height=altura - 42, alignment=ft.Alignment.CENTER),
                    ft.Text(
                        nome,
                        size=11,
                        text_align=ft.TextAlign.CENTER,
                        max_lines=2,
                        overflow=ft.TextOverflow.ELLIPSIS,
                    ),
                ],
                spacing=0,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            width=LARGURA_CARTAO,
            height=altura,
            padding=ft.Padding.symmetric(horizontal=4, vertical=4),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(8),
            bgcolor=ft.Colors.SURFACE,
            ink=True,
            tooltip=dica,
            on_click=lambda e: self._tocar_na_lista(o_que, chave),
        )
        flutuando = ft.Container(
            figura(),
            padding=ft.Padding.all(6),
            bgcolor="#CCFFFFFF",
            border=ft.Border.all(
                1.5, {"perfil": ARRASTADO, "ferragem": FERRAGEM}.get(o_que, LINHA)
            ),
            border_radius=ft.BorderRadius.all(8),
        )
        # No computador a lista rola para baixo e o desenho fica do lado; no celular ela
        # rola para o lado e o desenho fica embaixo.
        direcao = ft.Axis.HORIZONTAL if self.largo else ft.Axis.VERTICAL
        arrastado = Arrastado(o_que, chave, LARGURA_CARTAO, altura)
        return arrastavel(arrastado, cartao, flutuando, direcao)

    def _perfis(self) -> dict[str, str]:
        """Os alumínios que dá para colocar: os cadastrados e os criados pela empresa."""
        tabela = self.app.tabela
        chaves = [*PRIMEIROS_PERFIS, *tabela.nomes_perfis, *PERFIS, *tabela.aluminio]
        return {chave: self.nome_do_perfil(chave) for chave in dict.fromkeys(chaves)}

    def _ferragens(self) -> dict[str, str]:
        """As ferragens que dá para colocar (o silicone sai da fixação escolhida)."""
        tabela = self.app.tabela
        chaves = [*PRIMEIRAS_FERRAGENS, *tabela.nomes_ferragens, *FERRAGENS, *tabela.ferragens]
        nomes = {chave: tabela.nome_ferragem(chave) for chave in dict.fromkeys(chaves)}
        nomes.pop(FERRAGEM_PU, None)
        return nomes

    def nome_do_perfil(self, chave: str) -> str:
        # O preço do trilho do Light Holder é por via, mas ele se põe inteiro na peça.
        return self.app.tabela.nome_perfil(chave).replace(" (por via)", "")

    def nome_da_ferragem(self, chave: str) -> str:
        return self.app.tabela.nome_ferragem(chave)

    def _tocar_na_lista(self, o_que: str, chave: str) -> None:
        """Clique (sem arrastar): a peça vai para o fim do vão; o alumínio e a ferragem,
        para a peça escolhida, no lugar de costume."""
        if o_que == "peca":
            if chave == "bandeira":
                self.adicionar_bandeira()
            else:
                self._inserir(chave, len(self.e.modulos))
            return
        alvo = self.selecionado
        if alvo is None and len(self.e.modulos) == 1 and not self.e.bandeira:
            alvo = 0  # só tem uma peça: é ela
        if self.resultado is None or not self.resultado.paineis:
            self.avisar_sem_vidro()
        elif alvo is None:
            self.app.avisar(
                "Escolha antes uma peça no desenho (clique nela), ou arraste até o lugar certo."
            )
        elif o_que == "perfil":
            beirada = beirada_de_costume(self.resultado, alvo, chave)
            self.soltar_perfil(Arrastado("perfil", chave), beirada)
        else:
            manual = ferragem_de_costume(self.resultado, alvo, chave)
            if manual is not None:
                self.soltar_ferragem(Arrastado("ferragem", chave), alvo, manual)

    def _barra_do_vao(self) -> ft.Control:
        medidas = [self.campo_largura, ft.Text("×"), self.campo_altura]
        if not self.largo:  # celular: em duas linhas, sem espaço que estica
            return ft.Column(
                [
                    ft.Row(medidas, spacing=8),
                    ft.Row([self.campo_espessura, self.situacao], spacing=12),
                ],
                spacing=10,
            )
        return ft.Container(
            ft.Row(
                [*medidas, self.campo_espessura],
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
            width=120,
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
            campo = campo_decimal(rotulo, _curto(valor), sufixo=unidade)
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
            label="Alumínio desta estrutura",
            value=e.aluminio,
            options=_opcoes(NOMES_MODO_ALUMINIO),
            on_select=lambda ev: self._mudar_estrutura(aluminio=ev.control.value),
            dense=True,
            text_size=14,
        )
        self.campo_modo_ferragens = ft.Dropdown(
            label="Ferragens desta estrutura",
            value=e.modo_ferragens,
            options=_opcoes(NOMES_MODO_FERRAGENS),
            on_select=lambda ev: self._mudar_estrutura(modo_ferragens=ev.control.value),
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
        self.secao_materiais = ft.Column(
            [
                largura_toda(self.campo_modo_aluminio),
                largura_toda(self.campo_modo_ferragens),
                texto_ajuda(
                    "Automático: o aplicativo põe os perfis e as ferragens de cada peça e soma "
                    "os que você colocar. Um puxador, por exemplo, fica no lugar do automático. "
                    "Só os que eu colocar: a lista fica só com o que está marcado no desenho "
                    "(A1, A2... e F1, F2...)."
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
        self.guardar()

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
        self.campo_modo_ferragens.value = e.modo_ferragens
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
            campo.value = _curto(e.parametros.get(chave, getattr(padroes, chave)))

    # ---- mudanças -----------------------------------------------------------------
    def _mudar(self, acao: Callable[[], None], selecionar: int | None | str = "manter") -> None:
        """Guarda para desfazer, aplica, recalcula, redesenha e salva."""
        self._guardar((self.projeto.para_dict(), self.indice))
        acao()
        if selecionar != "manter":
            self.selecionado = selecionar  # type: ignore[assignment]
        self._depois_de_mudar()

    def _guardar(self, antes: tuple[dict[str, Any], int]) -> None:
        """Guarda como o projeto estava, para o "Desfazer"."""
        self.historico.append(antes)
        del self.historico[:-60]

    def _depois_de_mudar(self) -> None:
        self._mostrar()
        self.guardar()

    def _mostrar(self) -> None:
        """Calcula e desenha de novo."""
        self.botao_desfazer.disabled = not self.historico
        self.linha_barra.visible = self.projeto.corte_aluminio == "barras"
        self._calcular()
        self._preencher_peca()
        self._preencher_estruturas()
        self.desenho.redesenhar()

    def _desfazer(self, e=None) -> None:
        if not self.historico:
            return
        dados, indice = self.historico.pop()
        self.projeto = Projeto.de_dict(dados)
        self.indice = min(indice, len(self.projeto.estruturas) - 1)
        self._conferir_escolhida()
        self._atualizar_campos()
        self._depois_de_mudar()

    def _conferir_escolhida(self) -> None:
        """A peça escolhida pode não existir mais."""
        if self.selecionado is not None and self.selecionado >= len(self.e.modulos):
            self.selecionado = None
        if self.selecionado == -1 and not self.e.bandeira:
            self.selecionado = None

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
        self.desenho.redesenhar()

    def _nova_estrutura(self, e=None) -> None:
        atual = self.e
        nova = Estrutura(
            nome=self.projeto.nome_nova_estrutura(),
            espessura=atual.espessura,
            cor_vidro=atual.cor_vidro,
            cor_perfis=atual.cor_perfis,
            fixacao_cima=atual.fixacao_cima,
            fixacao_lateral=atual.fixacao_lateral,
            fixar_baixo=atual.fixar_baixo,
            fixar_laterais=atual.fixar_laterais,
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
            def aplicar() -> None:
                del self.projeto.estruturas[self.indice]
                self.indice = max(0, self.indice - 1)

            self._mudar(aplicar, None)
            self._atualizar_campos()
            self.app.avisar("Estrutura excluída (dá para desfazer).")
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title="Excluir estrutura?",
            content=ft.Text(f"“{self.e.nome}” sai do projeto."),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda ev: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Excluir", on_click=excluir, style=ft.ButtonStyle(color=COR_ERRO)),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _mudar_vao(self, largura: int | None = None, altura: int | None = None) -> None:
        if largura is not None and largura != self.e.largura:
            self._mudar(lambda: setattr(self.e, "largura", largura))
        elif altura is not None and altura != self.e.altura:
            self._mudar(lambda: setattr(self.e, "altura", altura))

    def _mudar_parametro(self, chave: str) -> None:
        campo = self.campos_parametros[chave]
        padrao = getattr(Parametros(), chave)
        texto = (campo.value or "").strip()
        try:
            valor = float(ler_numero(texto))
        except ValueError:
            valor = None
        atual = self.e.parametros.get(chave, padrao)
        minimo, maximo = LIMITES_PARAMETROS[chave]
        if valor is None or not minimo <= valor <= maximo:
            campo.value = _curto(atual)
            if texto:
                rotulo, unidade = ROTULOS_PARAMETROS[chave]
                self.app.avisar(
                    f"{rotulo}: use de {_curto(minimo)} a {_curto(maximo)} {unidade}.", erro=True
                )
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

    # peças
    def soltar_peca(self, arrastado: Arrastado, posicao: int) -> None:
        """Uma peça solta no desenho: nova (da lista) ou mudando de lugar."""
        if arrastado.de is not None:
            self._mover(arrastado.de[0], posicao)
        elif arrastado.chave == "bandeira":
            self.adicionar_bandeira()
        else:
            self._inserir(arrastado.chave, posicao)

    def _inserir(self, tipo: str, posicao: int) -> None:
        if tipo in TIPOS_MODULO:
            self._mudar(lambda: self.e.modulos.insert(posicao, Modulo(tipo)), posicao)

    def _mover(self, origem: int, destino: int) -> None:
        """Leva a peça para antes da que está em ``destino`` (o fim = quantas peças tem)."""
        if destino in (origem, origem + 1) or not 0 <= origem < len(self.e.modulos):
            self.escolher(origem)
            return
        final = destino - 1 if destino > origem else destino

        def aplicar() -> None:
            modulo = self.e.modulos.pop(origem)
            self.e.modulos.insert(final, modulo)

        self._mudar(aplicar, final)

    def _remover(self, indice: int) -> None:
        self._mudar(lambda: self.e.modulos.pop(indice), None)

    def adicionar_bandeira(self) -> None:
        if self.e.bandeira:
            self.escolher(-1)
            return
        altura = max(150, min(500, self.e.altura // 5))
        self._mudar(lambda: setattr(self.e, "bandeira", Bandeira(altura=altura)), -1)

    def _remover_bandeira(self, e=None) -> None:
        self._mudar(lambda: setattr(self.e, "bandeira", None), None)

    def selecionar(self, indice: int | None) -> None:
        """Clique numa peça do desenho: escolhe; de novo na mesma, deixa de escolher."""
        self.selecionado = None if self.selecionado == indice else indice
        self._preencher_peca()
        self.desenho.redesenhar()

    def escolher(self, indice: int) -> None:
        if self.selecionado != indice:
            self.selecionar(indice)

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

    def _trocar_juncao(self, juncao: str) -> None:
        bandeira = self.e.bandeira
        if bandeira and juncao != bandeira.juncao_usada:
            self._mudar(lambda: bandeira.trocar_juncao(juncao))

    # ---- cálculo -------------------------------------------------------------------
    def _calcular(self) -> None:
        """Calcula todas as estruturas (e o plano de corte do projeto todo)."""
        self._calculado_com = (self.app.tabela, self.app.regras)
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
        self._preencher_fixacao()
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
                    "Clique numa peça do desenho para mudar a largura, as folhas, o transpasse e "
                    "onde o trilho fica preso. Arraste para mudar de lugar. Num alumínio (A1) ou "
                    "numa ferragem (F1), o clique abre a medida e o botão de tirar."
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
                        indice, tipo=ev.control.value, folhas=0, sem_ferragens=[]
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
            controles += self._campos_transpasse(indice, padrao)
        if tipo.correr:
            apoios = dict(NOMES_APOIO)
            juncao = self.e.bandeira.juncao_usada if self.e.bandeira else ""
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
        controles += self._o_que_nao_passa(indice)
        controles += self._secao_ferragens_da_peca(indice)
        controles += self._secao_aluminio_da_peca(indice)
        return controles

    def _o_que_nao_passa(self, alvo: int) -> list[ft.Control]:
        """As verificações da peça que pedem atenção (todas ficam no Resultado)."""
        if not self.resultado:
            return []
        return [
            self._linha_verificacao(verificacao)
            for verificacao in self.resultado.verificacoes_do_modulo(alvo)
            if verificacao.situacao != OK
        ]

    def _campos_transpasse(self, indice: int, padrao: int) -> list[ft.Control]:
        """O transpasse: deslizar mexe no desenho na hora; no campo vai a medida exata."""
        modulo = self.e.modulos[indice]
        atual = padrao if modulo.transpasse is None else modulo.transpasse
        maximo = max(200, -(-atual // PASSO_TRANSPASSE) * PASSO_TRANSPASSE)
        titulo = ft.Text(f"Transpasse entre as folhas: {atual} mm", weight=ft.FontWeight.W_600)
        campo = self._campo_mm(
            "Medida exata",
            modulo.transpasse,
            lambda v: self._mudar_modulo(indice, transpasse=v),
            dica=f"padrão: {padrao}",
            ajuda=f"Vazio = padrão ({padrao} mm, muda em Ajustes > Modelos).",
        )

        def deslizou(ev) -> None:
            if self._antes_de_deslizar is None:
                self._antes_de_deslizar = (self.projeto.para_dict(), self.indice)
            modulo.transpasse = round(ev.control.value)
            titulo.value = f"Transpasse entre as folhas: {modulo.transpasse} mm"
            campo.value = str(modulo.transpasse)
            self._calcular()
            self.desenho.redesenhar()

        def parou(ev) -> None:
            antes, self._antes_de_deslizar = self._antes_de_deslizar, None
            if antes is not None and antes[0] != self.projeto.para_dict():
                self._guardar(antes)
                self._depois_de_mudar()

        return [
            titulo,
            ft.Row(
                [
                    ft.Text("0", size=11, color=COR_SECUNDARIA),
                    ft.Slider(
                        min=0,
                        max=maximo,
                        divisions=maximo // PASSO_TRANSPASSE,
                        value=atual,
                        label="{value} mm",
                        on_change=deslizou,
                        on_change_end=parou,
                        expand=True,
                        tooltip="Deslize para ver o transpasse mudar no desenho",
                    ),
                    ft.Text(f"{maximo} mm", size=11, color=COR_SECUNDARIA),
                ],
                spacing=0,
            ),
            campo,
        ]

    def _campos_bandeira(self) -> list[ft.Control]:
        bandeira = self.e.bandeira
        juncao = bandeira.juncao_usada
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
                    value=juncao,
                    options=_opcoes(NOMES_JUNCAO),
                    on_select=lambda ev: self._trocar_juncao(ev.control.value),
                    dense=True,
                )
            ),
        ]
        if juncao == "perfil_u":
            controles.append(
                texto_ajuda(
                    "Perfil U: o vidro fixo de baixo e a bandeira encaixam num perfil U "
                    "(como sempre foi)."
                )
            )
        elif juncao == "tubo":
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
        controles += self._o_que_nao_passa(-1)
        controles += self._secao_ferragens_da_peca(-1)
        controles += self._secao_aluminio_da_peca(-1)
        return controles

    # ---- alumínio e ferragens que a pessoa coloca ---------------------------------------
    def _lista_perfis(self, alvo: int) -> list[PerfilManual] | None:
        """Os alumínios colocados numa peça (-1 = bandeira)."""
        dona = self._dona(alvo)
        return dona.perfis if dona else None

    def _lista_ferragens(self, alvo: int) -> list[FerragemManual] | None:
        dona = self._dona(alvo)
        return dona.ferragens if dona else None

    def _dona(self, alvo: int) -> Modulo | Bandeira | None:
        if alvo == -1:
            return self.e.bandeira
        return self.e.modulos[alvo] if 0 <= alvo < len(self.e.modulos) else None

    def avisar_sem_vidro(self) -> None:
        self.app.avisar("Ponha antes uma porta, janela ou vidro no vão.")

    def soltar_perfil(self, arrastado: Arrastado, beirada: Beirada) -> None:
        """Um alumínio solto numa beirada (ou entre dois vidros): novo ou mudando de lugar."""
        novo = PerfilManual(arrastado.chave, beirada.lado, encontro=beirada.encontro)
        self._por_no_lugar(arrastado.de, beirada.modulo, novo, self._lista_perfis)

    def soltar_ferragem(self, arrastado: Arrastado, alvo: int, manual: FerragemManual) -> None:
        self._por_no_lugar(arrastado.de, alvo, manual, self._lista_ferragens)

    def _por_no_lugar(
        self,
        de: tuple[int, int] | None,
        alvo: int,
        novo: PerfilManual | FerragemManual,
        lista_da_peca: Callable[[int], list | None],
    ) -> None:
        """Põe um alumínio ou uma ferragem na peça ``alvo``.

        ``de``: já estava no desenho (a peça e a posição na lista dela) e só muda de lugar.
        """
        destino = lista_da_peca(alvo)
        if destino is None:
            return
        if self._ja_tem_tubo(alvo, novo, de[1] if de and de[0] == alvo else None):
            return
        if de is None:
            self._mudar(lambda: destino.append(novo), alvo)
            return
        origem, posicao = lista_da_peca(de[0]), de[1]
        if origem is None or not 0 <= posicao < len(origem):
            return
        if isinstance(novo, PerfilManual):
            novo.ajuste_mm = origem[posicao].ajuste_mm
        if de[0] == alvo and origem[posicao] == novo:
            self.escolher(alvo)  # soltou no mesmo lugar
            return

        def mudar() -> None:
            if de[0] == alvo:
                origem[posicao] = novo
            else:
                origem.pop(posicao)
                destino.append(novo)

        self._mudar(mudar, alvo)

    def _ja_tem_tubo(self, alvo: int, novo: Any, menos: int | None = None) -> bool:
        """O tubo 5 × 5 embaixo da bandeira é a junção dela com as peças: vai um só.

        ``menos``: a posição do que está mudando (não conta).
        """
        if alvo != -1 or not isinstance(novo, PerfilManual):
            return False
        tubo = (PERFIL_TUBO, "baixo")
        outros = [p for i, p in enumerate(self.e.bandeira.perfis) if i != menos]
        if (novo.perfil, novo.lado) != tubo or tubo not in [(p.perfil, p.lado) for p in outros]:
            return False
        self.app.avisar("O tubo 5 × 5 já está entre a bandeira e as peças de baixo.")
        return True

    def _tirar(self, alvo: int, lista: list, posicao: int) -> None:
        if 0 <= posicao < len(lista):
            self._mudar(lambda: lista.pop(posicao), alvo)

    def _tirar_automatica(self, alvo: int, chave: str) -> None:
        """A peça fica sem esta ferragem automática (dá para pôr de volta)."""
        self._mudar(lambda: self.e.modulos[alvo].sem_ferragens.append(chave), alvo)

    def _por_de_volta(self, alvo: int, chave: str) -> None:
        self._mudar(lambda: self.e.modulos[alvo].sem_ferragens.remove(chave), alvo)

    def _linha_colocada(
        self,
        etiqueta: str,
        cor: str,
        nome: str,
        detalhe: str,
        botao: tuple[str, str, Callable[[Any], None]],
        ao_abrir: Callable[[Any], None] | None = None,
    ) -> ft.Control:
        """Uma linha das listas de alumínio e ferragens: o clique abre a janelinha."""
        icone, dica, ao_tocar = botao
        return ft.Row(
            [
                ft.Container(
                    ft.Row(
                        [
                            ft.Text(etiqueta, color=cor, weight=ft.FontWeight.BOLD, width=28),
                            ft.Column(
                                [
                                    ft.Text(nome, size=13),
                                    ft.Text(detalhe, size=12, color=COR_SECUNDARIA),
                                ],
                                spacing=0,
                                expand=True,
                            ),
                        ],
                        spacing=4,
                    ),
                    expand=True,
                    padding=ft.Padding.symmetric(vertical=4),
                    border_radius=ft.BorderRadius.all(6),
                    ink=ao_abrir is not None,
                    on_click=ao_abrir,
                    tooltip="Mudar" if ao_abrir else None,
                ),
                ft.IconButton(
                    icone,
                    tooltip=dica,
                    icon_color=COR_ERRO if icone == ft.Icons.DELETE_OUTLINE else None,
                    on_click=self.app.um_toque(ao_tocar),
                ),
            ],
            spacing=0,
        )

    def _secao_aluminio_da_peca(self, alvo: int) -> list[ft.Control]:
        lista, r = self._lista_perfis(alvo), self.resultado
        if lista is None:
            return []
        colocados = {p.posicao: p for p in r.perfis_colocados if p.modulo == alvo} if r else {}
        controles: list[ft.Control] = [
            ft.Divider(height=8),
            ft.Text("Alumínio que você colocou", weight=ft.FontWeight.W_600),
        ]
        if not lista:
            controles.append(
                texto_ajuda("Nenhum. Arraste da lista até uma beirada ou entre dois vidros.")
            )
        for posicao, manual in enumerate(lista):
            colocado = colocados.get(posicao)
            onde = self._nome_do_lugar(manual)
            medida = colocado.medida if colocado else "não cabe mais: mude o lugar"
            vias = colocado.vias if colocado else 1
            controles.append(
                self._linha_colocada(
                    colocado.etiqueta if colocado else "–",
                    ARRASTADO,
                    nome_com_vias(self.nome_do_perfil(manual.perfil), vias),
                    f"{onde} · {medida}",
                    (
                        ft.Icons.DELETE_OUTLINE,
                        "Tirar este alumínio",
                        lambda e, p=posicao: self._tirar(alvo, lista, p),
                    ),
                    lambda e, p=posicao: self.abrir_perfil(alvo, p),
                )
            )
        controles.append(
            ft.TextButton(
                "Pôr alumínio", icon=ft.Icons.ADD, on_click=lambda e: self.abrir_perfil(alvo)
            )
        )
        if r and alvo >= 0 and self.e.modulos[alvo].tipo_modulo.correr:
            com_mao = {p.encontro for p in lista if p.perfil == "mao_amiga" and p.lado == "entre"}
            faltam = [e.numero for e in r.encontros_da_peca(alvo) if e.numero not in com_mao]
            if faltam:
                controles.append(
                    ft.TextButton(
                        "Mão amiga entre todos os vidros"
                        if len(faltam) > 1
                        else "Mão amiga entre os vidros",
                        icon=ft.Icons.ADD,
                        on_click=lambda e: self._mudar(
                            lambda: lista.extend(
                                PerfilManual("mao_amiga", "entre", encontro=n) for n in faltam
                            ),
                            alvo,
                        ),
                    )
                )
        return controles

    @staticmethod
    def _nome_do_lugar(manual: PerfilManual) -> str:
        if manual.lado == "entre":
            return f"Entre os vidros {manual.encontro} e {manual.encontro + 1}"
        return NOMES_LADO_PERFIL[manual.lado]

    def _secao_ferragens_da_peca(self, alvo: int) -> list[ft.Control]:
        """As colocadas (F1, F2...), as automáticas e as automáticas que a pessoa tirou."""
        lista, r = self._lista_ferragens(alvo), self.resultado
        if lista is None:
            return []
        colocadas = {f.posicao: f for f in r.ferragens_colocadas if f.modulo == alvo} if r else {}
        controles: list[ft.Control] = [
            ft.Divider(height=8),
            ft.Text("Ferragens", weight=ft.FontWeight.W_600),
        ]
        for posicao, manual in enumerate(lista):
            colocada = colocadas.get(posicao)
            vidro = r.paineis[colocada.painel].codigo if colocada else f"{manual.vidro}º vidro"
            controles.append(
                self._linha_colocada(
                    colocada.etiqueta if colocada else "–",
                    FERRAGEM,
                    self.nome_da_ferragem(manual.ferragem),
                    f"{vidro} · {(colocada or manual).lugar}",
                    (
                        ft.Icons.DELETE_OUTLINE,
                        "Tirar esta ferragem",
                        lambda e, p=posicao: self._tirar(alvo, lista, p),
                    ),
                    lambda e, p=posicao: self.abrir_ferragem(alvo, p),
                )
            )
        automaticas = r.automaticas_da_peca.get(alvo, {}) if r else {}
        for chave, quantas in automaticas.items():
            controles.append(
                self._linha_colocada(
                    f"{quantas}×",
                    COR_SECUNDARIA,
                    self.nome_da_ferragem(chave),
                    "automática" if quantas == 1 else "automáticas",
                    (
                        ft.Icons.DELETE_OUTLINE,
                        "Tirar desta peça",
                        lambda e, c=chave: self._tirar_automatica(alvo, c),
                    ),
                )
            )
        for chave in self.e.modulos[alvo].sem_ferragens if alvo >= 0 else []:
            controles.append(
                self._linha_colocada(
                    "0×",
                    COR_SECUNDARIA,
                    self.nome_da_ferragem(chave),
                    "automática que você tirou",
                    (
                        ft.Icons.UNDO,
                        "Pôr de volta",
                        lambda e, c=chave: self._por_de_volta(alvo, c),
                    ),
                )
            )
        if not lista and not automaticas:
            controles.append(texto_ajuda("Nenhuma. Arraste da lista até o lugar no vidro."))
        controles.append(
            ft.TextButton(
                "Pôr ferragem", icon=ft.Icons.ADD, on_click=lambda e: self.abrir_ferragem(alvo)
            )
        )
        return controles

    # ---- janelinhas do alumínio e da ferragem --------------------------------------------
    def abrir_perfil(self, alvo: int, posicao: int | None = None) -> None:
        """Qual alumínio, em que beirada e o ajuste da medida. Sem ``posicao``: um novo."""
        lista, r = self._lista_perfis(alvo), self.resultado
        if r is None or lista is None or not r.vidros_da_peca(alvo):
            self.avisar_sem_vidro()
            return
        nomes = self._perfis()
        novo = posicao is None
        if novo:
            chave = next(iter(nomes))
            beirada = beirada_de_costume(r, alvo, chave)
            manual = PerfilManual(chave, beirada.lado, encontro=beirada.encontro)
        elif posicao < len(lista):
            manual = lista[posicao]
        else:
            return
        beiradas = {self._chave_do_lugar(b): b for b in beiradas_da_peca(r, alvo)}
        lugares = {
            chave: self._nome_do_lugar(PerfilManual("", b.lado, encontro=b.encontro))
            for chave, b in beiradas.items()
        }
        atual = self._chave_do_lugar(manual)
        lugares.setdefault(atual, f"{self._nome_do_lugar(manual)} (não existe mais)")
        campo_perfil = ft.Dropdown(
            label="Alumínio",
            value=manual.perfil,
            options=_opcoes_dict_com_atual(nomes, manual.perfil),
            dense=True,
        )
        campo_onde = ft.Dropdown(label="Onde", value=atual, options=_opcoes(lugares), dense=True)
        campo_ajuste = ft.TextField(
            label="Ajuste na medida",
            value=str(manual.ajuste_mm) if manual.ajuste_mm else "",
            hint_text="0",
            suffix="mm",
            helper="Para mais ou para menos (ex.: -10).",
            input_filter=ft.InputFilter(
                regex_string=r"^-?[0-9]*$", allow=True, replacement_string=""
            ),
            dense=True,
        )
        medida = ft.Text(weight=ft.FontWeight.W_600)

        def mostrar_medida(ev=None) -> None:
            beirada = beiradas.get(campo_onde.value)
            medida.value = "Escolha outro lugar"
            if beirada:
                ajuste = _inteiro_com_sinal(campo_ajuste.value) or 0
                leva = medida_do_perfil(r, campo_perfil.value, beirada, ajuste)
                if leva.comprimento > 0:
                    vias = f", {leva.vias} vias" if leva.vias > 1 else ""
                    medida.value = f"Medida: {leva.texto}{vias}"

        def trocou_perfil(ev) -> None:
            if novo:  # cada alumínio tem o lugar em que costuma ir
                beirada = beirada_de_costume(r, alvo, campo_perfil.value)
                campo_onde.value = self._chave_do_lugar(beirada)
            mostrar_medida()

        campo_perfil.on_select = trocou_perfil
        campo_onde.on_select = campo_ajuste.on_change = mostrar_medida
        mostrar_medida()

        def salvar(ev=None) -> None:
            lado, _, encontro = campo_onde.value.partition(":")
            mudado = PerfilManual(
                campo_perfil.value,
                lado,
                _inteiro_com_sinal(campo_ajuste.value) or 0,
                int(encontro or 0),
            )
            self._salvar_na_lista(alvo, lista, posicao, mudado)
            self.app.fechar_dialogo(dialogo)

        dialogo = self._janelinha(
            "Pôr alumínio" if novo else self.nome_do_perfil(manual.perfil),
            [largura_toda(campo_perfil), largura_toda(campo_onde), campo_ajuste, medida],
            salvar,
            None if novo else ("Tirar", lambda: self._tirar(alvo, lista, posicao)),
        )
        self.app.abrir_dialogo(dialogo)

    @staticmethod
    def _chave_do_lugar(onde: PerfilManual | Beirada) -> str:
        """ "cima", "esquerda"... ou "entre:2"."""
        return f"entre:{onde.encontro}" if onde.lado == "entre" else onde.lado

    def abrir_automatica(self, ferragem: FerragemColocada) -> None:
        """Clique no puxador (ou na fechadura) que o aplicativo pôs: acertar o lugar ou tirar."""
        self.abrir_ferragem(ferragem.modulo, automatica=ferragem)

    def abrir_ferragem(
        self,
        alvo: int,
        posicao: int | None = None,
        automatica: FerragemColocada | None = None,
    ) -> None:
        """Qual ferragem e o lugar certo dela no vidro. Sem ``posicao``: uma nova.

        ``automatica``: a que o aplicativo pôs; ao salvar, a colocada fica no lugar dela.
        """
        lista, r = self._lista_ferragens(alvo), self.resultado
        vidros = r.vidros_da_peca(alvo) if r else []
        if lista is None or not vidros:
            self.avisar_sem_vidro()
            return
        nomes = self._ferragens()
        if automatica is not None:
            a = automatica
            manual = FerragemManual(a.ferragem, a.vidro, a.lado, a.distancia, a.base, a.altura)
        elif posicao is None:
            manual = ferragem_de_costume(r, alvo, next(iter(nomes)))
        elif posicao < len(lista):
            manual = replace(lista[posicao], vidro=min(lista[posicao].vidro, len(vidros)))
        else:
            return
        campo_ferragem = ft.Dropdown(
            label="Ferragem",
            options=_opcoes_dict_com_atual(nomes, manual.ferragem),
            value=manual.ferragem,
            dense=True,
        )
        campo_vidro = ft.Dropdown(
            label="Vidro, da esquerda para a direita",
            options=[
                ft.DropdownOption(key=str(n), text=f"{n}º vidro ({r.paineis[i].codigo})")
                for n, i in enumerate(vidros, start=1)
            ],
            dense=True,
        )
        campo_distancia = campo_inteiro("Distância", sufixo="mm", expand=True)
        campo_lado = ft.Dropdown(
            label="Medindo da",
            options=_opcoes({"esquerda": "Esquerda", "direita": "Direita"}),
            dense=True,
            width=150,
        )
        campo_altura = campo_inteiro("Altura", sufixo="mm", expand=True)
        campo_base = ft.Dropdown(
            label="Medindo de",
            options=_opcoes({"baixo": "Baixo", "cima": "Cima"}),
            dense=True,
            width=150,
        )

        def preencher(lugar: FerragemManual) -> None:
            campo_vidro.value = str(lugar.vidro)
            campo_distancia.value, campo_lado.value = str(lugar.distancia_mm), lugar.lado
            campo_altura.value, campo_base.value = str(lugar.altura_mm), lugar.base

        preencher(manual)

        def trocou_ferragem(ev) -> None:
            if posicao is None and automatica is None:
                preencher(ferragem_de_costume(r, alvo, campo_ferragem.value))

        campo_ferragem.on_select = trocou_ferragem

        def medida(campo: ft.TextField, maximo: int) -> int | None:
            """A medida do campo; fora do vidro, avisa no campo e devolve None."""
            valor = _inteiro(campo.value)
            certo = valor is not None and valor <= maximo
            campo.error = None if certo else f"De 0 a {maximo} mm"
            return valor if certo else None

        def salvar(ev=None) -> None:
            painel = r.paineis[vidros[int(campo_vidro.value) - 1]]
            distancia = medida(campo_distancia, painel.largura)
            altura = medida(campo_altura, painel.altura)
            if distancia is None or altura is None:
                return
            mudada = FerragemManual(
                campo_ferragem.value,
                int(campo_vidro.value),
                campo_lado.value,
                distancia,
                campo_base.value,
                altura,
            )
            self._salvar_na_lista(alvo, lista, posicao, mudada)
            self.app.fechar_dialogo(dialogo)

        tirar = None
        if posicao is not None:
            tirar = ("Tirar", lambda: self._tirar(alvo, lista, posicao))
        elif automatica is not None:
            quantas = r.automaticas_da_peca.get(alvo, {}).get(automatica.ferragem, 1)
            texto = "Tirar" if quantas == 1 else f"Tirar as {quantas}"
            tirar = (texto, lambda: self._tirar_automatica(alvo, automatica.ferragem))
        titulo = "Pôr ferragem"
        if tirar:
            titulo = self.nome_da_ferragem(manual.ferragem)
        dialogo = self._janelinha(
            titulo,
            [
                largura_toda(campo_ferragem),
                *([largura_toda(campo_vidro)] if len(vidros) > 1 else []),
                ft.Row([campo_distancia, campo_lado], spacing=8),
                ft.Row([campo_altura, campo_base], spacing=8),
                texto_ajuda(
                    "Da beirada do vidro até o meio da ferragem. Confira com a ferragem: "
                    "vidro temperado não dá para furar depois."
                ),
            ],
            salvar,
            tirar,
        )
        self.app.abrir_dialogo(dialogo)

    def _salvar_na_lista(self, alvo: int, lista: list, posicao: int | None, mudado: Any) -> None:
        if self._ja_tem_tubo(alvo, mudado, posicao):
            return
        if posicao is None:
            self._mudar(lambda: lista.append(mudado), alvo)
        elif lista[posicao] != mudado:
            self._mudar(lambda: lista.__setitem__(posicao, mudado), alvo)

    def _janelinha(
        self,
        titulo: str,
        campos: list[ft.Control],
        salvar: Callable[[Any], None],
        tirar: tuple[str, Callable[[], None]] | None,
    ) -> ft.AlertDialog:
        """Janelinha de um alumínio ou de uma ferragem: os campos, "Tirar" e "Salvar"."""

        def ao_tirar(ev) -> None:
            tirar[1]()
            self.app.fechar_dialogo(dialogo)

        acoes: list[ft.Control] = []
        if tirar:
            acoes.append(
                ft.TextButton(tirar[0], on_click=ao_tirar, style=ft.ButtonStyle(color=COR_ERRO))
            )
        acoes += [
            ft.TextButton("Cancelar", on_click=lambda ev: self.app.fechar_dialogo(dialogo)),
            ft.FilledButton("Salvar" if tirar else "Pôr", on_click=salvar),
        ]
        dialogo = ft.AlertDialog(
            title=ft.Text(titulo, size=18),
            content=ft.Column(campos, tight=True, spacing=12, width=380),
            actions=acoes,
        )
        return dialogo

    # ---- painel: fixação -----------------------------------------------------------------
    def _preencher_fixacao(self) -> None:
        """Parafuso, silicone ou nada: a escolha, com a conta dos três ao lado."""
        e, r = self.e, self.resultado
        comparacoes = {c.onde: c for c in r.com_e_sem_parafuso} if r else {}
        pressao = r.parametros.pressao_kgf_m2 if r else Parametros().pressao_kgf_m2
        controles: list[ft.Control] = [
            texto_ajuda(
                "Toque para escolher. O aplicativo faz a conta dos três jeitos: a estrutura "
                f"precisa segurar {numero(pressao).removesuffix(',0')} kgf/m² de vento e "
                "empurrão."
            )
        ]
        for onde, titulo, atributo in FIXACOES:
            comparacao = comparacoes.get(onde)
            controles.append(
                ft.Container(
                    ft.Text(titulo, weight=ft.FontWeight.W_600), padding=ft.Padding.only(top=8)
                )
            )
            for chave in FIXAR:
                controles.append(
                    self._linha_fixacao(
                        chave,
                        comparacao.opcao(chave) if comparacao else None,
                        getattr(e, atributo) == chave,
                        lambda ev, a=atributo, c=chave: self._mudar_estrutura(**{a: c}),
                    )
                )
        da_bandeira = comparacoes.get("bandeira")
        if da_bandeira:
            controles.append(
                ft.Container(
                    ft.Text("Laterais da bandeira", weight=ft.FontWeight.W_600),
                    padding=ft.Padding.only(top=8),
                )
            )
            if da_bandeira.escolhida != e.fixar_laterais:
                texto = "Sempre com parafusos: o peso dela fica pendurado nas laterais."
            else:
                texto = "Igual às laterais que você escolheu."
            controles.append(texto_ajuda(texto))
        self.secao_fixacao.controls = controles

    @staticmethod
    def _linha_fixacao(
        chave: str,
        opcao: OpcaoFixacao | None,
        escolhida: bool,
        ao_escolher: Callable[[Any], None],
    ) -> ft.Control:
        partes: list[ft.Control] = [
            ft.Icon(
                ft.Icons.RADIO_BUTTON_CHECKED if escolhida else ft.Icons.RADIO_BUTTON_UNCHECKED,
                size=20,
                color=LINHA if escolhida else COR_SECUNDARIA,
            )
        ]
        nome = ft.Text(
            NOMES_FIXACAO[chave],
            size=14,
            weight=ft.FontWeight.W_600 if escolhida else None,
        )
        if opcao is None:
            partes.append(nome)
        else:
            cor = COR_SITUACAO[opcao.situacao]
            conta = opcao.texto
            if opcao.aguenta is not None:
                conta = f"segura {numero(opcao.aguenta, 0)} kgf/m² · {conta}"
            partes += [
                ft.Column(
                    [nome, ft.Text(conta, size=12, color=COR_SECUNDARIA)], spacing=0, expand=True
                ),
                ft.Text(
                    TEXTO_SITUACAO[opcao.situacao],
                    size=12,
                    weight=ft.FontWeight.BOLD,
                    color=cor,
                ),
                ft.Icon(ICONE_SITUACAO[opcao.situacao], size=18, color=cor),
            ]
        return ft.Container(
            ft.Row(partes, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding.symmetric(horizontal=6, vertical=5),
            border_radius=ft.BorderRadius.all(8),
            bgcolor="#E3F2FD" if escolhida else None,
            ink=True,
            on_click=ao_escolher,
        )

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
        if r.colagens:
            tubos = sum(i.quantidade for i in r.ferragens if i.ferragem == FERRAGEM_PU)
            controles += [
                ft.Text("Silicone", weight=ft.FontWeight.W_600),
                ft.Text(
                    f"{numero(r.metros_de_pu)} m de cordão · {tubos} tubo{'s' * (tubos != 1)}",
                    size=12,
                    color=COLA,
                ),
            ]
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
                texto_ajuda("Alumínio: só os que você colocar, e ainda não tem nenhum.")
            )
        if r.ferragens:
            controles.append(ft.Text("Ferragens desta estrutura", weight=ft.FontWeight.W_600))
            for item in r.ferragens:
                controles.append(ft.Text(f"{item.quantidade}× {item.descricao}", size=12))
        rp = self.resultado_projeto
        if rp and rp.erro_aluminio:
            controles.append(ft.Text(rp.erro_aluminio, color=COR_ERRO, size=12))
        elif rp and rp.planos_de_corte:
            barras = sum(len(plano.barras) for plano in rp.planos_de_corte)
            metros = _curto(self.projeto.barra_mm / 1000)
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
        dialogo = ft.AlertDialog(
            title=ft.Text(verificacao.titulo, size=16),
            content=ft.Column(
                [ft.Text(verificacao.resumo, weight=ft.FontWeight.BOLD)]
                + [ft.Text(f"• {linha}", size=13) for linha in verificacao.linhas],
                tight=True,
                spacing=6,
                width=520,
                scroll=ft.ScrollMode.AUTO,
            ),
            actions=[ft.TextButton("Fechar", on_click=lambda e: self.app.fechar_dialogo(dialogo))],
        )
        self.app.abrir_dialogo(dialogo)

    # ---- desenho -------------------------------------------------------------------
    def tamanho_do_desenho(self) -> tuple[float, float]:
        """Largura e altura que sobram para o desenho, com as margens das cotas."""
        largura_tela = self.page.width or 1280
        altura_tela = self.page.height or 800
        if self.largo:
            largura = largura_tela - self.LARGURA_PALETA - self.LARGURA_PAINEL - 2
            altura = altura_tela - 56 - 80 - 16 - 46 - 28  # barra de cima, medidas, abas, legenda
        else:
            largura = largura_tela - 28
            altura = min(max(340, altura_tela * 0.6), largura * 1.2)
        return max(largura, 280), max(altura, 300)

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
        metros = _curto(projeto.barra_mm / 1000)
        escolha = ft.RadioGroup(
            value="barra" if projeto.corte_aluminio == "barras" else "kit",
            content=ft.Column(
                [
                    ft.Radio(value="kit", label="Kit: metros de cada pedaço"),
                    ft.Radio(value="barra", label=f"Barra: barras inteiras de {metros} m"),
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
                "das barras, com a sobra, é dividido entre elas."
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
        self.guardar()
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
