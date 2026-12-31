"""Dois aplicativos inteiros ligados à mesma página: quando conversam e o que a pessoa vê."""

import asyncio
import threading
from types import SimpleNamespace

import flet as ft
import pytest

from aplicativo import acompanhamento, copias_guardadas, tela_sincronia
from aplicativo.acompanhamento import (
    APLICATIVO_ANTIGO,
    CODIGO_NAO_VALE,
    DADOS_APAGADOS,
    FORA_DOS_OUTROS,
    JA_LIGADA,
    PAGINA_ANTIGA,
    SEM_RESPOSTA,
    ErroDaPagina,
    Ligacao,
)
from aplicativo.app import AppGoiano
from aplicativo.copias_guardadas import EXCLUIR, LIGAR
from aplicativo.sincronia import Disputa
from aplicativo.tela_copias import TelaCopia
from aplicativo.tela_sincronia import FALTA_ESCOLHER, Sincronia
from motor import Cliente, Empresa, Orcamento
from motor.agenda import Servico
from tests.aparelhos import relogio  # noqa: F401
from tests.conftest import (
    avisos,
    botao,
    da_frente,
    dentro_de,
    janelinha,
    orcamento_salvo,
    textos,
    tocar,
    ultimo_aviso,
)
from tests.pagina_falsa import ENDERECO

AJUSTES = 5
INESPERADO = Sincronia._inesperado  # o de verdade: nos testes, um erro desses para tudo


@pytest.fixture
def computador(app, pagina) -> AppGoiano:
    """O primeiro aparelho, já ligado."""
    app.page.esperar(app.sincronia.ligar(ENDERECO, copia=True))
    return app


@pytest.fixture
def celular(computador, tmp_path, abrir_app) -> AppGoiano:
    """O segundo, que entrou com o código curto."""
    celular = abrir_app(tmp_path / "celular")
    entrar(computador, celular)
    return celular


def entrar(quem_convida: AppGoiano, quem_entra: AppGoiano) -> None:
    codigo = quem_convida.page.esperar(quem_convida.sincronia.convidar())
    quem_entra.page.esperar(quem_entra.sincronia.entrar(codigo))


def olhar(app: AppGoiano) -> None:
    """Passou o tempo de conversar de novo com a página."""
    app.sincronia.chamar()
    app.page.esperar()


def mudar_de_estado(app: AppGoiano, estado: ft.AppLifecycleState) -> None:
    """O Android (ou o Windows) avisa que o aplicativo saiu da tela, ou voltou."""
    app.page.on_app_lifecycle_state_change(SimpleNamespace(state=estado))


def clientes(app: AppGoiano) -> dict[int, str]:
    return {o.numero: o.cliente.nome for o in app.dados.listar_orcamentos()}


def cartao(app: AppGoiano) -> ft.Control:
    """O cartão "Aparelhos da empresa", em Ajustes."""
    app.mostrar_aba(AJUSTES)
    return app.tela_da_frente.aparelhos.controle


def preencher(app: AppGoiano, texto: str) -> ft.TextField:
    """Digita na janelinha aberta e toca em "Ligar"."""
    (campo,) = dentro_de(janelinha(app).content, ft.TextField)
    campo.value = texto
    tocar(app, janelinha(app), "Ligar")
    return campo


# ---------------------------------------------------------------------------
# Ligar
# ---------------------------------------------------------------------------


def test_liga_o_primeiro_e_depois_o_outro_pelos_botoes(app, pagina, tmp_path, abrir_app):
    app.dados.salvar_orcamento(Orcamento(cliente=Cliente("Maria")))
    tocar(app, cartao(app), "Este é o primeiro")
    assert "vão ficar guardados também na página da empresa" in textos(janelinha(app).content)
    (campo,) = dentro_de(janelinha(app).content, ft.TextField)
    assert campo.value == "acompanhe.goianovidros.com.br"
    assert preencher(app, ENDERECO).error is None

    chave = app.dados.carregar_ligacao().chave
    assert pagina.chave == chave
    assert janelinha(app).title.value == "Guarde o código de recuperação"
    assert f"{ENDERECO}#{chave}" in textos(janelinha(app).content)
    tocar(app, janelinha(app), "Fechar")
    assert "Em dia com os outros aparelhos." in textos(cartao(app))

    tocar(app, cartao(app), "Ligar outro aparelho")
    (codigo,) = [t for t in textos(janelinha(app).content).splitlines() if t.startswith("http")]
    outro = abrir_app(tmp_path / "outro")
    tocar(outro, cartao(outro), "Já tem outro ligado")
    assert preencher(outro, "1234").error == "O código tem 8 números. Confira no outro aparelho."
    assert preencher(outro, codigo).error is None
    assert not janelinha(outro).open
    assert ultimo_aviso(outro) == "Ligado. Os dados da empresa estão chegando."
    assert clientes(outro) == {1: "Maria"}
    assert "Em dia com os outros aparelhos." in textos(cartao(outro))


def test_na_pagina_da_empresa_o_codigo_sao_so_os_numeros():
    da_empresa = Ligacao("https://acompanhe.goianovidros.com.br", "chave")
    assert da_empresa.codigo_curto("12345678") == "1234 5678"
    for digitado in ("12345678", " 1234 5678 ", "1234-5678"):
        assert acompanhamento.ler_codigo(digitado) == (da_empresa.endereco, "12345678")


def test_codigo_curto_serve_uma_vez_e_o_de_recuperacao_sempre(
    computador, pagina, tmp_path, abrir_app
):
    codigo = computador.page.esperar(computador.sincronia.convidar())
    aparelhos = [abrir_app(tmp_path / nome) for nome in ("celular", "atrasado", "novo")]
    for aparelho in aparelhos:
        tocar(aparelho, cartao(aparelho), "Já tem outro ligado")
    assert preencher(aparelhos[0], codigo).error is None
    assert preencher(aparelhos[1], codigo).error == CODIGO_NAO_VALE
    tocar(aparelhos[2], janelinha(aparelhos[2]).content, "Usar o código de recuperação")
    recuperacao = computador.dados.carregar_ligacao().codigo_de_recuperacao
    assert preencher(aparelhos[2], recuperacao[:-1]).error.startswith("O código veio cortado")
    assert preencher(aparelhos[2], recuperacao).error is None


def test_primeiro_aparelho_quando_a_pagina_ja_tem_dono(computador, tmp_path, abrir_app):
    outro = abrir_app(tmp_path / "outro")
    tocar(outro, cartao(outro), "Este é o primeiro")
    assert preencher(outro, ENDERECO).error == JA_LIGADA
    assert outro.dados.carregar_ligacao().endereco == ""


def test_pagina_publicada_antes_desta_versao(app, pagina):
    pagina.guarda_dados = False
    tocar(app, cartao(app), "Este é o primeiro")
    assert preencher(app, ENDERECO).error == PAGINA_ANTIGA
    assert not app.sincronia.ligada


def test_quem_ja_usava_so_os_links_passa_a_guardar_os_dados(app, pagina, monkeypatch):
    app.page.esperar(app.sincronia.ligar(ENDERECO))
    app.dados.salvar_servico(Servico(id="ana", cliente=Cliente("Ana")))
    link = app.page.esperar(app.acompanhamento.criar_link("ana"))
    assert "POST /api/dados" not in pagina.pedidos

    chave = pagina.chave
    tocar(app, cartao(app), "Este é o primeiro")
    preencher(app, ENDERECO)
    assert app.sincronia.ligada and pagina.chave == chave
    assert ("agenda", "ana") in pagina.dados.registros
    assert ("links", "ana") in pagina.dados.registros
    assert app.dados.carregar_ligacao().link("ana") == link


def test_toque_duplo_em_ligar(app, pagina, monkeypatch):
    tocar(app, cartao(app), "Este é o primeiro")
    aberta = janelinha(app)
    (campo,) = dentro_de(aberta.content, ft.TextField)
    campo.value = ENDERECO
    responder = threading.Event()

    def pedir_devagar(*args) -> dict:
        responder.wait(5)
        return pagina.pedir(*args)

    monkeypatch.setattr(acompanhamento, "pedir", pedir_devagar)

    async def dois_toques() -> None:
        primeiro = asyncio.create_task(botao(aberta, "Ligar").on_click(None))
        await asyncio.sleep(0)
        await botao(aberta, "Ligando...").on_click(None)
        responder.set()
        await primeiro

    app.page.esperar(dois_toques())
    assert pagina.pedidos.count("POST /api/ligar") == 1
    assert not aberta.open


# ---------------------------------------------------------------------------
# Conversar sozinho
# ---------------------------------------------------------------------------


def test_o_que_se_salva_num_aparece_no_outro(computador, celular):
    orcamento = orcamento_salvo(computador)
    computador.page.esperar()
    assert clientes(celular) == {}
    olhar(celular)
    assert clientes(celular) == {1: "Maria"}

    celular.abrir_orcamento(celular.dados.obter_orcamento(1))
    da_frente(celular).observacoes.value = "Portão azul"
    celular.fechar_view()
    celular.page.esperar()
    computador.abrir_orcamento(orcamento)
    olhar(computador)
    assert da_frente(computador).observacoes.value == "Portão azul"


def test_varias_mudancas_seguidas_vao_de_uma_vez(computador, pagina):
    pagina.pedidos.clear()
    for nome in ("Ana", "Bia", "Caio"):
        computador.dados.salvar_orcamento(Orcamento(cliente=Cliente(nome)))
    computador.page.esperar()
    assert pagina.pedidos == ["POST /api/dados"]


def test_sem_estar_ligado_nada_vai_para_a_internet(app, pagina):
    orcamento_salvo(app)
    app.sincronia.chamar()
    app.page.esperar()
    assert pagina.pedidos == []
    assert app.sincronia.acao_da_barra() is None


def test_com_o_aplicativo_na_tela_ele_olha_de_tempos_em_tempos(
    computador, celular, pagina, monkeypatch
):
    monkeypatch.setattr(tela_sincronia, "OLHAR_JA", 0.001)
    pagina.pedidos.clear()
    mudar_de_estado(celular, ft.AppLifecycleState.RESUME)
    orcamento_salvo(computador)

    async def ate_chegar() -> None:
        async with asyncio.timeout(5):
            while not clientes(celular):
                await asyncio.sleep(0.001)
        mudar_de_estado(celular, ft.AppLifecycleState.HIDE)

    async def os_dois() -> None:
        enviar = asyncio.create_task(ate_chegar())
        while computador.page._tarefas:
            await computador.page._tarefas.pop(0)
        while celular.page._tarefas:
            await celular.page._tarefas.pop(0)
        await enviar

    asyncio.run(os_dois())
    assert clientes(celular) == {1: "Maria"}
    assert not celular.sincronia._conversando  # fora da tela, parou


def test_quanto_espera_ate_conversar_de_novo(computador, monkeypatch):
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (10, 30, 60))
    monkeypatch.setattr(tela_sincronia.time, "monotonic", lambda: 1000.0)
    sincronia = computador.sincronia
    assert [sincronia._ate_a_proxima(falhas) for falhas in (1, 2, 3, 9)] == [10, 30, 60, 60]
    sincronia._ultima_novidade = 900
    assert sincronia._ate_a_proxima(0) is None  # em segundo plano
    sincronia.na_tela = True
    assert sincronia._ate_a_proxima(0) == tela_sincronia.OLHAR_JA
    sincronia._ultima_novidade = 800
    assert sincronia._ate_a_proxima(0) == tela_sincronia.OLHAR_DEPOIS
    computador.acompanhamento.erro = ErroDaPagina("O link não foi")  # os dados continuam
    assert sincronia._ate_a_proxima(0) == tela_sincronia.OLHAR_DEPOIS
    sincronia.erro = ErroDaPagina("A chave mudou")
    assert sincronia._ate_a_proxima(0) is None


def test_ao_abrir_o_aplicativo_ele_conversa(computador, celular, abrir_app):
    orcamento_salvo(computador)
    computador.page.esperar()
    aberto_de_novo = abrir_app(celular.dados.pasta)
    aberto_de_novo.page.esperar()
    assert clientes(aberto_de_novo) == {1: "Maria"}


def test_ao_sair_da_tela_guarda_o_que_se_digita_e_ao_voltar_conversa(computador, celular):
    computador.abrir_orcamento(orcamento_salvo(computador))
    da_frente(computador).observacoes.value = "Entregar de manhã"
    mudar_de_estado(computador, ft.AppLifecycleState.PAUSE)
    assert computador.dados.obter_orcamento(1).observacoes == "Entregar de manhã"
    computador.page.esperar()

    mudar_de_estado(celular, ft.AppLifecycleState.INACTIVE)
    celular.page.esperar()
    assert clientes(celular) == {}
    mudar_de_estado(celular, ft.AppLifecycleState.RESUME)
    celular.sincronia.na_tela = False
    celular.page.esperar()
    assert celular.dados.obter_orcamento(1).observacoes == "Entregar de manhã"


def test_sem_internet_mostra_a_nuvem_e_manda_quando_ela_volta(computador, pagina, monkeypatch):
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (0.01, 0.01, 0.01))
    computador.mostrar_aba(AJUSTES)
    pagina.quedas = 3
    vistos = []
    mostrar = computador.sincronia.mostrar

    def anotar(sempre: bool = False) -> None:
        mostrar(sempre)
        vistos.append((textos(cartao(computador)), computador.sincronia.acao_da_barra()))

    monkeypatch.setattr(computador.sincronia, "mostrar", anotar)
    antes = len(avisos(computador))
    orcamento_salvo(computador)
    computador.page.esperar()
    assert len(vistos) == 4
    for texto, nuvem in vistos[:3]:
        assert f"Não está em dia com os outros aparelhos. {SEM_RESPOSTA}" in texto
        assert "tenta de novo sozinho" in texto and "Tentar agora" not in texto
        assert nuvem.icon == ft.Icons.CLOUD_OFF
    texto, nuvem = vistos[3]
    assert "Em dia com os outros aparelhos." in texto and nuvem is None
    assert ("orcamentos",) in {(tipo,) for tipo, _ in pagina.dados.registros}
    assert len(avisos(computador)) == antes  # ninguém precisava fazer nada


def test_a_nuvem_leva_aos_ajustes(computador, pagina, monkeypatch):
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (60,))
    computador.mostrar_aba(0)
    pagina.quedas = 1
    computador.page.esperar(computador.sincronia.conversar())
    nuvem = computador.page.appbar.actions[0]
    assert nuvem.icon == ft.Icons.CLOUD_OFF
    nuvem.on_click(None)
    assert computador.aba_atual == AJUSTES
    tocar(computador, cartao(computador), "Tentar agora")
    assert ultimo_aviso(computador) == "Tudo em dia."
    assert ft.Icons.CLOUD_OFF not in [a.icon for a in computador.page.appbar.actions]


def test_erro_que_ninguem_esperava_aparece_e_a_conversa_continua(computador, monkeypatch, caplog):
    monkeypatch.setattr(Sincronia, "_inesperado", staticmethod(INESPERADO))
    respostas = [OSError(28, "Disco cheio"), None]

    async def sincronizar() -> None:
        resposta = respostas.pop(0)
        if resposta:
            raise resposta

    monkeypatch.setattr(computador.sincronia, "sincronizar", sincronizar)
    erros = []
    mostrar = computador.sincronia.mostrar
    monkeypatch.setattr(
        computador.sincronia,
        "mostrar",
        lambda: (erros.append(computador.sincronia.erro), mostrar()),
    )
    computador.sincronia.chamar()
    computador.page.esperar()
    assert respostas == []
    assert "Disco cheio" in str(erros[0]) and erros[0].temporario
    assert erros[1] is None
    assert "Disco cheio" in caplog.text


# ---------------------------------------------------------------------------
# Juntar
# ---------------------------------------------------------------------------


def test_com_uma_janelinha_aberta_os_dados_nao_mudam_por_baixo(computador, celular):
    orcamento_salvo(computador)
    computador.page.esperar()
    aberta = ft.AlertDialog(title="Aberta")
    celular.abrir_dialogo(aberta)
    vistos = []

    async def esperar_e_fechar() -> None:
        while not celular.sincronia.um_por_vez.locked():
            await asyncio.sleep(0.001)
        await asyncio.sleep(0.03)
        vistos.append(clientes(celular))
        celular.fechar_dialogo(aberta)

    async def os_dois() -> None:
        await asyncio.gather(celular.sincronia.conversar(), esperar_e_fechar())
        vistos.append(clientes(celular))

    celular.page.esperar(os_dois())
    assert vistos == [{}, {1: "Maria"}]


def test_mandar_nao_espera_a_janelinha(computador, pagina):
    computador.abrir_dialogo(ft.AlertDialog(title="Aberta"))
    orcamento_salvo(computador)
    computador.page.esperar()
    assert computador.sincronia.em_dia


def test_conta_os_numeros_que_mudaram_e_o_que_os_dois_mexeram(computador, celular):
    ana = computador.dados.salvar_orcamento(Orcamento(cliente=Cliente("Ana"), observacoes="Oi"))
    computador.page.esperar()
    olhar(celular)
    # Cada um trabalha para o seu lado, sem um saber do outro.
    ana.observacoes = "Vidro verde"
    for orcamento in (ana, Orcamento(cliente=Cliente("Bia")), Orcamento(cliente=Cliente("Davi"))):
        computador.dados.salvar_orcamento(orcamento)
    ana = celular.dados.obter_orcamento(1)
    ana.observacoes = "Vidro fumê"
    for orcamento in (Orcamento(cliente=Cliente("Caio")), Orcamento(), ana):
        celular.dados.salvar_orcamento(orcamento)
    computador.page.esperar()

    olhar(celular)
    assert clientes(celular) == {1: "Ana", 2: "Bia", 3: "Davi", 4: "Caio", 5: ""}
    texto = textos(janelinha(celular).content)
    assert janelinha(celular).title.value == "Juntei os aparelhos"
    assert "Caio: nº 2 → nº 4" in texto and "Cliente sem nome: nº 3 → nº 5" in texto
    assert "O orçamento nº 1 (Ana), observações: ficou “Vidro fumê”, e não “Vidro verde”." in texto
    tocar(celular, janelinha(celular), "Entendi")
    olhar(computador)
    assert clientes(computador) == clientes(celular)
    assert computador.dados.obter_orcamento(1).observacoes == "Vidro fumê"


def test_o_que_se_diz_de_cada_campo_e_a_lista_comprida():
    disputas = [
        Disputa("fase+historico", ("na_tempera", []), ("cancelado", []), "o serviço de Ana"),
        Disputa("data+hora", ("2026-12-30", "14:30"), (None, ""), "o serviço de Ana"),
        Disputa("aviso_manutencao", "2027-12-31", "", "o serviço de Ana"),
        Disputa("lembrar_manutencao", True, False, "o serviço de Ana"),
        Disputa("itens[a1].quantidade", 2, 3, "o orçamento nº 12"),
        Disputa("observacoes", "a" * 70, "", "o orçamento nº 12"),
        Disputa("aluminio.perfil_u", "10", "12", "a tabela de preços"),
        Disputa("aluminio.tubo", "10", "12", "a tabela de preços"),
    ]
    assert tela_sincronia._explicar(disputas) == [
        "O serviço de Ana, fase: ficou “Na têmpera”, e não “Cancelado”.",
        "O serviço de Ana, dia e hora: ficou “30/12/2026 14:30”, e não “sem dia”.",
        "O serviço de Ana, aviso da manutenção: ficou “31/12/2027”, e não “sem dia”.",
        "O serviço de Ana, lembrar a manutenção: ficou “sim”, e não “não”.",
        "O orçamento nº 12, quantidade: ficou “2”, e não “3”.",
        f"O orçamento nº 12, observações: ficou “{'a' * 60}...”, e não “vazio”.",
        "A tabela de preços.",
    ]
    titulo, *linhas = tela_sincronia._lista("Isto:", [f"linha {n}" for n in range(20)])
    assert len(linhas) == 9 and linhas[-1].value == "• e mais 12"


# ---------------------------------------------------------------------------
# De quem são os preços
# ---------------------------------------------------------------------------


@pytest.fixture
def com_precos(computador, tmp_path, abrir_app) -> AppGoiano:
    """Um aparelho que vai entrar, e já tinha a margem e a empresa dele."""
    outro = abrir_app(tmp_path / "outro")
    for aparelho, margem in ((computador, 30), (outro, 50)):
        tabela = aparelho.dados.carregar_tabela()
        tabela.margem_pct = margem
        aparelho.atualizar_tabela(tabela)
    computador.page.esperar()
    entrar(computador, outro)
    return outro


@pytest.mark.parametrize(
    "resposta, margem", [("Usar o da empresa", 30), ("Usar o deste aparelho", 50)]
)
def test_escolhe_de_quem_ficam_os_precos(computador, com_precos, resposta, margem):
    pergunta = janelinha(com_precos)
    assert pergunta.title.value == "Quais ficam?" and "a tabela de preços" in pergunta.content.value
    assert FALTA_ESCOLHER in textos(cartao(com_precos))
    assert FALTA_ESCOLHER not in avisos(com_precos)  # a pergunta já diz
    tocar(com_precos, pergunta, resposta)
    olhar(computador)
    for aparelho in (com_precos, computador):
        assert aparelho.tabela.margem_pct == margem
        assert aparelho.dados.carregar_tabela().margem_pct == margem
        assert "Em dia com os outros aparelhos." in textos(cartao(aparelho))


def test_enquanto_nao_escolhe_nada_se_mistura_e_a_pergunta_volta(
    computador, com_precos, pagina, abrir_app
):
    com_precos.fechar_dialogo(janelinha(com_precos))  # o voltar do Android
    orcamento_salvo(com_precos)
    com_precos.page.esperar()
    assert pagina.dados.registros.keys() == {("precos", "empresa")}
    tocar(com_precos, cartao(com_precos), "Escolher")
    assert janelinha(com_precos).title.value == "Quais ficam?" and janelinha(com_precos).open

    de_novo = abrir_app(com_precos.dados.pasta)  # fechou o aplicativo sem escolher
    olhar(de_novo)
    tocar(de_novo, janelinha(de_novo), "Usar o da empresa")
    assert de_novo.tabela.margem_pct == 30
    assert ("orcamentos",) in {(tipo,) for tipo, _ in pagina.dados.registros}


def test_sem_estar_em_dia_nenhum_link_e_publicado(computador, celular, pagina, com_link):
    """A empresa e os serviços deste aparelho podem estar velhos."""
    celular.sincronia.a_escolher = ["empresa"]
    mudar_fase(celular, "na_tempera")
    assert pagina.situacoes == ["Pedido confirmado"]


def test_a_escolha_vale_uma_vez_so(com_precos, pagina):
    """A página voltou para a cópia de outro dia: pode ser outra a resposta."""
    outro_dia = pagina.dados.fotografar()
    tocar(com_precos, janelinha(com_precos), "Usar o deste aparelho")
    pagina.dados.voltar(outro_dia)
    olhar(com_precos)
    assert com_precos.sincronia.a_escolher == ["precos"]
    assert com_precos.dados.carregar_tabela().margem_pct == 50


# ---------------------------------------------------------------------------
# Tirar um aparelho
# ---------------------------------------------------------------------------


def trocar_a_chave(app: AppGoiano) -> None:
    tocar(app, cartao(app), "Perdi um aparelho")
    tocar(app, janelinha(app), "Trocar a chave")


def test_aparelho_perdido_fica_de_fora_e_os_outros_entram_de_novo(computador, celular, pagina):
    antiga = computador.dados.carregar_ligacao().codigo_de_recuperacao
    trocar_a_chave(computador)
    ligacao = computador.dados.carregar_ligacao()
    assert ligacao.codigo_de_recuperacao != antiga and pagina.chave == ligacao.chave
    assert janelinha(computador).title.value == "Chave trocada"
    assert ligacao.codigo_de_recuperacao in textos(janelinha(computador).content)
    tocar(computador, janelinha(computador), "Fechar")
    orcamento_salvo(computador)
    computador.page.esperar()

    celular.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    celular.page.esperar()
    assert clientes(celular) == {1: "João"}  # não recebe nada
    assert avisos(celular).count(FORA_DOS_OUTROS) == 1
    celular.dados.salvar_orcamento(Orcamento(cliente=Cliente("José")))
    celular.page.esperar()
    assert avisos(celular).count(FORA_DOS_OUTROS) == 1  # não repete a cada coisa salva
    texto = textos(cartao(celular))
    assert FORA_DOS_OUTROS in texto and "Ligar outro aparelho" not in texto

    codigo = computador.page.esperar(computador.sincronia.convidar())
    tocar(celular, cartao(celular), "Digitar o código")
    assert preencher(celular, codigo).error is None
    olhar(computador)
    # O nº 1 dos dois era o mesmo: o que chegou depois à página ganhou outro.
    assert clientes(computador) == clientes(celular) == {1: "Maria", 2: "José", 3: "João"}


def test_entrar_de_novo_nao_publica_tudo_outra_vez(computador, celular, pagina, com_link):
    trocar_a_chave(computador)
    olhar(celular)
    assert celular.sincronia.erro.chave_recusada
    codigo = computador.page.esperar(computador.sincronia.convidar())
    pagina.pedidos.clear()

    async def entrar_e_olhar() -> ErroDaPagina | None:
        await celular.sincronia.entrar(codigo)
        return celular.sincronia.erro

    assert celular.page.esperar(entrar_e_olhar()) is None  # nem espera a primeira conversa
    assert "PUT" not in {pedido.partition(" ")[0] for pedido in pagina.pedidos}


def test_quem_ficou_de_fora_pode_so_desligar(computador, celular):
    trocar_a_chave(computador)
    olhar(celular)
    desligar(celular)
    assert not celular.sincronia.ligada


def test_trocar_a_chave_sem_internet_acontece_quando_ela_volta(computador, pagina):
    chave = pagina.chave
    pagina.quedas = 2
    trocar_a_chave(computador)
    assert ultimo_aviso(computador) == f"{SEM_RESPOSTA} A chave muda sozinha assim que der."
    ligacao = computador.dados.carregar_ligacao()
    assert (ligacao.chave, ligacao.chave_nova) == (pagina.chave, "")
    assert pagina.chave != chave
    assert janelinha(computador).title.value == "Chave trocada"


def test_a_troca_chegou_mas_a_resposta_se_perdeu(computador, pagina):
    chave = pagina.chave
    pagina.quedas, pagina.chegam = 1, True
    trocar_a_chave(computador)
    computador.page.esperar()
    ligacao = computador.dados.carregar_ligacao()
    assert (ligacao.chave, ligacao.chave_nova) == (pagina.chave, "")
    assert pagina.chave != chave and computador.sincronia.erro is None


def test_dois_trocam_a_chave_e_vale_a_primeira(computador, celular, pagina):
    trocar_a_chave(computador)
    trocar_a_chave(celular)
    assert celular.sincronia.ligada and pagina.chave == computador.dados.carregar_ligacao().chave
    olhar(celular)
    assert celular.sincronia.erro.chave_recusada
    entrar(computador, celular)
    olhar(computador)
    assert celular.sincronia.erro is computador.sincronia.erro is None  # não trocou outra vez


def desligar(app: AppGoiano) -> None:
    tocar(app, cartao(app), "Desligar")
    tocar(app, janelinha(app), "Desligar")


def test_desligar_manda_antes_o_que_falta_e_so_este_sai(computador, celular, pagina):
    celular.dados.ao_salvar = lambda: None  # a hora de mandar ainda não chegou
    orcamento_salvo(celular)
    desligar(celular)
    assert not celular.sincronia.ligada and clientes(celular) == {1: "Maria"}
    assert botao(cartao(celular), "Este é o primeiro")
    olhar(computador)
    assert clientes(computador) == {1: "Maria"}


def test_desligar_sem_internet_pergunta_antes(celular, pagina, monkeypatch):
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (60,))
    pagina.quedas = 1
    desligar(celular)
    pergunta = janelinha(celular)
    assert (
        pergunta.title.value == "Desligar assim mesmo?" and SEM_RESPOSTA in pergunta.content.value
    )
    assert celular.sincronia.ligada
    tocar(celular, pergunta, "Desligar assim mesmo")
    assert not celular.sincronia.ligada and celular.sincronia.erro is None


def test_o_link_que_faltava_tirar_sai_do_ar_quando_ligar_de_novo(
    computador, celular, pagina, com_link, monkeypatch
):
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (60,))
    pagina.quedas = 9
    celular.acompanhamento.tirar_do_ar("ana")
    celular.sincronia.esquecer()  # "Desligar assim mesmo"
    assert len(pagina.fichas) == 1
    pagina.quedas = 0
    entrar(computador, celular)
    assert pagina.fichas == {}


def test_ligar_de_novo_junta_o_que_cada_um_fez(computador, celular):
    desligar(celular)
    celular.dados.salvar_orcamento(Orcamento(cliente=Cliente("João")))
    orcamento_salvo(computador)
    computador.page.esperar()
    entrar(computador, celular)
    olhar(computador)
    assert clientes(computador) == clientes(celular) == {1: "Maria", 2: "João"}


def test_apagar_tudo_da_internet(computador, celular, pagina):
    orcamento_salvo(computador)
    computador.dados.salvar_servico(Servico(id="ana", cliente=Cliente("Ana")))
    computador.page.esperar(computador.acompanhamento.criar_link("ana"))
    olhar(celular)
    tocar(computador, cartao(computador), "Desligar")
    tocar(computador, janelinha(computador).content, "Quero apagar tudo da internet")
    assert janelinha(computador).title.value == "Apagar tudo da internet?"
    tocar(computador, janelinha(computador), "Apagar tudo")
    assert (pagina.chave, pagina.fichas, pagina.dados.registros) == ("", {}, {})
    assert ultimo_aviso(computador) == "Não há mais nada da empresa na página da internet."
    ligacao = computador.dados.carregar_ligacao()
    assert (ligacao.endereco, ligacao.links) == ("", {})
    assert clientes(computador) == {1: "Maria"}  # aqui não se perde nada

    olhar(celular)
    assert DADOS_APAGADOS in ultimo_aviso(celular)
    assert (pagina.chave, pagina.dados.registros) == ("", {})  # não manda tudo de novo sozinho
    tocar(celular, cartao(celular), "Ligar de novo")
    preencher(celular, ENDERECO)
    assert clientes(celular) == {1: "Maria"} and pagina.chave
    assert len(pagina.fichas) == 1  # o link que o cliente tem volta a funcionar
    entrar(celular, computador)
    assert computador.dados.carregar_ligacao().links.keys() == {"ana"}


def test_apagar_tudo_sem_resposta_pode_repetir(computador, pagina):
    pagina.quedas, pagina.chegam = 1, True
    for _ in range(2):
        tocar(computador, cartao(computador), "Desligar")
        tocar(computador, janelinha(computador).content, "Quero apagar tudo da internet")
        tocar(computador, janelinha(computador), "Apagar tudo")
        if computador.sincronia.ligada:
            assert ultimo_aviso(computador) == SEM_RESPOSTA
    assert not computador.sincronia.ligada


def test_aplicativo_antigo_e_avisado_uma_vez(computador, celular, pagina):
    pagina.dados.formato = 99  # outro aparelho já atualizou
    for _ in range(2):
        orcamento_salvo(celular)
        celular.page.esperar()
    assert avisos(celular).count(APLICATIVO_ANTIGO) == 1
    assert APLICATIVO_ANTIGO in textos(cartao(celular))
    tocar(celular, cartao(celular), "Tentar agora")
    assert avisos(celular).count(APLICATIVO_ANTIGO) == 2  # quem toca no botão quer resposta


# ---------------------------------------------------------------------------
# Os links dos clientes com mais de um aparelho
# ---------------------------------------------------------------------------


@pytest.fixture
def com_link(computador, celular) -> str:
    """O computador mandou o link da Ana, e o celular já sabe."""
    computador.dados.salvar_servico(Servico(id="ana", cliente=Cliente("Ana"), fase="pedir_vidro"))
    link = computador.page.esperar(computador.acompanhamento.criar_link("ana"))
    olhar(celular)
    return link


def mudar_fase(app: AppGoiano, fase: str) -> None:
    servico = app.dados.obter_servico("ana")
    servico.mudar_fase(fase)
    app.dados.salvar_servico(servico)
    app.page.esperar()


def test_o_link_feito_num_vale_no_outro(computador, celular, pagina, com_link):
    assert celular.page.esperar(celular.acompanhamento.criar_link("ana")) == com_link
    assert len(pagina.fichas) == 1
    mudar_fase(celular, "na_tempera")
    assert pagina.situacoes == ["Vidro em produção"]
    olhar(computador)
    assert computador.acompanhamento.faltam(computador.dados.carregar_ligacao()) == 0


def test_quem_esta_atrasado_recebe_antes_de_publicar(computador, celular, pagina, com_link):
    """A ficha velha de um aparelho não pode passar por cima da que o cliente já vê."""
    mudar_fase(celular, "na_tempera")
    computador.acompanhamento._sem_certeza(com_link.rpartition("/")[2])
    ligacao = computador.dados.carregar_ligacao()
    with pytest.raises(ErroDaPagina, match="Outro aparelho acabou de mudar"):
        computador.page.esperar(computador.acompanhamento._publicar("ana"))
    assert ligacao.links["ana"].publicado == ""
    assert pagina.situacoes == ["Vidro em produção"]
    olhar(computador)
    assert pagina.situacoes == ["Vidro em produção"]
    assert computador.dados.obter_servico("ana").fase == "na_tempera"


@pytest.fixture
def muda_no_meio(pagina, monkeypatch) -> list[str]:
    """Outro aparelho muda alguma coisa entre os dados e a ficha: a página recusa ela uma vez."""
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (60,))  # tem que ser na mesma hora
    recusas = []

    def pedir(metodo: str, url: str, *resto) -> dict:
        if metodo == "PUT" and not recusas:
            recusas.append(url)
            pagina.dados.versao += 1
            pagina.dados.registros["orcamentos", "novo"] = (
                pagina.dados.versao,
                Orcamento(numero=7, id="novo", cliente=Cliente("Zeca")).para_dict(),
            )
        return pagina.pedir(metodo, url, *resto)

    monkeypatch.setattr(acompanhamento, "pedir", pedir)
    return recusas


def test_outro_aparelho_muda_antes_de_a_ficha_chegar(celular, pagina, com_link, muda_no_meio):
    mudar_fase(celular, "na_tempera")
    assert muda_no_meio and pagina.situacoes == ["Vidro em produção"]
    assert clientes(celular) == {7: "Zeca"}


def test_outro_aparelho_muda_antes_de_o_link_ficar_pronto(celular, pagina, muda_no_meio):
    celular.dados.salvar_servico(Servico(id="ana", cliente=Cliente("Ana")))
    assert celular.page.esperar(celular.acompanhamento.criar_link("ana"))
    assert muda_no_meio and len(pagina.fichas) == 1
    assert clientes(celular) == {7: "Zeca"}
    assert not [pedido for pedido in pagina.pedidos if pedido.startswith("DELETE")]


def test_criar_link_nos_dois_ao_mesmo_tempo_fica_um_so(computador, celular, pagina):
    computador.dados.salvar_servico(Servico(id="ana", cliente=Cliente("Ana")))
    computador.page.esperar()
    olhar(celular)
    do_celular = celular.page.esperar(celular.acompanhamento.criar_link("ana"))
    celular.page.esperar()  # o computador ainda não sabe
    assert computador.page.esperar(computador.acompanhamento.criar_link("ana")) == do_celular
    assert len(pagina.fichas) == 1


def test_excluir_o_servico_num_tira_o_link_dos_dois(computador, celular, pagina, com_link):
    celular.abrir_servico(celular.dados.obter_servico("ana"))
    da_frente(celular)._confirmar_exclusao()
    tocar(celular, janelinha(celular), "Excluir")
    assert pagina.fichas == {}
    olhar(computador)
    assert computador.dados.listar_servicos() == []
    assert computador.dados.carregar_ligacao().links == {}


def test_excluido_com_o_aparelho_desligado_sai_do_ar_quando_ligar(
    computador, celular, pagina, com_link
):
    desligar(celular)
    assert celular.acompanhamento.link(celular.dados.obter_servico("ana")) == ""
    celular.acompanhamento.tirar_do_ar("ana")
    celular.dados.excluir_servico("ana")
    entrar(computador, celular)
    assert pagina.fichas == {}
    olhar(computador)
    assert computador.dados.listar_servicos() == []


def test_servico_antigo_que_chega_com_link_nao_e_publicado_de_novo(
    computador, pagina, tmp_path, abrir_app
):
    for nome, fase in (("ana", "concluido"), ("bia", "na_tempera")):
        servico = Servico(id=nome, cliente=Cliente(nome.title()), fase=fase)
        computador.dados.salvar_servico(servico)
        computador.page.esperar(computador.acompanhamento.criar_link(nome))
    pagina.pedidos.clear()
    novo = abrir_app(tmp_path / "novo")
    entrar(computador, novo)
    ligacao = novo.dados.carregar_ligacao()
    assert [p for p in pagina.pedidos if p.startswith("PUT")] == [
        f"PUT /api/a/{ligacao.links['bia'].codigo}"
    ]
    assert novo.acompanhamento.faltam(ligacao) == 0


def test_o_que_muda_enquanto_publica_vai_primeiro(computador, pagina, monkeypatch):
    """Muitos links atrasados não podem segurar o que a pessoa acabou de salvar."""
    for nome in ("ana", "bia", "caio"):
        computador.dados.salvar_servico(Servico(id=nome, cliente=Cliente(nome)))
        computador.page.esperar(computador.acompanhamento.criar_link(nome))
    pagina.pedidos.clear()
    pedir = pagina.pedir

    def salvar_no_meio(metodo: str, *args) -> dict:
        if metodo == "PUT" and not clientes(computador):
            orcamento_salvo(computador)
        return pedir(metodo, *args)

    monkeypatch.setattr(acompanhamento, "pedir", salvar_no_meio)
    computador.atualizar_ajustes(computador.regras, Empresa(telefone="65999990000"))
    computador.page.esperar()
    fez = [pedido.partition(" /api/")[2].partition("/")[0] for pedido in pagina.pedidos]
    assert fez == ["dados", "a", "dados", "a", "a"]
    assert {f["empresa"]["whatsapp"] for f in pagina.fichas.values()} == {"5565999990000"}


# ---- as cópias de segurança com os aparelhos ligados -------------------------------------------


def _abrir_copia(app: AppGoiano, motivo: str) -> TelaCopia:
    guardadas = app.copiador.guardadas
    tela = TelaCopia(app, guardadas.abrir(max(f for f in guardadas.feitas if f.motivo == motivo)))
    app.abrir_view(tela.view(), editor=tela)
    return tela


def test_o_que_volta_da_copia_chega_no_outro_aparelho(computador, celular):
    orcamento_salvo(computador)
    computador.page.esperar()
    olhar(celular)
    computador.dados.excluir_orcamento(1)
    computador.page.esperar()
    olhar(celular)
    assert clientes(celular) == {}
    tela = _abrir_copia(computador, EXCLUIR)
    assert "também nos outros aparelhos" in textos(tela.conteudo)
    tela.marcados = {diferenca.qual for diferenca in tela.diferencas}
    computador.page.esperar(tela.botao.on_click(None))
    olhar(celular)
    assert clientes(computador) == clientes(celular) == {1: "Maria"}


def test_o_que_o_outro_aparelho_ja_trouxe_sai_da_lista(computador, celular):
    orcamento_salvo(computador)
    computador.page.esperar()
    olhar(celular)
    maria = celular.dados.obter_orcamento(1)
    computador.dados.excluir_orcamento(1)
    computador.page.esperar()
    tela = _abrir_copia(computador, EXCLUIR)
    tela.marcados = {diferenca.qual for diferenca in tela.diferencas}
    maria.observacoes = "Mexeu antes de saber que excluíram"
    celular.dados.salvar_orcamento(maria)
    celular.page.esperar()
    olhar(computador)
    [diferenca] = tela.diferencas  # voltou sozinho, diferente do que era
    assert diferenca.agora["observacoes"].startswith("Mexeu")
    assert tela.botao.content == "Trazer de volta (1)"


def test_antes_de_ligar_guarda_como_estava(app, pagina, tmp_path, abrir_app):
    orcamento_salvo(app)
    app.page.esperar(app.sincronia.ligar(ENDERECO, copia=True))
    [feita] = [feita for feita in app.copiador.guardadas.feitas if feita.motivo == LIGAR]
    assert len(app.copiador.guardadas.abrir(feita).registros["orcamentos"]) == 1


def test_sem_a_copia_nao_liga(app, pagina, monkeypatch):
    def disco_cheio(*args) -> None:
        raise OSError("disco cheio")

    orcamento_salvo(app)
    monkeypatch.setattr(copias_guardadas, "gravar_inteiro", disco_cheio)
    with pytest.raises(ErroDaPagina, match="Não consegui guardar uma cópia antes: disco cheio"):
        app.page.esperar(app.sincronia.ligar(ENDERECO, copia=True))
    assert not app.dados.carregar_ligacao().endereco


def test_o_cartao_so_avisa_do_risco_se_nao_ha_outro_aparelho(app, pagina):
    app.mostrar_aba(AJUSTES)
    aviso = app.tela_da_frente.copias.so_aqui
    assert aviso.visible
    app.page.esperar(app.sincronia.ligar(ENDERECO, copia=True))
    app.tela_da_frente.link_mudou()
    assert not aviso.visible


def test_arquivo_estragado_com_os_aparelhos_ligados_volta_sozinho(computador, tmp_path, abrir_app):
    orcamento_salvo(computador)
    computador.page.esperar()
    (tmp_path / "orcamentos.json").write_text("[{", encoding="utf-8")
    de_novo = abrir_app(tmp_path)
    de_novo.mostrar_aba(1)
    assert not [j for j in de_novo.page.janelinhas if isinstance(j, ft.AlertDialog)]
    olhar(de_novo)
    assert clientes(de_novo) == {1: "Maria"}
