"""Prancha em PDF e o gerador de PDF."""

import re
import zlib

import pytest

from motor.empresa import Empresa
from motor.estrutura import (
    TIPOS_MODULO,
    Bandeira,
    Estrutura,
    FerragemManual,
    Modulo,
    PerfilManual,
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
    assert paginas <= 3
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


def test_prancha_mostra_transpasse_silicone_e_ferragens():
    porta = Estrutura(
        largura=3000,
        altura=2400,
        fixar_laterais="nada",
        modulos=[
            Modulo(
                "light_holder",
                transpasse=70,
                perfis=[PerfilManual("mao_amiga", "entre", encontro=2)],
                ferragens=[
                    FerragemManual("puxador", 4, "direita", 60, "baixo", 1000),
                    FerragemManual("puxador", 1, "esquerda", 60, "baixo", 1000),
                ],
            )
        ],
    )
    _, texto = _abrir(gerar_prancha(calcular_estrutura(porta)))
    for esperado in (
        "transpasse 70",
        "FERRAGENS NO VIDRO",
        "60 mm da direita e 1000 mm de baixo",
        "COM E SEM PARAFUSO",
        "* Silicone PU: 3,00 m de cordão",
        "* Nada: beirada solta",
        "Mão amiga entre os vidros 2 e 3 da peça 1",
        "Silicone PU (tubo)",
    ):
        assert esperado in texto, esperado
    assert "puxador a 60 mm" not in texto  # na lista de corte vai só a etiqueta (F1, F2)
    # o que não está OK aparece na primeira página, junto do resumo
    assert "Lateral esquerda – módulo 1" in texto.split("MEMÓRIA DE CÁLCULO")[0]


def test_prancha_so_marca_puxador_de_costume_quando_ninguem_colocou():
    porta = Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f")])
    aviso = "confirme antes de furar"
    assert aviso in _abrir(gerar_prancha(calcular_estrutura(porta)))[1]
    porta.modo_ferragens = "manual"
    porta.modulos[0].ferragens = [FerragemManual("puxador", 2, "direita", 60)]
    assert aviso not in _abrir(gerar_prancha(calcular_estrutura(porta)))[1]


def test_etiqueta_do_parafuso_desvia_da_ferragem():
    def meio_do_p1(*ferragens):
        fixo = Modulo("fixo", ferragens=list(ferragens))
        r = calcular_estrutura(Estrutura(largura=2000, altura=2100, modulos=[fixo]))
        _, texto = _abrir(gerar_prancha(r))
        return float(re.search(r"([\d.]+) [\d.]+ Tm \(P1\) Tj", texto).group(1))

    sozinha = meio_do_p1()
    # um conector em cima, bem no lugar da etiqueta: ela vai para o próximo espaço livre
    assert meio_do_p1(FerragemManual("conector_bandeira", 1, "esquerda", 200, "cima", 40)) > sozinha
    # longe dela, nada muda
    assert meio_do_p1(FerragemManual("conector_bandeira", 1, "direita", 200, "cima", 40)) == sozinha


def test_tabela_com_e_sem_parafuso_nao_se_separa_do_titulo():
    def pagina_de(texto: str, paginas: list[str]) -> int:
        return next(i for i, pagina in enumerate(paginas) if texto in pagina)

    for ferragens in range(6):  # a lista de ferragens empurra a tabela para o pé da coluna
        m = Modulo("fixo", largura=1000, ferragens=[FerragemManual("puxador")] * ferragens)
        e = Estrutura(
            largura=2200, altura=2600, bandeira=Bandeira(450), modulos=[m, Modulo("correr_2f")]
        )
        pdf = gerar_prancha(calcular_estrutura(e))
        paginas = [
            zlib.decompress(fluxo).decode("cp1252")
            for fluxo in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S)
        ]
        titulo = pagina_de("(COM E SEM PARAFUSO)", paginas)
        assert pagina_de("(Nada: beirada solta)", paginas) == titulo, ferragens
