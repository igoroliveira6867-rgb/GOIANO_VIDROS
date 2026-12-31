"""As telas abertas quando chega o que mudou em outro aparelho: nada que se digita se perde."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import flet as ft
import pytest

from aplicativo import app as app_goiano
from aplicativo.app import AppGoiano
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.tela_ajustes import TelaAjustes
from aplicativo.tela_calcular import TelaCalcular
from aplicativo.tela_orcamentos import EditorOrcamento, TelaOrcamentos
from aplicativo.tela_precos import TelaPrecos
from motor import CATALOGO, Cliente, ItemOrcamento, Orcamento
from motor.agenda import Servico, servico_do_orcamento
from motor.datas import somar_meses
from motor.estrutura import Estrutura, Modulo, Projeto
from tests.aparelhos import Aparelho, relogio  # noqa: F401
from tests.conftest import (
    da_frente,
    dentro_de,
    janelinha,
    orcamento_salvo,
    textos,
    tocar,
    ultimo_aviso,
)
from tests.pagina_falsa import ENDERECO


@pytest.fixture
def outro(app, pagina, tmp_path) -> Aparelho:
    """O celular de outra pessoa da empresa, ligado à mesma página que o ``app``."""
    app.page.esperar(app.sincronia.ligar(ENDERECO, copia=True))
    return Aparelho(tmp_path / "outro", pagina.dados)


def trocar(app: AppGoiano, outro: Aparelho) -> None:
    """Os dois ficam iguais, com as telas do ``app`` como estão."""
    outro.sincronizar()
    app.page.esperar(app.sincronia.conversar())
    if app.tem_janelinha:
        tocar(app, janelinha(app), "Entendi")
    outro.sincronizar()


def mostrar(app: AppGoiano, tipo: type):
    """Vai para uma aba e devolve a tela dela."""
    app.mostrar_aba(next(i for i, tela in enumerate(app.telas) if isinstance(tela, tipo)))
    return app.tela_da_frente


def titulos(tela: TelaOrcamentos) -> list[str]:
    return [cartao.title.value for cartao in dentro_de(tela.lista, ft.ListTile)]


# ---------------------------------------------------------------------------
# Orçamento
# ---------------------------------------------------------------------------


def test_orcamento_aberto_mostra_o_que_chegou_e_guarda_o_que_se_digita(app, outro):
    app.abrir_orcamento(orcamento_salvo(app))
    trocar(app, outro)
    editor = da_frente(app)
    editor.observacoes.value = "Entregar de man"  # ainda digitando
    editor.nome.value = "Maria Clara"

    de_la = outro.dados.obter_orcamento(1)
    de_la.cliente.nome, de_la.cliente.telefone = "Mariana", "65 99999-0000"
    de_la.itens.append(ItemOrcamento("janela_2f", {"largura": 900, "altura": 900}))
    outro.dados.salvar_orcamento(de_la)
    trocar(app, outro)

    assert da_frente(app) is editor
    assert editor.telefone.value == "65 99999-0000"
    assert editor.observacoes.value == "Entregar de man"
    assert editor.nome.value == "Maria Clara"  # o mesmo campo nos dois: fica o mais novo
    assert len(editor.lista_itens.controls) == 2
    for dados in (app.dados, outro.dados):
        orcamento = dados.obter_orcamento(1)
        assert orcamento.cliente == Cliente("Maria Clara", "65 99999-0000", "Rua 1")
        assert (orcamento.observacoes, len(orcamento.itens)) == ("Entregar de man", 2)


def test_abrir_pega_o_que_vale_agora_e_nao_o_que_a_lista_mostrava(app, outro):
    da_lista = orcamento_salvo(app)
    trocar(app, outro)
    de_la = outro.dados.obter_orcamento(1)
    de_la.observacoes = "Portão azul"
    outro.dados.salvar_orcamento(de_la)
    trocar(app, outro)
    item = ItemOrcamento("janela_2f", {"largura": 900, "altura": 900})
    mostrar(app, TelaCalcular)._colocar_no_orcamento(da_lista, item)
    assert da_frente(app).observacoes.value == "Portão azul"
    app.fechar_view()
    app.abrir_orcamento(da_lista)
    assert len(da_frente(app).lista_itens.controls) == 2
    app.fechar_view()
    orcamento = app.dados.obter_orcamento(1)
    assert (orcamento.observacoes, len(orcamento.itens)) == ("Portão azul", 2)


def test_o_mesmo_item_mudado_nos_dois(app, outro):
    app.abrir_orcamento(orcamento_salvo(app))
    trocar(app, outro)
    da_frente(app)._editar_item(0)
    editor = da_frente(app)
    editor.form.campo_ambiente.value = "Copa"
    editor.form.recalcular()

    de_la = outro.dados.obter_orcamento(1)
    de_la.itens[0].quantidade = 3
    outro.dados.salvar_orcamento(de_la)
    trocar(app, outro)
    assert da_frente(app) is editor and editor.form.campo_ambiente.value == "Copa"
    editor._salvar()
    trocar(app, outro)
    for dados in (app.dados, outro.dados):
        (item,) = dados.obter_orcamento(1).itens
        assert (item.ambiente, item.quantidade) == ("Copa", 3)


def test_item_tirado_em_outro_aparelho_volta_se_a_pessoa_salvar(app, outro):
    orcamento = orcamento_salvo(app)
    orcamento.itens.append(ItemOrcamento("janela_2f", {"largura": 900, "altura": 900}))
    app.abrir_orcamento(app.dados.salvar_orcamento(orcamento))
    trocar(app, outro)
    da_frente(app)._editar_item(0)
    de_la = outro.dados.obter_orcamento(1)
    del de_la.itens[0]
    outro.dados.salvar_orcamento(de_la)
    trocar(app, outro)
    assert len(app.dados.obter_orcamento(1).itens) == 1
    da_frente(app)._salvar()
    assert [i.ambiente for i in app.dados.obter_orcamento(1).itens] == ["", "Cozinha"]


def test_numero_novo_aparece_no_titulo_na_lista_e_na_busca(app, outro):
    """Os dois criaram o nº 1 sem internet: o que chegou depois à página ganha outro."""
    outro.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    app.abrir_orcamento(orcamento_salvo(app))
    trocar(app, outro)
    editor = da_frente(app)
    assert editor.titulo.value == "Orçamento nº 2 (era nº 1)"
    editor.observacoes.value = "Portão azul"
    app.fechar_view()
    assert app.dados.obter_orcamento(2).observacoes == "Portão azul"
    assert app.dados.obter_orcamento(1).cliente.nome == "João"

    lista = mostrar(app, TelaOrcamentos)
    assert titulos(lista) == ["Nº 2 (era nº 1) · Maria", "Nº 1 · João"]
    lista.busca.value = "1"  # o número que está no papel do cliente
    lista.reler()
    assert len(titulos(lista)) == 2


def test_lista_em_dia_quando_chega_e_quando_a_tela_de_cima_fecha(app, outro):
    lista = mostrar(app, TelaOrcamentos)
    outro.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    trocar(app, outro)
    assert titulos(lista) == ["Nº 1 · João"]
    app.abrir_orcamento(app.dados.obter_orcamento(1))
    da_frente(app).nome.value = "João Pedro"
    app.fechar_view()
    assert titulos(lista) == ["Nº 1 · João Pedro"]


def test_a_aba_so_se_refaz_se_usa_o_que_chegou(app, outro):
    lista = mostrar(app, TelaOrcamentos)
    antes = lista.lista.controls
    outro.dados.salvar_projeto(Projeto(nome="Sacada"))
    trocar(app, outro)
    assert lista.lista.controls is antes  # quem está rolando a lista não perde o lugar
    outro.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    trocar(app, outro)
    assert titulos(lista) == ["Nº 1 · João"]


# ---------------------------------------------------------------------------
# Excluído em outro aparelho
# ---------------------------------------------------------------------------


def test_servico_excluido_nao_volta_com_o_que_estava_digitado(app):
    servico = Servico(cliente=Cliente("Maria"))
    app.dados.salvar_servico(servico)
    app.abrir_servico(servico)
    da_frente(app).observacoes.value = "Levar escada"
    da_frente(app)._marcar_mudanca()
    app.dados.excluir_servico(servico.id)
    assert da_frente(app).reler() is False
    app.fechar_view()
    assert app.dados.listar_servicos() == []


def test_excluido_em_outro_aparelho_fecha_e_avisa(app, outro):
    orcamento = orcamento_salvo(app, "Aprovado")
    servico = servico_do_orcamento(orcamento)
    app.dados.salvar_servico(servico)
    projeto = Projeto(nome="Sacada")
    app.dados.salvar_projeto(projeto)
    trocar(app, outro)

    app.abrir_orcamento(orcamento)
    app.abrir_servico(servico)
    da_frente(app).observacoes.value = "Levar escada"
    da_frente(app)._marcar_mudanca()
    outro.dados.excluir_orcamento(1)
    trocar(app, outro)
    assert app._abertas == []  # o serviço estava aberto por cima do orçamento
    assert ultimo_aviso(app) == "O orçamento nº 1 (Maria) foi excluído em outro aparelho."
    assert app.dados.listar_orcamentos() == []
    assert app.dados.listar_servicos()[0].observacoes == "Levar escada"

    app.abrir_servico(servico)
    outro.dados.excluir_servico(servico.id)
    trocar(app, outro)
    assert app._abertas == []
    assert ultimo_aviso(app) == "O serviço de Maria na agenda foi excluído em outro aparelho."

    app.abrir_projeto(projeto)
    outro.dados.excluir_projeto(projeto.id)
    trocar(app, outro)
    assert app._abertas == [] and app.dados.listar_projetos() == []
    assert ultimo_aviso(app) == "O projeto “Sacada” foi excluído em outro aparelho."


def test_quem_esta_mexendo_ganha_de_quem_excluiu(app, outro):
    app.abrir_orcamento(orcamento_salvo(app))
    trocar(app, outro)
    editor = da_frente(app)
    editor.telefone.value = "65 98888-0000"
    outro.dados.excluir_orcamento(1)
    trocar(app, outro)
    assert da_frente(app) is editor
    assert outro.dados.obter_orcamento(1).cliente.telefone == "65 98888-0000"


@pytest.mark.parametrize("tela", [EditorOrcamento, EditorServico])
def test_o_que_ainda_nao_foi_salvo_continua_aberto(app, outro, tela):
    if tela is EditorOrcamento:
        app.abrir_orcamento(Orcamento())
    else:
        app.abrir_servico(Servico(), novo=True)
    outro.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    trocar(app, outro)
    assert isinstance(da_frente(app), tela)
    da_frente(app).nome.value = "Ana"
    if tela is EditorServico:
        da_frente(app)._marcar_mudanca()
    app.fechar_view()
    salvos = app.dados.listar_orcamentos() + app.dados.listar_servicos()
    assert {registro.cliente.nome for registro in salvos} == {"Ana", "João"}


# ---------------------------------------------------------------------------
# Serviço e projeto
# ---------------------------------------------------------------------------


def test_servico_aberto_junta_a_hora_digitada_com_o_que_chegou(app, outro):
    servico = Servico(cliente=Cliente("Ana"))
    app.dados.salvar_servico(servico)
    trocar(app, outro)
    app.abrir_servico(servico)
    editor = da_frente(app)
    editor.hora.value = "14h3"  # ainda vai digitar o zero
    editor._marcar_mudanca()

    de_la = outro.dados.obter_servico(servico.id)
    de_la.cliente.telefone = "65 99999-0000"
    de_la.mudar_fase("pedir_vidro")
    outro.dados.salvar_servico(de_la)
    trocar(app, outro)
    assert (editor.hora.value, editor.telefone.value) == ("14h3", "65 99999-0000")
    assert editor.servico.fase == "pedir_vidro"

    editor.hora.value = "14h30"
    editor._marcar_mudanca()
    editor._salvar()
    assert editor.hora.value == "14:30"
    trocar(app, outro)
    de_la = outro.dados.obter_servico(servico.id)
    assert (f"{de_la.hora:%H:%M}", de_la.fase) == ("14:30", "pedir_vidro")


def test_manutencao_em_dia_com_o_que_chega(app, outro):
    """Outro aparelho concluiu a instalação, mudou o prazo e avisou o cliente."""
    hoje = date.today()
    agenda = mostrar(app, TelaAgenda)
    agenda.modo.selected = ["manutencao"]
    agenda.reler()
    na_aba = app.icones_da_agenda[0]
    assert na_aba.badge is None

    servico = Servico(cliente=Cliente("Maria"), data=somar_meses(hoje, -6))
    servico.comecar_em("concluido")
    outro.dados.salvar_servico(servico)
    trocar(app, outro)
    assert "Próximos (1)" in textos(agenda.corpo) and na_aba.badge is None

    outro.dados.salvar_regras(replace(outro.dados.carregar_regras(), meses_manutencao=6))
    trocar(app, outro)
    assert "Para avisar (1)" in textos(agenda.corpo) and na_aba.badge == "1"

    mostrar(app, TelaCalcular)  # o número muda em qualquer aba
    servico.aviso_manutencao = hoje
    outro.dados.salvar_servico(servico)
    trocar(app, outro)
    assert na_aba.badge is None


def test_projeto_aberto_mostra_o_que_chegou_sem_sair_da_estrutura(app, outro):
    app.page.de_computador()
    porta, janela = (Estrutura(nome=nome, modulos=[Modulo("fixo")]) for nome in ("Porta", "Janela"))
    projeto = Projeto(nome="Casa", estruturas=[porta, janela])
    app.dados.salvar_projeto(projeto)
    trocar(app, outro)
    app.abrir_projeto(projeto)
    editor = da_frente(app)
    editor._escolher_estrutura(1)
    editor.selecionar(0)
    editor._mudar_vao(largura=1700)
    assert editor.historico

    de_la = outro.dados.obter_projeto(projeto.id)
    de_la.estruturas[1].altura = 1900
    de_la.estruturas.insert(0, Estrutura(nome="Box"))
    de_la.cliente = "Seu Jorge"
    outro.dados.salvar_projeto(de_la)
    trocar(app, outro)
    assert (editor.e.nome, editor.e.largura, editor.e.altura) == ("Janela", 1700, 1900)
    assert (editor.campo_altura.value, editor.campo_cliente.value) == ("1900", "Seu Jorge")
    assert editor.resultado.estrutura.altura == 1900
    assert editor.historico == [] and editor.botao_desfazer.disabled  # desfaria o do outro

    de_la = outro.dados.obter_projeto(projeto.id)
    de_la.estruturas[2].modulos.clear()  # a peça que está escolhida aqui
    outro.dados.salvar_projeto(de_la)
    trocar(app, outro)
    assert editor.selecionado is None

    de_la = outro.dados.obter_projeto(projeto.id)
    de_la.estruturas.pop()  # a estrutura que está aberta aqui
    outro.dados.salvar_projeto(de_la)
    trocar(app, outro)
    assert editor.e.nome == "Box"


def test_projeto_aberto_so_desenha_de_novo_se_precisar(app, outro):
    projeto = Projeto(nome="Casa", estruturas=[Estrutura(modulos=[Modulo("fixo")])])
    app.dados.salvar_projeto(projeto)
    app.abrir_projeto(projeto)
    trocar(app, outro)
    antes = da_frente(app).resultado
    outro.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    trocar(app, outro)
    assert da_frente(app).resultado is antes
    regras = outro.dados.carregar_regras()
    regras.arredondamento_mm = 100
    outro.dados.salvar_regras(regras)
    trocar(app, outro)
    assert da_frente(app).resultado is not antes


# ---------------------------------------------------------------------------
# Preços e ajustes: só são salvos no botão
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("mexendo", [True, False])
def test_precos_que_chegam_com_a_tela_aberta(app, outro, mexendo):
    precos = mostrar(app, TelaPrecos)
    if mexendo:
        precos.margem.value = "55"
    tabela = outro.dados.carregar_tabela()
    tabela.mao_de_obra_m2 = Decimal(99)
    outro.dados.salvar_tabela(tabela)
    trocar(app, outro)
    if mexendo:  # não apaga o que a pessoa está digitando; junta ao salvar
        assert (precos.margem.value, precos.mao_m2.value) != ("55", "99")
        precos.salvar()
        trocar(app, outro)
    assert precos.mao_m2.value == "99"
    for dados in (app.dados, outro.dados):
        tabela = dados.carregar_tabela()
        assert tabela.mao_de_obra_m2 == 99
        assert (tabela.margem_pct == 55) == mexendo


@pytest.mark.parametrize("mexendo", [True, False])
def test_ajustes_que_chegam_com_a_tela_aberta(app, outro, mexendo):
    ajustes = mostrar(app, TelaAjustes)
    if mexendo:
        ajustes.validade.value = "30"
        ajustes.campos_empresa["cidade"].value = "Várzea Grande"
    regras, empresa = outro.dados.carregar_regras(), outro.dados.carregar_empresa()
    regras.parcelas_sem_juros, empresa.telefone = 6, "65 99336-2478"
    outro.dados.salvar_regras(regras)
    outro.dados.salvar_empresa(empresa)
    trocar(app, outro)
    if mexendo:
        assert ajustes.validade.value == "30"
        ajustes.salvar()
        trocar(app, outro)
    assert ajustes.parcelas.value == "6"
    assert ajustes.campos_empresa["telefone"].value == "65 99336-2478"
    for dados in (app.dados, outro.dados):
        regras, empresa = dados.carregar_regras(), dados.carregar_empresa()
        assert (regras.parcelas_sem_juros, empresa.telefone) == (6, "65 99336-2478")
        assert (regras.validade_dias == 30) == mexendo
        assert (empresa.cidade == "Várzea Grande") == mexendo


@pytest.mark.parametrize("mexendo", [True, False])
def test_ferragens_do_modelo_que_chegam_com_a_tela_aberta(app, outro, mexendo):
    ajustes = mostrar(app, TelaAjustes)
    porta, janela = CATALOGO["porta_correr_2f"], CATALOGO["janela_2f"]
    ajustes._editar_composicao(porta)
    editor = da_frente(app)
    antes = len(editor.linhas_ferragens)
    if mexendo:
        editor.remover(editor.linhas_ferragens[0])
        editor.remover(editor.linhas_ferragens[0])

    regras = outro.dados.carregar_regras()
    for modelo in (porta, janela):
        composicao = modelo.composicao
        regras.composicoes[modelo.chave] = type(composicao)(
            composicao.perfis, composicao.ferragens[1:]
        )
    outro.dados.salvar_regras(regras)
    trocar(app, outro)
    assert len(editor.linhas_ferragens) == antes - (2 if mexendo else 1)
    editor.salvar()
    regras = app.dados.carregar_regras()
    assert len(regras.composicao_do_modelo(porta.chave).ferragens) == len(editor.linhas_ferragens)
    assert regras.composicoes[janela.chave].ferragens == janela.composicao.ferragens[1:]


def test_calculadora_usa_os_precos_que_chegaram_com_as_medidas_digitadas(app, outro):
    calcular = mostrar(app, TelaCalcular)
    for medida, valor in (("largura", "1870"), ("altura", "1200")):
        calcular.form.campos_medida[medida].value = valor
    calcular.form.recalcular()
    antes = calcular.form.resultado.total
    tabela = outro.dados.carregar_tabela()
    tabela.margem_pct += 10
    outro.dados.salvar_tabela(tabela)
    trocar(app, outro)
    assert calcular.form.campos_medida["largura"].value == "1870"
    assert calcular.form.resultado.item.medidas["largura"] == 1870
    assert calcular.form.resultado.total > antes


# ---------------------------------------------------------------------------
# Janelinha aberta: os dados esperam
# ---------------------------------------------------------------------------


def test_sabe_se_ha_uma_janelinha_aberta(app, monkeypatch):
    monkeypatch.setattr(app_goiano, "JANELINHA_SUMINDO", 1)
    app.avisar("Os avisos não contam")
    assert not app.tem_janelinha
    aberta = ft.AlertDialog(title="Oi")
    app.abrir_dialogo(aberta)
    assert app.tem_janelinha
    app.fechar_dialogo(aberta)
    assert app.tem_janelinha  # ainda está sumindo: o que ela faz por último está por vir
    app._ultima_fechou -= 2
    assert not app.tem_janelinha
