"""PDF simples, sem dependências: páginas com linhas, retângulos, círculos e texto.

Usa as fontes padrão de todo leitor de PDF (Helvetica e Helvetica negrito), com
os acentos do português pela codificação WinAnsi, então não precisa embutir
fonte nenhuma. Unidade: ponto (1/72 de polegada; ``MM`` pontos = 1 mm), com o
(0, 0) no canto de baixo à esquerda da página.

Exemplo::

    documento = DocumentoPdf(titulo="Teste")
    pagina = documento.nova_pagina()
    pagina.texto(50, 500, "Olá, vidraçaria!", tamanho=20, negrito=True)
    Path("teste.pdf").write_bytes(documento.para_bytes())
"""

from __future__ import annotations

import math
import zlib
from datetime import datetime

from motor._helvetica import HELVETICA, HELVETICA_NEGRITO

MM = 72 / 25.4
A4 = (595.28, 841.89)
A4_DEITADA = (841.89, 595.28)

Cor = tuple[float, float, float]
PRETO: Cor = (0, 0, 0)
BRANCO: Cor = (1, 1, 1)

# Caracteres que a WinAnsi não tem, trocados por parecidos.
_TROCAS = {
    "→": "->",
    "←": "<-",
    "≥": ">=",
    "≤": "<=",
    "≈": "~",
    "−": "-",
    "⁴": "4",
    "\u2009": " ",
    "\u00a0": " ",
    "\n": " ",
    "\t": " ",
}


def normalizar(texto: str) -> str:
    for de, para in _TROCAS.items():
        texto = texto.replace(de, para)
    return texto


def _bytes(texto: str) -> bytes:
    return normalizar(texto).encode("cp1252", errors="replace")


def largura_texto(texto: str, tamanho: float, negrito: bool = False) -> float:
    """Largura do texto em pontos."""
    tabela = HELVETICA_NEGRITO if negrito else HELVETICA
    return sum(tabela[c - 32] for c in _bytes(texto) if c >= 32) * tamanho / 1000


def quebrar_linhas(texto: str, largura: float, tamanho: float, negrito: bool = False) -> list[str]:
    """Quebra o texto em linhas que cabem na largura (palavras longas são cortadas)."""
    linhas: list[str] = []
    atual = ""
    for palavra in normalizar(texto).split(" "):
        tentativa = f"{atual} {palavra}" if atual else palavra
        if largura_texto(tentativa, tamanho, negrito) <= largura:
            atual = tentativa
            continue
        if atual:
            linhas.append(atual)
        while largura_texto(palavra, tamanho, negrito) > largura and len(palavra) > 1:
            corte = len(palavra)
            while corte > 1 and largura_texto(palavra[:corte], tamanho, negrito) > largura:
                corte -= 1
            linhas.append(palavra[:corte])
            palavra = palavra[corte:]
        atual = palavra
    if atual or not linhas:
        linhas.append(atual)
    return linhas


def _n(valor: float) -> str:
    texto = f"{valor:.2f}".rstrip("0").rstrip(".")
    return "0" if texto in ("-0", "") else texto


def _cor(cor: Cor) -> str:
    return " ".join(_n(c) for c in cor)


def _texto_literal(texto: str) -> bytes:
    dados = _bytes(texto)
    return b"(" + dados.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _texto_info(texto: str) -> bytes:
    """Texto para o dicionário de informações (UTF-16, aceita qualquer letra)."""
    return b"<" + ("\ufeff" + texto).encode("utf-16-be").hex().upper().encode() + b">"


class Pagina:
    def __init__(self, largura: float, altura: float):
        self.largura = largura
        self.altura = altura
        self._comandos: list[bytes] = []

    def _desenho(self, comandos: str) -> None:
        self._comandos.append(f"q {comandos} Q\n".encode("ascii"))

    @staticmethod
    def _estilo(
        contorno: Cor | None,
        preenchimento: Cor | None,
        espessura: float,
        tracejado: tuple[float, ...] | None,
    ) -> tuple[str, str]:
        partes = [f"{_n(espessura)} w"]
        if contorno:
            partes.append(f"{_cor(contorno)} RG")
        if preenchimento:
            partes.append(f"{_cor(preenchimento)} rg")
        if tracejado:
            partes.append(f"[{' '.join(_n(t) for t in tracejado)}] 0 d")
        if contorno and preenchimento:
            pintura = "B"
        elif preenchimento:
            pintura = "f"
        else:
            pintura = "S"
        return " ".join(partes), pintura

    # ---- desenho --------------------------------------------------------------
    def linha(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        espessura: float = 0.5,
        cor: Cor = PRETO,
        tracejado: tuple[float, ...] | None = None,
    ) -> None:
        estilo, _ = self._estilo(cor, None, espessura, tracejado)
        self._desenho(f"{estilo} {_n(x1)} {_n(y1)} m {_n(x2)} {_n(y2)} l S")

    def polilinha(
        self,
        pontos: list[tuple[float, float]],
        espessura: float = 0.5,
        contorno: Cor | None = PRETO,
        preenchimento: Cor | None = None,
        fechar: bool = False,
        tracejado: tuple[float, ...] | None = None,
    ) -> None:
        if len(pontos) < 2:
            return
        estilo, pintura = self._estilo(contorno, preenchimento, espessura, tracejado)
        (x0, y0), *resto = pontos
        caminho = f"{_n(x0)} {_n(y0)} m " + " ".join(f"{_n(x)} {_n(y)} l" for x, y in resto)
        if fechar or preenchimento:
            caminho += " h"
        self._desenho(f"{estilo} {caminho} {pintura}")

    def retangulo(
        self,
        x: float,
        y: float,
        largura: float,
        altura: float,
        contorno: Cor | None = PRETO,
        preenchimento: Cor | None = None,
        espessura: float = 0.5,
        tracejado: tuple[float, ...] | None = None,
    ) -> None:
        estilo, pintura = self._estilo(contorno, preenchimento, espessura, tracejado)
        self._desenho(f"{estilo} {_n(x)} {_n(y)} {_n(largura)} {_n(altura)} re {pintura}")

    def circulo(
        self,
        x: float,
        y: float,
        raio: float,
        contorno: Cor | None = PRETO,
        preenchimento: Cor | None = None,
        espessura: float = 0.5,
    ) -> None:
        estilo, pintura = self._estilo(contorno, preenchimento, espessura, None)
        k = 0.5523 * raio
        caminho = (
            f"{_n(x + raio)} {_n(y)} m "
            f"{_n(x + raio)} {_n(y + k)} {_n(x + k)} {_n(y + raio)} {_n(x)} {_n(y + raio)} c "
            f"{_n(x - k)} {_n(y + raio)} {_n(x - raio)} {_n(y + k)} {_n(x - raio)} {_n(y)} c "
            f"{_n(x - raio)} {_n(y - k)} {_n(x - k)} {_n(y - raio)} {_n(x)} {_n(y - raio)} c "
            f"{_n(x + k)} {_n(y - raio)} {_n(x + raio)} {_n(y - k)} {_n(x + raio)} {_n(y)} c h"
        )
        self._desenho(f"{estilo} {caminho} {pintura}")

    def seta(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        espessura: float = 0.6,
        cor: Cor = PRETO,
        ponta: float = 4,
        duas: bool = False,
    ) -> None:
        """Linha com ponta de flecha em (x2, y2) (e em (x1, y1) se ``duas``)."""
        self.linha(x1, y1, x2, y2, espessura, cor)
        angulo = math.atan2(y2 - y1, x2 - x1)
        pontas = [(x2, y2, angulo)] + ([(x1, y1, angulo + math.pi)] if duas else [])
        for x, y, a in pontas:
            esquerda = (x - ponta * math.cos(a - 0.4), y - ponta * math.sin(a - 0.4))
            direita = (x - ponta * math.cos(a + 0.4), y - ponta * math.sin(a + 0.4))
            self.polilinha([(x, y), esquerda, direita], 0.1, None, cor)

    # ---- texto ----------------------------------------------------------------
    def texto(
        self,
        x: float,
        y: float,
        texto: str,
        tamanho: float = 9,
        negrito: bool = False,
        cor: Cor = PRETO,
        alinhar: str = "esquerda",
        angulo: float = 0,
    ) -> float:
        """Escreve uma linha; ``alinhar``: "esquerda", "centro" ou "direita".

        Devolve a largura do texto.
        """
        largura = largura_texto(texto, tamanho, negrito)
        deslocamento = {"centro": largura / 2, "direita": largura}.get(alinhar, 0)
        cos, sen = math.cos(math.radians(angulo)), math.sin(math.radians(angulo))
        x -= deslocamento * cos
        y -= deslocamento * sen
        fonte = "F2" if negrito else "F1"
        self._comandos.append(
            f"BT /{fonte} {_n(tamanho)} Tf {_cor(cor)} rg "
            f"{_n(cos)} {_n(sen)} {_n(-sen)} {_n(cos)} {_n(x)} {_n(y)} Tm ".encode("ascii")
            + _texto_literal(texto)
            + b" Tj ET\n"
        )
        return largura

    def paragrafo(
        self,
        x: float,
        y: float,
        texto: str,
        largura: float,
        tamanho: float = 8,
        negrito: bool = False,
        cor: Cor = PRETO,
        entrelinha: float = 1.25,
    ) -> float:
        """Texto quebrado em linhas a partir de ``y`` (a 1ª linha). Devolve o y seguinte."""
        for linha in quebrar_linhas(texto, largura, tamanho, negrito):
            self.texto(x, y, linha, tamanho, negrito, cor)
            y -= tamanho * entrelinha
        return y

    def conteudo(self) -> bytes:
        return b"".join(self._comandos)


class DocumentoPdf:
    def __init__(
        self, titulo: str = "", autor: str = "", tamanho: tuple[float, float] = A4_DEITADA
    ):
        self.titulo = titulo
        self.autor = autor
        self.tamanho = tamanho
        self.paginas: list[Pagina] = []

    def nova_pagina(self, tamanho: tuple[float, float] | None = None) -> Pagina:
        pagina = Pagina(*(tamanho or self.tamanho))
        self.paginas.append(pagina)
        return pagina

    def para_bytes(self) -> bytes:
        if not self.paginas:
            self.nova_pagina()
        objetos: list[bytes] = [b"", b""]  # 1: catálogo, 2: páginas (preenchidos no fim)
        objetos.append(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
        )
        objetos.append(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >>"
        )
        filhas = []
        for pagina in self.paginas:
            dados = zlib.compress(pagina.conteudo(), 9)
            objetos.append(
                b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(dados)
                + dados
                + b"\nendstream"
            )
            conteudo = len(objetos)
            objetos.append(
                (
                    f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_n(pagina.largura)} "
                    f"{_n(pagina.altura)}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                    f"/Contents {conteudo} 0 R >>"
                ).encode("ascii")
            )
            filhas.append(len(objetos))
        objetos[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objetos[1] = (
            f"<< /Type /Pages /Kids [{' '.join(f'{n} 0 R' for n in filhas)}] "
            f"/Count {len(filhas)} >>"
        ).encode("ascii")
        agora = datetime.now().strftime("D:%Y%m%d%H%M%S")
        info = (
            b"<< /Producer " + _texto_info("Goiano Vidros") + b" /CreationDate (" + agora.encode()
        )
        info += b")"
        if self.titulo:
            info += b" /Title " + _texto_info(self.titulo)
        if self.autor:
            info += b" /Author " + _texto_info(self.autor)
        objetos.append(info + b" >>")

        saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        posicoes = []
        for numero, objeto in enumerate(objetos, start=1):
            posicoes.append(len(saida))
            saida += b"%d 0 obj\n" % numero + objeto + b"\nendobj\n"
        inicio_xref = len(saida)
        saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
        for posicao in posicoes:
            saida += b"%010d 00000 n \n" % posicao
        saida += b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
            len(objetos) + 1,
            len(objetos),
            inicio_xref,
        )
        return bytes(saida)
