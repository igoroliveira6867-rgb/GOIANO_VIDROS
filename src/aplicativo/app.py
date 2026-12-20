"""Aplicativo da Goiano Vidros: junta as telas, a navegação e os dados."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import flet as ft

from aplicativo import atualizacao
from aplicativo.armazenamento import Armazenamento
from aplicativo.estilo import COR_ERRO, COR_PRINCIPAL
from aplicativo.tela_ajustes import TelaAjustes
from aplicativo.tela_atualizacao import Atualizador, gravar_busca_para_teste
from aplicativo.tela_calcular import TelaCalcular
from aplicativo.tela_orcamentos import EditorOrcamento, TelaOrcamentos
from aplicativo.tela_precos import TelaPrecos
from aplicativo.tela_projetos import EditorProjeto, TelaProjetos
from motor import Empresa, Orcamento, Regras, TabelaPrecos
from motor.estrutura import Estrutura

PLATAFORMAS_DE_COMPUTADOR = (
    ft.PagePlatform.WINDOWS,
    ft.PagePlatform.MACOS,
    ft.PagePlatform.LINUX,
)


class AppGoiano:
    def __init__(self, page: ft.Page, dados: Armazenamento) -> None:
        self.page = page
        self.dados = dados
        self.tabela = dados.carregar_tabela()
        self.regras = dados.carregar_regras()
        self.empresa = dados.carregar_empresa()

        # Serviços do celular (compartilhar, abrir links, copiar)
        self.servico_compartilhar = ft.Share()
        self.servico_links = ft.UrlLauncher()
        self.servico_copiar = ft.Clipboard()
        self.servico_arquivos = ft.FilePicker()
        self.atualizador = Atualizador(self)

        self.telas = [
            TelaCalcular(self),
            TelaOrcamentos(self),
            TelaProjetos(self),
            TelaPrecos(self),
            TelaAjustes(self),
        ]
        self.aba_atual = 0
        self._ao_fechar: list[Callable[[], None] | None] = []
        self.conteudo = ft.Container(expand=True)

    # ---- início e navegação -------------------------------------------------
    def iniciar(self) -> None:
        page = self.page
        page.title = "Goiano Vidros"
        page.theme = ft.Theme(color_scheme_seed=COR_PRINCIPAL)
        page.theme_mode = ft.ThemeMode.LIGHT
        page.padding = 0
        self.ajustar_janela()
        page.appbar = ft.AppBar(
            title=ft.Text("Goiano Vidros"),
            bgcolor=COR_PRINCIPAL,
            color=ft.Colors.WHITE,
        )
        page.navigation_bar = ft.NavigationBar(
            destinations=[
                ft.NavigationBarDestination(
                    icon=ft.Icons.CALCULATE_OUTLINED,
                    selected_icon=ft.Icons.CALCULATE,
                    label="Calcular",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.RECEIPT_LONG_OUTLINED,
                    selected_icon=ft.Icons.RECEIPT_LONG,
                    label="Orçamentos",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.ARCHITECTURE_OUTLINED,
                    selected_icon=ft.Icons.ARCHITECTURE,
                    label="Projetos",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.PRICE_CHANGE_OUTLINED,
                    selected_icon=ft.Icons.PRICE_CHANGE,
                    label="Preços",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icons.SETTINGS_OUTLINED,
                    selected_icon=ft.Icons.SETTINGS,
                    label="Ajustes",
                ),
            ],
            on_change=lambda e: self.mostrar_aba(e.control.selected_index),
        )
        page.on_view_pop = lambda e: self.fechar_view()
        page.add(self.conteudo)
        self.mostrar_aba(0)
        if self.dados.precos_sao_de_exemplo():
            self.avisar("Os preços são de EXEMPLO. Cadastre os valores reais na aba Preços.")
        if atualizacao.pode_instalar_sozinho():
            page.run_task(self.atualizador.procurar_ao_abrir)
        self._testes_automaticos()

    def _testes_automaticos(self) -> None:
        """Ganchos do teste automático do instalador (workflow "Instalador Windows").

        ``GOIANO_TESTE_PROCURAR``: grava num JSON o resultado da procura no GitHub.
        ``GOIANO_TESTE_ATUALIZAR_COM``: atualiza com o instalador indicado, como o
        botão faria (o aplicativo fecha, o instalador instala e abre de novo).
        """
        arquivo = os.environ.pop("GOIANO_TESTE_PROCURAR", "")
        if arquivo:
            self.page.run_thread(gravar_busca_para_teste, Path(arquivo))
        instalador = os.environ.pop("GOIANO_TESTE_ATUALIZAR_COM", "")
        if instalador:
            self.page.run_task(self.atualizador.instalar_e_fechar, Path(instalador))

    def ajustar_janela(self) -> None:
        """No computador (Windows, Mac, Linux), abre numa janela do jeito do celular.

        As telas foram feitas para celular; esticadas na tela toda ficam ruins.
        A altura cabe numa tela de notebook de 768 pixels com a barra de tarefas.
        """
        page = self.page
        if page.web or page.platform not in PLATAFORMAS_DE_COMPUTADOR:
            return
        page.window.width = 520
        page.window.height = 720
        page.window.min_width = 380
        page.window.min_height = 560
        page.window.alignment = ft.Alignment.CENTER

    def mostrar_aba(self, indice: int) -> None:
        self.aba_atual = indice
        tela = self.telas[indice]
        self.page.navigation_bar.selected_index = indice
        self.page.appbar.title = ft.Text(
            "Goiano Vidros" if indice == 0 else f"Goiano Vidros · {tela.titulo}"
        )
        self.atualizar_barra()
        self.page.floating_action_button = (
            tela.botao_flutuante() if hasattr(tela, "botao_flutuante") else None
        )
        self.conteudo.content = tela.construir()
        self.page.update()

    def atualizar_barra(self) -> None:
        """Botões da barra de cima: os da aba atual e o aviso de versão nova."""
        tela = self.telas[self.aba_atual]
        acoes = tela.acoes() if hasattr(tela, "acoes") else []
        aviso = self.atualizador.acao_da_barra()
        self.page.appbar.actions = [aviso, *acoes] if aviso else acoes

    def abrir_view(self, view: ft.View, ao_fechar: Callable[[], None] | None = None) -> None:
        """Abre uma tela por cima (com seta de voltar)."""
        self._ao_fechar.append(ao_fechar)
        self.page.views.append(view)
        self.page.update()

    def fechar_view(self) -> None:
        """Fecha a tela de cima (seta de voltar, botão voltar do Android ou "Salvar")."""
        if len(self.page.views) <= 1:
            return
        self.page.views.pop()
        ao_fechar = self._ao_fechar.pop() if self._ao_fechar else None
        if ao_fechar:
            ao_fechar()
        self.page.update()

    def abrir_orcamento(self, orcamento: Orcamento) -> None:
        editor = EditorOrcamento(self, orcamento)

        def ao_fechar() -> None:
            editor.ao_fechar()
            if self.aba_atual == 1:
                self.mostrar_aba(1)  # atualiza a lista

        self.abrir_view(editor.view(), ao_fechar)

    def abrir_projeto(self, projeto: Estrutura) -> None:
        """Abre o editor de arrastar e montar (no computador, com a janela maximizada)."""
        editor = EditorProjeto(self, projeto)

        def ao_fechar() -> None:
            editor.ao_fechar()
            if isinstance(self.telas[self.aba_atual], TelaProjetos):
                self.mostrar_aba(self.aba_atual)  # atualiza a lista

        self.abrir_view(editor.view(), ao_fechar)
        editor.depois_de_abrir()

    # ---- dados ----------------------------------------------------------------
    def atualizar_tabela(self, tabela: TabelaPrecos) -> None:
        self.tabela = tabela
        self.dados.salvar_tabela(tabela)

    def atualizar_ajustes(self, regras: Regras, empresa: Empresa) -> None:
        self.regras, self.empresa = regras, empresa
        self.dados.salvar_regras(regras)
        self.dados.salvar_empresa(empresa)

    # ---- mensagens e compartilhamento ------------------------------------
    def avisar(self, mensagem: str, erro: bool = False) -> None:
        self.page.show_dialog(
            ft.SnackBar(
                ft.Text(mensagem),
                bgcolor=COR_ERRO if erro else None,
                duration=4000 if erro else 3000,
            )
        )

    async def copiar(self, texto: str) -> None:
        await self.servico_copiar.set(texto)
        self.avisar("Texto copiado. É só colar no WhatsApp.")

    async def compartilhar(self, texto: str) -> None:
        """Abre o menu de compartilhar do celular (WhatsApp, e-mail...)."""
        try:
            await self.servico_compartilhar.share_text(texto)
        except Exception:  # navegador sem suporte: copia o texto
            await self.copiar(texto)

    async def abrir_link(self, url: str) -> None:
        try:
            await self.servico_links.launch_url(url)
        except Exception:
            self.avisar("Não foi possível abrir o WhatsApp.", erro=True)


def main(page: ft.Page) -> None:
    AppGoiano(page, Armazenamento()).iniciar()
