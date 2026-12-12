from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from motor import Empresa
from site_clientes.main import criar_app, mensagem_de_orcamento


@pytest.fixture
def cliente():
    empresa = Empresa(
        telefone="(62) 3333-4444",
        whatsapp="(62) 99999-0000",
        cidade="Goiânia - GO",
        instagram="@goianovidros",
    )
    return TestClient(criar_app(empresa))


def test_pagina_inicial_mostra_produtos_e_contatos(cliente):
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    html = resposta.text
    for texto in ["Goiano Vidros", "Box frontal de correr", "Porta pivotante", "Guarda-corpo"]:
        assert texto in html
    assert "https://wa.me/5562999990000" in html
    assert "tel:+556233334444" in html
    assert "https://instagram.com/goianovidros" in html


def test_pedido_de_orcamento_abre_o_whatsapp_da_empresa(cliente):
    resposta = cliente.post(
        "/orcamento",
        data={
            "nome": "Maria",
            "telefone": "(62) 98888-7777",
            "local": "Setor Bueno",
            "produto": "Box frontal de correr",
            "medidas": "1,20 x 1,90",
            "mensagem": "Vidro fumê, alumínio preto",
        },
        follow_redirects=False,
    )
    assert resposta.status_code == 303
    link = urlparse(resposta.headers["location"])
    assert (link.netloc, link.path) == ("wa.me", "/5562999990000")
    texto = parse_qs(link.query)["text"][0]
    assert "*Nome:* Maria" in texto
    assert "*Produto:* Box frontal de correr" in texto
    assert "*Mensagem:* Vidro fumê, alumínio preto" in texto


def test_pedido_incompleto_mostra_os_erros(cliente):
    resposta = cliente.post("/orcamento", data={"nome": "M", "telefone": "123", "produto": "x"})
    assert resposta.status_code == 422
    assert "Conte pra gente o seu nome." in resposta.text
    assert "Informe o telefone com DDD." in resposta.text
    assert "Escolha o que você precisa." in resposta.text


def test_html_do_cliente_e_escapado(cliente):
    resposta = cliente.post("/orcamento", data={"nome": "<script>x</script>", "telefone": "1"})
    assert "<script>x</script>" not in resposta.text
    assert "&lt;script&gt;" in resposta.text


def test_mensagem_sem_campos_opcionais():
    texto = mensagem_de_orcamento("Ana", "62999990000", "", "Vidro fixo", "", "")
    assert "Bairro" not in texto and "Medidas" not in texto and "Mensagem" not in texto


def test_saude(cliente):
    assert cliente.get("/saude").json() == {"ok": True}
