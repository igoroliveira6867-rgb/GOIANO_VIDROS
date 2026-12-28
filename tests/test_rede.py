"""A conexão segura: em quais certificados o aplicativo confia."""

import shutil
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from aplicativo import acompanhamento
from aplicativo.acompanhamento import ErroDaPagina
from aplicativo.rede import CONEXAO_SEGURA_FALHOU, contexto_seguro

# O emissor imita o de um antivírus: falta o "critical" e o identificador da chave.
OPENSSL = """
[req]
distinguished_name = nome
[nome]
[emissor]
basicConstraints = CA:TRUE
subjectKeyIdentifier = none
authorityKeyIdentifier = none
[site]
subjectAltName = DNS:localhost
subjectKeyIdentifier = none
authorityKeyIdentifier = none
"""


class _Site(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args) -> None:
        pass


@pytest.fixture
def do_zero():
    for guardado in (contexto_seguro, acompanhamento._conexao):
        guardado.cache_clear()
    yield
    for guardado in (contexto_seguro, acompanhamento._conexao):
        guardado.cache_clear()


@pytest.fixture
def antivirus(do_zero, tmp_path, monkeypatch):
    """Um site https cujo certificado foi trocado pelo de um antivírus; devolve a porta."""
    if not shutil.which("openssl"):
        pytest.skip("precisa do programa openssl")
    (tmp_path / "openssl.cnf").write_text(OPENSSL)

    def certificado(nome: str, *opcoes: str) -> None:
        subprocess.run(
            ["openssl", "req", "-x509", "-config", "openssl.cnf", "-extensions", nome]
            + ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "2"]
            + ["-subj", f"/CN={nome}", "-keyout", f"{nome}.key", "-out", f"{nome}.pem", *opcoes],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    certificado("emissor")
    certificado("site", "-CA", "emissor.pem", "-CAkey", "emissor.key")
    seguranca = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    seguranca.load_cert_chain(tmp_path / "site.pem", tmp_path / "site.key")
    http = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    http.socket = seguranca.wrap_socket(http.socket, server_side=True)
    threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setenv("no_proxy", "localhost,127.0.0.1")
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "emissor.pem"))  # a lista do aparelho
    yield http.server_port
    http.shutdown()
    http.server_close()


def test_os_certificados_da_mozilla_vem_no_aplicativo(do_zero, monkeypatch):
    """Num Windows novo faltam muitos; estes são de quem emite para o Cloudflare e o GitHub."""
    vazio = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    monkeypatch.setattr(ssl, "create_default_context", lambda: vazio)
    nomes = {
        dict(parte[0] for parte in emissor["subject"]).get("commonName")
        for emissor in contexto_seguro().get_ca_certs()
    }
    assert {
        "GTS Root R4",
        "ISRG Root X1",
        "USERTrust ECC Certification Authority",
    } <= nomes


def test_aceita_o_certificado_do_antivirus_instalado(antivirus):
    assert acompanhamento.pedir("GET", f"https://localhost:{antivirus}/api") == {}


def test_recusa_quem_o_aparelho_nao_conhece(antivirus, monkeypatch, tmp_path):
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "nenhum.pem"))
    with pytest.raises(ErroDaPagina, match=CONEXAO_SEGURA_FALHOU):
        acompanhamento.pedir("GET", f"https://localhost:{antivirus}/api")


def test_recusa_certificado_de_outro_site(antivirus):
    with pytest.raises(ErroDaPagina, match=CONEXAO_SEGURA_FALHOU):
        acompanhamento.pedir("GET", f"https://127.0.0.1:{antivirus}/api")
