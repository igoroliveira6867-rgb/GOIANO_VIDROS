"""Manutenção das instalações: quem avisar, quem já foi avisado e os próximos.

É uma parte da aba Agenda (``ListaDaManutencao``) e um cartão na instalação concluída
(``CartaoDaManutencao``). Quando avisar está em ``motor.manutencao``, e a mensagem, em
``motor.textos``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo.calendario import escolher_dia_antigo
from aplicativo.estilo import (
    COR_PRINCIPAL,
    POR_VEZ,
    botao_mostrar_mais,
    cartao,
    texto_ajuda,
)
from motor import link_whatsapp, texto_manutencao
from motor.agenda import Servico
from motor.datas import dia_relativo, tempo_desde
from motor.manutencao import Lembrete, avisados, para_avisar, proximos, tem_lembrete

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

# Nome, cor, ícone e explicação de cada parte da lista.
PARA_AVISAR = (
    "Para avisar",
    ft.Colors.DEEP_ORANGE_900,
    ft.Icons.NOTIFICATIONS_ACTIVE,
    "Está na hora da manutenção. A mensagem já abre pronta no WhatsApp, é só enviar.",
)
AVISADOS = (
    "Avisados",
    ft.Colors.BLUE_800,
    ft.Icons.MARK_CHAT_READ,
    "Quando o cliente responder, marque a visita.",
)
PROXIMOS = (
    "Próximos",
    ft.Colors.BLUE_GREY_700,
    ft.Icons.EVENT_REPEAT,
    "O aplicativo lembra quando chegar a hora.",
)


# ---------------------------------------------------------------------------
# O que dá para fazer com um lembrete
# ---------------------------------------------------------------------------


def _anotar(
    app: AppGoiano, instalacoes: Iterable[Servico], campo: str, valor: Any
) -> Callable[[], None]:
    """Muda um campo das instalações, e a tela da frente mostra. Devolve o que volta atrás."""
    antes = {servico.id: getattr(servico, campo) for servico in instalacoes}

    def por(valores: dict[str, Any]) -> None:
        servicos = [s for chave in valores if (s := app.dados.obter_servico(chave))]
        for servico in servicos:
            setattr(servico, campo, valores[servico.id])
        app.dados.salvar_servico(*servicos)
        app.reler_tela()

    por(dict.fromkeys(antes, valor))
    return lambda: por(antes)


def _anotar_aviso(app: AppGoiano, lembrete: Lembrete) -> Callable[[], None]:
    """O cliente foi avisado hoje. Basta anotar numa instalação: vale para todas as do lugar."""
    return _anotar(app, lembrete.instalacoes[:1], "aviso_manutencao", date.today())


async def mandar_mensagem(app: AppGoiano, lembrete: Lembrete) -> None:
    """Abre o WhatsApp com a mensagem pronta e anota que o cliente foi avisado."""
    texto = texto_manutencao(lembrete, app.empresa, date.today())
    # Anota antes: com o WhatsApp na frente, o Android pode fechar o aplicativo.
    desfazer = _anotar_aviso(app, lembrete)
    if await app.abrir_link(link_whatsapp(lembrete.cliente.telefone, texto)):
        _passou_para_avisados(app, lembrete, desfazer)
    else:
        desfazer()
        app.page.update()


def _mandar(app: AppGoiano, lembrete: Lembrete) -> None:
    app.page.run_task(mandar_mensagem, app, lembrete)


def _passou_para_avisados(app: AppGoiano, lembrete: Lembrete, desfazer: Callable[[], None]) -> None:
    app.avisar(f"{lembrete.titulo} passou para “{AVISADOS[0]}”.", desfazer=desfazer)


def ja_falei(app: AppGoiano, lembrete: Lembrete) -> None:
    """Avisou de outro jeito: por telefone, ou na loja."""
    _passou_para_avisados(app, lembrete, _anotar_aviso(app, lembrete))


def ainda_nao_avisei(app: AppGoiano, lembrete: Lembrete) -> None:
    com_aviso = [servico for servico in lembrete.instalacoes if servico.aviso_manutencao]
    desfazer = _anotar(app, com_aviso, "aviso_manutencao", None)
    app.avisar(f"{lembrete.titulo}: o aviso foi desmarcado.", desfazer=desfazer)


def nao_lembrar_mais(app: AppGoiano, lembrete: Lembrete) -> None:
    desfazer = _anotar(app, lembrete.instalacoes, "lembrar_manutencao", False)
    app.avisar(f"{lembrete.titulo} saiu dos lembretes de manutenção.", desfazer=desfazer)


def marcar_visita(app: AppGoiano, lembrete: Lembrete) -> None:
    app.abrir_servico(lembrete.manutencao(), novo=True)


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------


def prazo(meses: int) -> str:
    return "1 mês" if meses == 1 else f"{meses} meses"


def _desde_quando(lembrete: Lembrete, hoje: date) -> str:
    """ "Instalado em 31/12/2026 · há 1 ano"."""
    o_que = "Última manutenção" if lembrete.ja_teve else "Instalado"
    tempo = tempo_desde(lembrete.desde, hoje)
    return f"{o_que} em {lembrete.desde:%d/%m/%Y}" + (f" · há {tempo}" if tempo else "")


def _em_que_pe_esta(lembrete: Lembrete, hoje: date) -> str:
    """A visita marcada, quando avisaram ou quando avisar."""
    if lembrete.marcada is not None:
        if lembrete.marcada.data is None:
            return "Manutenção na agenda, sem dia marcado"
        return f"Manutenção marcada: {lembrete.marcada.quando(hoje)}"
    if lembrete.dia <= hoje:
        return "Está na hora de avisar o cliente."
    avisar = f"visar em {lembrete.dia:%d/%m/%Y}"
    if lembrete.avisado_em is None:
        return f"A{avisar}"
    quando = dia_relativo(lembrete.avisado_em, hoje) or f"em {lembrete.avisado_em:%d/%m/%Y}"
    if avisados([lembrete], hoje):
        return f"Avisado {quando}"
    return f"Avisado {quando} · a{avisar}"


# ---------------------------------------------------------------------------
# Na aba Agenda
# ---------------------------------------------------------------------------


class ListaDaManutencao:
    """Um cartão para cada cliente, com a mensagem pronta para mandar."""

    def __init__(self, app: AppGoiano, busca: ft.TextField) -> None:
        self.app = app
        self.busca = busca
        self.quantos = POR_VEZ  # de cada parte
        self.hoje = date.today()

    def controles(self) -> list[ft.Control]:
        self.hoje = date.today()
        meses = self.app.regras.meses_manutencao
        if meses < 1:
            abrir = ft.OutlinedButton(
                "Abrir os Ajustes",
                icon=ft.Icons.SETTINGS,
                on_click=lambda e: self.app.abrir_ajustes(),
            )
            return [self._recado("O lembrete de manutenção está desligado.", abrir)]
        todos = self.app.dados.lembretes()
        antiga = ft.OutlinedButton(
            "Anotar instalação antiga",
            icon=ft.Icons.ADD,
            tooltip="Para os clientes de antes do aplicativo",
            on_click=self._anotar_antiga,
        )
        if not todos:
            recado = (
                f"Nenhuma instalação concluída ainda.\n{prazo(meses)} depois de concluir uma "
                "instalação na agenda, o cliente aparece aqui para você avisar da manutenção."
            )
            return [self._recado(recado, antiga)]
        termo = (self.busca.value or "").strip().lower()
        achados = [
            lembrete
            for lembrete in todos
            if any(termo in servico.texto_de_busca for servico in lembrete.instalacoes)
        ]
        em_cima = ft.ResponsiveRow(
            [self.busca, ft.Row([antiga], col={"xs": 12, "md": 5})],
            spacing=12,
            run_spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        if not achados:
            return [em_cima, self._recado("Ninguém encontrado.")]
        partes = [
            (PARA_AVISAR, para_avisar(achados, self.hoje)),
            (AVISADOS, avisados(achados, self.hoje)),
            (PROXIMOS, proximos(achados, self.hoje)),
        ]
        return [
            em_cima,
            *(
                self._parte(parte, da_parte)
                for parte, da_parte in partes
                if da_parte or (parte is PARA_AVISAR and not termo)
            ),
        ]

    def _recado(self, texto: str, *embaixo: ft.Control) -> ft.Control:
        return ft.Container(
            ft.Column(
                [
                    ft.Icon(ft.Icons.EVENT_REPEAT, size=48, color=ft.Colors.OUTLINE),
                    ft.Text(texto, text_align=ft.TextAlign.CENTER),
                    *embaixo,
                ],
                spacing=16,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.all(24),
            alignment=ft.Alignment.CENTER,
        )

    def _parte(
        self, parte: tuple[str, str, ft.IconData, str], lembretes: list[Lembrete]
    ) -> ft.Control:
        nome, cor, icone, explicacao = parte
        titulo = ft.Text(
            f"{nome} ({len(lembretes)})", size=16, weight=ft.FontWeight.BOLD, color=cor
        )
        controles: list[ft.Control] = [
            ft.Row([ft.Icon(icone, color=cor), titulo], spacing=8),
            texto_ajuda(explicacao if lembretes else "Ninguém para avisar agora."),
        ]
        if lembretes:
            controles.append(
                ft.ResponsiveRow(
                    [self._cartao(lembrete, parte) for lembrete in lembretes[: self.quantos]],
                    spacing=8,
                    run_spacing=8,
                )
            )
        if len(lembretes) > self.quantos:
            controles.append(botao_mostrar_mais(self._mostrar_mais))
        return ft.Column(controles, spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def _mostrar_mais(self) -> None:
        self.quantos += POR_VEZ
        self.app.reler_tela()

    def _cartao(self, lembrete: Lembrete, parte: tuple) -> ft.Control:
        linhas: list[ft.Control] = [
            ft.Text(lembrete.titulo, size=16, weight=ft.FontWeight.W_600),
        ]
        if lembrete.descricao_curta != lembrete.titulo:
            linhas.append(texto_ajuda(lembrete.descricao_curta))
        if lembrete.cliente.endereco:
            linhas.append(texto_ajuda(lembrete.cliente.endereco))
        linhas.append(texto_ajuda(_desde_quando(lembrete, self.hoje)))
        if parte is not PARA_AVISAR:
            linhas.append(
                ft.Text(
                    _em_que_pe_esta(lembrete, self.hoje),
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=COR_PRINCIPAL,
                )
            )
        app = self.app
        mandar = ("Mandar mensagem", ft.Icons.SEND, _mandar)
        marcar = ("Marcar visita", ft.Icons.EVENT, marcar_visita)
        # O que se faz naquela hora é um botão; o resto fica no ⋮.
        botao, menu = None, []
        if parte is PARA_AVISAR:
            botao = mandar
            menu = [("Já falei com o cliente", ft.Icons.MARK_CHAT_READ, ja_falei), marcar]
        elif parte is AVISADOS:
            botao = marcar
            menu = [
                ("Mandar de novo", ft.Icons.SEND, _mandar),
                ("Ainda não avisei", ft.Icons.UNDO, ainda_nao_avisei),
            ]
        elif lembrete.marcada is None:
            menu = [mandar, marcar]
        menu.append(("Não lembrar mais", ft.Icons.NOTIFICATIONS_OFF, nao_lembrar_mais))
        if botao:
            nome, icone, fazer = botao
            ao_tocar = app.um_toque(lambda e: fazer(app, lembrete))
            linhas.append(ft.Row([ft.FilledButton(nome, icon=icone, on_click=ao_tocar)]))
        opcoes = ft.PopupMenuButton(
            tooltip="Mais opções",
            items=[
                ft.PopupMenuItem(nome, icon=icone, on_click=lambda e, f=fazer: f(app, lembrete))
                for nome, icone, fazer in menu
            ],
        )
        return ft.Card(
            ft.Container(
                ft.Row(
                    [
                        ft.Column(
                            linhas,
                            spacing=3,
                            expand=True,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        ),
                        opcoes,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    spacing=0,
                ),
                padding=ft.Padding.only(left=14, right=2, top=10, bottom=10),
                border_radius=ft.BorderRadius.all(12),
                ink=True,
                on_click=lambda e: app.abrir_servico(lembrete.marcada or lembrete.instalacoes[0]),
            ),
            margin=0,
            col={"xs": 12, "md": 6, "xl": 4},
        )

    def _anotar_antiga(self, e=None) -> None:
        """Um cliente de antes do aplicativo: a instalação entra já concluída, no dia em que foi."""

        def escolheu(dia: date) -> None:
            servico = Servico(data=dia)
            servico.comecar_em("concluido")
            self.app.abrir_servico(servico, novo=True)

        escolher_dia_antigo(self.app, "Quando foi a instalação?", escolheu)


# ---------------------------------------------------------------------------
# No serviço
# ---------------------------------------------------------------------------


class CartaoDaManutencao:
    """Na instalação concluída: quando lembrar o cliente, a mensagem e a chave que desliga."""

    def __init__(
        self, app: AppGoiano, servico: Callable[[], Servico], mudou: Callable[[], None]
    ) -> None:
        self.app = app
        self._servico = servico
        self._mudou = mudou
        self.corpo = ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.controle = cartao(self.corpo, titulo="Manutenção")
        # Sempre a mesma: desenhar de novo não pode levar embora a chave tocada.
        self.lembrar = ft.Switch(on_change=self._ligar_ou_desligar)

    def _lembrete(self) -> Lembrete | None:
        """O do lugar deste serviço (com as outras instalações do cliente ali)."""
        chave = self._servico().id
        return next(
            (
                lembrete
                for lembrete in self.app.dados.lembretes()
                if any(servico.id == chave for servico in lembrete.instalacoes)
            ),
            None,
        )

    def atualizar(self) -> None:
        servico, meses = self._servico(), self.app.regras.meses_manutencao
        salvo = self.app.dados.obter_servico(servico.id) is not None
        self.controle.visible = salvo and meses > 0 and tem_lembrete(servico)
        if not self.controle.visible:
            return
        self.lembrar.value = servico.lembrar_manutencao
        self.lembrar.label = f"Lembrar a cada {prazo(meses)}"
        lembrete, hoje = self._lembrete(), date.today()
        if lembrete is None:
            self.corpo.controls = [self.lembrar]
            return
        botoes: list[ft.Control] = []
        if para_avisar([lembrete], hoje):  # antes da hora, seria mandar sem querer
            botoes.append(
                ft.FilledButton("Mandar mensagem", icon=ft.Icons.SEND, on_click=self._mandar)
            )
        if lembrete.marcada is None:
            botoes.append(
                ft.OutlinedButton("Marcar visita", icon=ft.Icons.EVENT, on_click=self._marcar)
            )
        self.corpo.controls = [
            ft.Column(
                [
                    ft.Text(_em_que_pe_esta(lembrete, hoje), weight=ft.FontWeight.W_600),
                    texto_ajuda(_desde_quando(lembrete, hoje)),
                ],
                spacing=2,
            ),
            ft.Row(botoes, wrap=True, spacing=8, run_spacing=4, visible=bool(botoes)),
            self.lembrar,
        ]

    def _ligar_ou_desligar(self, e=None) -> None:
        self._servico().lembrar_manutencao = bool(self.lembrar.value)
        self._mudou()

    async def _mandar(self, e=None) -> None:
        self.app.guardar_tela()  # o nome que acabou de digitar vai na mensagem
        lembrete = self._lembrete()
        if lembrete is not None:
            await mandar_mensagem(self.app, lembrete)

    def _marcar(self, e=None) -> None:
        self.app.guardar_tela()
        lembrete = self._lembrete()
        if lembrete is not None:
            marcar_visita(self.app, lembrete)
