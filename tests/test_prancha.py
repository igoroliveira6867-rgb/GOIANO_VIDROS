"""Prancha em PDF e o gerador de PDF."""

import re
import zlib

import pytest

from motor.empresa import Empresa
from motor.estrutura import (
    TIPOS_MODULO,
    Bandeira,
    Estrutura,
    Modulo,
    Projeto,
    calcular_estrutura,
    calcular_projeto,
)
from motor.estrutura.prancha import gerar_prancha, nome_arquivo_prancha
from motor.pdf import DocumentoPdf, largura_texto, normalizar, quebrar_linhas


def _abrir(pdf: bytes) -> tuple[int, str]:
    """Número de páginas e todo o texto desenhado (para procurar)."""
    assert pdf.startswith(b"%PDF-1.4") and pdf.endswith(b"%%EOF\n")
    # cada objeto está na posição que a tabela xref diz
    inicio = int(pdf.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    tabela = pdf[inicio:].split(b"trailer")[0].split(b"\n")[3:]
    for numero, linha in enumerate(filter(None, tabela), start=1):
        posicao = int(linha.split()[0])
        assert pdf[posicao:].startswith(b"%d 0 obj" % numero)
    textos = []
    for fluxo in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S):
        texto = zlib.decompress(fluxo).decode("cp1252")
        textos.append(texto.replace("\\(", "(").replace("\\)", ")"))
    paginas = int(re.search(rb"/Count (\d+)", pdf).group(1))
    return paginas, "\n".join(textos)


def test_pdf_simples_abre():
    documento = DocumentoPdf(titulo="Ação")
    pagina = documento.nova_pagina()
    pagina.texto(10, 10, "Olá (vidro) \\ teste → ok", 12)
    paginas, texto = _abrir(documento.para_bytes())
    assert paginas == 1
    assert "Olá (vidro) \\\\ teste -> ok" in texto


def test_quebra_de_linha_respeita_a_largura():
    texto = "Parafuso passante com bucha de nylon " * 5 + "palavraenormesemespacoalgum" * 3
    for linha in quebrar_linhas(texto, 120, 8):
        assert largura_texto(linha, 8) <= 120
    assert normalizar("≥ 3 → 4 cm⁴") == ">= 3 -> 4 cm4"


def test_nome_do_arquivo_e_seguro():
    from datetime import datetime

    nome = nome_arquivo_prancha('Loja: "Maria"/Box?', datetime(2026, 12, 20))
    assert nome == "Prancha - Loja Maria Box - 2026-12-20.pdf"
    assert nome_arquivo_prancha("...", datetime(2026, 1, 2)) == "Prancha - Projeto - 2026-01-02.pdf"


def test_prancha_tem_desenho_listas_e_memoria():
    estrutura = Estrutura(
        largura=2000,
        altura=2700,
        espessura=10,
        bandeira=Bandeira(500),
        modulos=[Modulo("correr_2f")],
    )
    projeto = Projeto(
        nome="Porta da sala",
        cliente="Dona Maria",
        observacoes="Entregar na sexta.",
        estruturas=[estrutura],
    )
    resultado = calcular_estrutura(estrutura)
    paginas, texto = _abrir(
        gerar_prancha(calcular_projeto(projeto), Empresa(telefone="(62) 99999-0000"))
    )
    assert paginas == 2
    for esperado in (
        "Porta da sala",
        "Cliente: Dona Maria",
        "GOIANO VIDROS",
        "(62) 99999-0000",
        "VISTA DE FRENTE",
        "MEMÓRIA DE CÁLCULO",
        "Entregar na sexta.",
        "1025 × 2185",
        "1990 × 490",
        "P1",
    ):
        assert esperado in texto, esperado
    for peca in resultado.pecas:
        assert peca.codigo in texto


@pytest.mark.parametrize("tipo", sorted(TIPOS_MODULO))
@pytest.mark.parametrize("bandeira", [None, Bandeira(450)])
def test_prancha_de_todo_modulo(tipo, bandeira):
    estrutura = Estrutura(largura=2400, altura=2600, bandeira=bandeira, modulos=[Modulo(tipo)])
    paginas, texto = _abrir(gerar_prancha(calcular_estrutura(estrutura)))
    assert paginas >= 2 and "escala 1:" in texto


def test_prancha_de_projeto_vazio_e_de_vao_enorme():
    paginas, texto = _abrir(gerar_prancha(calcular_estrutura(Estrutura())))
    assert "Projeto vazio" in texto
    grande = Estrutura(
        largura=20_000, altura=3000, modulos=[Modulo("fixo", folhas=6) for _ in range(5)]
    )
    paginas, texto = _abrir(gerar_prancha(calcular_estrutura(grande)))
    assert paginas >= 2
