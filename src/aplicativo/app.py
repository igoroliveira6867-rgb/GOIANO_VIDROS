"""Aplicativo da Goiano Vidros: junta as telas, a navegação e os dados."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import flet as ft

from aplicativo import atualizacao
from aplicativo.armazenamento import Armazenamento
from aplicativo.estilo import COR_ERRO, COR_PRINCIPAL
from aplicativo.tela_acompanhamento import Acompanhamento
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_ajustes import TelaAjustes
from aplicativo.tela_atualizacao import Atualizador, gravar_busca_para_teste
from aplicativo.tela_calcular import TelaCalcular
from aplicativo.tela_orcamentos import EditorOrcamento, TelaOrcamentos
from aplicativo.tela_precos import TelaPrecos
from aplicativo.tela_projetos import EditorProjeto, TelaProjetos
from motor import Empresa, Orcamento, Regras, TabelaPrecos
from motor.agenda import Servico
from motor.estrutura import Projeto

PLATAFORMAS_DE_COMPUTADOR = (
    ft.PagePlatform.WINDOWS,
    ft.PagePlatform.MACOS,
    ft.PagePlatform.LINUX,
)
TOQUE_DUPLO = 0.4  # segundos entre os dois toques, no máximo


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
        self.acompanhamento = Acompanhamento(self)

        self.telas = [
            TelaCalcular(self),
            TelaOrcamentos(self),
            TelaProjetos(self),
            TelaAgenda(self),
            TelaPrecos(self),
            TelaAjustes(self),
        ]
        self.aba_atual = 0
        # Telas abertas por cima da aba, na ordem: (o que fazer ao fechar, o editor).
        self._abertas: list[tuple[Callable[[], None] | None, Any]] = []
        self.conteudo = ft.Container(expand=True)
        self._letra_das_abas = 0.0
        self._ultimo_toque = float("-inf")  # em um botão de ``um_toque``

    # ---- início e navegação -------------------------------------------------
    def iniciar(self) -> None:
        page = self.page
        page.title = "Goiano Vidros"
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
                    icon=ft.Icons.CALENDAR_MONTH_OUTLINED,
                    selected_icon=ft.Icons.CALENDAR_MONTH,
                    label="Agenda",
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
        page.on_resize = lambda e: self._ajustar_abas()
        page.add(self.conteudo)
        self._ajustar_abas()
        self.mostrar_aba(0)
        if self.dados.precos_sao_de_exemplo():
            self.avisar("Os preços são de EXEMPLO. Cadastre os valores reais na aba Preços.")
        if atualizacao.pode_instalar_sozinho():
            page.run_task(self.atualizador.procurar_ao_abrir)
        self.acompanhamento.mudou()  # manda aos clientes o que faltou da última vez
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

    def _ajustar_abas(self) -> None:
        """Encolhe a letra das abas para "Orçamentos" caber inteiro no celular estreito."""
        largura_da_aba = (self.page.width or 520) / len(self.telas)
        tamanho = round(max(9.0, min(12.0, (largura_da_aba - 4) / 5.5)), 1)
        if tamanho != self._letra_das_abas:
            self._letra_das_abas = tamanho
            self.page.theme = ft.Theme(
                color_scheme_seed=COR_PRINCIPAL,
                navigation_bar_theme=ft.NavigationBarTheme(
                    label_text_style=ft.TextStyle(size=tamanho, letter_spacing=0)
                ),
            )
            self.page.update()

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

    def abrir_view(
        self,
        view: ft.View,
        ao_fechar: Callable[[], None] | None = None,
        editor: Any = None,
    ) -> None:
        """Abre uma tela por cima (com seta de voltar).

        O ``editor`` que tiver ``ao_voltar`` é avisado quando a tela de cima dele fecha.
        """
        self._abertas.append((ao_fechar, editor))
        self.page.views.append(view)
        self.page.update()

    def fechar_view(self) -> None:
        """Fecha a tela de cima (seta de voltar, botão voltar do Android ou "Salvar")."""
        if len(self.page.views) <= 1:
            return
        self.page.views.pop()
        ao_fechar = self._abertas.pop()[0] if self._abertas else None
        if ao_fechar:
            ao_fechar()
        self.reler_tela()
        self.page.update()

    @property
    def tela_da_frente(self) -> Any:
        """O editor de cima ou, sem nenhum aberto, a aba."""
        return self._abertas[-1][1] if self._abertas else self.telas[self.aba_atual]

    def reler_tela(self) -> None:
        """O editor que está na frente pega dos dados o que mudou fora dele."""
        editor = self.tela_da_frente
        if hasattr(editor, "ao_voltar"):
            editor.ao_voltar()

    def _voltar_ate(self, ja_aberto: Callable[[Any], bool]) -> bool:
        """Se a tela pedida já está aberta embaixo de outras, volta até ela.

        Orçamento, projeto e serviço abrem um ao outro. Com a mesma coisa aberta duas
        vezes, a tela de baixo gravaria os dados velhos por cima dos novos.
        """
        for posicao, (_, editor) in enumerate(self._abertas):
            if editor is not None and ja_aberto(editor):
                while len(self._abertas) > posicao + 1:
                    self.fechar_view()
                return True
        return False

    def _atualizar_lista(self) -> None:
        """Depois de fechar um editor: a lista da aba mostra o que mudou."""
        if isinstance(self.telas[self.aba_atual], (TelaOrcamentos, TelaProjetos, TelaAgenda)):
            self.mostrar_aba(self.aba_atual)

    def abrir_orcamento(self, orcamento: Orcamento) -> None:
        if orcamento.numero and self._voltar_ate(
            lambda e: isinstance(e, EditorOrcamento) and e.orc.numero == orcamento.numero
        ):
            return
        editor = EditorOrcamento(self, orcamento)

        def ao_fechar() -> None:
            editor.ao_fechar()
            self._atualizar_lista()

        self.abrir_view(editor.view(), ao_fechar, editor)

    def abrir_projeto(self, projeto: Projeto) -> None:
        """Abre o editor de arrastar e montar (no computador, com a janela maximizada)."""
        if self._voltar_ate(lambda e: isinstance(e, EditorProjeto) and e.projeto.id == projeto.id):
            return
        editor = EditorProjeto(self, projeto)

        def ao_fechar() -> None:
            editor.ao_fechar()
            self._atualizar_lista()

        self.abrir_view(editor.view(), ao_fechar, editor)
        editor.depois_de_abrir()

    def abrir_servico(self, servico: Servico, novo: bool = False) -> None:
        """Abre um serviço da agenda (``novo``: ainda não foi marcado)."""
        if self._voltar_ate(
            lambda e: (
                isinstance(e, EditorServico) and (e.servico.id == servico.id or (novo and e.novo))
            )
        ):
            return
        editor = EditorServico(self, servico, novo)

        def ao_fechar() -> None:
            editor.ao_fechar()
            self._atualizar_lista()

        self.abrir_view(editor.view(), ao_fechar, editor)

    # ---- dados ----------------------------------------------------------------
    def atualizar_tabela(self, tabela: TabelaPrecos) -> None:
        self.tabela = tabela
        self.dados.salvar_tabela(tabela)

    def atualizar_ajustes(self, regras: Regras, empresa: Empresa) -> None:
        self.regras, self.empresa = regras, empresa
        self.dados.salvar_regras(regras)
        self.dados.salvar_empresa(empresa)

    # ---- mensagens e compartilhamento ------------------------------------
    def abrir_dialogo(self, dialogo: ft.DialogControl) -> None:
        """Abre uma janelinha (ou um aviso) com a tela de baixo já atualizada.

        Depois de um toque, o Flet só atualiza a tela sozinho se nada foi atualizado no
        meio, e abrir uma janelinha conta: sem isto, o que mudou na tela não aparecia.

        Cuida também do toque duplo. Se o segundo chega ao botão, a janelinha já fechou e ele
        não faz mais nada ("Pôr" colocava duas ferragens). Se cai no fundo escuro, que ainda
        está sumindo, o Flet entendia "voltar" e saía da tela de baixo: por isso ``modal``
        (só os botões e o voltar do Android fecham).
        """
        if hasattr(dialogo, "modal"):  # os avisos não têm
            dialogo.modal = True
        if isinstance(dialogo, ft.AlertDialog):
            dialogo.scrollable = True  # com o teclado do celular aberto, sobra pouca altura
            if (self.page.width or 520) < 600 and dialogo.inset_padding is None:
                dialogo.inset_padding = ft.Padding.symmetric(horizontal=16, vertical=24)
        for botao in getattr(dialogo, "actions", ()):
            botao.on_click = _com_ela_aberta(dialogo, botao.on_click)
        self.page.update()
        self.page.show_dialog(dialogo)

    def fechar_dialogo(
        self, dialogo: ft.DialogControl, depois: Callable[[], None] | None = None
    ) -> None:
        """Fecha esta janelinha e atualiza a tela de baixo (mude a tela antes de chamar).

        Abrir uma tela tem que ser no ``depois``, que espera a janelinha sumir: no mesmo
        instante, ela ficava presa embaixo da tela nova e aparecia de novo ao voltar.
        (``page.pop_dialog`` fecha a última que abriu, que pode ser um aviso, e não esta.)
        """
        if not dialogo.open:
            return
        if depois is not None:
            ao_sumir = dialogo.on_dismiss  # do Flet: tira a janelinha da lista dele

            async def sumiu(e) -> None:
                await ao_sumir(e)
                depois()
                self.page.update()

            dialogo.on_dismiss = sumiu
        dialogo.open = False
        self.page.update()

    def um_toque(self, ao_tocar: Callable[[Any], None]) -> Callable[[Any], None]:
        """Para o botão que tira uma linha da lista ou passa de fase: toque duplo vale por um.

        Quando chega o segundo toque, a linha de baixo (ou a outra fase) já está no lugar.
        """

        def tocar(e) -> None:
            if time.monotonic() - self._ultimo_toque > TOQUE_DUPLO:
                ao_tocar(e)
                self._ultimo_toque = time.monotonic()

        return tocar

    def avisar(
        self, mensagem: str, erro: bool = False, desfazer: Callable[[], None] | None = None
    ) -> None:
        """Mostra um aviso embaixo, que some sozinho. Com ``desfazer``, ganha esse botão."""
        tempo = 6000 if desfazer else 4000 if erro else 3000
        self.abrir_dialogo(
            ft.SnackBar(
                ft.Text(mensagem),
                bgcolor=COR_ERRO if erro else None,
                duration=max(tempo, 60 * len(mensagem)),  # dá tempo de ler os compridos
                action="Desfazer" if desfazer else None,
                on_action=(lambda e: desfazer()) if desfazer else None,
                persist=False,
            )
        )

    async def copiar(
        self, texto: str, aviso: str = "Texto copiado. É só colar no WhatsApp."
    ) -> bool:
        """Copia e avisa. Devolve se deu certo."""
        for tentativa in range(3):
            await asyncio.sleep(0.2 * tentativa)
            try:
                await self.servico_copiar.set(texto)
            except Exception:  # no Windows, outro programa pode estar usando o "copiar"
                continue
            self.avisar(aviso)
            return True
        self.avisar("Não consegui copiar. Tente de novo.", erro=True)
        return False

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
            self.avisar("Não foi possível abrir o link neste aparelho.", erro=True)


def _com_ela_aberta(
    janelinha: ft.DialogControl, ao_tocar: Callable[[Any], Any]
) -> Callable[[Any], Any]:
    return lambda e: ao_tocar(e) if janelinha.open else None


def main(page: ft.Page) -> None:
    AppGoiano(page, Armazenamento()).iniciar()
