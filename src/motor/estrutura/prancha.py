"""Prancha do projeto em PDF (A4 deitada), sem dependências.

Para cada estrutura do projeto:

* uma página com o desenho de frente em escala, com as cotas, os vidros (código
  e medida de corte), o transpasse das folhas, as que correm (setas), a porta
  pivotante, o tubo e as ferragens da bandeira, os perfis arrastados (A1, A2...),
  as ferragens colocadas (F1, F2...), o silicone PU e os parafusos marcados (P1,
  P2...); ao lado, o que não passou, a lista de corte dos vidros, o lugar de cada
  ferragem no vidro, a tabela de parafusos e a conta com e sem parafuso;
* depois, a memória de cálculo (cada verificação explicada), perfis, ferragens
  e os parâmetros usados.

No fim, o que é do projeto todo: o plano de corte das barras (os pedaços de
todas as estruturas juntos), as ferragens somadas e as observações.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from motor.empresa import Empresa
from motor.estrutura.calculo import (
    ATENCAO,
    NAO_PASSA,
    OK,
    Encontro,
    FerragemColocada,
    Fixacao,
    Painel,
    PerfilColocado,
    ResultadoEstrutura,
    ResultadoProjeto,
    centimetros,
    numero,
)
from motor.estrutura.lugares import familia_da_ferragem
from motor.estrutura.projeto import Projeto
from motor.estrutura.tipos import (
    ROTULOS_PARAMETROS,
    TUBO_BANDEIRA,
    obter_perfil,
    obter_substrato,
)
from motor.pdf import (
    A4_DEITADA,
    MM,
    PRETO,
    Cor,
    DocumentoPdf,
    Pagina,
    largura_texto,
    quebrar_linhas,
)

ESCALAS = (5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 125, 150, 200, 250)

AZUL_VIDRO: Cor = (0.83, 0.92, 0.98)
AZUL_FRENTE: Cor = (0.69, 0.84, 0.95)
AZUL_TRANSPASSE: Cor = (0.47, 0.69, 0.86)  # onde um vidro passa por cima do outro
AZUL_LINHA: Cor = (0.11, 0.32, 0.55)
VERMELHO: Cor = (0.80, 0.10, 0.10)
VERDE: Cor = (0.08, 0.50, 0.22)
AMARELO: Cor = (0.80, 0.50, 0.00)
CINZA: Cor = (0.45, 0.45, 0.45)
CINZA_CLARO: Cor = (0.93, 0.93, 0.93)
CINZA_PAREDE: Cor = (0.80, 0.80, 0.80)
CINZA_LINHA: Cor = (0.70, 0.70, 0.70)
ALUMINIO: Cor = (0.62, 0.64, 0.66)
ARRASTADO: Cor = (0.56, 0.14, 0.67)  # perfis arrastados (A1, A2...), roxo
FERRAGEM: Cor = (0.00, 0.40, 0.36)  # ferragens colocadas (F1, F2...), verde-azulado
COLA: Cor = (0.90, 0.49, 0.05)  # silicone PU, laranja

COR_SITUACAO = {OK: VERDE, ATENCAO: AMARELO, NAO_PASSA: VERMELHO}
TEXTO_SITUACAO = {OK: "OK", ATENCAO: "ATENÇÃO", NAO_PASSA: "NÃO PASSA"}
FRASE_SITUACAO = {
    OK: "Passa em todas as verificações.",
    ATENCAO: "Passa, mas tem pontos de atenção (veja abaixo).",
    NAO_PASSA: "Tem item que não passa: veja o que mudar.",
}

AVISO_LEGAL = (
    "Valores de referência para conferência na vidraçaria: não substituem projeto de "
    "engenheiro (ART). Confira o catálogo do fabricante do kit, das buchas e dos perfis, "
    "e a NBR 7199 para o vidro."
)

MARGEM = 20.0
ALTURA_CABECALHO = 46.0
ALTURA_RODAPE = 16.0


def nome_arquivo_prancha(nome_projeto: str, data: datetime | None = None) -> str:
    """Nome de arquivo seguro: "Prancha - Loja da Maria - 2026-12-20.pdf"."""
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nome_projeto)
    limpo = re.sub(r"\s+", " ", limpo).strip(" .") or "Projeto"
    return f"Prancha - {limpo[:60]} - {(data or datetime.now()):%Y-%m-%d}.pdf"


# ---------------------------------------------------------------------------
# Texto corrido em colunas, passando de coluna e de página sozinho
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Coluna:
    titulo: str
    largura: float
    alinhar: str = "esquerda"


class _Fluxo:
    def __init__(
        self,
        nova_pagina: Callable[[], Pagina],
        colunas_pagina: list[tuple[float, float]],
        pagina: Pagina,
        colunas_primeira: list[tuple[float, float]],
        topo: float,
        base: float,
    ):
        self._nova_pagina = nova_pagina
        self._colunas_pagina = colunas_pagina
        self.pagina = pagina
        self._colunas = list(colunas_primeira)
        self._indice = 0
        self.topo, self.base = topo, base
        self.y = topo

    @property
    def x(self) -> float:
        return self._colunas[self._indice][0]

    @property
    def largura(self) -> float:
        return self._colunas[self._indice][1]

    def quebrar_coluna(self) -> None:
        self._indice += 1
        if self._indice >= len(self._colunas):
            self.quebrar_pagina()
        else:
            self.y = self.topo

    def quebrar_pagina(self) -> None:
        self.pagina = self._nova_pagina()
        self._colunas = list(self._colunas_pagina)
        self._indice = 0
        self.y = self.topo

    def garantir(self, altura: float) -> bool:
        """Passa para a próxima coluna se não couber. Verdadeiro se passou."""
        if self.y - altura < self.base and self.y < self.topo:
            self.quebrar_coluna()
            return True
        return False

    def espaco(self, altura: float) -> None:
        self.y -= altura

    def titulo(self, texto: str, cor: Cor = PRETO) -> None:
        self.garantir(52)  # título sozinho no pé da coluna não
        self.pagina.texto(self.x, self.y - 9, texto.upper(), 8.5, negrito=True, cor=cor)
        self.pagina.linha(self.x, self.y - 12, self.x + self.largura, self.y - 12, 0.6, cor)
        self.y -= 18

    def paragrafo(
        self,
        texto: str,
        tamanho: float = 7,
        negrito: bool = False,
        cor: Cor = PRETO,
        recuo: float = 0,
        marcador: str = "",
    ) -> None:
        entrelinha = tamanho * 1.3
        linhas = quebrar_linhas(texto, self.largura - recuo, tamanho, negrito)
        for i, linha in enumerate(linhas):
            self.garantir(entrelinha)
            if marcador and i == 0:
                self.pagina.texto(self.x + recuo - 7, self.y - tamanho, marcador, tamanho, cor=cor)
            self.pagina.texto(self.x + recuo, self.y - tamanho, linha, tamanho, negrito, cor)
            self.y -= entrelinha

    def etiqueta(self, situacao: str, titulo: str, resumo: str) -> None:
        """Linha com a situação colorida (OK, ATENÇÃO, NÃO PASSA) e o texto."""
        tamanho = 7
        chip = 44
        linhas_titulo = quebrar_linhas(titulo, self.largura - chip - 4, tamanho, True)
        linhas_resumo = quebrar_linhas(resumo, self.largura - chip - 4, tamanho)
        altura = (len(linhas_titulo) + len(linhas_resumo)) * tamanho * 1.3 + 3
        self.garantir(altura)
        cor = COR_SITUACAO.get(situacao, CINZA)
        self.pagina.retangulo(self.x, self.y - 10, chip - 4, 10, None, cor)
        self.pagina.texto(
            self.x + (chip - 4) / 2,
            self.y - 7.6,
            TEXTO_SITUACAO.get(situacao, situacao),
            6,
            True,
            (1, 1, 1),
            "centro",
        )
        y = self.y - tamanho
        for linha in linhas_titulo:
            self.pagina.texto(self.x + chip, y, linha, tamanho, True)
            y -= tamanho * 1.3
        for linha in linhas_resumo:
            self.pagina.texto(self.x + chip, y, linha, tamanho, cor=CINZA)
            y -= tamanho * 1.3
        self.y -= altura

    def tabela(
        self,
        colunas: list[Coluna],
        linhas: list[list[str]],
        tamanho: float = 7,
        cores: dict[tuple[int, int], Cor] | None = None,
    ) -> None:
        """``cores``: (linha, coluna) → cor do texto, em negrito."""
        total = sum(c.largura for c in colunas)
        escala = self.largura / total
        larguras = [c.largura * escala for c in colunas]
        entrelinha = tamanho * 1.25

        def cabecalho() -> None:
            self.pagina.retangulo(self.x, self.y - 11, self.largura, 11, None, CINZA_CLARO)
            x = self.x
            for coluna, largura in zip(colunas, larguras, strict=True):
                self._celula(x, self.y - 8, largura, coluna.titulo, 6.5, True, coluna.alinhar)
                x += largura
            self.y -= 12

        self.garantir(12 + entrelinha + 4)
        cabecalho()
        for numero_linha, linha in enumerate(linhas):
            celulas = [
                quebrar_linhas(texto, largura - 4, tamanho) if texto else [""]
                for texto, largura in zip(linha, larguras, strict=True)
            ]
            altura = max(len(c) for c in celulas) * entrelinha + 3
            if self.garantir(altura):
                cabecalho()
            if numero_linha % 2:
                self.pagina.retangulo(
                    self.x, self.y - altura, self.largura, altura, None, (0.97,) * 3
                )
            x = self.x
            for numero_coluna, (coluna, largura, partes) in enumerate(
                zip(colunas, larguras, celulas, strict=True)
            ):
                cor = (cores or {}).get((numero_linha, numero_coluna))
                y = self.y - tamanho - 0.5
                for parte in partes:
                    self._celula(x, y, largura, parte, tamanho, bool(cor), coluna.alinhar, cor)
                    y -= entrelinha
                x += largura
            self.y -= altura
            self.pagina.linha(self.x, self.y, self.x + self.largura, self.y, 0.3, CINZA_LINHA)

    def _celula(self, x, y, largura, texto, tamanho, negrito, alinhar, cor=None) -> None:
        ponto = {"direita": x + largura - 2, "centro": x + largura / 2}.get(alinhar, x + 2)
        self.pagina.texto(ponto, y, texto, tamanho, negrito, cor or PRETO, alinhar)


# ---------------------------------------------------------------------------
# Desenho de frente
# ---------------------------------------------------------------------------


def _cota_horizontal(pagina: Pagina, xa: float, xb: float, y: float, texto: str, desde: float):
    """Cota com linhas de chamada saindo de ``desde`` (y do objeto) até a linha da cota."""
    for x in (xa, xb):
        pagina.linha(x, desde - 2, x, y - 3, 0.3, CINZA)
        pagina.linha(x - 2, y - 2, x + 2, y + 2, 0.7, PRETO)
    pagina.linha(xa - 3, y, xb + 3, y, 0.4, PRETO)
    tamanho = 7 if largura_texto(texto, 7) < xb - xa - 4 else 5.5
    pagina.texto((xa + xb) / 2, y + 2, texto, tamanho, alinhar="centro")


def _cota_vertical(pagina: Pagina, ya: float, yb: float, x: float, texto: str, desde: float):
    lado = 1 if x > desde else -1
    for y in (ya, yb):
        pagina.linha(desde + 2 * lado, y, x + 3 * lado, y, 0.3, CINZA)
        pagina.linha(x - 2, y - 2, x + 2, y + 2, 0.7, PRETO)
    pagina.linha(x, ya - 3, x, yb + 3, 0.4, PRETO)
    tamanho = 7 if largura_texto(texto, 7) < yb - ya - 4 else 5.5
    pagina.texto(x - 2, (ya + yb) / 2, texto, tamanho, alinhar="centro", angulo=90)


class _Desenho:
    """Elevação (vista de frente) do vão, em escala, dentro de um retângulo da página."""

    def __init__(
        self, pagina: Pagina, resultado: ResultadoEstrutura, caixa, etiquetas, titulo: str = ""
    ):
        self.pagina = pagina
        self.r = resultado
        self.e = resultado.estrutura
        self.etiquetas: dict[int, str] = etiquetas
        self.titulo = titulo or "VISTA DE FRENTE"
        x0, y0, x1, y1 = caixa
        self.caixa = caixa
        esquerda, direita, embaixo, emcima = 44, 50 if self.e.bandeira else 24, 60, 34
        largura_real = max(
            [self.e.largura]
            + [m.x + m.largura for m in resultado.modulos]
            + [p.x + p.largura for p in resultado.paineis]
        )
        self.largura_real = largura_real
        disponivel_l = x1 - x0 - esquerda - direita
        disponivel_a = y1 - y0 - embaixo - emcima
        self.escala = next(
            (
                s
                for s in ESCALAS
                if largura_real * MM / s <= disponivel_l and self.e.altura * MM / s <= disponivel_a
            ),
            None,
        )
        if self.escala:
            self.k = MM / self.escala
        else:  # vão enorme: escala fora da lista, só para caber
            self.k = min(disponivel_l / largura_real, disponivel_a / self.e.altura)
        self.ox = x0 + esquerda + (disponivel_l - largura_real * self.k) / 2
        self.oy = y0 + embaixo + (disponivel_a - self.e.altura * self.k) / 2

    @property
    def texto_escala(self) -> str:
        if self.escala:
            return f"1:{self.escala}"
        return f"1:{round(MM / self.k)} (aprox.)"

    def ponto(self, x: float, y: float) -> tuple[float, float]:
        return self.ox + x * self.k, self.oy + y * self.k

    def desenhar(self) -> None:
        self._paredes()
        self._tubo()
        self._paineis()
        self._conectores()
        self._perfis()
        self._silicone()
        self._parafusos()
        self._medidas_do_transpasse()
        self._etiquetas_dos_perfis()
        self._ferragens()
        self._cotas()
        self._titulo_e_legenda()

    def _tubo(self) -> None:
        """Tubo 5 × 5 entre a bandeira e as peças de baixo."""
        bandeira = self.e.bandeira
        if not bandeira or bandeira.juncao_usada != "tubo":
            return
        x0, y0 = self.ponto(0, self.r.altura_modulos)
        x1, y1 = self.ponto(self.e.largura, self.r.altura_modulos + TUBO_BANDEIRA.altura_mm)
        cor = ARRASTADO if bandeira.tubo_arrastado else ALUMINIO
        self.pagina.retangulo(x0, y0, x1 - x0, y1 - y0, PRETO, cor, 0.5)
        if y1 - y0 >= 5:
            tamanho = min(5.5, (y1 - y0) * 0.8)
            self.pagina.texto((x0 + x1) / 2, y0 + (y1 - y0 - tamanho * 0.7) / 2, "TUBO 5 × 5",
                              tamanho, True, (1, 1, 1), "centro")  # fmt: skip

    def _conectores(self) -> None:
        """Ferragens que prendem o vidro fixo na bandeira."""
        for x, y in self.r.conectores:
            px, py = self.ponto(x, y)
            self.pagina.retangulo(px - 2.2, py - 2.2, 4.4, 4.4, (1, 1, 1), PRETO, 0.4)

    def _linha_do_perfil(self, perfil: PerfilColocado, afastar: float):
        """As pontas do perfil no desenho, ``afastar`` pontos para dentro da peça."""
        x0, y0 = self.ponto(perfil.x, perfil.y)
        tamanho = perfil.tamanho * self.k
        if perfil.lado == "entre":  # em cima do encontro, um de cada lado
            x0 += (perfil.ordem + 1) // 2 * (3.2 if perfil.ordem % 2 else -3.2)
        elif perfil.vertical:
            x0 += afastar if perfil.lado == "esquerda" else -afastar
        else:
            y0 += afastar if perfil.lado == "baixo" else -afastar
        return (x0, y0, x0, y0 + tamanho) if perfil.vertical else (x0, y0, x0 + tamanho, y0)

    def _perfis(self) -> None:
        """Os perfis das beiradas (os automáticos em cinza) e o puxador e a fechadura
        que a pessoa ainda não pôs no lugar."""
        pg = self.pagina
        for ferragem in self.r.ferragens_automaticas:
            self._ferragem(ferragem, CINZA)
        for perfil in self.r.perfis_automaticos:
            pg.linha(*self._linha_do_perfil(perfil, 1.0), 1.4, ALUMINIO)
        for perfil in self.r.perfis_colocados:
            if not perfil.grossura:  # o tubo da junção já foi desenhado (_tubo)
                x0, y0, x1, y1 = self._linha_do_perfil(perfil, 1.6 + 3.2 * perfil.ordem)
                pg.linha(x0, y0, x1, y1, 2.4, ARRASTADO)

    def _etiqueta(self, x: float, y: float, texto: str, cor: Cor, negrito: bool = True) -> None:
        """Etiqueta (A1, F1, a medida do transpasse) centrada no ponto."""
        tamanho = 6 if negrito else 5.5
        largura = largura_texto(texto, tamanho, negrito) + 3.5
        self.pagina.retangulo(x - largura / 2, y - 3.6, largura, 7.4, cor, (1, 1, 1), 0.5)
        self.pagina.texto(x, y - 2, texto, tamanho, negrito, cor, "centro")

    def _etiquetas_dos_perfis(self) -> None:
        """As da mesma beirada, uma embaixo da outra (ou uma ao lado da outra)."""
        for perfil in self.r.perfis_colocados:
            self._etiqueta(*self._meio_da_etiqueta(perfil), perfil.etiqueta, ARRASTADO)

    def _meio_da_etiqueta(self, perfil: PerfilColocado) -> tuple[float, float]:
        if perfil.grossura:  # no começo do tubo: o nome dele fica no meio
            x, y = self.ponto(perfil.x, perfil.y + perfil.grossura / 2)
            return x + 14, y
        x0, y0, x1, y1 = self._linha_do_perfil(perfil, 1.6 + 3.2 * perfil.ordem)
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        return (x, y - 9 * perfil.ordem) if perfil.vertical else (x + 15 * perfil.ordem, y)

    def _silicone(self) -> None:
        """Onde o perfil é preso só com silicone PU: um cordão laranja."""
        pg = self.pagina
        for cola in self.r.colagens:
            x, y = self.ponto(cola.x, cola.y)
            tamanho = cola.comprimento * self.k
            if cola.vertical:
                na_esquerda = cola.x <= self.largura_real / 2
                x += -1.2 if na_esquerda else 1.2
                pg.linha(x, y, x, y + tamanho, 1.8, COLA)
                xt, lado = (x - 11, "direita") if na_esquerda else (x + 11, "esquerda")
                pg.texto(xt, y + tamanho / 2 - 2, "PU", 6.5, True, COLA, lado)
            else:
                pg.linha(x, y - 1.2, x + tamanho, y - 1.2, 1.8, COLA)
                # no meio do primeiro vidro, longe do transpasse
                vidro = min(
                    (p.largura for p in self.r.paineis if p.modulo == cola.modulo),
                    default=cola.comprimento,
                )
                xt = x + min(tamanho, vidro * self.k) / 2
                pg.texto(xt, y + 6, "PU", 6.5, True, COLA, "centro")

    def _ferragens(self) -> None:
        """O que a pessoa colocou nos vidros (F1, F2...)."""
        for ferragem in self.r.ferragens_colocadas:
            self._ferragem(ferragem, FERRAGEM)

    def _ferragem(self, ferragem: FerragemColocada, cor: Cor) -> None:
        pg = self.pagina
        x, y = self.ponto(ferragem.x, ferragem.y)
        familia = familia_da_ferragem(ferragem.ferragem)
        largura, altura = {
            "puxador": (2.6, 15.0),
            "fechadura": (5.0, 7.5),
            "trinco": (5.0, 7.5),
        }.get(familia, (4.6, 4.6))
        dentro = cor if ferragem.etiqueta else (1.0, 1.0, 1.0)
        pg.retangulo(x - largura / 2, y - altura / 2, largura, altura, cor, dentro, 0.6)
        if not ferragem.etiqueta:
            return
        # a etiqueta fica para o lado de dentro do vidro
        meio = largura / 2 + 3.2 + largura_texto(ferragem.etiqueta, 6, True) / 2
        x += meio if ferragem.lado == "esquerda" else -meio
        self._etiqueta(x, y, ferragem.etiqueta, cor)

    def _livre(self, x: float, y: float) -> bool:
        """Cabe uma etiqueta de parafuso com o meio aqui? As A1 e F1 têm lugar certo."""
        for ferragem in self.r.ferragens_colocadas:
            xf, yf = self.ponto(ferragem.x, ferragem.y)
            xf += 6 if ferragem.lado == "esquerda" else -6  # a ferragem e a etiqueta dela
            if abs(x - xf) < 18 and abs(y - yf) < 12:
                return False
        meios = [self._meio_da_etiqueta(perfil) for perfil in self.r.perfis_colocados]
        return all(abs(x - xa) >= 13 or abs(y - ya) >= 8 for xa, ya in meios)

    # ---- partes -----------------------------------------------------------------
    def _paredes(self) -> None:
        pg, e = self.pagina, self.e
        x0, y0 = self.ponto(0, 0)
        x1, y1 = self.ponto(self.largura_real, e.altura)
        parede = 9
        cima = obter_substrato(e.fixacao_cima)
        pg.retangulo(x0 - parede, y0, parede, y1 - y0 + parede, None, CINZA_PAREDE)
        pg.retangulo(x1, y0, parede, y1 - y0 + parede, None, CINZA_PAREDE)
        cor_cima = (0.88, 0.88, 0.88) if cima.chave == "forro" else CINZA_PAREDE
        pg.retangulo(x0 - parede, y1, x1 - x0 + 2 * parede, parede, None, cor_cima)
        pg.texto((x0 + x1) / 2, y1 + 2.6, cima.nome_curto.upper(), 5, cor=CINZA, alinhar="centro")
        lateral = obter_substrato(e.fixacao_lateral).nome_curto.upper()
        pg.texto(x0 - 3, (y0 + y1) / 2, lateral, 5, cor=CINZA, alinhar="centro", angulo=90)
        pg.texto(x1 + 6, (y0 + y1) / 2, lateral, 5, cor=CINZA, alinhar="centro", angulo=90)
        # piso
        pg.linha(x0 - parede - 6, y0, x1 + parede + 6, y0, 1.0)
        x = x0 - parede - 4
        while x < x1 + parede + 4:
            pg.linha(x, y0, x - 4, y0 - 4, 0.3, CINZA)
            x += 6
        pg.retangulo(x0, y0, x1 - x0, y1 - y0, CINZA_LINHA, None, 0.4, (2, 2))
        # divisões dos módulos e travessa da bandeira
        altura_modulos = self.r.altura_modulos
        for m in self.r.modulos[1:]:
            xa, ya = self.ponto(m.x, 0)
            _, yb = self.ponto(m.x, altura_modulos)
            pg.linha(xa, ya, xa, yb, 0.4, CINZA, (3, 2))
        if e.bandeira:
            _, yb = self.ponto(0, altura_modulos)
            pg.linha(x0, yb, x1, yb, 1.4, (0.3, 0.3, 0.3))

    def _paineis(self) -> None:
        paineis = sorted(self.r.paineis, key=lambda p: (p.frente, p.papel == "bandeira"))
        for painel in paineis:
            self._vidro(painel)
        for encontro in self._transpasses():
            self._transpasse(encontro)
        for painel in paineis:
            self._rotulo(painel)

    def _transpasses(self) -> list[Encontro]:
        encontros = [e for m in self.r.modulos for e in self.r.encontros_da_peca(m.indice)]
        return [encontro for encontro in encontros if encontro.transpasse]

    def _transpasse(self, encontro: Encontro) -> None:
        """A faixa em que um vidro passa por cima do outro."""
        pg = self.pagina
        x0, y0 = self.ponto(encontro.inicio, encontro.y)
        x1, y1 = self.ponto(encontro.fim, encontro.y + encontro.altura)
        pg.retangulo(x0, y0, x1 - x0, y1 - y0, None, AZUL_TRANSPASSE)
        # a beirada do vidro da frente é cheia e a do de trás, tracejada
        vidros = self.r.vidros_da_peca(encontro.modulo)
        frente_na_direita = self.r.paineis[vidros[encontro.numero]].frente
        for x, da_direita in ((x0, True), (x1, False)):
            tracejado = None if da_direita == frente_na_direita else (2.5, 1.5)
            pg.linha(x, y0, x, y1, 0.8, AZUL_LINHA, tracejado)

    def _medidas_do_transpasse(self) -> None:
        for encontro in self._transpasses():
            x, y = self.ponto(encontro.x, encontro.y + encontro.altura * 0.8)
            if encontro.altura * self.k < 24:
                continue
            texto = f"transpasse {encontro.transpasse}"
            folha = min(p.largura for p in self.r.paineis_do_modulo(encontro.modulo)) * self.k
            if largura_texto(texto, 5.5) > folha - 12:
                texto = str(encontro.transpasse)
            self._etiqueta(x, y, texto, AZUL_LINHA, negrito=False)

    def _vidro(self, painel: Painel) -> None:
        pg = self.pagina
        x, y = self.ponto(painel.x, painel.y)
        largura, altura = painel.largura * self.k, painel.altura * self.k
        cor = AZUL_FRENTE if painel.frente or painel.papel == "porta" else AZUL_VIDRO
        pg.retangulo(x, y, largura, altura, AZUL_LINHA, cor, 0.8)
        if largura > 30 and altura > 30:  # reflexo do vidro
            for d in (0, 5):
                pg.linha(x + largura - 16 - d, y + altura - 5, x + largura - 5, y + altura - 16 - d,
                         0.4, (1, 1, 1))  # fmt: skip
        if painel.papel == "movel" and painel.seta:
            comprimento = min(largura * 0.45, 42)
            ym = y + altura * 0.3
            xm = x + largura / 2
            if painel.seta == "esquerda":
                pg.seta(xm + comprimento / 2, ym, xm - comprimento / 2, ym, 0.9, AZUL_LINHA, 5)
            else:
                pg.seta(xm - comprimento / 2, ym, xm + comprimento / 2, ym, 0.9, AZUL_LINHA, 5)
        if painel.papel == "porta":
            pivo_esquerda = painel.pivo == "esquerda"
            xp = x if pivo_esquerda else x + largura
            xa = x + largura if pivo_esquerda else x
            pg.linha(xa, y, xp, y + altura / 2, 0.6, AZUL_LINHA, (4, 2))
            pg.linha(xa, y + altura, xp, y + altura / 2, 0.6, AZUL_LINHA, (4, 2))
            eixo = self.r.parametros.distancia_pivo * self.k
            xe = x + eixo if pivo_esquerda else x + largura - eixo
            for ye in (y, y + altura):
                pg.circulo(xe, ye, 2.2, AZUL_LINHA, (1, 1, 1), 0.8)
            pg.texto(xe, y + 4, "pivô", 5.5, cor=AZUL_LINHA, alinhar="centro")

    def _rotulo(self, painel: Painel) -> None:
        pg = self.pagina
        x, y = self.ponto(painel.x, painel.y)
        largura, altura = painel.largura * self.k, painel.altura * self.k
        medida = f"{painel.largura} × {painel.altura}"
        cx, cy = x + largura / 2, y + altura / 2
        if painel.papel == "bandeira" or altura < 40:
            texto = f"{painel.codigo}  {medida}"
            tamanho = 6.5 if largura_texto(texto, 6.5) < largura - 4 else 5
            pg.texto(cx, cy - tamanho / 3, texto, tamanho, True, AZUL_LINHA, "centro")
            return
        if largura_texto(medida, 6.5) < largura - 4:
            if altura > 100 and painel.papel != "porta":
                cy = y + altura * 0.65  # a 1 m do chão ficam o puxador e a fechadura
            pg.texto(cx, cy + 2, painel.codigo, 9, True, AZUL_LINHA, "centro")
            pg.texto(cx, cy - 7, medida, 6.5, cor=AZUL_LINHA, alinhar="centro")
        else:  # folha estreita no desenho: texto em pé
            pg.texto(cx - 1, cy, f"{painel.codigo}  {medida}", 6.5, True, AZUL_LINHA, "centro", 90)

    def _parafusos(self) -> None:
        pg = self.pagina
        for indice, fixacao in enumerate(self.r.fixacoes):
            pontos = [self._ponto_parafuso(fixacao, p) for p in fixacao.posicoes]
            for px, py in pontos:
                pg.circulo(px, py, 1.6, (1, 1, 1), VERMELHO, 0.3)
            self._etiqueta_parafuso(fixacao, pontos, self.etiquetas[indice])

    def _ponto_parafuso(self, fixacao: Fixacao, posicao: int) -> tuple[float, float]:
        if fixacao.vertical:
            return self.ponto(fixacao.x, fixacao.y + posicao)
        return self.ponto(fixacao.x + posicao, fixacao.y)

    def _etiqueta_parafuso(self, fixacao: Fixacao, pontos, etiqueta: str) -> None:
        pg = self.pagina
        if not pontos:
            return
        if fixacao.vertical:  # do lado de fora da parede, na altura do meio
            y = (pontos[0][1] + pontos[-1][1]) / 2
            if len(pontos) > 1 and len(pontos) % 2:
                y = (pontos[len(pontos) // 2][1] + pontos[len(pontos) // 2 - 1][1]) / 2
            if fixacao.x <= self.largura_real / 2:
                pg.texto(pontos[0][0] - 11, y - 2, etiqueta, 6.5, True, VERMELHO, "direita")
            else:
                pg.texto(pontos[0][0] + 11, y - 2, etiqueta, 6.5, True, VERMELHO)
            return
        x, y = pontos[0]
        y += 3 if fixacao.y <= 0 else -8.5  # em cima do piso ou embaixo do trilho
        if len(pontos) > 1:  # entre os dois primeiros, ou no primeiro espaço livre
            vagas = [(a[0] + b[0]) / 2 for a, b in zip(pontos, pontos[1:], strict=False)]
            x = next((vaga for vaga in vagas if self._livre(vaga, y + 2)), vagas[0])
        pg.texto(x, y, etiqueta, 6.5, True, VERMELHO, "centro")

    def _cotas(self) -> None:
        pg, e = self.pagina, self.e
        x0, y0 = self.ponto(0, 0)
        x1, y1 = self.ponto(e.largura, e.altura)
        modulos = self.r.modulos
        if len(modulos) > 1:
            for m in modulos:
                xa, _ = self.ponto(m.x, 0)
                xb, _ = self.ponto(m.x + m.largura, 0)
                _cota_horizontal(pg, xa, xb, y0 - 17, str(m.largura), y0)
        _cota_horizontal(pg, x0, x1, y0 - 33, f"{e.largura}", y0)
        _cota_vertical(pg, y0, y1, x0 - 30, f"{e.altura}", x0 - 9)
        if e.bandeira:
            _, ym = self.ponto(0, self.r.altura_modulos)
            xd = self.ponto(self.largura_real, 0)[0]
            _cota_vertical(pg, y0, ym, xd + 33, str(self.r.altura_modulos), xd + 9)
            _cota_vertical(pg, ym, y1, xd + 33, str(e.bandeira.altura), xd + 9)

    def _titulo_e_legenda(self) -> None:
        pg = self.pagina
        x0, y0, x1, y1 = self.caixa
        pg.texto(x0, y1 - 9, self.titulo, 9, True)
        pg.texto(
            x0 + largura_texto(self.titulo, 9, True) + 8,
            y1 - 9,
            f"escala {self.texto_escala} (A4)  ·  medidas em mm  ·  vidros: medida de corte",
            7,
            cor=CINZA,
        )
        self._legenda(x0, y0 + 4, x1)

    def _legenda(self, inicio: float, y: float, fim: float) -> None:
        """Só o que aparece neste desenho, em quantas linhas precisar."""
        pg, r = self.pagina, self.r
        itens: list[tuple[bool, str, float, Callable[[float, float], None]]] = [
            (
                bool(r.fixacoes),
                "parafuso (P1...: tabela ao lado)",
                6,
                lambda x, y: pg.circulo(x + 3, y, 1.6, (1, 1, 1), VERMELHO, 0.3),
            ),
            (
                bool(r.colagens),
                "silicone PU, sem parafuso",
                14,
                lambda x, y: pg.linha(x, y, x + 14, y, 1.8, COLA),
            ),
            (
                bool(r.ferragens_colocadas),
                "ferragem (F1...: tabela ao lado)",
                5,
                lambda x, y: pg.retangulo(x, y - 2.3, 4.6, 4.6, FERRAGEM, FERRAGEM, 0.6),
            ),
            (
                bool(r.ferragens_automaticas),
                "puxador ou fechadura no lugar de costume: confirme antes de furar",
                3,
                lambda x, y: pg.retangulo(x, y - 3.2, 2.6, 6.4, CINZA, (1, 1, 1), 0.6),
            ),
            (
                bool(r.perfis_colocados),
                "alumínio arrastado (A1...: lista)",
                14,
                lambda x, y: pg.linha(x, y, x + 14, y, 2.4, ARRASTADO),
            ),
            (
                any(p.papel == "movel" for p in r.paineis),
                "folha que corre",
                16,
                lambda x, y: pg.seta(x, y, x + 16, y, 0.9, AZUL_LINHA, 4),
            ),
            (
                any(p.papel == "porta" for p in r.paineis),
                "porta que abre (bico no lado do pivô)",
                14,
                lambda x, y: pg.linha(x, y - 2.3, x + 14, y + 2.3, 0.6, AZUL_LINHA, (3, 1.5)),
            ),
        ]
        linhas = [[]]
        x = inicio
        for aparece, texto, largura, desenhar in itens:
            if not aparece:
                continue
            tamanho = largura + 3 + largura_texto(texto, 6)
            if x > inicio and x + tamanho > fim:
                x = inicio
                linhas.append([])
            linhas[-1].append((x, texto, largura, desenhar))
            x += tamanho + 10
        for altura, linha in enumerate(reversed(linhas)):
            for x, texto, largura, desenhar in linha:
                desenhar(x, y + 9 * altura + 2.1)
                pg.texto(x + largura + 3, y + 9 * altura, texto, 6, cor=CINZA)


# ---------------------------------------------------------------------------
# A prancha inteira
# ---------------------------------------------------------------------------


class _Prancha:
    def __init__(self, resultado: ResultadoProjeto, empresa: Empresa | None, agora: datetime):
        self.rp = resultado
        self.projeto: Projeto = resultado.projeto
        self.empresa = empresa or Empresa()
        self.agora = agora
        self.documento = DocumentoPdf(
            titulo=f"Prancha – {self.projeto.nome}", autor=self.empresa.nome
        )
        self.largura, self.altura = A4_DEITADA
        self.topo = self.altura - MARGEM - ALTURA_CABECALHO - 8
        self.base = MARGEM + ALTURA_RODAPE + 6
        self.varias = len(resultado.validos) > 1
        # Para o cabeçalho: de que estrutura é cada página e a escala do desenho.
        self.paginas: list[tuple[int | None, str]] = []
        self._agora_em: tuple[int | None, str] = (None, "")
        self.r: ResultadoEstrutura | None = None
        self.etiquetas: dict[int, str] = {}

    @property
    def e(self):
        return self.r.estrutura

    def nova_pagina(self) -> Pagina:
        self.paginas.append(self._agora_em)
        return self.documento.nova_pagina()

    def _colunas(self) -> list[tuple[float, float]]:
        meio = (self.largura - 2 * MARGEM - 12 - 18) / 2
        return [(MARGEM + 6, meio), (MARGEM + 6 + meio + 18, meio)]

    def gerar(self) -> bytes:
        fluxo = None
        for indice, resultado in self.rp.validos:
            fluxo = self._estrutura(indice, resultado)
        self._agora_em = (None, "")
        if fluxo is None or self.varias:
            pagina = self.nova_pagina()
            fluxo = _Fluxo(self.nova_pagina, self._colunas(), pagina, self._colunas(),
                           self.topo, self.base)  # fmt: skip
            self._resumo_do_projeto(fluxo)
        if self.rp.planos_de_corte:
            self._plano_de_corte(fluxo)
        if self.varias:
            self._ferragens_do_projeto(fluxo)
        self._observacoes(fluxo)

        total = len(self.documento.paginas)
        for numero_pagina, pagina in enumerate(self.documento.paginas, start=1):
            self._moldura(pagina, numero_pagina, total)
        return self.documento.para_bytes()

    def _estrutura(self, indice: int, resultado: ResultadoEstrutura) -> _Fluxo:
        """Página do desenho e listas de uma estrutura, e a memória de cálculo dela."""
        self.r = resultado
        self.etiquetas = {i: f"P{i + 1}" for i in range(len(resultado.fixacoes))}
        self._agora_em = (indice, "")
        primeira = self.nova_pagina()
        divisa = 520.0
        caixa = (MARGEM + 6, self.base, divisa - 10, self.topo)
        titulo = f"{indice + 1}. {self.e.nome.upper()}" if self.varias else ""
        desenho = _Desenho(primeira, resultado, caixa, self.etiquetas, titulo)
        desenho.desenhar()
        self.paginas[-1] = (indice, desenho.texto_escala)
        primeira.linha(divisa, self.base, divisa, self.topo, 0.4, CINZA_LINHA)
        fluxo = _Fluxo(
            self.nova_pagina,
            self._colunas(),
            primeira,
            [(divisa + 10, self.largura - MARGEM - 6 - divisa - 10)],
            self.topo,
            self.base,
        )
        self._resumo(fluxo)
        self._vidros(fluxo)
        self._ferragens_no_vidro(fluxo)
        self._tabela_parafusos(fluxo)
        self._com_e_sem_parafuso(fluxo)
        self._avisos(fluxo)
        if fluxo.pagina is primeira:
            fluxo.quebrar_pagina()
        self._memoria(fluxo)
        self._perfis_e_ferragens(fluxo)
        self._parametros(fluxo)
        return fluxo

    # ---- moldura, cabeçalho e rodapé ----------------------------------------------
    def _moldura(self, pagina: Pagina, numero_pagina: int, total: int) -> None:
        l, a, m = self.largura, self.altura, MARGEM  # noqa: E741
        pagina.retangulo(m, m, l - 2 * m, a - 2 * m, PRETO, None, 1.0)
        topo_cabecalho = a - m - ALTURA_CABECALHO
        pagina.linha(m, topo_cabecalho, l - m, topo_cabecalho, 0.8)
        pagina.linha(m, m + ALTURA_RODAPE, l - m, m + ALTURA_RODAPE, 0.4)
        empresa = self.empresa
        pagina.texto(m + 8, a - m - 19, empresa.nome.upper(), 15, True, AZUL_LINHA)
        contato = "  ·  ".join(
            parte for parte in (empresa.telefone, empresa.cidade, empresa.instagram) if parte
        )
        pagina.texto(m + 8, a - m - 31, contato or "Vidros temperados", 7, cor=CINZA)
        pagina.texto(m + 8, a - m - 40, "Projeto de vidro temperado", 7, cor=CINZA)

        projeto = self.projeto
        indice, escala = self.paginas[numero_pagina - 1]
        x = 270
        pagina.linha(x - 10, topo_cabecalho, x - 10, a - m, 0.4)
        pagina.texto(x, a - m - 15, projeto.nome, 12, True)
        detalhes = [
            f"Cliente: {projeto.cliente}" if projeto.cliente else "",
            f"Local: {projeto.local}" if projeto.local else "",
        ]
        pagina.texto(x, a - m - 27, "   ".join(d for d in detalhes if d) or " ", 7.5)
        if indice is not None:
            e = projeto.estruturas[indice]
            cor_vidro = e.cor_vidro.lower() if e.cor_vidro else ""
            prefixo = f"{indice + 1}. {e.nome}: " if self.varias else ""
            linha = (
                f"{prefixo}vão {e.largura} × {e.altura} mm  ·  vidro temperado {e.espessura} mm "
                f"{cor_vidro}  ·  perfis {e.cor_perfis.lower()}"
            )
        else:
            quantas = len(projeto.estruturas)
            linha = f"{quantas} estrutura{'s' if quantas != 1 else ''}: " + ", ".join(
                e.nome for e in projeto.estruturas
            )
        largura_maxima = l - m - 150 - 10 - x - 6
        while largura_texto(linha, 7.5) > largura_maxima and len(linha) > 4:
            linha = linha[:-4] + "..."
        pagina.texto(x, a - m - 38, linha, 7.5)

        x = l - m - 150
        pagina.linha(x - 10, topo_cabecalho, x - 10, a - m, 0.4)
        pagina.texto(x, a - m - 15, f"PRANCHA {numero_pagina}/{total}", 11, True)
        pagina.texto(x, a - m - 27, f"Data: {self.agora:%d/%m/%Y}", 7.5)
        if escala:
            pagina.texto(x, a - m - 38, f"Escala do desenho: {escala}", 7.5)
        elif indice is not None:
            pagina.texto(x, a - m - 38, "Memória de cálculo e listas", 7.5)
        else:
            pagina.texto(x, a - m - 38, "Materiais do projeto", 7.5)
        pagina.paragrafo(m + 6, m + 10, AVISO_LEGAL, l - 2 * m - 170, 6, cor=CINZA)
        pagina.texto(
            l - m - 6,
            m + 6,
            f"Gerado em {self.agora:%d/%m/%Y %H:%M}",
            6,
            cor=CINZA,
            alinhar="direita",
        )

    def _resumo_do_projeto(self, fluxo: _Fluxo) -> None:
        fluxo.titulo("Estruturas do projeto")
        linhas = []
        for indice, estrutura in enumerate(self.projeto.estruturas):
            resultado = self.rp.resultados[indice]
            if resultado is None:
                situacao = self.rp.erros[indice] or "–"
                vidros = "–"
            else:
                situacao = TEXTO_SITUACAO[resultado.situacao] if resultado.paineis else "vazia"
                pecas = sum(p.quantidade for p in resultado.pecas)
                vidros = f"{pecas} ({numero(resultado.area_total_m2, 2)} m²)"
            linhas.append(
                [
                    str(indice + 1),
                    estrutura.nome,
                    f"{estrutura.largura} × {estrutura.altura}",
                    vidros,
                    situacao,
                ]
            )
        fluxo.tabela(
            [
                Coluna("", 14),
                Coluna("Estrutura", 110),
                Coluna("Vão (mm)", 56, "centro"),
                Coluna("Vidros", 60, "centro"),
                Coluna("Situação", 50, "centro"),
            ],
            linhas,
        )
        fluxo.espaco(10)

    # ---- primeira página ---------------------------------------------------------
    def _resumo(self, fluxo: _Fluxo) -> None:
        situacao = self.r.situacao
        cor = COR_SITUACAO[situacao]
        if not self.r.paineis:
            vazio = "Estrutura vazia" if self.varias else "Projeto vazio"
            fluxo.paragrafo(f"{vazio}: arraste portas, janelas ou vidros para o vão.", 9, True)
            fluxo.espaco(8)
            return
        pagina = fluxo.pagina
        altura = 34
        pagina.retangulo(fluxo.x, fluxo.y - altura, fluxo.largura, altura, cor, None, 1.2)
        pagina.retangulo(fluxo.x, fluxo.y - altura, 62, altura, None, cor)
        pagina.texto(
            fluxo.x + 31,
            fluxo.y - 20,
            TEXTO_SITUACAO[situacao],
            8.5 if situacao != NAO_PASSA else 7.5,
            True,
            (1, 1, 1),
            "centro",
        )
        pagina.texto(fluxo.x + 70, fluxo.y - 13, FRASE_SITUACAO[situacao], 7.5, True, cor)
        pecas = sum(p.quantidade for p in self.r.pecas)
        partes = [
            f"{pecas} vidros",
            f"{numero(self.r.area_total_m2, 2)} m²",
            f"{numero(self.r.peso_total_kg)} kg",
            f"{self.r.parafusos_total} parafusos",
        ]
        if self.r.colagens:
            partes.append(f"{numero(self.r.metros_de_pu)} m de PU")
        pagina.texto(fluxo.x + 70, fluxo.y - 25, "  ·  ".join(partes), 7.5)
        fluxo.espaco(altura + 6)
        ruins = [v for v in self.r.verificacoes if v.situacao != OK]
        for verificacao in sorted(ruins, key=lambda v: v.situacao != NAO_PASSA):
            fluxo.paragrafo(
                f"{verificacao.titulo}: {verificacao.resumo}",
                7,
                cor=COR_SITUACAO[verificacao.situacao],
                recuo=8,
                marcador="•",
            )
        fluxo.espaco(6)

    def _vidros(self, fluxo: _Fluxo) -> None:
        cor_vidro = f" {self.e.cor_vidro.lower()}" if self.e.cor_vidro else ""
        fluxo.titulo(f"Vidros – lista de corte (temperado {self.e.espessura} mm{cor_vidro})")
        if not self.r.pecas:
            fluxo.paragrafo("Nenhum vidro: arraste portas, janelas ou vidros fixos para o vão.")
            fluxo.espaco(6)
            return
        linhas = []
        for peca in self.r.pecas:
            furacao = peca.furacao
            etiquetas: dict[str, list[str]] = {}  # a posição está na tabela das ferragens
            for ferragem in self.r.ferragens_colocadas:
                if self.r.paineis[ferragem.painel].codigo == peca.codigo:
                    etiquetas.setdefault(ferragem.furo, []).append(ferragem.etiqueta)
            for furo, quais in etiquetas.items():
                furacao = furacao.replace(furo, "/".join(quais), 1)
            nome = peca.nome + (f" – {furacao}" if furacao else "")
            linhas.append(
                [
                    peca.codigo,
                    nome,
                    str(peca.quantidade),
                    f"{peca.largura} × {peca.altura}",
                    numero(peca.area_m2, 2),
                    numero(peca.peso_unitario_kg),
                ]
            )
        linhas.append(
            [
                "",
                f"Total: {numero(self.r.peso_total_kg)} kg de vidro",
                str(sum(p.quantidade for p in self.r.pecas)),
                "",
                numero(self.r.area_total_m2, 2),
                "",
            ]
        )
        fluxo.tabela(
            [
                Coluna("Cód.", 22),
                Coluna("Peça e furação", 110),
                Coluna("Qtd", 20, "centro"),
                Coluna("Larg. × alt. (mm)", 58, "centro"),
                Coluna("m²", 26, "direita"),
                Coluna("kg cada", 36, "direita"),
            ],
            linhas,
        )
        fluxo.espaco(10)

    def _ferragens_no_vidro(self, fluxo: _Fluxo) -> None:
        """Onde vai cada ferragem que a pessoa colocou: o vidro é furado na fábrica."""
        if not self.r.ferragens_colocadas:
            return
        fluxo.titulo("Ferragens no vidro (F1, F2...: marcadas no desenho)")
        fluxo.tabela(
            [
                Coluna("", 18),
                Coluna("Ferragem", 104),
                Coluna("Vidro", 28, "centro"),
                Coluna("Do canto do vidro ao meio dela", 126),
            ],
            [
                [f.etiqueta, f.nome, self.r.paineis[f.painel].codigo, f.lugar]
                for f in self.r.ferragens_colocadas
            ],
        )
        fluxo.espaco(10)

    def _com_e_sem_parafuso(self, fluxo: _Fluxo) -> None:
        """Cada lugar preso com parafusos, só com silicone PU e sem nada."""
        comparacoes = self.r.com_e_sem_parafuso
        if not comparacoes:
            return
        pressao = numero(self.r.parametros.pressao_kgf_m2, 0)
        quantas = sum(len(comparacao.opcoes) for comparacao in comparacoes)
        fluxo.garantir(54 + 12 * quantas)  # o título, a explicação e a tabela juntos
        fluxo.titulo("Com e sem parafuso")
        fluxo.paragrafo(
            f"Quanto cada jeito aguenta de vento e empurrão, já com a folga de segurança "
            f"(precisa de {pressao} kgf/m²). O escolhido vai com um asterisco (*).",
            6.5,
            cor=CINZA,
        )
        fluxo.espaco(3)
        nomes = {"parafuso": "Parafusos", "pu": "Silicone PU", "nada": "Nada"}
        linhas, cores = [], {}
        for comparacao in comparacoes:
            for opcao in comparacao.opcoes:
                escolhida = opcao.chave == comparacao.escolhida
                cores[(len(linhas), 3)] = COR_SITUACAO[opcao.situacao]
                linhas.append(
                    [
                        comparacao.titulo if opcao is comparacao.opcoes[0] else "",
                        f"{'* ' if escolhida else ''}{nomes[opcao.chave]}: {opcao.texto}",
                        "–" if opcao.aguenta is None else numero(opcao.aguenta, 0),
                        TEXTO_SITUACAO[opcao.situacao],
                    ]
                )
        fluxo.tabela(
            [
                Coluna("Onde", 66),
                Coluna("Preso com", 124),
                Coluna("kgf/m²", 32, "centro"),
                Coluna("Aguenta?", 54, "centro"),
            ],
            linhas,
            cores=cores,
        )
        fluxo.espaco(10)

    def _tabela_parafusos(self, fluxo: _Fluxo) -> None:
        fluxo.titulo("Parafusos e buchas (P1, P2...: marcados no desenho)")
        if not self.r.fixacoes:
            fluxo.paragrafo("Nenhum parafuso calculado.")
            fluxo.espaco(6)
            return
        linhas = []
        for indice, fixacao in enumerate(self.r.fixacoes):
            onde = fixacao.local
            if fixacao.modulo >= 0:
                onde += f" (mód. {fixacao.modulo + 1})"
            espacamento = centimetros(fixacao.espacamento) if fixacao.quantidade > 1 else "–"
            linhas.append(
                [
                    self.etiquetas[indice],
                    onde,
                    str(fixacao.quantidade),
                    espacamento,
                    fixacao.substrato.nome_curto,
                ]
            )
        linhas.append(["", "Total", str(self.r.parafusos_total), "", ""])
        fluxo.tabela(
            [
                Coluna("", 18),
                Coluna("Onde", 128),
                Coluna("Qtd", 22, "centro"),
                Coluna("A cada", 36, "centro"),
                Coluna("Em quê", 72),
            ],
            linhas,
        )
        fluxo.espaco(5)
        materiais = {}
        for fixacao in self.r.fixacoes:
            materiais.setdefault(fixacao.substrato.chave, fixacao.substrato)
        for substrato in materiais.values():
            fluxo.paragrafo(
                f"{substrato.nome_curto}: {substrato.fixador} (até "
                f"{numero(substrato.carga_kgf, 0)} kgf por parafuso)",
                6.5,
                cor=CINZA,
                recuo=8,
                marcador="•",
            )
        fluxo.espaco(8)

    def _avisos(self, fluxo: _Fluxo) -> None:
        if not self.r.avisos:
            return
        fluxo.titulo("Avisos")
        cores = {"erro": VERMELHO, "atencao": AMARELO, "info": CINZA}
        for aviso in self.r.avisos:
            fluxo.paragrafo(aviso.texto, 7, cor=cores.get(aviso.nivel, PRETO), recuo=8,
                            marcador="•")  # fmt: skip
        fluxo.espaco(8)

    # ---- páginas seguintes ----------------------------------------------------------
    def _memoria(self, fluxo: _Fluxo) -> None:
        fluxo.titulo("Memória de cálculo")
        fluxo.paragrafo(
            "Como se conta: cada folha pendurada fica em 2 roldanas; o peso de cada roldana "
            "vai para os dois parafusos vizinhos, nas piores posições das folhas (abertas, "
            "fechadas e no meio). O parafuso mais carregado, com o peso e o vento/empurrão "
            "juntos e vezes o fator de segurança, tem que caber na carga do parafuso naquela "
            "parede ou teto. Vidro temperado: 2,5 kg por m² a cada mm de espessura.",
            7,
            cor=CINZA,
        )
        fluxo.espaco(6)
        contas: dict[tuple[str, ...], str] = {}
        for verificacao in self.r.verificacoes:
            fluxo.etiqueta(verificacao.situacao, verificacao.titulo, verificacao.resumo)
            # A lateral direita costuma ser igual à esquerda: a conta não se repete.
            conta = tuple(li.replace("direita", "esquerda") for li in verificacao.linhas)
            igual = contas.setdefault(conta, verificacao.titulo) if conta else verificacao.titulo
            linhas = verificacao.linhas
            if igual != verificacao.titulo:
                linhas = (f"A mesma conta de “{igual}”.",)
            for linha in linhas:
                fluxo.paragrafo(linha, 7, recuo=52, marcador="–")
            fluxo.espaco(6)
        if not self.r.verificacoes:
            fluxo.paragrafo("Nada para verificar ainda.")
        fluxo.espaco(6)

    def _perfis_e_ferragens(self, fluxo: _Fluxo) -> None:
        if self.r.perfis:
            fluxo.titulo(f"Perfis de alumínio ({self.e.cor_perfis.lower()})")
            fluxo.tabela(
                [
                    Coluna("Perfil", 190),
                    Coluna("Qtd", 24, "centro"),
                    Coluna("Comprimento", 60, "direita"),
                ],  # fmt: skip
                [[p.descricao, str(p.quantidade), f"{p.comprimento} mm"] for p in self.r.perfis],
            )
            if any(p.manual for p in self.r.perfis):
                fluxo.espaco(3)
                fluxo.paragrafo(
                    "A1, A2...: alumínio arrastado para o desenho (marcado em roxo).",
                    6.5,
                    cor=CINZA,
                )
            fluxo.espaco(10)
        elif self.e.aluminio == "manual" and self.r.paineis:
            fluxo.titulo("Perfis de alumínio")
            fluxo.paragrafo(
                "Só os perfis arrastados para o desenho, e nenhum foi arrastado ainda.", 7
            )
            fluxo.espaco(10)
        if self.r.ferragens:
            fluxo.titulo("Ferragens")
            fluxo.tabela(
                [Coluna("Ferragem", 230), Coluna("Qtd", 44, "centro")],
                [[f.descricao, str(f.quantidade)] for f in self.r.ferragens],
            )
            fluxo.espaco(10)

    def _plano_de_corte(self, fluxo: _Fluxo) -> None:
        """Otimização do corte: quantas barras de cada perfil e como cortar cada uma."""
        planos = self.rp.planos_de_corte
        barra = planos[0].comprimento_barra
        todas = " (todas as estruturas juntas)" if self.varias else ""
        fluxo.titulo(f"Plano de corte – barras de {numero(barra / 1000, 2)} m{todas}")
        compra = ", ".join(
            f"{len(pl.barras)} × {_minuscula(pl.nome)}" for pl in planos if pl.barras
        )
        fluxo.paragrafo(f"Comprar: {compra}.", 7, negrito=True)
        fluxo.paragrafo(
            f"Os pedaços maiores primeiro, cada um na barra em que sobra menos. Cada corte "
            f"gasta {planos[0].serra} mm de serra. Medidas em mm.",
            6.5,
            cor=CINZA,
        )
        fluxo.espaco(4)
        linhas = []
        for plano in planos:
            for numero_barra, barra_plano in enumerate(plano.barras, start=1):
                linhas.append(
                    [
                        f"{plano.nome} – barra {numero_barra}",
                        " + ".join(str(c) for c in barra_plano.cortes),
                        f"{barra_plano.sobra}",
                    ]
                )
            for grande in plano.maiores_que_a_barra:
                linhas.append([plano.nome, f"{grande} (maior que a barra: emendar)", "–"])
        fluxo.tabela(
            [Coluna("Perfil e barra", 120), Coluna("Cortes", 124), Coluna("Sobra", 34, "direita")],
            linhas,
        )
        total = sum(len(pl.barras) for pl in planos)
        cortado = sum(pl.total_cortado_mm for pl in planos)
        aproveitamento = cortado / (total * barra) if total else 0
        fluxo.paragrafo(
            f"{total} barra{'s' if total != 1 else ''} no total · aproveitamento "
            f"{numero(aproveitamento * 100, 0)}%.",
            7,
            cor=CINZA,
        )
        for aviso in self.rp.avisos:
            fluxo.paragrafo(aviso.texto, 7, cor=AMARELO, recuo=8, marcador="•")
        fluxo.espaco(10)

    def _ferragens_do_projeto(self, fluxo: _Fluxo) -> None:
        """As ferragens de todas as estruturas somadas (para separar o material)."""
        somadas: dict[str, int] = {}
        for _, resultado in self.rp.validos:
            for ferragem in resultado.ferragens:
                somadas[ferragem.descricao] = somadas.get(ferragem.descricao, 0) + (
                    ferragem.quantidade
                )
        if not somadas:
            return
        fluxo.titulo("Ferragens do projeto (todas as estruturas)")
        fluxo.tabela(
            [Coluna("Ferragem", 230), Coluna("Qtd", 44, "centro")],
            [[descricao, str(quantidade)] for descricao, quantidade in somadas.items()],
        )
        fluxo.espaco(10)

    def _parametros(self, fluxo: _Fluxo) -> None:
        fluxo.titulo("Parâmetros usados")
        p = self.r.parametros
        if any(m.apoio == "pontas" for m in self.r.modulos):
            perfil = obter_perfil(self.e.perfil_trilho)
            fluxo.paragrafo(
                f"Trilho no vão livre: {perfil.nome} (I = {numero(perfil.inercia_cm4)} cm4, "
                f"W = {numero(perfil.modulo_cm3)} cm³).",
                7,
            )
            fluxo.espaco(3)
        celulas = []
        for chave, (rotulo, unidade) in ROTULOS_PARAMETROS.items():
            valor = numero(getattr(p, chave), 2)
            celulas.append([rotulo, f"{valor.rstrip('0').rstrip(',')} {unidade}"])
        if len(celulas) % 2:
            celulas.append(["", ""])
        metade = len(celulas) // 2  # duas colunas de parâmetros
        fluxo.tabela(
            [
                Coluna("Parâmetro", 146),
                Coluna("Valor", 44),
                Coluna("Parâmetro", 146),
                Coluna("Valor", 44),
            ],
            [a + b for a, b in zip(celulas[:metade], celulas[metade:], strict=True)],
            6.5,
        )
        fluxo.espaco(10)

    def _observacoes(self, fluxo: _Fluxo) -> None:
        if self.projeto.observacoes.strip():
            fluxo.titulo("Observações")
            for linha in self.projeto.observacoes.splitlines():
                fluxo.paragrafo(linha or " ", 7.5)
            fluxo.espaco(8)
        fluxo.titulo("Importante")
        fluxo.paragrafo(AVISO_LEGAL, 7)
        fluxo.paragrafo(
            "Confira as medidas do vão na obra (prumo, nível e esquadro) antes de pedir os "
            "vidros: vidro temperado não pode ser cortado nem furado depois de pronto.",
            7,
        )


def _minuscula(nome: str) -> str:
    """Nome no meio da frase: "Perfil U" vira "perfil U"; siglas ("LH superior") ficam."""
    if len(nome) > 1 and nome[1].isupper():
        return nome
    return nome[:1].lower() + nome[1:]


def gerar_prancha(
    resultado: ResultadoProjeto | ResultadoEstrutura,
    empresa: Empresa | None = None,
    agora: datetime | None = None,
) -> bytes:
    """O PDF da prancha (bytes), pronto para salvar ou enviar.

    Recebe o projeto calculado (``calcular_projeto``) ou uma estrutura só
    (``calcular_estrutura``). Dá ``ErroDeCalculo`` se alguma estrutura está com
    medida errada.
    """
    if isinstance(resultado, ResultadoEstrutura):
        estrutura = resultado.estrutura
        projeto = Projeto(nome=estrutura.nome, estruturas=[estrutura])
        resultado = ResultadoProjeto(projeto, [resultado], [""])
    resultado.conferir()
    return _Prancha(resultado, empresa, agora or datetime.now()).gerar()
