"""As telas sem o Flutter: abrir, salvar, voltar e desfazer (a página é a do conftest)."""

import asyncio
from collections.abc import Callable
from datetime import date

import flet as ft
import pytest

from aplicativo import atualizacao
from aplicativo.app import AppGoiano
from aplicativo.atualizacao import NOVA, Busca
from aplicativo.estilo import POR_VEZ
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_modelos import EditorComposicao
from aplicativo.tela_orcamentos import EditorOrcamento, TelaOrcamentos
from aplicativo.tela_precos import TelaPrecos
from aplicativo.tela_projetos import TelaProjetos
from motor import CATALOGO, Cliente, ItemOrcamento, Orcamento
from motor.agenda import Servico, servico_do_orcamento
from motor.estrutura import Projeto
from tests.conftest import da_frente, dentro_de, orcamento_salvo, ultimo_aviso

HOJE = date.today()


def test_todas_as_abas_montam(app):
    app.dados.salvar_servico(Servico(cliente=Cliente("Ana"), data=HOJE))
    app.dados.salvar_servico(servico_do_orcamento(orcamento_salvo(app, "Aprovado")))
    for indice in range(len(app.telas)):
        app.mostrar_aba(indice)
    agenda = next(tela for tela in app.telas if isinstance(tela, TelaAgenda))
    agenda.modo.selected = ["fases"]
    agenda.construir()
    assert agenda.filtro.options[0].text == "Em andamento (2)"


@pytest.mark.parametrize("qual", [TelaOrcamentos, TelaProjetos])
def test_lista_comprida_aparece_aos_poucos(app, qual):
    """Com anos de trabalho, montar todos de uma vez travaria a tela."""
    for n in range(POR_VEZ + 3):
        if qual is TelaOrcamentos:
            app.dados.salvar_orcamento(Orcamento(cliente=Cliente(f"Cliente {n}")))
        else:
            app.dados.salvar_projeto(Projeto(nome=f"Projeto {n}"))
    tela = next(tela for tela in app.telas if isinstance(tela, qual))
    app.mostrar_aba(app.telas.index(tela))

    def quantos() -> int:
        return len(list(dentro_de(tela.lista, ft.Card)))

    def mais() -> list[ft.OutlinedButton]:
        return list(dentro_de(tela.lista, ft.OutlinedButton))

    assert quantos() == POR_VEZ
    mais()[0].on_click(None)
    assert quantos() == POR_VEZ + 3 and mais() == []
    app.reler_tela()  # chegou alguma coisa, ou fechou um editor: não encolhe
    assert quantos() == POR_VEZ + 3
    tela.busca.value = f" {POR_VEZ + 2} "
    tela.busca.on_change(None)
    assert quantos() == (2 if qual is TelaOrcamentos else 1)  # o cliente e o número
    tela.busca.value = ""
    tela.busca.on_change(None)
    assert quantos() == POR_VEZ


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


# ---------------------------------------------------------------------------
# Toque duplo: quando chega o segundo, a linha de baixo já está no mesmo lugar
# ---------------------------------------------------------------------------


def itens_do_orcamento(app: AppGoiano) -> tuple[Callable[[], ft.Control], Callable[[], list]]:
    orcamento = orcamento_salvo(app)
    orcamento.itens += [
        ItemOrcamento("janela_2f", {"largura": n, "altura": 900}) for n in (800, 900)
    ]
    app.abrir_orcamento(app.dados.salvar_orcamento(orcamento))
    return da_frente(app).view, lambda: app.dados.obter_orcamento(1).itens


def cores_do_vidro(app: AppGoiano) -> tuple[Callable[[], ft.Control], Callable[[], list]]:
    precos = next(tela for tela in app.telas if isinstance(tela, TelaPrecos))
    tela = precos.construir()
    return lambda: tela, lambda: precos.cores


def ferragens_do_modelo(app: AppGoiano) -> tuple[Callable[[], ft.Control], Callable[[], list]]:
    editor = EditorComposicao(app, CATALOGO["porta_correr_2f"])
    return lambda: editor.coluna_ferragens, lambda: editor.linhas_ferragens


@pytest.mark.parametrize("lista", [itens_do_orcamento, cores_do_vidro, ferragens_do_modelo])
def test_toque_duplo_em_remover_nao_leva_a_linha_de_baixo(app, lista):
    tela, linhas = lista(app)

    def tocar() -> None:
        textos = [b for b in dentro_de(tela(), ft.TextButton) if b.content == "Remover"]
        icones = [b for b in dentro_de(tela(), ft.IconButton) if b.icon == ft.Icons.DELETE_OUTLINE]
        [*textos, *icones][0].on_click(None)  # o da primeira linha que ainda está lá

    antes = list(linhas())
    for quantas in (1, 2):
        tocar()
        tocar()
        assert linhas() == antes[quantas:]
        app._ultimo_toque -= 1  # um segundo depois


def test_toque_duplo_passa_uma_fase_so(app):
    app.dados.salvar_servico(Servico(cliente=Cliente("Ana"), data=HOJE, fase="na_tempera"))
    agenda = next(tela for tela in app.telas if isinstance(tela, TelaAgenda))

    def proxima(tela: ft.Control, tipo: type) -> ft.Control:
        return next(b for b in dentro_de(tela, tipo) if b.icon == ft.Icons.ARROW_FORWARD)

    for _ in range(2):
        proxima(agenda.construir(), ft.TextButton).on_click(None)
    (servico,) = app.dados.listar_servicos()
    assert servico.fase == "pronto_retirar"
    app._ultimo_toque -= 1
    app.abrir_servico(servico)
    depois = servico.proxima_fase
    for _ in range(2):
        proxima(da_frente(app).view(), ft.FilledButton).on_click(None)
    assert app.dados.listar_servicos()[0].fase == depois


def test_excluir_orcamento_e_projeto_apaga_um_so(app):
    app.abrir_orcamento(orcamento_salvo(app))
    da_frente(app)._confirmar_exclusao()
    pergunta = app.page.janelinhas[-1]
    pergunta.actions[-1].on_click(None)
    pergunta.actions[-1].on_click(None)
    asyncio.run(pergunta.on_dismiss(None))  # a janelinha sumiu da tela
    assert (app.dados.listar_orcamentos(), app._abertas) == ([], [])
    assert ultimo_aviso(app) == "Orçamento excluído."

    fica, sai = Projeto(nome="Fica"), Projeto(nome="Sai")
    app.dados.salvar_projeto(fica)
    app.dados.salvar_projeto(sai)
    projetos = next(tela for tela in app.telas if isinstance(tela, TelaProjetos))
    projetos.construir()
    projetos._confirmar_exclusao(sai)
    pergunta = app.page.janelinhas[-1]
    pergunta.actions[-1].on_click(None)
    assert not pergunta.open
    assert [p.nome for p in app.dados.listar_projetos()] == ["Fica"]


def test_janelinha_nao_fecha_por_fora_e_cabe_no_celular(app):
    """O segundo toque no fundo de uma janelinha comum fechava a tela de baixo."""
    no_celular, no_computador = (ft.AlertDialog(title="Oi") for _ in range(2))
    app.abrir_dialogo(no_celular)
    app.page.de_computador()
    app.abrir_dialogo(no_computador)
    for janelinha in (no_celular, no_computador):
        assert janelinha.modal and janelinha.scrollable
    assert no_celular.inset_padding.left == 16 and no_computador.inset_padding is None


def test_enter_duas_vezes_cria_uma_cor_sem_reclamar(app):
    precos = next(tela for tela in app.telas if isinstance(tela, TelaPrecos))
    precos.construir()
    precos._nova_cor()
    janelinha = app.page.janelinhas[-1]
    campo = janelinha.content
    campo.on_submit(None)
    assert janelinha.open and campo.error == "Preencha este campo"
    campo.value = " Jateado "
    campo.on_submit(None)
    campo.on_submit(None)
    assert precos.cores.count("Jateado") == 1
    assert app.page.janelinhas == [janelinha] and not janelinha.open  # nenhum aviso de erro


def test_copiar_que_falha_vira_aviso(app):
    """No Windows, outro programa pode travar o "copiar". O erro derrubava a tela inteira."""

    class CopiarTravado:
        falhas = 2

        async def set(self, texto: str) -> None:
            if self.falhas:
                self.falhas -= 1
                raise RuntimeError("Unable to open clipboard")
            self.texto = texto

    app.servico_copiar = CopiarTravado()
    assert app.page.esperar(app.copiar("oi"))
    assert app.servico_copiar.texto == "oi"
    assert ultimo_aviso(app).startswith("Texto copiado")

    app.servico_copiar.falhas = 99
    assert not app.page.esperar(app.copiar("oi"))
    assert ultimo_aviso(app) == "Não consegui copiar. Tente de novo."
