"""Manutenção na tela: o número na aba, a lista da Agenda e o cartão no serviço."""

import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import flet as ft
import pytest

from aplicativo import app as app_goiano
from aplicativo import tela_agenda, tela_manutencao
from aplicativo.app import AppGoiano
from aplicativo.estilo import POR_VEZ
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_ajustes import TelaAjustes
from motor import Cliente
from motor.agenda import Servico
from motor.datas import somar_meses
from tests.conftest import botao, da_frente, dentro_de, janelinha, textos, tocar, ultimo_aviso

HOJE = date.today()
HA_UM_ANO = somar_meses(HOJE, -12)


def instalar(app: AppGoiano, nome: str = "Maria", dia: date = HA_UM_ANO, **campos) -> Servico:
    """Uma instalação concluída nesse dia."""
    campos.setdefault("descricao", "Box de canto (Suíte)")
    servico = Servico(cliente=Cliente(nome, "(65) 99999-1111", f"Rua {nome}, 1"), **campos)
    servico.data = dia
    servico.comecar_em("concluido")
    app.dados.salvar_servico(servico)
    return servico


def na_manutencao(app: AppGoiano) -> TelaAgenda:
    """A aba Agenda, na parte da manutenção."""
    app.mostrar_aba(next(i for i, tela in enumerate(app.telas) if isinstance(tela, TelaAgenda)))
    agenda = app.tela_da_frente
    agenda.modo.selected = ["manutencao"]
    agenda.modo.on_change(None)
    return agenda


def numero_na_aba(app: AppGoiano) -> str | None:
    destino = next(d for d in app.page.navigation_bar.destinations if d.label == "Agenda")
    assert destino.icon.badge == destino.selected_icon.badge
    return destino.icon.badge


def grupos(agenda: TelaAgenda) -> list[str]:
    titulos = [str(texto.value) for texto in dentro_de(agenda.corpo, ft.Text)]
    return [titulo for titulo in titulos if re.search(r" \(\d+\)$", titulo)]


def do_menu(app: AppGoiano, agenda: TelaAgenda, texto: str) -> None:
    """Toca numa opção do ⋮ do primeiro cartão."""
    menu = next(dentro_de(agenda.corpo, ft.PopupMenuButton))
    opcao = next(item for item in menu.items if item.content == texto)
    app.page.esperar(opcao.on_click(None))


@pytest.fixture
def links(app) -> list[str]:
    """Os links que o aplicativo abriu."""
    abertos: list[str] = []

    class Abridor:
        async def launch_url(self, url: str) -> None:
            abertos.append(url)

    app.servico_links = Abridor()
    return abertos


# ---------------------------------------------------------------------------
# O lembrete
# ---------------------------------------------------------------------------


def test_o_numero_na_aba_e_a_chamada_levam_ate_o_cliente(app):
    instalar(app)
    instalar(app, "Ana", HA_UM_ANO + timedelta(days=3))
    app.mostrar_aba(0)
    assert numero_na_aba(app) == "1"

    app.mostrar_aba(3)
    agenda = app.tela_da_frente
    chamada = next(
        c for c in dentro_de(agenda.corpo, ft.Container) if c.on_click and "Manutenção" in textos(c)
    )
    assert textos(chamada) == "Manutenção: 1 cliente para avisar"
    chamada.on_click(None)
    assert grupos(agenda) == ["Para avisar (1)", "Próximos (1)"]
    assert "Maria\nBox de canto (Suíte)\nRua Maria, 1\n" in textos(agenda.corpo)
    assert f"Instalado em {HA_UM_ANO:%d/%m/%Y} · há 1 ano" in textos(agenda.corpo)
    assert f"Avisar em {HOJE + timedelta(days=3):%d/%m/%Y}" in textos(agenda.corpo)


def test_sem_ninguem_para_avisar_nao_tem_numero_nem_chamada(app):
    instalar(app, dia=HOJE)
    app.mostrar_aba(3)
    assert numero_na_aba(app) is None
    assert "Manutenção:" not in textos(app.tela_da_frente.corpo)
    agenda = na_manutencao(app)
    assert grupos(agenda) == ["Para avisar (0)", "Próximos (1)"]


def test_mandar_mensagem_abre_o_whatsapp_e_anota(app, links):
    servico = instalar(app)
    agenda = na_manutencao(app)
    tocar(app, agenda.corpo, "Mandar mensagem")

    (link,) = links
    assert urlsplit(link).path == "/5565999991111"
    (mensagem,) = parse_qs(urlsplit(link).query)["text"]
    assert mensagem.startswith("Olá, Maria! Aqui é da Goiano Vidros.\n\nJá faz 1 ano da sua")
    assert app.dados.obter_servico(servico.id).aviso_manutencao == HOJE
    assert grupos(agenda) == ["Para avisar (0)", "Avisados (1)"]
    assert "Avisado hoje" in textos(agenda.corpo)
    assert numero_na_aba(app) is None

    # Abriu o WhatsApp e desistiu de mandar.
    assert ultimo_aviso(app) == "Maria passou para “Avisados”."
    app.page.janelinhas[-1].on_action(None)
    assert app.dados.obter_servico(servico.id).aviso_manutencao is None
    assert (grupos(agenda), numero_na_aba(app)) == (["Para avisar (1)"], "1")


def test_se_o_whatsapp_nao_abre_o_cliente_continua_na_lista(app):
    servico = instalar(app)
    agenda = na_manutencao(app)
    vistos: list[list[str]] = []
    app.page.update = lambda: vistos.append(grupos(agenda))
    tocar(app, agenda.corpo, "Mandar mensagem")
    assert ultimo_aviso(app) == "Não foi possível abrir o link neste aparelho."
    assert app.dados.obter_servico(servico.id).aviso_manutencao is None
    assert numero_na_aba(app) == "1"
    assert vistos[-1] == grupos(agenda) == ["Para avisar (1)"]  # na tela também


def test_o_numero_muda_quando_a_agenda_muda_ali_mesmo(app):
    """Concluir pela lista das fases, sem abrir o serviço nem trocar de aba."""
    servico = Servico(cliente=Cliente("Maria"), data=HA_UM_ANO, fase="pronto_instalar")
    app.dados.salvar_servico(servico)
    app.mostrar_aba(3)
    agenda = app.tela_da_frente
    agenda.modo.selected = ["fases"]
    agenda.reler()
    assert numero_na_aba(app) is None
    tocar(app, agenda.corpo, "Concluído")
    assert numero_na_aba(app) == "1"


@pytest.mark.parametrize("com_janelinha", [False, True])
def test_aberto_de_um_dia_para_o_outro(app, monkeypatch, com_janelinha):
    """Quem deixa o aplicativo aberto também é lembrado, ao voltar para ele."""
    instalar(app, dia=HA_UM_ANO + timedelta(days=1))
    agenda = na_manutencao(app)
    voltar = ft.AppLifecycleStateChangeEvent(
        name="app_lifecycle_state_change",
        control=None,
        data=None,
        state=ft.AppLifecycleState.RESUME,
    )
    app.page.on_app_lifecycle_state_change(voltar)
    assert (grupos(agenda), numero_na_aba(app)) == (["Para avisar (0)", "Próximos (1)"], None)
    if com_janelinha:
        tocar(app, agenda.corpo, "Anotar instalação antiga")

    class Amanha(date):
        @classmethod
        def today(cls) -> date:
            return HOJE + timedelta(days=1)

    for modulo in (app_goiano, tela_agenda, tela_manutencao):
        monkeypatch.setattr(modulo, "date", Amanha)
    app.page.on_app_lifecycle_state_change(voltar)
    assert numero_na_aba(app) == "1"
    # Com uma janelinha aberta, a tela de baixo espera.
    esperado = ["Para avisar (0)", "Próximos (1)"] if com_janelinha else ["Para avisar (1)"]
    assert grupos(agenda) == esperado


def test_toque_duplo_nao_manda_para_o_cliente_de_baixo(app, links):
    instalar(app)
    instalar(app, "Ana")
    agenda = na_manutencao(app)
    for _ in range(2):  # no segundo toque, o cartão do lugar já é o da Maria
        tocar(app, agenda.corpo, "Mandar mensagem")
    assert len(links) == 1
    assert grupos(agenda) == ["Para avisar (1)", "Avisados (1)"]


def test_ja_falei_e_ainda_nao_avisei(app):
    servico = instalar(app)
    agenda = na_manutencao(app)
    do_menu(app, agenda, "Já falei com o cliente")
    assert app.dados.obter_servico(servico.id).aviso_manutencao == HOJE
    assert grupos(agenda) == ["Para avisar (0)", "Avisados (1)"]
    do_menu(app, agenda, "Ainda não avisei")
    assert app.dados.obter_servico(servico.id).aviso_manutencao is None
    assert grupos(agenda) == ["Para avisar (1)"]


def test_nao_lembrar_mais_vale_para_tudo_do_cliente(app):
    ids = [instalar(app).id, instalar(app, descricao="Espelho", dia=HOJE).id]
    agenda = na_manutencao(app)
    do_menu(app, agenda, "Não lembrar mais")
    assert [app.dados.obter_servico(i).lembrar_manutencao for i in ids] == [False, False]
    assert grupos(agenda) == [] and numero_na_aba(app) is None
    app.page.janelinhas[-1].on_action(None)
    assert grupos(agenda) == ["Para avisar (1)"]


def test_marcar_a_visita(app):
    servico = instalar(app, orcamento=7, aviso_manutencao=HOJE - timedelta(days=2))
    agenda = na_manutencao(app)
    assert grupos(agenda) == ["Para avisar (0)", "Avisados (1)"]
    tocar(app, agenda.corpo, "Marcar visita")
    editor = da_frente(app)
    assert isinstance(editor, EditorServico) and editor.novo
    assert (editor.tipo.value, editor.nome.value) == ("manutencao", "Maria")
    assert editor.descricao.value == "Box de canto (Suíte)"
    editor._mudou_dia(HOJE + timedelta(days=2))
    editor._marcar()
    marcada = next(s for s in app.dados.listar_servicos() if s.tipo == "manutencao")
    assert (marcada.manutencao_de, marcada.orcamento, marcada.fase) == (servico.id, 7, "agendado")
    assert grupos(agenda) == ["Para avisar (0)", "Próximos (1)"]
    assert "Manutenção marcada: " in textos(agenda.corpo)
    assert numero_na_aba(app) is None

    # Tocar no cartão abre a manutenção, que é o que interessa agora.
    next(c for c in dentro_de(agenda.corpo, ft.Container) if c.on_click).on_click(None)
    assert da_frente(app).servico.id == marcada.id


def test_voltar_sem_marcar_nao_cria_nada(app):
    instalar(app)
    do_menu(app, na_manutencao(app), "Marcar visita")
    assert da_frente(app).nome.value == "Maria"
    app.fechar_view()
    assert len(app.dados.listar_servicos()) == 1


# ---------------------------------------------------------------------------
# A lista
# ---------------------------------------------------------------------------


def test_sem_instalacao_explica_e_deixa_anotar_uma_antiga(app):
    agenda = na_manutencao(app)
    assert "Nenhuma instalação concluída ainda." in textos(agenda.corpo)
    assert "12 meses depois" in textos(agenda.corpo)
    tocar(app, agenda.corpo, "Anotar instalação antiga")

    pergunta = janelinha(app)
    assert pergunta.title.value == "Quando foi a instalação?"
    ano = HA_UM_ANO.year
    assert str(ano) in textos(pergunta) and "seg" not in textos(pergunta)
    next(b for b in dentro_de(pergunta, ft.IconButton) if b.tooltip == "Ano anterior").on_click(
        None
    )
    tocar(app, pergunta, "Março")
    assert f"Março de {ano - 1}" in textos(pergunta) and "seg" in textos(pergunta)
    assert "Não lembra o dia?" in textos(pergunta)
    dia_dez = next(c for c in dentro_de(pergunta, ft.Container) if c.on_click and textos(c) == "10")
    app.page.esperar(dia_dez.on_click(None))

    editor, tela = da_frente(app), app.page.views[-1]
    assert (editor.servico.data, editor.servico.fase) == (date(ano - 1, 3, 10), "concluido")
    assert tela.appbar.title.value == "Instalação antiga"
    conteudo = tela.controls[0]
    assert "Dia da instalação" in textos(conteudo)
    assert "Fase" not in textos(conteudo) and "Tirar o dia" not in textos(conteudo)
    visiveis = [c.label for c in dentro_de(conteudo, ft.TextField, escondidos=False)]
    assert visiveis == [
        "O que foi instalado",
        "Observações (só para a empresa)",
        "Nome do cliente",
        "Telefone / WhatsApp",
        "Endereço",
    ]
    assert not list(dentro_de(conteudo, ft.Dropdown, escondidos=False))
    tocar(app, conteudo, "Guardar")
    assert ultimo_aviso(app) == "Escreva o nome do cliente ou o que vai ser feito."
    editor.nome.value = "Dona Lúcia"
    editor._marcar_mudanca()
    tocar(app, conteudo, "Guardar")
    assert ultimo_aviso(app) == "Dona Lúcia entrou na lista da manutenção."
    assert grupos(agenda) == ["Para avisar (1)"]
    assert "Dona Lúcia" in textos(agenda.corpo) and numero_na_aba(app) == "1"

    # Depois de guardada, abre como as outras.
    app.abrir_servico(app.dados.listar_servicos()[0])
    editor, tela = da_frente(app), app.page.views[-1]
    assert tela.appbar.title.value == "Serviço" and editor.manutencao.controle.visible
    assert "Fase" in textos(tela.controls[0])


def test_no_calendario_da_para_voltar_do_mes_para_o_ano(app):
    tocar(app, na_manutencao(app).corpo, "Anotar instalação antiga")
    pergunta = janelinha(app)
    tocar(app, pergunta, "Maio")
    titulo = next(c for c in dentro_de(pergunta, ft.Container) if c.tooltip == "Escolher o mês")
    titulo.on_click(None)
    assert botao(pergunta, "Dezembro") and "seg" not in textos(pergunta)


def test_lembrete_desligado(app):
    instalar(app)
    app.regras.meses_manutencao = 0
    app.dados.salvar_regras(app.regras)
    agenda = na_manutencao(app)
    assert "desligado" in textos(agenda.corpo) and grupos(agenda) == []
    assert numero_na_aba(app) is None
    tocar(app, agenda.corpo, "Abrir os Ajustes")
    assert isinstance(app.tela_da_frente, TelaAjustes)


def test_busca_e_lista_comprida(app):
    for n in range(POR_VEZ + 2):
        instalar(app, f"Cliente {n:02}", HOJE - timedelta(days=n))
    agenda = na_manutencao(app)

    def quantos() -> int:
        return len(list(dentro_de(agenda.corpo, ft.Card)))

    assert (quantos(), grupos(agenda)) == (
        POR_VEZ,
        ["Para avisar (0)", f"Próximos ({POR_VEZ + 2})"],
    )
    tocar(app, agenda.corpo, "Mostrar mais")
    assert quantos() == POR_VEZ + 2
    app.reler_tela()  # chegou alguma coisa, ou fechou um serviço: não encolhe
    assert quantos() == POR_VEZ + 2
    agenda.busca.value = " cliente 07 "
    agenda.busca.on_change(None)
    assert (quantos(), grupos(agenda)) == (1, ["Próximos (1)"])
    agenda.busca.value = "ninguém"
    agenda.busca.on_change(None)
    assert quantos() == 0 and "Ninguém encontrado." in textos(agenda.corpo)
    agenda.busca.value = ""
    na_manutencao(app)  # abriu a aba de novo
    assert quantos() == POR_VEZ


def test_a_conta_so_se_refaz_quando_muda_alguma_coisa(app):
    """O número na aba pede os lembretes a cada toque."""
    servico = instalar(app)
    antes = app.dados.lembretes()
    assert app.dados.lembretes() is antes
    servico.descricao = "Espelho"
    app.dados.salvar_servico(servico)
    (lembrete,) = app.dados.lembretes()
    assert lembrete.descricao == "Espelho"
    app.regras.meses_manutencao = 6
    app.dados.salvar_regras(app.regras)
    assert app.dados.lembretes()[0].dia == somar_meses(HA_UM_ANO, 6)


# ---------------------------------------------------------------------------
# No serviço e nos ajustes
# ---------------------------------------------------------------------------


def test_cartao_na_instalacao_concluida(app, links):
    servico = instalar(app)
    app.abrir_servico(servico)
    editor = da_frente(app)
    cartao = editor.manutencao.controle
    assert cartao.visible
    assert f"Instalado em {HA_UM_ANO:%d/%m/%Y} · há 1 ano" in textos(cartao)
    assert "Está na hora de avisar o cliente." in textos(cartao)

    editor.observacoes.value = "Portão azul"  # digitou e tocou direto no botão
    editor._marcar_mudanca()
    tocar(app, cartao, "Mandar mensagem")
    assert len(links) == 1
    assert "Avisado hoje" in textos(cartao)
    with pytest.raises(StopIteration):
        botao(cartao, "Mandar mensagem")

    editor.endereco.value = "Rua 2"  # voltou a digitar e desistiu do aviso
    editor._marcar_mudanca()
    app.page.janelinhas[-1].on_action(None)
    assert editor.endereco.value == "Rua 2"
    assert app.dados.obter_servico(servico.id).aviso_manutencao is None
    tocar(app, cartao, "Mandar mensagem")
    (mensagem,) = parse_qs(urlsplit(links[-1]).query)["text"]
    assert "Endereço: Rua 2" in mensagem  # o que acabou de digitar já vai
    app.fechar_view()  # ao fechar, não pode gravar por cima o serviço de antes
    salvo = app.dados.obter_servico(servico.id)
    assert (salvo.observacoes, salvo.aviso_manutencao) == ("Portão azul", HOJE)
    assert salvo.cliente.endereco == "Rua 2"


def test_antes_da_hora_o_cartao_so_oferece_marcar_a_visita(app):
    """Logo depois de concluir, "Mandar mensagem" seria mandar sem querer."""
    app.abrir_servico(instalar(app, dia=HOJE))
    cartao = da_frente(app).manutencao.controle
    assert f"Avisar em {somar_meses(HOJE, 12):%d/%m/%Y}" in textos(cartao)
    with pytest.raises(StopIteration):
        botao(cartao, "Mandar mensagem")
    tocar(app, cartao, "Marcar visita")
    da_frente(app)._mudou_dia(HOJE + timedelta(days=2))
    da_frente(app)._marcar()
    assert "Manutenção marcada: " in textos(cartao)
    with pytest.raises(StopIteration):
        botao(cartao, "Marcar visita")


def test_chave_de_lembrar_no_servico(app):
    servico = instalar(app)
    app.mostrar_aba(3)
    assert numero_na_aba(app) == "1"
    app.abrir_servico(servico)
    cartao = da_frente(app).manutencao.controle
    chave = next(dentro_de(cartao, ft.Switch))
    assert (chave.value, chave.label) == (True, "Lembrar a cada 12 meses")
    chave.value = False
    chave.on_change(None)
    assert app.dados.obter_servico(servico.id).lembrar_manutencao is False
    with pytest.raises(StopIteration):
        botao(cartao, "Mandar mensagem")
    chave.value = True
    chave.on_change(None)
    assert app.dados.obter_servico(servico.id).lembrar_manutencao is True
    assert botao(cartao, "Mandar mensagem")
    chave.value = False
    chave.on_change(None)
    app.fechar_view()
    assert numero_na_aba(app) is None


@pytest.mark.parametrize(
    "servico",
    [
        Servico(cliente=Cliente("Ana"), fase="pronto_instalar"),
        Servico("entrega", cliente=Cliente("Ana"), fase="concluido"),
        Servico("manutencao", cliente=Cliente("Ana"), fase="concluido"),
    ],
)
def test_cartao_so_aparece_na_instalacao_concluida(app, servico):
    app.dados.salvar_servico(servico)
    app.abrir_servico(servico)
    editor = da_frente(app)
    assert not editor.manutencao.controle.visible
    if servico.tipo == "instalacao":
        editor._mudar_fase("concluido")
        assert editor.manutencao.controle.visible


def test_servico_novo_nao_mostra_o_cartao(app):
    novo = Servico(data=HA_UM_ANO)
    novo.comecar_em("concluido")
    app.abrir_servico(novo, novo=True)
    assert not da_frente(app).manutencao.controle.visible


def test_prazo_nos_ajustes(app):
    instalar(app, dia=somar_meses(HOJE, -6))
    app.mostrar_aba(5)
    assert numero_na_aba(app) is None
    ajustes = app.tela_da_frente
    assert ajustes.meses_manutencao.value == "12"
    ajustes.meses_manutencao.value = "6"
    ajustes.salvar()
    assert app.dados.carregar_regras().meses_manutencao == 6
    assert numero_na_aba(app) == "1"
