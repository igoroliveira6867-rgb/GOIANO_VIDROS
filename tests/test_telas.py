"""As telas sem o Flutter: abrir, salvar, voltar e desfazer, com uma página de mentira."""

import asyncio
from datetime import date
from types import SimpleNamespace

import flet as ft
import pytest

from aplicativo import atualizacao
from aplicativo.app import AppGoiano
from aplicativo.armazenamento import Armazenamento
from aplicativo.atualizacao import NOVA, Busca
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_orcamentos import EditorOrcamento
from motor import Cliente, ItemOrcamento, Orcamento
from motor.agenda import Servico, servico_do_orcamento

HOJE = date.today()


class PaginaDeMentira:
    """O pedaço da página do Flet que as telas usam, sem abrir janela nenhuma."""

    web = False
    width, height = 412, 880

    def __init__(self) -> None:
        self.views = ["a tela das abas"]
        self.appbar = ft.AppBar(title=ft.Text(""))
        self.navigation_bar = SimpleNamespace(selected_index=0)
        self.floating_action_button = None
        self.janelinhas: list[ft.DialogControl] = []

    def update(self, *controles) -> None:
        pass

    def show_dialog(self, janelinha: ft.DialogControl) -> None:
        async def tirar_da_lista(e) -> None:
            pass

        janelinha.open = True
        janelinha.on_dismiss = tirar_da_lista  # o Flet põe a função dele aqui
        self.janelinhas.append(janelinha)


@pytest.fixture
def app(tmp_path, monkeypatch) -> AppGoiano:
    for servico_do_celular in ("Share", "UrlLauncher", "Clipboard", "FilePicker"):
        monkeypatch.setattr(ft, servico_do_celular, object)  # só funcionam com o app aberto
    return AppGoiano(PaginaDeMentira(), Armazenamento(tmp_path))


def da_frente(app: AppGoiano):
    return app._abertas[-1][1]


def ultimo_aviso(app: AppGoiano) -> str:
    avisos = [j for j in app.page.janelinhas if isinstance(j, ft.SnackBar)]
    return avisos[-1].content.value


def orcamento_salvo(app: AppGoiano, situacao: str = "Em aberto") -> Orcamento:
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha")
    return app.dados.salvar_orcamento(
        Orcamento(cliente=Cliente("Maria", endereco="Rua 1"), itens=[item], situacao=situacao)
    )


def test_todas_as_abas_montam(app):
    app.dados.salvar_servico(Servico(cliente=Cliente("Ana"), data=HOJE))
    app.dados.salvar_servico(servico_do_orcamento(orcamento_salvo(app, "Aprovado")))
    for indice in range(len(app.telas)):
        app.mostrar_aba(indice)
    agenda = next(tela for tela in app.telas if isinstance(tela, TelaAgenda))
    agenda.modo.selected = ["fases"]
    agenda.construir()
    assert agenda.filtro.options[0].text == "Em andamento (2)"


def test_aviso_de_versao_nova_some_sozinho_e_o_icone_fica(app, monkeypatch):
    async def sem_esperar(segundos: float) -> None:
        pass

    monkeypatch.setattr(asyncio, "sleep", sem_esperar)
    monkeypatch.setattr(atualizacao, "procurar", lambda: Busca(NOVA, versao="9.9.9"))
    asyncio.run(app.atualizador.procurar_ao_abrir())
    aviso = app.page.janelinhas[-1]
    assert ultimo_aviso(app) == "Versão nova 9.9.9 disponível."
    # Com botão, o aviso do Flet só some sozinho se pedir (senão cobre o fim da tela).
    assert (aviso.action, aviso.persist) == ("Ver", False)
    assert app.page.appbar.actions[0].tooltip == "Versão 9.9.9 disponível"


# ---------------------------------------------------------------------------
# Orçamento > aprovou? > agenda
# ---------------------------------------------------------------------------


def test_aprovar_marca_um_servico_so_e_concluir_volta_para_o_orcamento(app):
    app.abrir_orcamento(orcamento_salvo(app))
    editor = da_frente(app)
    editor._escolher_situacao("Aprovado")
    pergunta = app.page.janelinhas[-1]
    assert pergunta.title == "Marcar na agenda?"
    assert app.dados.listar_servicos() == []  # só marca se a pessoa confirmar

    sim = pergunta.actions[-1]
    sim.on_click(None)
    sim.on_click(None)  # toque duplo
    assert not pergunta.open
    asyncio.run(pergunta.on_dismiss(None))  # a janelinha sumiu da tela
    editor._marcar_na_agenda()  # o botão do cartão, tocado de novo antes de a tela mudar
    (servico,) = app.dados.listar_servicos()
    assert (servico.fase, servico.orcamento, servico.cliente.nome) == ("pedir_vidro", 1, "Maria")
    assert isinstance(da_frente(app), EditorServico)

    da_frente(app)._mudar_fase("concluido")
    app.fechar_view()
    assert da_frente(app) is editor
    assert editor.situacoes["Concluído"].selected and not editor.situacoes["Aprovado"].selected
    app.fechar_view()  # fechar o orçamento não grava a situação velha por cima
    assert app.dados.obter_orcamento(1).situacao == "Concluído"


def test_recusar_cancela_o_servico_se_a_pessoa_quiser(app):
    orcamento = orcamento_salvo(app, "Aprovado")
    app.dados.salvar_servico(servico_do_orcamento(orcamento))
    app.abrir_orcamento(orcamento)
    da_frente(app)._escolher_situacao("Recusado")
    pergunta = app.page.janelinhas[-1]
    assert pergunta.title == "Cancelar também na agenda?"
    assert app.dados.listar_servicos()[0].fase == "pedir_vidro"
    pergunta.actions[-1].on_click(None)
    asyncio.run(pergunta.on_dismiss(None))
    assert app.dados.listar_servicos()[0].fase == "cancelado"
    assert app.dados.obter_orcamento(1).situacao == "Recusado"


def test_abrir_o_que_ja_esta_aberto_volta_ate_ele(app):
    """Duas telas do mesmo orçamento: a de baixo gravaria os dados velhos ao fechar."""
    orcamento = orcamento_salvo(app, "Aprovado")
    app.dados.salvar_servico(servico_do_orcamento(orcamento))
    app.abrir_orcamento(orcamento)
    app.abrir_servico(app.dados.listar_servicos()[0])
    assert len(app._abertas) == 2
    da_frente(app)._abrir_orcamento()
    assert len(app._abertas) == 1 and len(app.page.views) == 2
    assert isinstance(da_frente(app), EditorOrcamento)


def test_marcar_outro_servico_volta_para_o_orcamento(app):
    orcamento = orcamento_salvo(app, "Aprovado")
    app.dados.salvar_servico(servico_do_orcamento(orcamento))
    app.abrir_orcamento(orcamento)
    da_frente(app)._marcar_outro()
    editor = da_frente(app)
    editor._marcar()
    editor._marcar()  # toque duplo: não pode fechar o orçamento também
    assert isinstance(da_frente(app), EditorOrcamento)
    assert sorted((s.tipo, s.fase, s.orcamento) for s in app.dados.listar_servicos()) == [
        ("instalacao", "pedir_vidro", 1),
        ("medicao", "agendado", 1),
    ]


# ---------------------------------------------------------------------------
# Serviço avulso
# ---------------------------------------------------------------------------


def test_servico_novo_so_entra_na_agenda_com_alguma_coisa_escrita(app):
    app.abrir_servico(Servico(data=HOJE), novo=True)
    app.abrir_servico(Servico(data=HOJE), novo=True)  # toque duplo no botão "Marcar"
    assert len(app._abertas) == 1
    da_frente(app)._marcar()
    assert ultimo_aviso(app) == "Escreva o nome do cliente ou o que vai ser feito."
    app.fechar_view()
    assert app.dados.listar_servicos() == []

    app.abrir_servico(Servico(data=HOJE), novo=True)
    da_frente(app).nome.value = "Seu Jorge"
    da_frente(app)._marcar_mudanca()
    app.fechar_view()  # voltou sem tocar em "Marcar na agenda": não perde o que escreveu
    assert [s.cliente.nome for s in app.dados.listar_servicos()] == ["Seu Jorge"]


def test_hora_errada_nao_marca(app):
    app.abrir_servico(Servico(data=HOJE), novo=True)
    editor = da_frente(app)
    editor.nome.value, editor.hora.value = "Ana", "99:99"
    editor._marcar()
    assert app.dados.listar_servicos() == []
    assert editor.hora.error
    editor.hora.value = "14h30"
    editor._marcar()
    editor._marcar()  # toque duplo
    (servico,) = app.dados.listar_servicos()
    assert f"{servico.hora:%H:%M}" == "14:30"
    assert app._abertas == []


# ---------------------------------------------------------------------------
# Mudar a fase
# ---------------------------------------------------------------------------


def test_desfazer_no_aviso_volta_a_fase_e_o_orcamento(app):
    orcamento = orcamento_salvo(app, "Aprovado")
    app.dados.salvar_servico(servico_do_orcamento(orcamento))
    agenda = next(tela for tela in app.telas if isinstance(tela, TelaAgenda))
    agenda._mudar_fase(app.dados.listar_servicos()[0], "concluido")
    assert app.dados.obter_orcamento(1).situacao == "Concluído"
    aviso = app.page.janelinhas[-1]
    assert (aviso.action, aviso.persist) == ("Desfazer", False)
    aviso.on_action(None)
    aviso.on_action(None)  # toque duplo
    assert app.dados.listar_servicos()[0].fase == "pedir_vidro"
    assert app.dados.obter_orcamento(1).situacao == "Aprovado"


def test_mandar_para_a_tempera_pergunta_o_pedido_e_a_previsao(app):
    app.dados.salvar_servico(Servico(cliente=Cliente("Ana"), data=HOJE, fase="pedir_vidro"))
    agenda = next(tela for tela in app.telas if isinstance(tela, TelaAgenda))
    agenda._mudar_fase(app.dados.listar_servicos()[0], "na_tempera")
    pergunta = app.page.janelinhas[-1]
    assert pergunta.title.value == "Ana: na têmpera"
    _, pedido, _ = pergunta.content.controls
    pedido.value = " PED-77 "
    pergunta.actions[-1].on_click(None)
    servico = app.dados.listar_servicos()[0]
    assert (servico.fase, servico.pedido_tempera) == ("na_tempera", "PED-77")
