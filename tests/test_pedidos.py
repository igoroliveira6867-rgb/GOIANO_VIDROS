"""Os pedidos do aplicativo à página, feitos a um servidor de verdade neste computador."""

import gzip
import json
import ssl
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from aplicativo import acompanhamento
from aplicativo.acompanhamento import (
    APLICATIVO_ANTIGO,
    CODIGO_NAO_VALE,
    PAGINA_ANTIGA,
    QUEM_E_A_PAGINA,
    RESPOSTA_ESTRANHA,
    SEM_RESPOSTA,
    ErroDaPagina,
)
from aplicativo.versao import VERSAO
from tests.pagina_falsa import ENDERECO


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


# ---- os dados da empresa ----------------------------------------------------------------


def _responder(servidor, resposta: dict, codigo: int = 200, comprimir: bool = False) -> None:
    texto = json.dumps(resposta, ensure_ascii=False).encode()
    if comprimir:
        servidor.resposta = (codigo, gzip.compress(texto), {"Content-Encoding": "gzip"})
    else:
        servidor.resposta = (codigo, texto, {})


def _pedido(*mudancas: dict) -> dict:
    return {"formato": 1, "envio": "e", "origem": "o", "desde": 3, "mudancas": list(mudancas)}


@pytest.mark.parametrize("comprimir", [False, True])
def test_cada_registro_vai_e_volta_como_um_texto_pronto(servidor, comprimir):
    volta = {"tipo": "agenda", "id": "b", "dados": '{"cliente": "José", "preço": "10.50"}'}
    excluido = {"tipo": "agenda", "id": "c", "dados": None}
    recebida = {
        "aceito": False,
        "origem": "o",
        "versao": 5,
        "registros": [volta, excluido],
        "mais": True,
    }
    _responder(servidor, recebida, comprimir=comprimir)
    joao = {"cliente": "João"}
    pedido = _pedido(
        {"tipo": "agenda", "id": "a", "dados": joao}, {"tipo": "links", "id": "a", "dados": None}
    )
    resposta = acompanhamento.trocar_dados(servidor.endereco, "segredo", pedido)
    assert resposta == {
        **recebida,
        "registros": [{**volta, "dados": {"cliente": "José", "preço": "10.50"}}, excluido],
    }
    ((metodo, caminho, cabecalhos, corpo),) = servidor.pedidos
    assert (metodo, caminho) == ("POST", "/api/dados")
    assert cabecalhos["Authorization"] == "Bearer segredo"
    assert cabecalhos["Accept-Encoding"] == "gzip"  # as respostas grandes vêm bem menores
    assert json.loads(corpo) == _pedido(
        {"tipo": "agenda", "id": "a", "dados": '{"cliente":"João"}'},
        {"tipo": "links", "id": "a", "dados": None},
    )
    assert pedido["mudancas"][0]["dados"] is joao  # se a resposta se perder, vai de novo igual


@pytest.mark.parametrize(
    ("codigo", "frase"), [(404, PAGINA_ANTIGA), (409, APLICATIVO_ANTIGO), (401, "a chave")]
)
def test_a_pagina_recusou_os_dados(servidor, codigo, frase):
    _responder(servidor, {}, codigo)
    with pytest.raises(ErroDaPagina, match=frase) as erro:
        acompanhamento.trocar_dados(servidor.endereco, "segredo", _pedido())
    assert (erro.value.codigo, erro.value.temporario) == (codigo, False)


@pytest.mark.parametrize(
    "resposta", [{}, {"aceito": True}, {"registros": [{"tipo": "agenda", "id": "a", "dados": "{"}]}]
)
def test_resposta_que_nao_da_para_entender(servidor, resposta):
    certa = {"aceito": False, "origem": "o", "versao": 5, "registros": [], "mais": False}
    _responder(servidor, {**certa, **resposta} if "registros" in resposta else resposta)
    with pytest.raises(ErroDaPagina, match=RESPOSTA_ESTRANHA):
        acompanhamento.trocar_dados(servidor.endereco, "segredo", _pedido())


def test_resposta_cortada_no_meio_e_falta_de_internet(servidor):
    servidor.resposta = (200, gzip.compress(b"{}" * 99)[:-9], {"Content-Encoding": "gzip"})
    with pytest.raises(ErroDaPagina, match=SEM_RESPOSTA) as erro:
        acompanhamento.trocar_dados(servidor.endereco, "segredo", _pedido())
    assert erro.value.temporario


def test_a_ficha_diz_de_que_ponto_dos_dados_ela_saiu(servidor):
    acompanhamento.publicar(servidor.endereco, "segredo", "codigo", {}, "origem:7")
    assert servidor.pedidos[0][1] == "/api/a/codigo?copia=origem:7"
    _responder(servidor, {}, 412)
    with pytest.raises(ErroDaPagina) as erro:
        acompanhamento.publicar(servidor.endereco, "segredo", "codigo", {}, "origem:7")
    assert erro.value.codigo == 412


# ---- os aparelhos da empresa --------------------------------------------------------------


def test_liga_outro_aparelho_com_o_codigo_curto(servidor):
    _responder(servidor, {"codigo": "01234567", "segundos": 600})
    assert acompanhamento.convidar(servidor.endereco, "segredo") == ("01234567", 600)

    servidor.pedidos.clear()
    _responder(servidor, {"pagina": QUEM_E_A_PAGINA, "dados": 1, "chave": "segredo"})
    assert acompanhamento.entrar(servidor.endereco, "01234567") == "segredo"
    conferir, entrar = servidor.pedidos
    assert conferir[:2] == ("GET", "/api")  # o endereço pode estar errado: o código não vai já
    assert entrar[:2] == ("POST", "/api/entrar")
    assert json.loads(entrar[3]) == {"codigo": "01234567"}
    assert "Authorization" not in entrar[2]


def test_pagina_que_ainda_nao_guarda_os_dados(servidor):
    _responder(servidor, {"pagina": QUEM_E_A_PAGINA})
    with pytest.raises(ErroDaPagina, match=PAGINA_ANTIGA):
        acompanhamento.entrar(servidor.endereco, "01234567")
    with pytest.raises(ErroDaPagina, match=PAGINA_ANTIGA):
        acompanhamento.ligar(servidor.endereco, "segredo", com_dados=True)
    assert [caminho for _, caminho, *_ in servidor.pedidos] == ["/api", "/api"]


def test_codigo_curto_que_nao_vale_mais(servidor, monkeypatch):
    monkeypatch.setattr(acompanhamento, "conferir", lambda *args, **kwargs: None)
    _responder(servidor, {}, 403)
    with pytest.raises(ErroDaPagina, match=CODIGO_NAO_VALE):
        acompanhamento.entrar(servidor.endereco, "01234567")


def test_troca_a_chave(servidor):
    acompanhamento.trocar_chave(servidor.endereco, "antiga", "nova")
    ((metodo, caminho, cabecalhos, corpo),) = servidor.pedidos
    assert (metodo, caminho) == ("POST", "/api/chave")
    assert cabecalhos["Authorization"] == "Bearer antiga"
    assert json.loads(corpo) == {"nova": "nova"}
