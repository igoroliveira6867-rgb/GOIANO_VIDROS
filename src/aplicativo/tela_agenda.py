"""Aba Agenda: o calendário dos serviços, a lista por fase e o editor do serviço.

Um serviço entra na agenda de dois jeitos: avulso (botão "Marcar") ou pelo orçamento
aprovado (cartão "O cliente aprovou?", em ``tela_orcamentos.py``). A terceira parte da aba, a dos
lembretes de manutenção, está em ``tela_manutencao.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import date, time
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.calendario import Calendario, Marca, bolinha, escolher_dia
from aplicativo.estilo import (
    COR_AVISO,
    COR_ERRO,
    COR_PRINCIPAL,
    COR_SECUNDARIA,
    POR_VEZ,
    SE_FOR_ENGANO,
    cartao,
    linha_de_aviso,
    mostrar_o_que_mudou,
    texto_ajuda,
)
from aplicativo.sincronia import nome_do_registro
from aplicativo.tela_acompanhamento import CartaoDoLink
from aplicativo.tela_manutencao import CartaoDaManutencao, ListaDaManutencao
from motor import ErroDeCalculo, agenda, calcular_orcamento, formatar_reais, link_whatsapp
from motor import texto_aviso_servico as texto_para_o_cliente
from motor.agenda import CRONOGRAMA, FASES, ORIGEM_MANUAL, TIPOS_SERVICO, Servico
from motor.datas import (
    data_curta,
    data_por_extenso,
    dia_relativo,
    feriados,
    formatar_hora,
    ler_hora,
)
from motor.manutencao import para_avisar

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

# Cor e ícone de cada fase (chaves de motor.agenda.FASES).
APARENCIA_DAS_FASES: dict[str, tuple[str, ft.IconData]] = {
    "agendado": (ft.Colors.BLUE_800, ft.Icons.EVENT),
    "pedir_vidro": (ft.Colors.DEEP_ORANGE_900, ft.Icons.EDIT_NOTE),
    "na_tempera": (ft.Colors.PURPLE_700, ft.Icons.LOCAL_FIRE_DEPARTMENT),
    "pronto_retirar": (ft.Colors.GREEN_800, ft.Icons.LOCAL_SHIPPING),
    "pronto_instalar": (ft.Colors.PINK_700, ft.Icons.HANDYMAN),
    "concluido": (ft.Colors.BLUE_GREY_700, ft.Icons.CHECK_CIRCLE),
    "cancelado": (ft.Colors.GREY_700, ft.Icons.CANCEL),
}
# Quantos serviços encerrados mostrar de uma vez (os mais novos).
MAXIMO_DE_ENCERRADOS = 50


def cor_da_fase(fase: str) -> str:
    return APARENCIA_DAS_FASES[fase][0]


def pilula_da_fase(fase: str, com_seta: bool = False) -> ft.Container:
    """O nome da fase com a cor dela; com a setinha, mostra que dá para mudar."""
    cor, icone = APARENCIA_DAS_FASES[fase]
    conteudo: list[ft.Control] = [
        ft.Icon(icone, size=16, color=cor),
        ft.Text(FASES[fase].nome, size=13, weight=ft.FontWeight.W_600, color=cor),
    ]
    if com_seta:
        conteudo.append(ft.Icon(ft.Icons.ARROW_DROP_DOWN, size=18, color=cor))
    return ft.Container(
        ft.Row(conteudo, spacing=4, tight=True),
        bgcolor=ft.Colors.with_opacity(0.1, cor),
        border_radius=ft.BorderRadius.all(16),
        padding=ft.Padding.only(left=10, right=6 if com_seta else 12, top=5, bottom=5),
    )


def marcas_da_agenda(app: AppGoiano) -> dict[date, list[Marca]]:
    """As bolinhas do calendário: cheias nos dias com serviço, vazadas quando chega vidro."""
    marcas: dict[date, list[Marca]] = {}
    servicos = app.dados.listar_servicos()
    for servico in servicos:
        if servico.data is not None and servico.fase != "cancelado":
            marcas.setdefault(servico.data, []).append(Marca(cor_da_fase(servico.fase)))
    for servico in servicos:
        if servico.previsao_tempera is not None and servico.fase == "na_tempera":
            marcas.setdefault(servico.previsao_tempera, []).append(
                Marca(cor_da_fase("na_tempera"), cheia=False)
            )
    return marcas


def mudar_fase(app: AppGoiano, servico: Servico, fase: str) -> str:
    """Muda a fase, salva e deixa a situação do orçamento em dia. Devolve o que contar."""
    servico.mudar_fase(fase)
    app.dados.salvar_servico(servico)
    situacao = app.dados.acertar_orcamento(servico.orcamento)
    mensagem = f"{servico.titulo}: {FASES[fase].nome.lower()}."
    if situacao:
        mensagem += f" Orçamento nº {servico.orcamento}: {situacao.lower()}."
    if app.acompanhamento.link(servico) and app.acompanhamento.erro is None:
        mensagem += " A página do cliente muda junto."
    return mensagem


def linha_do_servico(servico: Servico, hoje: date, ao_tocar: Callable[[], None]) -> ft.Control:
    """Uma linha curta (tipo, dia e fase), para mostrar o serviço dentro do orçamento."""
    return ft.Container(
        ft.Row(
            [
                ft.Column(
                    [
                        ft.Text(
                            f"{servico.nome_tipo} · {servico.quando(hoje)}",
                            weight=ft.FontWeight.W_600,
                        ),
                        ft.Row([pilula_da_fase(servico.fase)]),
                    ],
                    spacing=6,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=COR_SECUNDARIA),
            ]
        ),
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=ft.BorderRadius.all(10),
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        ink=True,
        on_click=lambda e: ao_tocar(),
    )


# ---------------------------------------------------------------------------
# Aba: calendário e fases
# ---------------------------------------------------------------------------


class TelaAgenda:
    titulo = "Agenda"
    mostra = ("agenda", "links", "regras")

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.hoje = date.today()
        self.servicos: list[Servico] = []
        self.ligacao = app.dados.carregar_ligacao()  # os links dos clientes
        self.link_parado = False  # a lista está mostrando que a página não recebeu algo
        self.calendario = Calendario(
            self._escolheu_dia, lambda: marcas_da_agenda(self.app), self.hoje
        )
        self.modo = ft.SegmentedButton(
            segments=[
                ft.Segment("calendario", label="Calendário"),
                ft.Segment("fases", label="Fases"),
                ft.Segment("manutencao", label="Manutenção"),
            ],
            selected=["calendario"],
            show_selected_icon=False,
            # Assim os três cabem no celular estreito, mesmo com a letra aumentada.
            style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=2)),
            col={"xs": 12, "sm": 8, "md": 6, "lg": 4},
            on_change=lambda e: self.reler(),
        )
        self.busca = ft.TextField(
            hint_text="Buscar por cliente, endereço ou pedido",
            prefix_icon=ft.Icons.SEARCH,
            on_change=lambda e: self.reler(),
            dense=True,
            col={"xs": 12, "md": 7},
        )
        self.filtro = ft.Dropdown(
            label="Mostrar",
            value="andamento",
            on_select=lambda e: self.reler(),
            expand=True,
        )
        self.manutencao = ListaDaManutencao(app, self.busca)
        self.corpo = ft.Column(
            spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, tight=True
        )
        # A mesma lista sempre: ao voltar de um serviço, a tela continua onde estava.
        self.pagina = ft.ListView(
            [
                ft.ResponsiveRow([self.modo], alignment=ft.MainAxisAlignment.CENTER),
                self.corpo,
                ft.Container(height=80),
            ],
            padding=ft.Padding.all(16),
            spacing=12,
            expand=True,
        )

    def botao_flutuante(self) -> ft.FloatingActionButton:
        return ft.FloatingActionButton(
            icon=ft.Icons.ADD,
            content="Marcar",
            tooltip="Marcar um serviço avulso",
            on_click=lambda e: self._novo(),
        )

    def construir(self) -> ft.Control:
        self.manutencao.quantos = POR_VEZ
        self.reler()
        return self.pagina

    def reler(self) -> None:
        self.hoje = date.today()
        self.servicos = self.app.dados.listar_servicos()
        self.ligacao = self.app.dados.carregar_ligacao()
        self.link_parado = self.app.acompanhamento.erro is not None
        if self.modo.selected == ["fases"]:
            self.corpo.controls = self._ver_fases()
        elif self.modo.selected == ["manutencao"]:
            self.corpo.controls = self.manutencao.controles()
        else:
            self.calendario.atualizar()
            self.corpo.controls = self._ver_calendario()
        self.app.contar_manutencoes()

    def link_mudou(self) -> None:
        """Mandou para a página dos clientes: só redesenha se parou ou voltou a funcionar."""
        if self.link_parado != (self.app.acompanhamento.erro is not None):
            self.reler()

    def _novo(self) -> None:
        dia = self.calendario.dia if self.modo.selected == ["calendario"] else None
        self.app.abrir_servico(Servico(data=dia), novo=True)

    # ---- calendário ------------------------------------------------------------
    def _escolheu_dia(self, dia: date) -> None:
        self.corpo.controls = self._ver_calendario()

    def _ver_calendario(self) -> list[ft.Control]:
        legenda = ft.Row(
            [
                bolinha(Marca(cor_da_fase("agendado"))),
                texto_ajuda("serviço marcado"),
                ft.Container(width=8),
                bolinha(Marca(cor_da_fase("na_tempera"), cheia=False)),
                texto_ajuda("vidro previsto"),
            ],
            spacing=5,
            alignment=ft.MainAxisAlignment.CENTER,
        )
        return [
            *self._chamadas(),
            ft.ResponsiveRow(
                [
                    ft.Card(
                        ft.Container(
                            ft.Column([self.calendario.controle, legenda], spacing=4),
                            padding=ft.Padding.only(left=12, right=8, top=6, bottom=12),
                        ),
                        col={"xs": 12, "md": 6, "lg": 5},
                    ),
                    ft.Column(
                        self._lista_do_dia(self.calendario.dia or self.hoje),
                        spacing=8,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        col={"xs": 12, "md": 6, "lg": 7},
                    ),
                ],
                spacing=16,
                run_spacing=12,
            ),
        ]

    def _chamadas(self) -> list[ft.Control]:
        """Em cima do calendário: o que atrasou, o que está sem dia e quem avisar da manutenção."""
        atrasados = len(agenda.atrasados(self.servicos, self.hoje))
        sem_dia = len(agenda.sem_dia(self.servicos))
        avisar = len(para_avisar(self.app.dados.lembretes(), self.hoje))
        chamadas: list[ft.Control] = []
        if atrasados:
            texto = "1 atrasado" if atrasados == 1 else f"{atrasados} atrasados"
            chamadas.append(self._chamada(texto, lambda: self._ver("atrasados"), COR_AVISO))
        if sem_dia:
            chamadas.append(
                self._chamada(f"{sem_dia} sem dia", lambda: self._ver("sem_dia"), ft.Colors.BLUE_50)
            )
        linhas: list[ft.Control] = [ft.Row(chamadas, spacing=8)] if chamadas else []
        if avisar:
            clientes = "1 cliente" if avisar == 1 else f"{avisar} clientes"
            texto = f"Manutenção: {clientes} para avisar"
            linhas.append(ft.Row([self._chamada(texto, self._ver_manutencao, ft.Colors.TEAL_50)]))
        return linhas

    def _chamada(self, texto: str, ao_tocar: Callable[[], None], cor: str) -> ft.Control:
        return ft.Container(
            ft.Row(
                [
                    ft.Text(texto, weight=ft.FontWeight.W_600, expand=True),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=COR_PRINCIPAL),
                ]
            ),
            bgcolor=cor,
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.only(left=14, right=8, top=7, bottom=7),
            ink=True,
            expand=True,
            on_click=lambda e: ao_tocar(),
        )

    def _ver(self, filtro: str) -> None:
        self.modo.selected = ["fases"]
        self.filtro.value = filtro
        self.busca.value = ""
        self.reler()

    def _ver_manutencao(self) -> None:
        self.modo.selected = ["manutencao"]
        self.busca.value = ""
        self.reler()

    def _lista_do_dia(self, dia: date) -> list[ft.Control]:
        titulo = data_por_extenso(dia)
        relativo = dia_relativo(dia, self.hoje)
        detalhes = [texto for texto in (relativo, feriados(dia.year).get(dia)) if texto]
        controles: list[ft.Control] = [
            ft.Text(titulo[0].upper() + titulo[1:], size=16, weight=ft.FontWeight.BOLD)
        ]
        if detalhes:
            detalhe = " · ".join(detalhes)
            controles.append(texto_ajuda(detalhe[0].upper() + detalhe[1:]))
        do_dia = agenda.do_dia(self.servicos, dia)
        if do_dia:
            controles += [self._cartao(servico, com_dia=False) for servico in do_dia]
        else:
            controles += [
                texto_ajuda("Nada marcado neste dia."),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Marcar neste dia",
                            icon=ft.Icons.ADD,
                            on_click=lambda e: self._novo(),
                        )
                    ]
                ),
            ]
        previsoes = [s for s in agenda.previsoes_do_dia(self.servicos, dia) if s not in do_dia]
        if previsoes:
            controles.append(ft.Text("Vidro previsto para ficar pronto", weight=ft.FontWeight.BOLD))
            controles += [self._cartao(servico, com_dia=True) for servico in previsoes]
        return controles

    # ---- por fase ----------------------------------------------------------------
    def _filtrados(self, filtro: str) -> list[Servico]:
        if filtro == "andamento":
            return [s for s in self.servicos if not s.encerrado]
        if filtro == "todos":
            return self.servicos
        if filtro == "atrasados":
            return agenda.atrasados(self.servicos, self.hoje)
        if filtro == "sem_dia":
            return agenda.sem_dia(self.servicos)
        return [s for s in self.servicos if s.fase == filtro]

    def _ver_fases(self) -> list[ft.Control]:
        nomes = {
            "andamento": "Em andamento",
            "atrasados": "Atrasados",
            "sem_dia": "Sem dia marcado",
            **{chave: fase.nome for chave, fase in FASES.items()},
            "todos": "Todos",
        }
        self.filtro.options = [
            ft.DropdownOption(key=chave, text=f"{nome} ({len(self._filtrados(chave))})")
            for chave, nome in nomes.items()
        ]
        servicos = self._filtrados(self.filtro.value or "andamento")
        termo = (self.busca.value or "").strip().lower()
        if termo:
            servicos = [s for s in servicos if termo in s.texto_de_busca]
        return [
            ft.ResponsiveRow(
                [self.busca, ft.Row([self.filtro], col={"xs": 12, "md": 5})],
                spacing=12,
                run_spacing=8,
            ),
            self._grupos(servicos) if servicos else self._vazio(termo),
        ]

    def _grupos(self, servicos: list[Servico]) -> ft.Control:
        """Um grupo por fase: na tela larga ficam lado a lado, como um quadro."""
        grupos: list[ft.Control] = []
        for chave, fase in FASES.items():
            da_fase = [s for s in servicos if s.fase == chave]
            if not da_fase:
                continue
            quantos = len(da_fase)
            if chave in agenda.FASES_ENCERRADAS:  # os últimos encerrados primeiro
                da_fase.sort(key=lambda s: s.historico[-1].quando, reverse=True)
                da_fase = da_fase[:MAXIMO_DE_ENCERRADOS]
            cor, icone = APARENCIA_DAS_FASES[chave]
            controles: list[ft.Control] = [
                ft.Row(
                    [
                        ft.Icon(icone, color=cor),
                        ft.Text(
                            f"{fase.nome} ({quantos})",
                            size=16,
                            weight=ft.FontWeight.BOLD,
                            color=cor,
                        ),
                    ],
                    spacing=8,
                ),
                texto_ajuda(fase.explicacao),
                *(self._cartao(servico, com_dia=True) for servico in da_fase),
            ]
            if quantos > len(da_fase):
                controles.append(
                    texto_ajuda(
                        f"Mostrando os {len(da_fase)} mais novos. Use a busca para achar os outros."
                    )
                )
            grupos.append(
                ft.Column(
                    controles,
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    col={"xs": 12, "md": 6, "xl": 4},
                )
            )
        return ft.ResponsiveRow(grupos, spacing=16, run_spacing=20)

    def _vazio(self, termo: str) -> ft.Control:
        if termo:
            mensagem = "Nenhum serviço encontrado.\nPara procurar nos concluídos, mostre “Todos”."
        elif not self.servicos:
            mensagem = (
                "Nenhum serviço na agenda ainda.\nToque em “Marcar” para um serviço avulso, ou "
                "marque pelo orçamento quando o cliente aprovar."
            )
        else:
            mensagem = "Nenhum serviço aqui."
        return ft.Container(
            ft.Column(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH, size=48, color=ft.Colors.OUTLINE),
                    ft.Text(mensagem, text_align=ft.TextAlign.CENTER),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.Padding.all(32),
            alignment=ft.Alignment.CENTER,
        )

    # ---- cartão do serviço ------------------------------------------------------
    def _cartao(self, servico: Servico, com_dia: bool) -> ft.Control:
        if com_dia:
            quando = servico.quando(self.hoje)
        else:
            quando = formatar_hora(servico.hora) if servico.hora else "Sem hora"
        topo: list[ft.Control] = [
            ft.Text(
                f"{quando} · {servico.nome_tipo}",
                size=13,
                weight=ft.FontWeight.W_600,
                color=COR_PRINCIPAL,
                expand=True,
            )
        ]
        if servico.id in self.ligacao.links:
            topo.append(
                ft.Icon(
                    ft.Icons.LINK,
                    size=18,
                    color=COR_PRINCIPAL,
                    tooltip="O cliente acompanha pelo link",
                )
            )
        linhas: list[ft.Control] = [
            ft.Row(topo),
            ft.Text(servico.titulo, size=16, weight=ft.FontWeight.W_600),
        ]
        if servico.descricao_curta != servico.titulo:
            linhas.append(texto_ajuda(servico.descricao_curta))
        if servico.cliente.endereco:
            linhas.append(texto_ajuda(servico.cliente.endereco))
        if servico.fase == "na_tempera":
            dados = []
            if servico.pedido_tempera:
                dados.append(f"Pedido {servico.pedido_tempera}")
            if servico.previsao_tempera:
                dados.append(f"previsão {data_curta(servico.previsao_tempera, self.hoje)}")
            if dados:
                texto = " · ".join(dados)
                linhas.append(texto_ajuda(texto[0].upper() + texto[1:]))
        linhas += [linha_de_aviso(aviso) for aviso in servico.avisos(self.hoje)]
        parado = self.app.acompanhamento.aviso(servico, self.ligacao)
        if parado:
            linhas.append(linha_de_aviso(parado))
        acoes: list[ft.Control] = [
            ft.PopupMenuButton(
                content=pilula_da_fase(servico.fase, com_seta=True),
                tooltip="Mudar a fase",
                items=[
                    ft.PopupMenuItem(
                        content=ft.Text(
                            fase.nome,
                            weight=ft.FontWeight.BOLD if chave == servico.fase else None,
                        ),
                        icon=ft.Icon(
                            APARENCIA_DAS_FASES[chave][1], color=APARENCIA_DAS_FASES[chave][0]
                        ),
                        on_click=lambda e, c=chave: self._mudar_fase(servico, c),
                    )
                    for chave, fase in FASES.items()
                ],
            )
        ]
        proxima = servico.proxima_fase
        if proxima:
            acoes.append(
                ft.TextButton(
                    FASES[proxima].nome,
                    icon=ft.Icons.ARROW_FORWARD,
                    tooltip=f"Passar para: {FASES[proxima].nome}",
                    on_click=self.app.um_toque(lambda e: self._mudar_fase(servico, proxima)),
                )
            )
        linhas.append(
            ft.Row(
                acoes,
                wrap=True,
                spacing=4,
                run_spacing=0,
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
        return ft.Card(
            ft.Container(
                ft.Column(linhas, spacing=3, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                padding=ft.Padding.only(left=14, right=10, top=10, bottom=8),
                border_radius=ft.BorderRadius.all(12),
                ink=True,
                on_click=lambda e: self.app.abrir_servico(servico),
            ),
            margin=0,
        )

    def _mudar_fase(self, servico: Servico, fase: str) -> None:
        if fase == servico.fase:
            return
        mensagem = mudar_fase(self.app, servico, fase)
        self.reler()
        if fase == "na_tempera" and not (servico.pedido_tempera or servico.previsao_tempera):
            self._perguntar_da_tempera(servico)
        else:
            self.app.avisar(mensagem, desfazer=lambda: self._desfazer(servico.id, fase))

    def _desfazer(self, id_servico: str, fase: str) -> None:
        """Tocou na fase errada: volta à de antes, se ninguém mudou de novo."""
        servico = self.app.dados.obter_servico(id_servico)
        if servico is None or servico.fase != fase or not servico.desfazer_fase():
            return
        self.app.dados.salvar_servico(servico)
        self.app.dados.acertar_orcamento(servico.orcamento)
        self.app.reler_tela()

    def _perguntar_da_tempera(self, servico: Servico) -> None:
        """Foi para a têmpera: o número do pedido e a previsão, se a pessoa já souber."""
        pedido = ft.TextField(label="Número do pedido", dense=True)
        previsao: list[date | None] = [None]

        def escolheu(dia: date) -> None:
            previsao[0] = dia
            botao.content = f"Fica pronto {data_curta(dia, self.hoje)}"

        botao = ft.OutlinedButton(
            "Escolher quando fica pronto",
            icon=ft.Icons.EVENT,
            on_click=lambda e: escolher_dia(
                self.app,
                "Previsão da têmpera",
                previsao[0],
                escolheu,
                lambda: marcas_da_agenda(self.app),
            ),
        )

        def salvar(e=None) -> None:
            servico.pedido_tempera = (pedido.value or "").strip()
            servico.previsao_tempera = previsao[0]
            self.app.dados.salvar_servico(servico)
            self.reler()
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title=ft.Text(f"{servico.titulo}: na têmpera", size=18),
            content=ft.Column(
                [
                    texto_ajuda(
                        "Se já souber, anote o número do pedido e quando o vidro fica pronto. "
                        "A agenda avisa se atrasar."
                    ),
                    pedido,
                    botao,
                ],
                tight=True,
                spacing=12,
                width=360,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            actions=[
                ft.TextButton("Agora não", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.FilledButton("Salvar", on_click=salvar),
            ],
        )
        self.app.abrir_dialogo(dialogo)


# ---------------------------------------------------------------------------
# Editor do serviço
# ---------------------------------------------------------------------------


class EditorServico:
    """Um serviço: a fase, o dia e a hora, o que fazer e para quem.

    Salva sozinho, como o orçamento. O serviço novo só entra na agenda pelo botão "Marcar
    na agenda" ou ao voltar com alguma coisa escrita.

    O novo que já chega concluído é uma instalação antiga, anotada para o lembrete da manutenção:
    mostra só o que a mensagem precisa.
    """

    def __init__(self, app: AppGoiano, servico: Servico, novo: bool = False) -> None:
        self.app = app
        self.servico = servico
        self.salvo = deepcopy(servico)  # como ele está no arquivo
        self.novo = novo
        self.antiga = novo and servico.fase == "concluido"
        self.mexeu = False
        self.excluido = False
        self.hoje = date.today()

        self.tipo = ft.Dropdown(
            label="Tipo de serviço",
            options=[ft.DropdownOption(key=c, text=nome) for c, nome in TIPOS_SERVICO.items()],
            on_select=self._mudou_tipo,
            expand=True,
        )
        o_que = "O que foi instalado" if self.antiga else "O que vai ser feito"
        self.descricao = self._campo(o_que, multiline=True, min_lines=2)
        self.observacoes = self._campo(
            "Observações (só para a empresa)", multiline=True, min_lines=1
        )
        self.nome = self._campo("Nome do cliente", capitalization=ft.TextCapitalization.WORDS)
        self.telefone = self._campo("Telefone / WhatsApp", keyboard_type=ft.KeyboardType.PHONE)
        self.endereco = self._campo("Endereço")
        self.pedido = self._campo("Nº do pedido na têmpera")
        self.hora = ft.TextField(
            label="Hora",
            hint_text="14:30",
            keyboard_type=ft.KeyboardType.DATETIME,
            suffix_icon=ft.IconButton(
                ft.Icons.SCHEDULE, tooltip="Escolher no relógio", on_click=self._abrir_relogio
            ),
            on_change=self._marcar_mudanca,
            on_blur=self._salvar,
            width=130,
            dense=True,
            visible=not self.antiga,
        )
        self.dia = ft.OutlinedButton(
            icon=ft.Icons.EVENT,
            on_click=self._escolher_dia,
            style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=12)),  # cabe com o ano
            expand=True,
        )
        self.tirar_dia = ft.TextButton("Tirar o dia", on_click=lambda e: self._mudou_dia(None))
        self.outros_do_dia = texto_ajuda("")
        self.previsao = ft.OutlinedButton(
            icon=ft.Icons.EVENT, on_click=self._escolher_previsao, expand=True
        )
        self.tirar_previsao = ft.IconButton(
            ft.Icons.CLOSE,
            tooltip="Tirar a previsão",
            on_click=lambda e: self._mudou_previsao(None),
        )
        self.fases = ft.Column(spacing=4, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.avisos = ft.Column(spacing=4)
        self.ligacao = ft.Column(spacing=6)
        self.cartao_tempera = cartao(
            self.pedido,
            ft.Row([self.previsao, self.tirar_previsao], spacing=4),
            titulo="Vidro na têmpera",
        )
        self.cartao_ligacao = cartao(self.ligacao, titulo="Orçamento")
        self.link = CartaoDoLink(app, lambda: self.servico, self._salvar)
        self.link.controle.visible = not novo
        self.manutencao = CartaoDaManutencao(app, lambda: self.servico, self._mudou)
        self.campos = (
            (self.descricao, lambda s: s.descricao),
            (self.observacoes, lambda s: s.observacoes),
            (self.nome, lambda s: s.cliente.nome),
            (self.telefone, lambda s: s.cliente.telefone),
            (self.endereco, lambda s: s.cliente.endereco),
            (self.pedido, lambda s: s.pedido_tempera),
            (self.hora, lambda s: formatar_hora(s.hora) if s.hora else ""),
        )
        mostrar_o_que_mudou(self.campos, None, servico)
        self._atualizar()

    def _campo(self, rotulo: str, **opcoes) -> ft.TextField:
        return ft.TextField(
            label=rotulo,
            on_change=self._marcar_mudanca,
            on_blur=self._salvar,
            dense=True,
            **opcoes,
        )

    # ---- tela --------------------------------------------------------------------
    def view(self) -> ft.View:
        fase = cartao(self.avisos, self.fases, titulo="Fase")
        dia = cartao(
            ft.Row([self.dia, self.hora], spacing=10),
            self.outros_do_dia,
            ft.Row([self.tirar_dia], visible=not self.antiga),
            titulo="Dia da instalação" if self.antiga else "Dia e hora",
        )
        servico = cartao(
            ft.Row([self.tipo], visible=not self.antiga),
            self.descricao,
            self.observacoes,
            titulo="Serviço",
        )
        cliente = cartao(
            self.nome,
            self.telefone,
            self.endereco,
            ft.OutlinedButton(
                "Avisar o cliente pelo WhatsApp",
                icon=ft.Icons.SEND,
                on_click=self._avisar_cliente,
                visible=not self.novo,
            ),
            titulo="Cliente",
        )
        titulo, marcar, icone = "Serviço", "Marcar na agenda", ft.Icons.EVENT_AVAILABLE
        if self.antiga:
            titulo, marcar, icone = "Instalação antiga", "Guardar", ft.Icons.SAVE
            colunas = [[dia, servico], [cliente]]
        elif self.novo:
            titulo = "Novo serviço"
            colunas = [[dia, servico], [cliente, fase, self.cartao_tempera]]
        else:
            colunas = [
                [dia, fase, self.manutencao.controle, self.cartao_tempera],
                [self.link.controle, servico, cliente, self.cartao_ligacao],
            ]
        conteudo: list[ft.Control] = [
            ft.ResponsiveRow(
                [
                    ft.Column(
                        coluna,
                        spacing=12,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        col={"xs": 12, "md": 6},
                    )
                    for coluna in colunas
                ],
                spacing=12,
                run_spacing=12,
            )
        ]
        if self.novo:
            conteudo.append(ft.FilledButton(marcar, icon=icone, on_click=self._marcar))
        conteudo.append(ft.Container(height=24))
        return ft.View(
            route=f"/servico/{self.servico.id}",
            appbar=ft.AppBar(
                title=ft.Text(titulo),
                actions=[]
                if self.novo
                else [
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        tooltip="Excluir da agenda",
                        on_click=self._confirmar_exclusao,
                    )
                ],
            ),
            padding=0,
            controls=[
                ft.SafeArea(
                    ft.ListView(conteudo, padding=ft.Padding.all(16), spacing=12, expand=True),
                    expand=True,
                )
            ],
        )

    def _atualizar(self) -> None:
        """Desenha de novo tudo o que não é campo de digitar."""
        servico = self.servico
        self.tipo.value = servico.tipo
        self.dia.content = data_curta(servico.data, self.hoje) if servico.data else "Escolher o dia"
        self.tirar_dia.visible = servico.data is not None
        self.outros_do_dia.value = self._ja_marcados()
        self.outros_do_dia.visible = bool(self.outros_do_dia.value)
        self.previsao.content = (
            f"Fica pronto {data_curta(servico.previsao_tempera, self.hoje)}"
            if servico.previsao_tempera
            else "Quando fica pronto"
        )
        self.tirar_previsao.visible = servico.previsao_tempera is not None
        self.cartao_tempera.visible = servico.usa_vidro
        self.avisos.controls = [linha_de_aviso(a) for a in servico.avisos(self.hoje)]
        self.avisos.visible = bool(self.avisos.controls)
        self.fases.controls = self._linha_do_tempo()
        self.link.atualizar()
        self.manutencao.atualizar()
        self._atualizar_ligacao()

    def _ja_marcados(self) -> str:
        """Quem já está marcado no mesmo dia, para não marcar em cima."""
        if self.servico.data is None or self.antiga:
            return ""
        outros = [
            s
            for s in agenda.do_dia(self.app.dados.listar_servicos(), self.servico.data)
            if s.id != self.servico.id
        ]
        if not outros:
            return ""
        nomes = [
            f"{formatar_hora(s.hora)} {s.titulo}" if s.hora else f"{s.titulo} (sem hora)"
            for s in outros
        ]
        return "Já marcado neste dia: " + ", ".join(nomes)

    # ---- fase ----------------------------------------------------------------------
    def _linha_do_tempo(self) -> list[ft.Control]:
        servico = self.servico
        if servico.fase == "cancelado":
            return [
                ft.Row([pilula_da_fase("cancelado")]),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Reabrir o serviço",
                            icon=ft.Icons.UNDO,
                            on_click=lambda e: self._mudar_fase(servico.fase_antes_de_cancelar),
                        )
                    ]
                ),
            ]
        fases = CRONOGRAMA if servico.usa_vidro else (CRONOGRAMA[0], CRONOGRAMA[-1])
        posicao = fases.index(servico.fase)
        controles: list[ft.Control] = [texto_ajuda("Toque na fase em que o serviço está.")]
        for indice, chave in enumerate(fases):
            controles.append(self._passo(chave, indice - posicao))
        acoes: list[ft.Control] = []
        proxima = servico.proxima_fase
        if proxima:
            acoes.append(
                ft.FilledButton(
                    f"Passar para: {FASES[proxima].nome}",
                    icon=ft.Icons.ARROW_FORWARD,
                    on_click=self.app.um_toque(lambda e: self._mudar_fase(proxima)),
                )
            )
        if not servico.usa_vidro and not servico.encerrado:
            acoes.append(
                ft.TextButton(
                    "Vai precisar de vidro", on_click=lambda e: self._mudar_fase("pedir_vidro")
                )
            )
        if not servico.encerrado and not self.novo:
            acoes.append(
                ft.TextButton(
                    "Cancelar o serviço",
                    style=ft.ButtonStyle(color=COR_ERRO),
                    on_click=lambda e: self._mudar_fase("cancelado"),
                )
            )
        if acoes and not self.novo:
            controles.append(ft.Row(acoes, wrap=True, spacing=8, run_spacing=4))
        return controles

    def _passo(self, chave: str, distancia: int) -> ft.Control:
        """Uma fase da linha do tempo: antes (feita), agora ou depois da fase atual."""
        fase = FASES[chave]
        cor, icone = APARENCIA_DAS_FASES[chave]
        mudanca = self.servico.entrou_na_fase(chave) if distancia <= 0 else None
        detalhes = [fase.explicacao] if distancia == 0 else []
        if mudanca is not None and not self.novo:
            quando = f"{mudanca.quando:%d/%m/%Y às %H:%M}"
            if mudanca.origem != ORIGEM_MANUAL:
                quando += f" ({mudanca.origem})"
            detalhes.append(quando)
        if distancia < 0:
            icone, cor = ft.Icons.CHECK_CIRCLE, ft.Colors.GREEN_700
        elif distancia > 0:
            icone, cor = ft.Icons.RADIO_BUTTON_UNCHECKED, ft.Colors.OUTLINE
        textos: list[ft.Control] = [
            ft.Text(
                fase.nome,
                weight=ft.FontWeight.BOLD if distancia == 0 else None,
                color=cor if distancia == 0 else None,
            )
        ]
        if detalhes:
            textos.append(texto_ajuda(" ".join(detalhes)))
        return ft.Container(
            ft.Row(
                [ft.Icon(icone, color=cor), ft.Column(textos, spacing=0, expand=True)], spacing=12
            ),
            bgcolor=ft.Colors.with_opacity(0.08, cor) if distancia == 0 else None,
            border_radius=ft.BorderRadius.all(10),
            padding=ft.Padding.symmetric(horizontal=8, vertical=7),
            ink=True,
            on_click=lambda e: self._mudar_fase(chave),
        )

    def _mudar_fase(self, fase: str) -> None:
        if fase == self.servico.fase:
            return
        if self.novo:
            self.servico.comecar_em(fase)
            self.mexeu = True
            self._atualizar()
            return
        self._ler_campos()
        mensagem = mudar_fase(self.app, self.servico, fase)
        self._foi_salvo()
        self._atualizar()
        self.app.avisar(mensagem)

    # ---- dia, hora e previsão ---------------------------------------------------------
    def _escolher_dia(self, e=None) -> None:
        escolher_dia(
            self.app,
            "Dia do serviço",
            self.servico.data,
            self._mudou_dia,
            lambda: marcas_da_agenda(self.app),
        )

    def _mudou_dia(self, dia: date | None) -> None:
        self.servico.data = dia
        self._mudou()

    def _escolher_previsao(self, e=None) -> None:
        escolher_dia(
            self.app,
            "Previsão da têmpera",
            self.servico.previsao_tempera,
            self._mudou_previsao,
            lambda: marcas_da_agenda(self.app),
        )

    def _mudou_previsao(self, dia: date | None) -> None:
        self.servico.previsao_tempera = dia
        self._mudou()

    def _abrir_relogio(self, e=None) -> None:
        def escolheu(ev) -> None:
            self.hora.value = formatar_hora(relogio.value)
            self._mudou()

        relogio = ft.TimePicker(
            value=self.servico.hora or time(8),
            hour_format=ft.TimePickerHourFormat.H24,
            help_text="Hora do serviço",
            hour_label_text="Hora",
            minute_label_text="Minuto",
            error_invalid_text="Hora inválida",
            cancel_text="Cancelar",
            confirm_text="Escolher",
            on_change=escolheu,
        )
        self.app.abrir_dialogo(relogio)

    # ---- campos ------------------------------------------------------------------------
    def _marcar_mudanca(self, e=None) -> None:
        self.mexeu = True

    def _mudou(self) -> None:
        """Mudou alguma coisa que aparece em outro lugar da tela: salva e desenha de novo."""
        self.mexeu = True
        self._salvar()
        self._atualizar()

    def _mudou_tipo(self, e=None) -> None:
        self._mudou()

    def _ler_campos(self) -> bool:
        """Passa os campos para o serviço. Devolve se a hora está certa."""
        servico = self.servico
        servico.tipo = self.tipo.value or "outro"
        servico.descricao = (self.descricao.value or "").strip()
        servico.observacoes = (self.observacoes.value or "").strip()
        servico.cliente.nome = (self.nome.value or "").strip()
        servico.cliente.telefone = (self.telefone.value or "").strip()
        servico.cliente.endereco = (self.endereco.value or "").strip()
        servico.pedido_tempera = (self.pedido.value or "").strip()
        try:
            servico.hora = ler_hora(self.hora.value or "")
        except ErroDeCalculo:
            self.hora.error = "Ex.: 14:30"
            return False
        self.hora.error = None
        return True

    def _tem_conteudo(self) -> bool:
        cliente = self.servico.cliente
        return bool(
            cliente.nome or cliente.telefone or self.servico.descricao or self.servico.observacoes
        )

    # ---- salvar e excluir ------------------------------------------------------------------
    def _salvar(self, e=None) -> None:
        self.guardar()
        if not self.hora.error:  # "14h30" vira "14:30"
            self.hora.value = formatar_hora(self.servico.hora) if self.servico.hora else ""

    def guardar(self) -> None:
        self._ler_campos()
        if self.mexeu and not self.novo and not self.excluido:
            self.app.dados.salvar_servico(self.servico)
            self._foi_salvo()

    def _foi_salvo(self) -> None:
        self.salvo = deepcopy(self.servico)
        self.mexeu = False

    def _marcar(self, e=None) -> None:
        if not self.novo:
            return  # toque duplo no botão
        if not self._ler_campos():
            self.app.avisar("Confira a hora. Escreva como 14:30.", erro=True)
            return
        if not self._tem_conteudo():
            self.app.avisar("Escreva o nome do cliente ou o que vai ser feito.", erro=True)
            return
        self.app.dados.salvar_servico(self.servico)
        self.novo = self.mexeu = False
        self.app.fechar_view()
        if self.antiga:
            self.app.avisar(f"{self.servico.titulo} entrou na lista da manutenção.")
        else:
            self.app.avisar(f"Na agenda: {self.servico.quando(self.hoje).lower()}.")

    def ao_fechar(self) -> None:
        if self.novo and self.mexeu:
            self._ler_campos()
            if self._tem_conteudo():
                self.novo = False
                self.app.dados.salvar_servico(self.servico)
                self.app.avisar("O serviço ficou salvo na agenda.")
            return
        self._salvar()

    @property
    def o_que_e(self) -> str:
        return nome_do_registro("agenda", self.servico.para_dict())

    def reler(self) -> bool:
        """Pega o que mudou fora desta tela: no orçamento, em cima dela, ou em outro aparelho.

        O que está digitado e ainda não foi salvo continua nos campos. Devolve se o serviço ainda
        existe.
        """
        if self.novo:
            return True  # ainda não está na agenda
        agora = self.app.dados.obter_servico(self.servico.id)
        if agora is None:
            self.excluido = True
            return False
        mostrar_o_que_mudou(self.campos, self.salvo, agora)
        self.tipo.value = agora.tipo
        self.salvo, self.servico = deepcopy(agora), agora
        self._ler_campos()
        self._atualizar()
        return True

    def link_mudou(self) -> None:
        """Acabou de mandar para a página do cliente (ou não conseguiu)."""
        self.link.atualizar()

    def _confirmar_exclusao(self, e=None) -> None:
        def excluir() -> None:
            self.excluido = True
            self.app.acompanhamento.tirar_do_ar(self.servico.id)
            self.app.dados.excluir_servico(self.servico.id)
            self.app.fechar_view()
            self.app.avisar("Serviço excluído da agenda.")

        texto = "O serviço some da agenda."
        if self.servico.orcamento:
            texto += f" O orçamento nº {self.servico.orcamento} continua salvo."
        if self.app.acompanhamento.link(self.servico):
            texto += " O link que o cliente recebeu para de funcionar."
        dialogo = ft.AlertDialog(
            title="Excluir da agenda?",
            content=ft.Text(f"{texto} {SE_FOR_ENGANO}"),
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton(
                    "Excluir",
                    on_click=lambda e: self.app.fechar_dialogo(dialogo, excluir),
                    style=ft.ButtonStyle(color=COR_ERRO),
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    # ---- cliente e orçamento ----------------------------------------------------------------
    async def _avisar_cliente(self, e=None) -> None:
        self._salvar()
        self._atualizar()
        link = self.app.acompanhamento.link(self.servico)
        texto = texto_para_o_cliente(self.servico, self.app.empresa, self.hoje, link)
        await self.app.abrir_link(link_whatsapp(self.servico.cliente.telefone, texto))

    def _atualizar_ligacao(self) -> None:
        """O orçamento (e o projeto) de onde veio o serviço."""
        numero = self.servico.orcamento
        self.cartao_ligacao.visible = bool(numero)
        if not numero:
            return
        orcamento = self.app.dados.obter_orcamento(numero)
        if orcamento is None:
            self.ligacao.controls = [texto_ajuda(f"O orçamento nº {numero} foi excluído.")]
            return
        try:
            total = calcular_orcamento(orcamento, self.app.tabela, self.app.regras).total
            valor = f" · {formatar_reais(total)}"
        except ErroDeCalculo:
            valor = ""
        botoes: list[ft.Control] = [
            ft.OutlinedButton(
                "Abrir orçamento",
                icon=ft.Icons.RECEIPT_LONG,
                on_click=lambda e: self._abrir_orcamento(),
            )
        ]
        if self.servico.projeto_id and self.app.dados.obter_projeto(self.servico.projeto_id):
            botoes.append(
                ft.OutlinedButton(
                    "Abrir projeto",
                    icon=ft.Icons.ARCHITECTURE,
                    on_click=lambda e: self._abrir_projeto(),
                )
            )
        self.ligacao.controls = [
            ft.Text(f"Nº {numero} · {orcamento.situacao}{valor}", weight=ft.FontWeight.W_600),
            ft.Row(botoes, wrap=True, spacing=8, run_spacing=8),
        ]

    def _abrir_orcamento(self) -> None:
        self._salvar()
        orcamento = self.app.dados.obter_orcamento(self.servico.orcamento)
        if orcamento is not None:
            self.app.abrir_orcamento(orcamento)

    def _abrir_projeto(self) -> None:
        self._salvar()
        projeto = self.app.dados.obter_projeto(self.servico.projeto_id)
        if projeto is not None:
            self.app.abrir_projeto(projeto)
