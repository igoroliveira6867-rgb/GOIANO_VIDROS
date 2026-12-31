"""Aplicativo da Goiano Vidros: junta as telas, a navegação e os dados."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import flet as ft

from aplicativo import atualizacao
from aplicativo.armazenamento import Armazenamento
from aplicativo.estilo import COR_ERRO, COR_PRINCIPAL
from aplicativo.sincronia import Chegada, juntar_digitado
from aplicativo.tela_acompanhamento import Acompanhamento
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_ajustes import TelaAjustes
from aplicativo.tela_atualizacao import Atualizador, gravar_busca_para_teste
from aplicativo.tela_calcular import TelaCalcular
from aplicativo.tela_copias import Copiador
from aplicativo.tela_orcamentos import EditorOrcamento, TelaOrcamentos
from aplicativo.tela_precos import TelaPrecos
from aplicativo.tela_projetos import EditorProjeto, TelaProjetos
from aplicativo.tela_sincronia import Sincronia
from motor import Empresa, Orcamento, Regras, TabelaPrecos
from motor.agenda import Servico
from motor.estrutura import Projeto
from motor.manutencao import para_avisar

PLATAFORMAS_DE_COMPUTADOR = (
    ft.PagePlatform.WINDOWS,
    ft.PagePlatform.MACOS,
    ft.PagePlatform.LINUX,
)
TOQUE_DUPLO = 0.4  # segundos entre os dois toques, no máximo
JANELINHA_SUMINDO = 1.0  # segundos: ao fechar, a última coisa que ela faz ainda está por vir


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
        self.copiador = Copiador(self)
        self.sincronia = Sincronia(self)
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
        self.icones_da_agenda = (
            ft.Icon(ft.Icons.CALENDAR_MONTH_OUTLINED),
            ft.Icon(ft.Icons.CALENDAR_MONTH),
        )
        self._dia_da_conta: date | None = None  # do número em cima deles
        # Telas abertas por cima da aba, na ordem: (o que fazer ao fechar, o editor).
        self._abertas: list[tuple[Callable[[], None] | None, Any]] = []
        self.conteudo = ft.Container(expand=True)
        self._letra_das_abas = 0.0
        self._ultimo_toque = float("-inf")  # em um botão de ``um_toque``
        self._janelinhas: list[ft.DialogControl] = []  # as que abriram (sem os avisos)
        self._ultima_fechou = float("-inf")

    # ---- início e navegação -------------------------------------------------
    def iniciar(self) -> None:
        page = self.page
        page.title = "Goiano Vidros"
        page.theme_mode = ft.ThemeMode.LIGHT
        # Os textos que são do Flutter ("Voltar", o relógio, copiar e colar) saem em português.
        portugues = ft.Locale("pt", "BR")
        page.locale_configuration = ft.LocaleConfiguration([portugues], portugues)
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
                    icon=self.icones_da_agenda[0],
                    selected_icon=self.icones_da_agenda[1],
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
        page.on_app_lifecycle_state_change = self.sincronia.mudou_de_estado
        page.add(self.conteudo)
        self._ajustar_abas()
        self.mostrar_aba(0)
        if self.dados.precos_sao_de_exemplo():
            self.avisar("Os preços são de EXEMPLO. Cadastre os valores reais na aba Preços.")
        if atualizacao.pode_instalar_sozinho():
            page.run_task(self.atualizador.procurar_ao_abrir)
        self.sincronia.chamar()  # manda o que faltou da última vez e recebe o que mudou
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
        self.contar_manutencoes()
        self.page.update()
        self.copiador.avisar_estragados()  # se um arquivo não abre, foi agora que se descobriu

    def contar_manutencoes(self) -> None:
        """O número na aba Agenda: quantos clientes falta avisar da manutenção."""
        self._dia_da_conta = date.today()
        quantos = len(para_avisar(self.dados.lembretes(), self._dia_da_conta))
        for icone in self.icones_da_agenda:
            icone.badge = str(quantos) if quantos else None

    def conferir_o_dia(self) -> None:
        """Voltou para a tela no outro dia: a Agenda e o número na aba já não são os mesmos."""
        if self._dia_da_conta == date.today():
            return
        if self.tem_janelinha:  # a tela não pode mudar por baixo dela
            self.contar_manutencoes()
        else:
            self.reler_tela()
        self.page.update()

    def abrir_ajustes(self) -> None:
        self.mostrar_aba(next(n for n, tela in enumerate(self.telas) if tela.titulo == "Ajustes"))

    def atualizar_barra(self) -> None:
        """Botões da barra de cima: os da aba atual e os avisos (versão nova, sem internet)."""
        tela = self.telas[self.aba_atual]
        acoes = tela.acoes() if hasattr(tela, "acoes") else []
        avisos = (self.atualizador.acao_da_barra(), self.sincronia.acao_da_barra())
        self.page.appbar.actions = [*filter(None, avisos), *acoes]

    def abrir_view(
        self,
        view: ft.View,
        ao_fechar: Callable[[], None] | None = None,
        editor: Any = None,
    ) -> None:
        """Abre uma tela por cima (com seta de voltar).

        O ``editor`` pode ter ``guardar`` (salva o que está digitado) e ``reler`` (pega dos dados
        o que mudou fora dele: quando a tela de cima fecha e quando chega alguma coisa de outro
        aparelho). ``reler`` devolve ``False`` quando o que ele mostra foi excluído.
        """
        self.guardar_tela()  # só a tela da frente pode ter coisa por salvar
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

    def voltar_para_a_aba(self) -> None:
        """Fecha tudo o que está aberto por cima dela."""
        while self._abertas:
            self.fechar_view()

    @property
    def tela_da_frente(self) -> Any:
        """O editor de cima ou, sem nenhum aberto, a aba."""
        return self._abertas[-1][1] if self._abertas else self.telas[self.aba_atual]

    def guardar_tela(self) -> None:
        """Salva o que está digitado na tela da frente."""
        editor = self.tela_da_frente
        if hasattr(editor, "guardar"):
            editor.guardar()

    def reler_tela(self) -> None:
        """A tela da frente pega dos dados o que mudou fora dela."""
        tela = self.tela_da_frente
        if hasattr(tela, "reler"):
            tela.reler()
        self.contar_manutencoes()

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

    @property
    def tem_janelinha(self) -> bool:
        """Uma janelinha guarda o registro como ele estava quando ela abriu.

        Enquanto houver uma, os dados não podem mudar por baixo: ao tocar em "Salvar", ela
        gravaria o antigo por cima.
        """
        self._janelinhas = [janelinha for janelinha in self._janelinhas if janelinha.open]
        sumindo = time.monotonic() - self._ultima_fechou < JANELINHA_SUMINDO
        return bool(self._janelinhas) or sumindo

    def dados_mudaram(self, chegada: Chegada) -> None:
        """Chegou alguma coisa de outro aparelho: as telas abertas mostram.

        A aba só se refaz se usa o que chegou (``mostra``). As outras se fazem ao abrir.
        """
        if chegada.tem("precos", "regras", "empresa"):
            self.tabela = self.dados.carregar_tabela()
            self.regras = self.dados.carregar_regras()
            self.empresa = self.dados.carregar_empresa()
        # Primeiro todas releem: ao fechar, cada uma salva o que tem.
        editores = [editor for _, editor in self._abertas]
        existe = [editor.reler() if hasattr(editor, "reler") else True for editor in editores]
        if False in existe:
            posicao = existe.index(False)
            while len(self._abertas) > posicao:
                self.fechar_view()
            o_que_e = editores[posicao].o_que_e
            self.avisar(f"{o_que_e[0].upper()}{o_que_e[1:]} foi excluído em outro aparelho.")
        elif not editores and chegada.tem(*self.tela_da_frente.mostra):
            self.reler_tela()
        self.contar_manutencoes()
        self.page.update()

    def abrir_orcamento(self, orcamento: Orcamento) -> None:
        if self._voltar_ate(lambda e: isinstance(e, EditorOrcamento) and e.orc.id == orcamento.id):
            return
        # Quem chamou pode ter lido o orçamento antes de chegar uma mudança de outro aparelho.
        editor = EditorOrcamento(self, self.dados.orcamento_de_id(orcamento.id) or orcamento)
        self.abrir_view(editor.view(), editor.ao_fechar, editor)

    def abrir_projeto(self, projeto: Projeto) -> None:
        """Abre o editor de arrastar e montar (no computador, com a janela maximizada)."""
        if self._voltar_ate(lambda e: isinstance(e, EditorProjeto) and e.projeto.id == projeto.id):
            return
        editor = EditorProjeto(self, self.dados.obter_projeto(projeto.id) or projeto)
        self.abrir_view(editor.view(), editor.ao_fechar, editor)
        editor.depois_de_abrir()

    def abrir_servico(self, servico: Servico, novo: bool = False) -> None:
        """Abre um serviço da agenda (``novo``: ainda não foi marcado)."""
        if self._voltar_ate(
            lambda e: (
                isinstance(e, EditorServico) and (e.servico.id == servico.id or (novo and e.novo))
            )
        ):
            return
        editor = EditorServico(self, self.dados.obter_servico(servico.id) or servico, novo)
        self.abrir_view(editor.view(), editor.ao_fechar, editor)

    # ---- dados ----------------------------------------------------------------
    def atualizar_tabela(self, tabela: TabelaPrecos, antes: TabelaPrecos | None = None) -> None:
        """Salva os preços. ``antes``: os que a tela mostrava antes de a pessoa mexer.

        Se outro aparelho mudou outros preços enquanto isso, ficam as mudanças dos dois.
        """
        self.tabela = juntar_digitado(antes, tabela, self.tabela)
        self.dados.salvar_tabela(self.tabela)

    def atualizar_ajustes(
        self, regras: Regras, empresa: Empresa, antes: tuple[Regras, Empresa] | None = None
    ) -> None:
        """Salva os ajustes e a empresa. ``antes``: como em ``atualizar_tabela``."""
        regras_antes, empresa_antes = antes or (None, None)
        self.regras = juntar_digitado(regras_antes, regras, self.regras)
        self.empresa = juntar_digitado(empresa_antes, empresa, self.empresa)
        self.dados.salvar_regras(self.regras)
        self.dados.salvar_empresa(self.empresa)
        self.contar_manutencoes()  # o prazo pode ter mudado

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
        if not isinstance(dialogo, ft.SnackBar):
            self._janelinhas.append(dialogo)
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
        self._ultima_fechou = time.monotonic()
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

    async def abrir_link(self, url: str) -> bool:
        """Abre no navegador ou no WhatsApp. Se não deu, avisa e devolve ``False``."""
        try:
            await self.servico_links.launch_url(url)
        except Exception:
            self.avisar("Não foi possível abrir o link neste aparelho.", erro=True)
            return False
        return True


def _com_ela_aberta(
    janelinha: ft.DialogControl, ao_tocar: Callable[[Any], Any]
) -> Callable[[Any], Any]:
    return lambda e: ao_tocar(e) if janelinha.open else None


def main(page: ft.Page) -> None:
    AppGoiano(page, Armazenamento()).iniciar()
