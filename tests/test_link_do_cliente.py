"""O link do cliente no aplicativo: falar com a página, publicar sozinho e os botões."""

import asyncio
import json
import re
import ssl
import threading
import urllib.error
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import flet as ft
import pytest

from aplicativo import acompanhamento, tela_acompanhamento
from aplicativo.acompanhamento import (
    CHAVE_RECUSADA,
    FORMATO_DA_CHAVE,
    QUEM_E_A_PAGINA,
    SEM_RESPOSTA,
    ErroDaPagina,
    Ligacao,
    Link,
    ler_endereco,
    nova_chave,
)
from aplicativo.tela_acompanhamento import CartaoDaPagina
from aplicativo.tela_agenda import EditorServico, TelaAgenda
from aplicativo.versao import VERSAO
from motor import Cliente, Empresa, link_whatsapp
from motor.acompanhamento import VERSAO_DA_FICHA, novo_codigo
from motor.agenda import Servico
from tests.conftest import dentro_de

ENDERECO = "https://goiano-vidros.exemplo.workers.dev"
CODIGO_DA_PAGINA = Path(__file__).parent.parent / "pagina_acompanhamento" / "src" / "index.js"


# ---- endereço e o que fica guardado -----------------------------------------------------


@pytest.mark.parametrize(
    "colado",
    [
        "goiano-vidros.exemplo.workers.dev",
        "  https://goiano-vidros.exemplo.workers.dev/  ",
        "http://Goiano-Vidros.exemplo.workers.dev",
        "https://goiano-vidros.exemplo.workers.dev/a/k3v9qpzmw7xhb2tncdfr?x=1",
    ],
)
def test_aceita_o_endereco_de_qualquer_jeito_que_colarem(colado):
    assert ler_endereco(colado) == (ENDERECO, "")


@pytest.mark.parametrize(
    "colado", ["", "   ", "goiano", "goiano vidros.com", "https://", "http://[x", "a.com:porta"]
)
def test_recusa_endereco_pela_metade(colado):
    with pytest.raises(ErroDaPagina):
        ler_endereco(colado)


def test_codigo_de_outro_aparelho_leva_a_chave():
    chave = nova_chave()
    assert FORMATO_DA_CHAVE.fullmatch(chave)
    codigo = Ligacao(ENDERECO, chave).codigo_para_outro_aparelho
    assert ler_endereco(codigo) == (ENDERECO, chave)
    with pytest.raises(ErroDaPagina, match="cortado"):
        ler_endereco(codigo[:-3])


def test_ligacao_ida_e_volta():
    ligacao = Ligacao(ENDERECO, "chave", {"id": Link("codigo", "resumo")}, ["velho"])
    assert Ligacao.de_dict(json.loads(json.dumps(ligacao.para_dict()))) == ligacao
    assert ligacao.link("id") == f"{ENDERECO}/a/codigo"
    assert ligacao.link("outro") == ""
    assert Ligacao.de_dict({}) == Ligacao()


def test_a_pagina_e_o_aplicativo_combinam():
    """O que está escrito nos dois lados (Python e JavaScript) tem que ser igual."""
    pagina = CODIGO_DA_PAGINA.read_text(encoding="utf-8")
    assert f'QUEM_SOU = "{QUEM_E_A_PAGINA}"' in pagina
    assert f"VERSAO_DA_FICHA = {VERSAO_DA_FICHA};" in pagina
    formato = re.search(r"CODIGO = /(.+)/;", pagina).group(1)
    assert re.fullmatch(formato, novo_codigo())
    assert int(re.search(r"MENOR_CHAVE = (\d+)", pagina).group(1)) <= len(nova_chave())


# ---- pedidos, num servidor de verdade -------------------------------------------------------


class _Servidor(BaseHTTPRequestHandler):
    pedidos: list[tuple[str, str, dict, bytes]] = []
    resposta: tuple[int, bytes, dict] = (200, b"{}", {})

    def _responder(self) -> None:
        corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.pedidos.append((self.command, self.path, dict(self.headers), corpo))
        codigo, texto, cabecalhos = self.resposta
        self.send_response(codigo)
        for nome, valor in {**cabecalhos, "Content-Length": str(len(texto))}.items():
            self.send_header(nome, valor)
        self.end_headers()
        self.wfile.write(texto)

    do_GET = do_POST = do_PUT = do_DELETE = _responder

    def log_message(self, *args) -> None:
        pass


@pytest.fixture
def servidor(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    acompanhamento._conexao.cache_clear()
    _Servidor.pedidos, _Servidor.resposta = [], (200, b"{}", {})
    http = ThreadingHTTPServer(("127.0.0.1", 0), _Servidor)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    _Servidor.endereco = f"http://127.0.0.1:{http.server_port}"
    yield _Servidor
    http.shutdown()
    http.server_close()


def test_publica_a_ficha_com_a_chave(servidor):
    acompanhamento.publicar(servidor.endereco, "segredo", "codigo", {"cliente": "João"})
    acompanhamento.tirar(servidor.endereco, "segredo", "codigo")
    (metodo, caminho, cabecalhos, corpo), (outro_metodo, outro_caminho, *_) = servidor.pedidos
    assert (metodo, caminho) == ("PUT", "/api/a/codigo")
    assert json.loads(corpo) == {"cliente": "João"}
    assert cabecalhos["Authorization"] == "Bearer segredo"
    # O Cloudflare recusa programas sem nome (o "Python-urllib" de fábrica).
    assert cabecalhos["User-Agent"] == f"GoianoVidros/{VERSAO}"
    assert (outro_metodo, outro_caminho) == ("DELETE", "/api/a/codigo")


def test_nao_manda_a_chave_para_o_endereco_errado(servidor):
    servidor.resposta = (200, b'{"outra": "coisa"}', {})
    with pytest.raises(ErroDaPagina, match="não é o da página"):
        acompanhamento.ligar(servidor.endereco, "segredo")
    assert len(servidor.pedidos) == 1
    assert "Authorization" not in servidor.pedidos[0][2]


def test_nao_segue_desvio_para_outro_endereco(servidor):
    servidor.resposta = (302, b"", {"Location": f"{servidor.endereco}/outro"})
    with pytest.raises(ErroDaPagina):
        acompanhamento.pedir("GET", f"{servidor.endereco}/api", "segredo")
    assert len(servidor.pedidos) == 1


@pytest.mark.parametrize(
    ("codigo", "corpo", "temporario"),
    [
        (401, b"{}", False),
        (404, b"nada aqui", False),
        (409, b"{}", False),
        (429, b"muitos pedidos", True),
        (503, b"", True),
        (200, b"<html>login do wi-fi</html>", True),
        (200, b"[]", False),
    ],
)
def test_erros_viram_frases(servidor, codigo, corpo, temporario):
    servidor.resposta = (codigo, corpo, {})
    with pytest.raises(ErroDaPagina) as erro:
        acompanhamento.tirar(servidor.endereco, "segredo", "codigo")
    assert erro.value.temporario is temporario
    assert erro.value.chave_recusada is (codigo == 401)
    assert str(erro.value).startswith(("A página", "Esse endereço"))


def test_certificado_recusado_nao_e_falta_de_internet(monkeypatch):
    """O relógio do computador errado, por exemplo: "confira a internet" enganaria."""
    recusado = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate has expired"))

    class Conexao:
        def open(self, *args, **kwargs):
            raise recusado

    monkeypatch.setattr(acompanhamento, "_conexao", Conexao)
    with pytest.raises(ErroDaPagina, match="data e a hora") as erro:
        acompanhamento.pedir("GET", f"{ENDERECO}/api")
    assert erro.value.temporario


def test_sem_internet_e_temporario(servidor):
    with pytest.raises(ErroDaPagina, match=SEM_RESPOSTA) as erro:
        acompanhamento.pedir("GET", "http://127.0.0.1:9/api")  # ninguém atende nesta porta
    assert erro.value.temporario


# ---- o aplicativo com uma página de mentira ---------------------------------------------------


class PaginaFalsa:
    """Faz o que pagina_acompanhamento/src/index.js faz, na memória."""

    def __init__(self) -> None:
        self.chave = ""
        self.fichas: dict[str, dict] = {}
        self.pedidos: list[str] = []
        self.quedas = 0  # quantos pedidos ainda vão ficar sem resposta...
        self.chegam = False  # ...e se eles chegam à página mesmo assim

    def pedir(self, metodo: str, url: str, chave: str = "", corpo: dict | None = None) -> dict:
        caminho = url.removeprefix(ENDERECO)
        self.pedidos.append(f"{metodo} {caminho}")
        if self.quedas:
            self.quedas -= 1
            if self.chegam:
                self._atender(metodo, caminho, chave, corpo)
            raise ErroDaPagina(SEM_RESPOSTA, temporario=True)
        return self._atender(metodo, caminho, chave, corpo)

    def _atender(self, metodo: str, caminho: str, chave: str, corpo: dict | None) -> dict:
        if (metodo, caminho) == ("GET", "/api"):
            return {"pagina": QUEM_E_A_PAGINA, "ligada": bool(self.chave)}
        if (metodo, caminho) == ("POST", "/api/ligar"):
            self.chave = self.chave or chave
        if chave != self.chave:
            raise ErroDaPagina(CHAVE_RECUSADA, chave_recusada=True)
        codigo = caminho.removeprefix("/api/a/")
        if metodo == "PUT":
            self.fichas[codigo] = json.loads(json.dumps(corpo))
        elif metodo == "DELETE":
            self.fichas.pop(codigo, None)
        return {"ok": True}

    @property
    def situacoes(self) -> list[str]:
        return [ficha["situacao"]["nome"] for ficha in self.fichas.values()]


@pytest.fixture
def pagina(monkeypatch) -> PaginaFalsa:
    falsa = PaginaFalsa()
    monkeypatch.setattr(acompanhamento, "pedir", falsa.pedir)
    monkeypatch.setattr(tela_acompanhamento, "JUNTAR_MUDANCAS", 0)
    monkeypatch.setattr(tela_acompanhamento, "TENTAR_DE_NOVO", (0.01,))
    return falsa


@pytest.fixture
def ligado(app, pagina):
    """O aplicativo com a página ligada, um serviço na agenda e os links abertos anotados."""
    app.page.esperar(app.acompanhamento.ligar(ENDERECO))
    app.empresa = Empresa(telefone="62999990000")
    app.dados.salvar_servico(_servico())
    app.abertos, app.copiados = [], []

    async def abrir_link(url: str) -> None:
        app.abertos.append(url)

    async def copiar(texto: str, aviso: str = "") -> bool:
        app.copiados.append(texto)
        return True

    app.abrir_link, app.copiar = abrir_link, copiar
    return app


def _servico(**campos) -> Servico:
    campos.setdefault("cliente", Cliente("Dona Ana", "62 98888-7777"))
    return Servico(id="ana", descricao="Box", fase="pedir_vidro", **campos)


def _editor(app, id_servico: str = "ana") -> EditorServico:
    app.abrir_servico(app.dados.obter_servico(id_servico))
    return app.tela_da_frente


def _botao(raiz: ft.Control, texto: str) -> ft.Control:
    return next(
        botao
        for botao in dentro_de(raiz, ft.Control)
        if getattr(botao, "on_click", None) and getattr(botao, "content", None) == texto
    )


def _textos(raiz: ft.Control) -> str:
    return "\n".join(str(texto.value) for texto in dentro_de(raiz, ft.Text))


def _avisos(app) -> list[str]:
    return [j.content.value for j in app.page.janelinhas if isinstance(j, ft.SnackBar)]


def _tocar(app, raiz: ft.Control, texto: str) -> None:
    resultado = _botao(raiz, texto).on_click(None)
    app.page.esperar(resultado)


def test_mandar_o_link_poe_no_ar_e_abre_o_whatsapp(ligado, pagina):
    editor = _editor(ligado)
    assert "Preços, endereço e observações não aparecem" in _textos(editor.link.controle)
    _tocar(ligado, editor.link.controle, "Mandar pelo WhatsApp")

    (codigo,) = pagina.fichas
    link = f"{ENDERECO}/a/{codigo}"
    assert pagina.fichas[codigo]["cliente"] == "Dona Ana"
    (aberto,) = ligado.abertos
    assert aberto.startswith("https://wa.me/5562988887777?text=")
    assert link_whatsapp("", link).split("text=")[1] in aberto
    assert "No ar. O cliente vê: “Pedido confirmado”." in _textos(editor.link.controle)

    # De novo: o mesmo link, sem publicar outra vez.
    pedidos = len(pagina.pedidos)
    _tocar(ligado, editor.link.controle, "Copiar o link")
    assert ligado.copiados == [link]
    assert len(pagina.pedidos) == pedidos


def test_toque_duplo_nao_cria_dois_links(ligado, pagina):
    editor = _editor(ligado)
    mandar = _botao(editor.link.controle, "Mandar pelo WhatsApp").on_click

    async def dois_toques() -> None:
        await asyncio.gather(mandar(None), mandar(None))

    ligado.page.esperar(dois_toques())
    assert len(pagina.fichas) == len(ligado.abertos) == 1


def test_muda_a_fase_e_a_pagina_do_cliente_muda_sozinha(ligado, pagina):
    editor = _editor(ligado)
    _tocar(ligado, editor.link.controle, "Copiar o link")
    editor._mudar_fase("na_tempera")
    assert "Atualizando a página do cliente..." in _textos(editor.link.controle)
    assert "A página do cliente muda junto." in _avisos(ligado)[-1]
    ligado.page.esperar()
    assert pagina.situacoes == ["Vidro em produção"]
    assert "“Vidro em produção”" in _textos(editor.link.controle)

    # O que o cliente não vê não publica nada.
    pedidos = len(pagina.pedidos)
    editor.observacoes.value, editor.mexeu = "Cobrar", True
    editor._salvar()
    ligado.page.esperar()
    assert len(pagina.pedidos) == pedidos


def test_servico_sem_link_nao_vai_para_a_internet(ligado, pagina):
    editor = _editor(ligado)
    editor._mudar_fase("na_tempera")
    ligado.page.esperar()
    assert pagina.fichas == {}
    assert "página do cliente" not in _avisos(ligado)[-1]


def test_na_lista_muda_a_fase_e_desfaz(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    ligado.mostrar_aba(3)
    tela = ligado.tela_da_frente
    assert isinstance(tela, TelaAgenda)
    tela._mudar_fase(tela.servicos[0], "pronto_retirar")
    ligado.page.esperar()
    assert pagina.situacoes == ["Vidro pronto"]
    tela._desfazer("ana", "pronto_retirar")
    ligado.page.esperar()
    assert pagina.situacoes == ["Pedido confirmado"]


def test_sem_internet_o_link_novo_nao_sai(ligado, pagina):
    pagina.quedas = 3
    editor = _editor(ligado)
    _tocar(ligado, editor.link.controle, "Mandar pelo WhatsApp")
    assert ligado.abertos == []
    assert _avisos(ligado)[-1] == SEM_RESPOSTA
    assert ligado.dados.carregar_ligacao().links == {}
    assert _botao(editor.link.controle, "Mandar pelo WhatsApp")  # dá para tentar de novo


def test_resposta_perdida_e_desfeita_nao_engana_o_cliente(ligado, pagina, monkeypatch):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    ligado.mostrar_aba(3)
    tela = ligado.tela_da_frente
    monkeypatch.setattr(tela_acompanhamento, "TENTAR_DE_NOVO", (60,))
    pagina.quedas, pagina.chegam = 1, True

    async def mudar_e_desfazer() -> None:
        tela._mudar_fase(tela.servicos[0], "pronto_retirar")
        enviando = asyncio.ensure_future(ligado.page._tarefas.pop(0))
        while ligado.acompanhamento.erro is None:
            await asyncio.sleep(0.001)
        assert pagina.situacoes == ["Vidro pronto"]  # chegou, sem o aplicativo saber
        tela._desfazer("ana", "pronto_retirar")
        await enviando

    ligado.page.esperar(mudar_e_desfazer())
    assert pagina.situacoes == ["Pedido confirmado"]


def test_resposta_perdida_do_link_novo_nao_deixa_pagina_sem_dono(ligado, pagina):
    pagina.quedas, pagina.chegam = 1, True
    editor = _editor(ligado)
    _tocar(ligado, editor.link.controle, "Mandar pelo WhatsApp")
    assert ligado.abertos == []
    assert pagina.fichas == {}
    assert ligado.dados.carregar_ligacao().a_tirar == []


def test_sem_internet_a_mudanca_vai_quando_ela_voltar(ligado, pagina, monkeypatch):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    ligado.mostrar_aba(3)
    tela = ligado.tela_da_frente
    tela.modo.selected = ["fases"]
    tela.atualizar()

    avisou = []
    original = pagina.pedir

    def pedir(*args) -> dict:
        avisou.append("O cliente ainda não vê a última mudança no link." in _textos(tela.corpo))
        return original(*args)

    monkeypatch.setattr(acompanhamento, "pedir", pedir)
    pagina.quedas = 2
    tela._mudar_fase(tela.servicos[0], "pronto_retirar")
    ligado.page.esperar()
    assert avisou == [False, True, True]
    assert pagina.situacoes == ["Vidro pronto"]
    assert "O cliente ainda não vê" not in _textos(tela.corpo)
    # Ninguém precisa fazer nada, então não aparece aviso de erro.
    assert not any("Link do cliente" in aviso for aviso in _avisos(ligado))

    ligado.acompanhamento.erro = ErroDaPagina(SEM_RESPOSTA)  # já sabe que está sem: não promete
    tela._mudar_fase(tela.servicos[0], "pronto_instalar")
    assert "página do cliente" not in _avisos(ligado)[-1]


def test_o_que_faltou_vai_quando_o_aplicativo_abre(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    servico = ligado.dados.obter_servico("ana")
    servico.mudar_fase("concluido")
    ligado.dados.ao_mudar_agenda = lambda: None  # o aplicativo fechou antes de mandar
    ligado.dados.salvar_servico(servico)
    assert pagina.situacoes == ["Pedido confirmado"]
    tela_acompanhamento.Acompanhamento(ligado).mudou()  # o que ``iniciar`` faz
    ligado.page.esperar()
    assert pagina.situacoes == ["Concluído"]


def test_mudar_os_dados_da_empresa_muda_as_paginas(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    ligado.atualizar_ajustes(ligado.regras, Empresa(nome="Goiano", telefone="6233334444"))
    ligado.page.esperar()
    (ficha,) = pagina.fichas.values()
    assert ficha["empresa"]["nome"] == "Goiano"


def test_tirar_do_ar_e_mandar_de_novo_muda_o_link(ligado, pagina):
    editor = _editor(ligado)
    _tocar(ligado, editor.link.controle, "Copiar o link")
    _tocar(ligado, editor.link.controle, "Tirar do ar")
    janelinha = ligado.page.janelinhas[-1]
    janelinha.actions[-1].on_click(None)
    ligado.page.esperar()
    assert pagina.fichas == {}
    assert ligado.dados.carregar_ligacao().a_tirar == []
    _tocar(ligado, editor.link.controle, "Copiar o link")
    assert ligado.copiados[0] != ligado.copiados[1]


def test_excluir_o_servico_tira_a_pagina_do_ar(ligado, pagina):
    editor = _editor(ligado)
    _tocar(ligado, editor.link.controle, "Copiar o link")
    editor._confirmar_exclusao()
    janelinha = ligado.page.janelinhas[-1]
    assert "O link que o cliente recebeu para de funcionar." in janelinha.content.value
    janelinha.actions[-1].on_click(None)
    ligado.page.esperar(janelinha.on_dismiss(None))
    assert ligado.dados.listar_servicos() == []
    assert pagina.fichas == {}


def test_excluido_enquanto_a_pagina_respondia_nao_fica_no_ar(ligado, pagina, monkeypatch):
    original = pagina.pedir

    def excluir_no_meio(*args) -> dict:
        ligado.dados.excluir_servico("ana")
        return original(*args)

    monkeypatch.setattr(acompanhamento, "pedir", excluir_no_meio)
    assert ligado.page.esperar(ligado.acompanhamento.criar_link("ana")) == ""
    assert pagina.fichas == {}


def test_o_aviso_do_whatsapp_leva_o_link(ligado, pagina):
    editor = _editor(ligado)
    ligado.page.esperar(editor._avisar_cliente())
    assert "workers.dev" not in ligado.abertos[-1]
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    ligado.page.esperar(editor._avisar_cliente())
    assert next(iter(pagina.fichas)) in ligado.abertos[-1]


def test_servico_novo_ainda_nao_tem_link(ligado):
    ligado.abrir_servico(Servico(data=date(2026, 12, 28)), novo=True)
    assert not ligado.tela_da_frente.link.controle.visible


# ---- ligar e desligar a página -------------------------------------------------------------------


def _ligar(app, colado: str) -> ft.TextField:
    """Faz pela janelinha, como a pessoa faria. Devolve o campo do endereço."""
    app.acompanhamento.perguntar_endereco()
    janelinha = app.page.janelinhas[-1]
    (campo,) = dentro_de(janelinha.content, ft.TextField)
    campo.value = colado
    app.page.esperar(janelinha.actions[-1].on_click(None))
    return campo


def test_liga_pelo_cartao_dos_ajustes(app, pagina):
    app.mostrar_aba(5)
    cartao = app.tela_da_frente.pagina_do_cliente
    assert _botao(cartao.controle, "Ligar a página")
    assert _ligar(app, "goiano").error.startswith("O endereço está incompleto")

    campo = _ligar(app, ENDERECO)
    assert campo.error is None
    assert not app.page.janelinhas[-2].open  # fechou, e veio o aviso
    assert _avisos(app)[-1].startswith("Página ligada.")
    assert pagina.chave == app.dados.carregar_ligacao().chave
    texto = _textos(cartao.controle)
    assert "goiano-vidros.exemplo.workers.dev" in texto
    assert "Preencha o telefone" in texto  # a empresa ainda não tem


def test_a_chave_fica_guardada_mesmo_se_a_resposta_se_perder(app, pagina, monkeypatch):
    def cadastrar_e_cair(metodo: str, *args) -> dict:
        resposta = pagina.pedir(metodo, *args)
        if metodo == "POST":
            raise ErroDaPagina(SEM_RESPOSTA, temporario=True)
        return resposta

    monkeypatch.setattr(acompanhamento, "pedir", cadastrar_e_cair)
    assert _ligar(app, ENDERECO).error == SEM_RESPOSTA
    assert pagina.chave  # a página já guardou: agora só aceita esta
    monkeypatch.setattr(acompanhamento, "pedir", pagina.pedir)
    assert _ligar(app, ENDERECO).error is None
    assert app.dados.carregar_ligacao() == Ligacao(ENDERECO, pagina.chave)


def test_segundo_aparelho_so_entra_com_o_codigo(app, pagina):
    pagina.chave = nova_chave()  # o primeiro já ligou
    assert "Ligar outro aparelho" in _ligar(app, ENDERECO).error
    assert app.dados.carregar_ligacao().endereco == ""
    assert _ligar(app, f"{ENDERECO}#{pagina.chave}").error is None
    assert app.dados.carregar_ligacao().chave == pagina.chave


def test_codigo_para_outro_aparelho(ligado, pagina):
    cartao = CartaoDaPagina(ligado)
    _tocar(ligado, cartao.controle, "Ligar outro aparelho")
    janelinha = ligado.page.janelinhas[-1]
    ligado.page.esperar(janelinha.actions[-1].on_click(None))
    assert ligado.copiados == [f"{ENDERECO}#{pagina.chave}"]
    assert not janelinha.open


def test_desligar_tira_os_links_e_guarda_a_chave(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    cartao = CartaoDaPagina(ligado)
    assert "1 serviço com link, tudo em dia." in _textos(cartao.controle)
    _tocar(ligado, cartao.controle, "Desligar")
    janelinha = ligado.page.janelinhas[-1]
    janelinha.actions[-1].on_click(None)
    ligado.page.esperar(janelinha.on_dismiss(None))
    assert pagina.fichas == {}
    assert ligado.dados.carregar_ligacao() == Ligacao(chave=pagina.chave)
    assert _botao(cartao.controle, "Ligar a página")
    assert _ligar(ligado, ENDERECO).error is None  # a página ainda aceita este aparelho


def test_desligar_sem_internet_pergunta_antes(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    pagina.quedas = 1
    cartao = CartaoDaPagina(ligado)
    cartao._confirmar_desligar(1)
    janelinha = ligado.page.janelinhas[-1]
    janelinha.actions[-1].on_click(None)
    ligado.page.esperar(janelinha.on_dismiss(None))
    assert ligado.dados.carregar_ligacao().endereco == ENDERECO
    janelinha = ligado.page.janelinhas[-1]
    assert janelinha.title == "Desligar assim mesmo?"
    janelinha.actions[-1].on_click(None)
    assert ligado.dados.carregar_ligacao() == Ligacao(chave=pagina.chave)


def test_desistir_de_desligar_poe_os_links_no_ar_de_novo(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    pagina.quedas, pagina.chegam = 1, True  # o link saiu do ar, mas a resposta se perdeu
    cartao = CartaoDaPagina(ligado)
    ligado.page.esperar(cartao._desligar())
    assert pagina.fichas == {}
    ligado.page.janelinhas[-1].actions[0].on_click(None)  # "Voltar"
    ligado.page.esperar()
    assert pagina.situacoes == ["Pedido confirmado"]


def test_pagina_refeita_liga_de_novo_e_manda_tudo(ligado, pagina):
    ligado.page.esperar(ligado.acompanhamento.criar_link("ana"))
    pagina.chave, pagina.fichas = "outra coisa", {}  # apagaram a página e fizeram outra
    servico = ligado.dados.obter_servico("ana")
    servico.mudar_fase("na_tempera")
    ligado.dados.salvar_servico(servico)
    ligado.page.esperar()
    assert _avisos(ligado)[-1] == f"Link do cliente: {CHAVE_RECUSADA}"
    editor = _editor(ligado)
    assert "O cliente ainda não vê a última mudança." in _textos(editor.link.controle)

    _tocar(ligado, editor.link.controle, "Tentar agora")  # a página já é de outra pessoa
    assert "outro aparelho" in _avisos(ligado)[-1]
    pagina.chave = ""  # nova em folha
    _tocar(ligado, editor.link.controle, "Tentar agora")
    assert pagina.situacoes == ["Vidro em produção"]
    assert _avisos(ligado)[-1] == "Tudo em dia na página dos clientes."


def test_sem_pagina_ligada_nada_muda_no_aplicativo(app, pagina):
    app.dados.salvar_servico(_servico())
    editor = _editor(app)
    editor._mudar_fase("na_tempera")
    app.page.esperar()
    assert pagina.pedidos == []
    assert _botao(editor.link.controle, "Ligar a página")
