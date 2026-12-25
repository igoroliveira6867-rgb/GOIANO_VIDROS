"""Cálculo do projeto: medidas de corte, pesos, parafusos e verificações.

Coordenadas em milímetros, com o (0, 0) no canto de baixo à esquerda do vão.
Pesos em kg e forças em kgf (1 kgf = o peso de 1 kg).

Como os parafusos são contados (para cada trilho ou perfil):

1. pelo espaçamento máximo (padrão 40 cm em cima e 50 cm nas laterais), com o
   primeiro e o último parafuso perto das pontas;
2. pela força: o peso das folhas penduradas passa pelas roldanas para o trilho e
   do trilho para os parafusos. Cada roldana é dividida entre os dois parafusos
   vizinhos, nas piores posições das folhas (abertas, fechadas, no meio). O
   parafuso mais carregado, vezes o fator de segurança, tem que caber na carga
   do parafuso naquela parede/teto. Também entra o vento e o empurrão no vidro.
   Se não couber, põe mais parafusos (até 15 cm entre eles).

Trilho preso só nas pontas (bandeira em cima, sem laje para parafusar): o
trilho vira uma viga entre as paredes. Confere a flecha (quanto ele desce no
meio: até vão/500 e no máximo 4 mm), a tensão no alumínio e os parafusos das
pontas, que seguram todo o peso.

Bandeira com tubo 5 × 5 cm embaixo (junção "tubo"): o tubo vai de parede a
parede, apoiado nas paredes e em cima dos vidros fixos. Em cada trecho sem
vidro fixo embaixo (portas, janelas) ele é uma viga com o peso da bandeira, das
folhas penduradas no trilho preso nele e o dele: mesma conta de flecha e tensão.

Embaixo e nas laterais (``Estrutura.fixar_baixo`` e ``fixar_laterais``) os perfis
só seguram vento e empurrão, porque o peso fica no piso. A conta é feita dos três
jeitos (com parafusos, só com silicone e sem nada: ``ComparacaoFixacao``) e o
escolhido vira a verificação. Onde há peso pendurado (laterais da bandeira, pontas
do trilho e do tubo) sempre vão parafusos.

``calcular_projeto`` calcula todas as estruturas do projeto e, se o alumínio é
comprado em barra, faz um plano de corte só com os pedaços de todas elas.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from itertools import product

from motor.composicao import ComposicaoModelo
from motor.corte import PlanoDeCorte, otimizar_corte
from motor.erros import ErroDeCalculo
from motor.estrutura.lugares import (
    ENCOSTAR_MM,
    LUGAR_NO_FECHO,
    PERFIS_DE_BAIXO,
    PERFIS_DEITADOS,
    PERFIS_EM_PE,
    Medida,
    beiradas_da_peca,
    familia_da_ferragem,
    fechos,
    ferragem_no_fecho,
    fica_no_lugar,
    medida_do_perfil,
    onde_fica,
    ponto_da_ferragem,
)
from motor.estrutura.projeto import PERFIL_TUBO, Estrutura, FerragemManual, Modulo, Projeto
from motor.estrutura.tipos import (
    GRAVIDADE,
    MODULO_ELASTICIDADE_ALUMINIO,
    PERFIS_TRILHO,
    PESO_VIDRO_KG_M2_POR_MM,
    TUBO_BANDEIRA,
    Parametros,
    PerfilTrilho,
    Substrato,
    TipoModulo,
    obter_perfil,
    obter_substrato,
    valores_bandeira,
)
from motor.modelos import (
    CATALOGO,
    PERFIS_U,
    TrechoPerfil,
    descricao_do_perfil,
    largura_folha_correr,
    perfil_u_do_vidro,
)
from motor.precos import PERFIS, TabelaPrecos, nome_ferragem

OK = "ok"
ATENCAO = "atencao"
NAO_PASSA = "nao_passa"
_GRAVIDADE_SITUACAO = {OK: 0, ATENCAO: 1, NAO_PASSA: 2}

PISO = Substrato("piso", "Piso", "bucha 6 + parafuso 4,2 × 40", 50)
VIDRO_BANDEIRA = Substrato(
    "vidro", "Vidro da bandeira", "parafuso passante com bucha de nylon (furo no vidro)", 100
)
TUBO = Substrato(
    "tubo", "Tubo 5 × 5 da bandeira", "parafuso autobrocante 4,2 × 16", 30, curto="Tubo 5 × 5"
)
TENSAO_VIDRO_TEMPERADO = 40  # N/mm², admissível para o vidro da bandeira como viga
ALTURA_MINIMA_BANDEIRA_COM_TUBO = 200

# Jeitos de prender o perfil de baixo e os das laterais.
NOMES_FIXAR = {
    "parafuso": "com parafusos",
    "pu": "só com silicone",
    "nada": "sem nada",
}
FERRAGEM_PU = "silicone_pu"

LARGURA_MAXIMA_VAO = 20_000
ALTURA_MAXIMA_VAO = 6_000


def numero(valor: float, casas: int = 1) -> str:
    """Número no jeito brasileiro: 1234.5 → "1.234,5"."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def centimetros(valor_mm: float) -> str:
    return f"{numero(valor_mm / 10, 1).removesuffix(',0')} cm"


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Painel:
    """Um vidro na elevação (desenho de frente)."""

    nome: str
    modulo: int  # índice do módulo; -1 = bandeira
    x: int
    y: int
    largura: int  # = medida de corte
    altura: int
    papel: str  # "fixo", "movel", "porta" ou "bandeira"
    espessura: int
    seta: str = ""  # para onde corre ou abre: "esquerda" ou "direita"
    pivo: str = ""  # lado do pivô (porta pivotante)
    furacao: str = ""
    frente: bool = False  # desenhar por cima (folha que corre na frente)
    codigo: str = ""

    @property
    def area_m2(self) -> float:
        return self.largura * self.altura / 1_000_000

    @property
    def peso_kg(self) -> float:
        return self.area_m2 * self.espessura * PESO_VIDRO_KG_M2_POR_MM


@dataclass(frozen=True)
class Peca:
    """Linha da lista de corte (vidros iguais juntos)."""

    codigo: str
    nome: str
    largura: int
    altura: int
    espessura: int
    quantidade: int
    furacao: str = ""

    @property
    def area_m2(self) -> float:
        return self.largura * self.altura / 1_000_000 * self.quantidade

    @property
    def peso_unitario_kg(self) -> float:
        return self.largura * self.altura / 1_000_000 * self.espessura * PESO_VIDRO_KG_M2_POR_MM


@dataclass(frozen=True)
class ItemLista:
    """Perfil (com comprimento) ou ferragem."""

    descricao: str
    quantidade: int
    comprimento: int = 0  # mm (perfis)
    perfil: str = ""  # chave do perfil (preço e plano de corte)
    ferragem: str = ""  # chave da ferragem (preço)
    vias: int = 1  # trilho Light Holder: uma via por folha (o preço é por via)
    manual: bool = False  # arrastado para o desenho

    @property
    def total_mm(self) -> int:
        """Comprimento × quantidade × vias (o que se paga no kit)."""
        return self.comprimento * self.quantidade * self.vias


@dataclass(frozen=True)
class PerfilColocado:
    """Perfil numa beirada: onde fica no desenho.

    Os arrastados têm etiqueta (A1, A2...); os que o aplicativo põe, não.
    """

    etiqueta: str
    perfil: str
    descricao: str
    modulo: int  # -1 = bandeira
    lado: str
    x: int
    y: int
    comprimento: int  # medida de corte de cada pedaço (com o ajuste)
    tamanho: int  # tamanho da beirada no desenho
    vertical: bool
    posicao: int = 0  # índice em ``Modulo.perfis`` (ou ``Bandeira.perfis``)
    encontro: int = 0  # lado "entre": 1 = entre o 1º e o 2º vidro da peça
    ordem: int = 0  # quantos arrastados já estão nesta beirada (desenhar lado a lado)
    grossura: int = 0  # mm, quando ocupa lugar no vão (o tubo da junção); 0 = só uma linha
    quantidade: int = 1  # pedaços (o leito do Light Holder: um por folha)
    vias: int = 1  # do trilho do Light Holder: uma por folha

    @property
    def medida(self) -> str:
        """ "3000 mm" ou "4 × 787 mm"."""
        return Medida(self.quantidade, self.comprimento).texto


@dataclass(frozen=True)
class FerragemColocada:
    """Ferragem num vidro: a que a pessoa colocou (F1, F2...) ou uma automática.

    As automáticas não têm etiqueta e ficam num lugar sugerido (o de costume).
    """

    etiqueta: str
    ferragem: str
    nome: str
    modulo: int  # -1 = bandeira
    vidro: int  # qual vidro da peça, da esquerda para a direita (1, 2...)
    painel: int  # índice em ``ResultadoEstrutura.paineis``
    x: int  # o meio dela, no vão
    y: int
    lado: str  # a beirada do vidro de onde sai a distância
    distancia: int
    base: str  # "baixo" ou "cima": de onde sai a altura
    altura: int
    posicao: int = -1  # índice em ``Modulo.ferragens`` (ou da bandeira); -1 = automática

    @property
    def lugar(self) -> str:
        """Onde fica no vidro: "60 mm da esquerda e 1000 mm de baixo"."""
        return FerragemManual(
            self.ferragem, self.vidro, self.lado, self.distancia, self.base, self.altura
        ).lugar

    @property
    def furo(self) -> str:
        """O que vai na furação do vidro: "puxador a 60 mm da esquerda e..."."""
        ligacao = "a " if self.lugar[:1].isdigit() else ""
        return f"{self.nome[:1].lower()}{self.nome[1:]} {ligacao}{self.lugar}"


@dataclass(frozen=True)
class Encontro:
    """Onde dois vidros vizinhos da mesma peça se encontram."""

    numero: int  # 1 = entre o 1º e o 2º vidro da peça
    modulo: int  # -1 = bandeira
    inicio: int  # x onde começa o vidro da direita
    fim: int  # x onde termina o da esquerda
    y: int
    altura: int  # a parte em que os dois vidros estão lado a lado

    @property
    def transpasse(self) -> int:
        """Quanto um vidro passa por cima do outro (0 = só encostam)."""
        return max(0, self.fim - self.inicio)

    @property
    def x(self) -> int:
        return (self.inicio + self.fim) // 2


@dataclass(frozen=True)
class Colagem:
    """Um pedaço de perfil preso só com silicone."""

    local: str
    modulo: int
    x: int
    y: int
    comprimento: int
    vertical: bool


@dataclass(frozen=True)
class OpcaoFixacao:
    """Um jeito de prender um perfil e se ele aguenta."""

    chave: str  # "parafuso", "pu" ou "nada"
    situacao: str
    texto: str
    aguenta: float | None = None  # kgf/m² de vento/empurrão, já com o fator de segurança


@dataclass(frozen=True)
class ComparacaoFixacao:
    """O mesmo lugar preso com parafusos, só com silicone e sem nada."""

    onde: str  # "baixo", "laterais" ou "bandeira"
    titulo: str
    escolhida: str
    opcoes: tuple[OpcaoFixacao, ...]
    modulo: int = -1

    def opcao(self, chave: str) -> OpcaoFixacao:
        return next(opcao for opcao in self.opcoes if opcao.chave == chave)


@dataclass(frozen=True)
class Fixacao:
    """Um grupo de parafusos ao longo de um trilho ou perfil."""

    local: str
    modulo: int  # -1 = vão inteiro / bandeira
    substrato: Substrato
    quantidade: int
    espacamento: int  # mm entre parafusos
    borda: int  # mm do primeiro parafuso até a ponta
    x: int  # início do trilho/perfil no desenho
    y: int
    comprimento: int
    vertical: bool
    posicoes: tuple[int, ...]  # mm a partir do início
    motivo: str = ""


@dataclass(frozen=True)
class Verificacao:
    titulo: str
    situacao: str  # OK, ATENCAO ou NAO_PASSA
    resumo: str
    linhas: tuple[str, ...] = ()
    modulo: int = -1  # -1 = bandeira / vão inteiro


@dataclass(frozen=True)
class Aviso:
    nivel: str  # "erro", "atencao" ou "info"
    texto: str


@dataclass(frozen=True)
class ModuloCalculado:
    indice: int
    tipo: TipoModulo
    x: int
    largura: int
    altura: int
    folhas: int
    peso_em_cima: bool
    apoio: str  # "teto", "pontas" ou "" (sem trilho)


@dataclass
class ResultadoEstrutura:
    estrutura: Estrutura
    parametros: Parametros
    altura_modulos: int
    larguras: list[int] = field(default_factory=list)  # de cada peça do vão
    modulos: list[ModuloCalculado] = field(default_factory=list)
    paineis: list[Painel] = field(default_factory=list)
    pecas: list[Peca] = field(default_factory=list)
    perfis: list[ItemLista] = field(default_factory=list)
    ferragens: list[ItemLista] = field(default_factory=list)
    fixacoes: list[Fixacao] = field(default_factory=list)
    verificacoes: list[Verificacao] = field(default_factory=list)
    avisos: list[Aviso] = field(default_factory=list)
    perfis_colocados: list[PerfilColocado] = field(default_factory=list)  # arrastados
    perfis_automaticos: list[PerfilColocado] = field(default_factory=list)  # nas beiradas
    conectores: list[tuple[int, int]] = field(default_factory=list)  # ferragens da bandeira
    ferragens_colocadas: list[FerragemColocada] = field(default_factory=list)  # pela pessoa
    ferragens_automaticas: list[FerragemColocada] = field(default_factory=list)  # no desenho
    automaticas_da_peca: dict[int, dict[str, int]] = field(default_factory=dict)
    colagens: list[Colagem] = field(default_factory=list)  # silicone
    comparacoes: list[ComparacaoFixacao] = field(default_factory=list)

    @property
    def area_total_m2(self) -> float:
        return sum(painel.area_m2 for painel in self.paineis)

    @property
    def peso_total_kg(self) -> float:
        return sum(painel.peso_kg for painel in self.paineis)

    @property
    def parafusos_total(self) -> int:
        return sum(fixacao.quantidade for fixacao in self.fixacoes)

    @property
    def situacao(self) -> str:
        """A pior situação entre as verificações e os avisos de erro."""
        pior = max((_GRAVIDADE_SITUACAO[v.situacao] for v in self.verificacoes), default=0)
        if any(aviso.nivel == "erro" for aviso in self.avisos):
            pior = max(pior, _GRAVIDADE_SITUACAO[NAO_PASSA])
        return next(chave for chave, valor in _GRAVIDADE_SITUACAO.items() if valor == pior)

    @property
    def metros_de_pu(self) -> float:
        return sum(colagem.comprimento for colagem in self.colagens) / 1000

    @property
    def com_e_sem_parafuso(self) -> list[ComparacaoFixacao]:
        """Embaixo, laterais e bandeira: a pior conta de cada lugar em cada jeito."""
        juntas = []
        for onde, titulo in (
            ("baixo", "Embaixo"),
            ("laterais", "Laterais"),
            ("bandeira", "Laterais da bandeira"),
        ):
            daqui = [c for c in self.comparacoes if c.onde == onde]
            if daqui:
                opcoes = tuple(
                    max(
                        (c.opcao(chave) for c in daqui),
                        key=lambda o: (_GRAVIDADE_SITUACAO[o.situacao], -(o.aguenta or 0)),
                    )
                    for chave in NOMES_FIXAR
                )
                juntas.append(ComparacaoFixacao(onde, titulo, daqui[0].escolhida, opcoes))
        return juntas

    def retangulo(self, indice: int) -> tuple[int, int, int, int]:
        """x, y, largura e altura de uma peça no vão (-1 = bandeira, sem o tubo)."""
        e = self.estrutura
        if indice >= 0:
            return sum(self.larguras[:indice]), 0, self.larguras[indice], self.altura_modulos
        com_tubo = e.bandeira is not None and e.bandeira.juncao_usada == "tubo"
        base = self.altura_modulos + (TUBO_BANDEIRA.altura_mm if com_tubo else 0)
        return 0, base, e.largura, e.altura - base

    def paineis_do_modulo(self, indice: int) -> list[Painel]:
        return [painel for painel in self.paineis if painel.modulo == indice]

    def vidros_da_peca(self, indice: int) -> list[int]:
        """Índices dos vidros de uma peça (-1 = bandeira), da esquerda para a direita."""
        daqui = [i for i, painel in enumerate(self.paineis) if painel.modulo == indice]
        return sorted(daqui, key=lambda i: self.paineis[i].x)

    def encontros_da_peca(self, indice: int) -> list[Encontro]:
        """Onde os vidros da peça se encontram (com o transpasse de cada um)."""
        vidros = [self.paineis[i] for i in self.vidros_da_peca(indice)]
        encontros = []
        for numero_encontro, (a, b) in enumerate(zip(vidros, vidros[1:], strict=False), start=1):
            y = max(a.y, b.y)
            alto = min(a.y + a.altura, b.y + b.altura) - y
            encontros.append(Encontro(numero_encontro, indice, b.x, a.x + a.largura, y, alto))
        return encontros

    def verificacoes_do_modulo(self, indice: int) -> list[Verificacao]:
        return [v for v in self.verificacoes if v.modulo == indice]

    def fixacoes_do_modulo(self, indice: int) -> list[Fixacao]:
        return [f for f in self.fixacoes if f.modulo == indice]


# ---------------------------------------------------------------------------
# Folhas que correm (cargas no trilho)
# ---------------------------------------------------------------------------


Cargas = list[tuple[float, float]]  # o que pesa no trilho: (posição em mm, kgf)


@dataclass(frozen=True)
class FolhaMovel:
    largura: int
    peso_kg: float
    x_min: int  # posições possíveis da borda esquerda, dentro do módulo
    x_max: int
    x_fechada: int


def _posicoes(inicio: int, fim: int, passo: int = 20) -> list[int]:
    if fim <= inicio:
        return [inicio]
    quantidade = max(1, math.ceil((fim - inicio) / passo))
    return [round(inicio + (fim - inicio) * i / quantidade) for i in range(quantidade + 1)]


def _roldanas(x: float, folha: FolhaMovel, distancia: int) -> Cargas:
    d = min(distancia, folha.largura / 4)
    metade = folha.peso_kg / 2
    return [(x + d, metade), (x + folha.largura - d, metade)]


def grupos_de_carga(folhas: list[FolhaMovel], distancia_roldana: int) -> list[list[Cargas]]:
    """Posições das folhas a testar, separadas pelo que anda sozinho.

    Cada grupo é uma lista de posições possíveis. Até duas folhas, cada uma é um grupo:
    qualquer posição de uma combina com qualquer posição da outra. Muitas folhas (Light
    Holder) são um grupo só: fechadas, ou todas juntas em qualquer ponto.
    """
    if len(folhas) <= 2:
        passo = 20 if len(folhas) == 1 else 40
        return [
            [_roldanas(x, f, distancia_roldana) for x in _posicoes(f.x_min, f.x_max, passo)]
            for f in folhas
        ]
    posicoes = [[f.x_fechada for f in folhas]]
    inicio = min(f.x_min for f in folhas)
    fim = max(f.x_max for f in folhas)
    for x in _posicoes(inicio, fim, 25):
        posicoes.append([min(max(x, f.x_min), f.x_max) for f in folhas])
    return [
        [
            [
                carga
                for x, folha in zip(xs, folhas, strict=True)
                for carga in _roldanas(x, folha, distancia_roldana)
            ]
            for xs in posicoes
        ]
    ]


def combinar_grupos(grupos: list[list[Cargas]]) -> Iterator[Cargas]:
    """Todas as combinações: uma posição de cada grupo. Sem folha nenhuma, só o trilho."""
    for partes in product(*grupos):
        yield [carga for cargas in partes for carga in cargas]


def pior_soma(grupos: list[list[Cargas]], efeito: Callable[[Cargas], float]) -> float:
    """O maior efeito das folhas juntas, estejam onde estiverem.

    Só para o que se soma carga por carga (força numa ponta, flecha): aí o pior de todas as
    combinações é a soma do pior de cada grupo, sem precisar testar uma por uma. Duas folhas
    num vão grande dão dezenas de milhares de combinações, e a tela ficaria parada.
    """
    return sum(max(efeito(cargas) for cargas in grupo) for grupo in grupos)


# ---------------------------------------------------------------------------
# Contas de viga (trilho)
# ---------------------------------------------------------------------------


def distribuir_parafusos(
    comprimento: int, espacamento_maximo: int, borda: int, minimo: int = 2
) -> tuple[int, int, tuple[int, ...]]:
    """Quantidade, espaçamento e posições de parafusos ao longo de um perfil."""
    util = comprimento - 2 * borda
    if util <= 0:
        return 1, 0, (comprimento // 2,)
    quantidade = max(minimo, math.ceil(util / espacamento_maximo - 1e-9) + 1)
    passo = util / (quantidade - 1)
    posicoes = tuple(round(borda + i * passo) for i in range(quantidade))
    return quantidade, round(passo), posicoes


def _posicoes_com_quantidade(comprimento: int, quantidade: int, borda: int) -> tuple[int, ...]:
    util = comprimento - 2 * borda
    passo = util / (quantidade - 1)
    return tuple(round(borda + i * passo) for i in range(quantidade))


def _dividir_nos_parafusos(posicoes: tuple[int, ...], cargas: Cargas) -> dict[int, float]:
    """Cada carga dividida entre os dois parafusos vizinhos: {parafuso: kgf}."""
    reacoes: dict[int, float] = {}
    for x, carga in cargas:
        if x <= posicoes[0]:
            reacoes[0] = reacoes.get(0, 0.0) + carga
        elif x >= posicoes[-1]:
            ultimo = len(posicoes) - 1
            reacoes[ultimo] = reacoes.get(ultimo, 0.0) + carga
        else:
            k = bisect_right(posicoes, x) - 1
            a, b = posicoes[k], posicoes[k + 1]
            reacoes[k] = reacoes.get(k, 0.0) + carga * (b - x) / (b - a)
            reacoes[k + 1] = reacoes.get(k + 1, 0.0) + carga * (x - a) / (b - a)
    return reacoes


def reacoes_nos_parafusos(
    posicoes: tuple[int, ...], grupos: list[list[Cargas]], q: float, comprimento: int
) -> list[float]:
    """A maior força que cada parafuso recebe (kgf), com as folhas na pior posição para ele.

    Cada carga se divide entre os dois parafusos vizinhos. ``q`` é o peso próprio do trilho
    (kgf/mm), dividido pela faixa de cada parafuso.
    """
    reacoes = [0.0] * len(posicoes)
    for grupo in grupos:
        maiores: dict[int, float] = {}
        for cargas in grupo:
            for k, kgf in _dividir_nos_parafusos(posicoes, cargas).items():
                maiores[k] = max(maiores.get(k, 0.0), kgf)
        for k, kgf in maiores.items():
            reacoes[k] += kgf
    if q:
        for k, posicao in enumerate(posicoes):
            esquerda = posicao if k == 0 else (posicao - posicoes[k - 1]) / 2
            direita = (
                comprimento - posicao if k == len(posicoes) - 1 else (posicoes[k + 1] - posicao) / 2
            )
            reacoes[k] += q * (esquerda + direita)
    return reacoes


def flecha_viga_apoiada(vao: float, cargas: Cargas, q: float, ei: float) -> float:
    """Flecha no meio (mm) de uma viga apoiada nas pontas.

    ``cargas`` em kgf com a posição a partir da ponta esquerda; ``q`` em kgf/mm;
    ``ei`` em N·mm². Para uma carga só, a flecha máxima fica a menos de 3% desta.
    """
    if vao <= 0:
        return 0.0
    total = 0.0
    for x, carga in cargas:
        b = min(x, vao - x)
        if b <= 0:
            continue
        total += carga * GRAVIDADE * b * (3 * vao**2 - 4 * b**2) / (48 * ei)
    total += 5 * q * GRAVIDADE * vao**4 / (384 * ei)
    return total


def momento_maximo(vao: float, cargas: Cargas, q: float) -> float:
    """Momento fletor máximo (kgf·mm) de uma viga apoiada nas pontas."""
    if vao <= 0:
        return 0.0
    dentro = sorted((x, c) for x, c in cargas if 0 < x < vao)
    reacao = sum(c * (vao - x) / vao for x, c in dentro)
    maior = 0.0
    for x, _ in dentro:
        momento = reacao * x - sum(c * (x - xi) for xi, c in dentro if xi < x)
        maior = max(maior, momento)
    return maior + q * vao**2 / 8


# ---------------------------------------------------------------------------
# Larguras dos módulos
# ---------------------------------------------------------------------------


def _dividir(sobra: int, minimos: list[int]) -> list[int]:
    """Divide igualmente, mas sem deixar módulo abaixo do mínimo (quando cabe)."""
    n = len(minimos)
    if sobra < sum(minimos):
        cada, resto = divmod(max(sobra, 0), n)
        return [cada] * (n - 1) + [cada + resto]
    partes = [0] * n
    livres = list(range(n))
    restante = sobra
    while True:
        nivel = restante / len(livres)
        presos = [i for i in livres if minimos[i] > nivel]
        if not presos:
            break
        for i in presos:
            partes[i] = minimos[i]
            restante -= minimos[i]
            livres.remove(i)
    cada, resto = divmod(restante, len(livres))
    for i in livres:
        partes[i] = cada
    partes[livres[-1]] += resto
    return partes


def distribuir_larguras(largura_vao: int, modulos: list[Modulo]) -> tuple[list[int], str]:
    """Largura de cada módulo e um aviso (texto vazio se estiver tudo certo).

    Nunca dá erro: se não couber, os módulos automáticos ficam estreitos (até 0)
    e o aviso explica, para o desenho continuar aparecendo enquanto se monta.
    """
    if not modulos:
        return [], ""
    fixas = sum(m.largura for m in modulos if m.largura)
    automaticos = [i for i, m in enumerate(modulos) if not m.largura]
    larguras = [m.largura or 0 for m in modulos]
    sobra = largura_vao - fixas
    if automaticos:
        minimos = [modulos[i].tipo_modulo.largura_minima for i in automaticos]
        for i, largura in zip(automaticos, _dividir(sobra, minimos), strict=True):
            larguras[i] = largura
        precisa = fixas + sum(modulos[i].tipo_modulo.largura_minima for i in automaticos)
        if precisa > largura_vao:
            return larguras, (
                f"Não cabe: estes módulos precisam de pelo menos {precisa} mm e o vão tem "
                f"{largura_vao} mm. Aumente o vão, diminua alguma largura ou tire um módulo."
            )
        return larguras, ""
    if fixas != largura_vao:
        return larguras, (
            f"As larguras dos módulos somam {fixas} mm, mas o vão tem {largura_vao} mm. "
            "Ajuste as larguras ou deixe uma automática."
        )
    return larguras, ""


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------


@dataclass
class _Automatica:
    """Uma ferragem que o aplicativo põe numa peça."""

    ferragem: str
    modulo: int
    painel: int = -1  # índice do vidro, quando tem lugar no desenho
    x: int = 0
    y: int = 0
    lado: str = "esquerda"
    na_bandeira: bool = False  # conector entre o vidro fixo e a bandeira

    @property
    def tem_lugar(self) -> bool:
        return self.painel >= 0


@dataclass(frozen=True, eq=False)
class _PerfilAutomatico:
    """Um pedaço de perfil que o aplicativo põe e a beirada dele.

    ``lado`` vazio: não dá para saber onde vai (ex.: um perfil criado pela empresa).
    """

    item: ItemLista
    modulo: int
    lado: str = ""
    encontro: int = 0


class _Calculo:
    def __init__(
        self,
        estrutura: Estrutura,
        ajustes: dict[str, dict[str, int]] | None,
        composicoes: dict[str, ComposicaoModelo] | None = None,
        tabela: TabelaPrecos | None = None,
    ):
        self.e = estrutura
        self.ajustes = ajustes or {}
        self.composicoes = composicoes or {}
        self.tabela = tabela
        self.p = Parametros.com_ajustes(estrutura.parametros)
        self.perfil: PerfilTrilho = obter_perfil(estrutura.perfil_trilho)
        self.cima = obter_substrato(estrutura.fixacao_cima)
        self.lateral = obter_substrato(estrutura.fixacao_lateral)
        self.altura_bandeira = estrutura.bandeira.altura if estrutura.bandeira else 0
        self.juncao = estrutura.bandeira.juncao_usada if estrutura.bandeira else ""
        # O tubo da junção ocupa a parte de baixo da bandeira.
        self.altura_tubo = TUBO_BANDEIRA.altura_mm if self.juncao == "tubo" else 0
        self.r = ResultadoEstrutura(
            estrutura, self.p, altura_modulos=estrutura.altura - self.altura_bandeira
        )
        self.folhas_moveis: dict[int, list[FolhaMovel]] = {}
        self.perfis: list[_PerfilAutomatico] = []
        self.automaticas: list[_Automatica] = []
        self.fecha_no_perfil_u = False  # alguma porta fecha dentro de um perfil U

    # ---- entrada ------------------------------------------------------------
    def validar(self) -> None:
        e = self.e
        if not 300 <= e.largura <= LARGURA_MAXIMA_VAO:
            raise ErroDeCalculo(
                f"Largura do vão: use de 300 a {LARGURA_MAXIMA_VAO} mm (ex.: 2400)."
            )
        if not 300 <= e.altura <= ALTURA_MAXIMA_VAO:
            raise ErroDeCalculo(f"Altura do vão: use de 300 a {ALTURA_MAXIMA_VAO} mm (ex.: 2100).")
        if e.espessura <= 0:
            raise ErroDeCalculo("Escolha a espessura do vidro.")
        for indice, modulo in enumerate(e.modulos):
            if (modulo.largura or 0) > LARGURA_MAXIMA_VAO:
                raise ErroDeCalculo(
                    f"Peça {indice + 1}: a largura vai até {LARGURA_MAXIMA_VAO} mm."
                )
            if modulo.transpasse is not None and not 0 <= modulo.transpasse <= 500:
                raise ErroDeCalculo(f"Peça {indice + 1}: o transpasse vai de 0 a 500 mm.")
        if e.bandeira:
            if e.bandeira.altura < 150:
                raise ErroDeCalculo("A bandeira precisa de pelo menos 150 mm de altura.")
            if e.altura - e.bandeira.altura < 400:
                raise ErroDeCalculo(
                    "A bandeira está alta demais: sobram menos de 400 mm para as portas."
                )
            if self.juncao == "tubo" and e.bandeira.altura < ALTURA_MINIMA_BANDEIRA_COM_TUBO:
                raise ErroDeCalculo(
                    f"Com o tubo 5 × 5, a bandeira precisa de pelo menos "
                    f"{ALTURA_MINIMA_BANDEIRA_COM_TUBO} mm (o tubo ocupa "
                    f"{TUBO_BANDEIRA.altura_mm} mm dela)."
                )

    def ajustes_do(self, chave: str) -> dict[str, int]:
        return self.ajustes.get(chave, {})

    def ajustes_do_modulo(self, modulo: Modulo, chave: str) -> dict[str, int]:
        """Folgas da empresa para o modelo, com o transpasse escolhido na peça."""
        ajustes = dict(self.ajustes_do(chave))
        if modulo.transpasse is not None:
            ajustes["transpasse"] = modulo.transpasse
        return ajustes

    def composicao_do(self, chave: str) -> ComposicaoModelo:
        return self.composicoes.get(chave) or CATALOGO[chave].composicao

    def nome_perfil(self, chave: str, descricao: str = "") -> str:
        return nome_do_perfil(chave, self.tabela, descricao)

    def nome_ferragem(self, chave: str) -> str:
        return self.tabela.nome_ferragem(chave) if self.tabela else nome_ferragem(chave)

    # ---- módulos --------------------------------------------------------------
    def calcular(self) -> ResultadoEstrutura:
        self.validar()
        larguras, aviso = distribuir_larguras(self.e.largura, self.e.modulos)
        self.r.larguras = larguras
        if aviso:
            self.r.avisos.append(Aviso("erro", aviso))
        if not self.e.modulos:
            self.r.avisos.append(
                Aviso("info", "Arraste uma peça (porta, janela, vidro fixo) para dentro do vão.")
            )
        x = 0
        for indice, (modulo, largura) in enumerate(zip(self.e.modulos, larguras, strict=True)):
            if largura < modulo.tipo_modulo.largura_minima:
                self.r.avisos.append(
                    Aviso(
                        "erro",
                        f"Módulo {indice + 1} ({modulo.tipo_modulo.nome}): {largura} mm é "
                        f"estreito demais (mínimo {modulo.tipo_modulo.largura_minima} mm).",
                    )
                )
                x += largura
                continue
            self._modulo(indice, modulo, x, largura)
            x += largura
        if self.e.bandeira:
            self._bandeira()
        self._perfis_arrastados()
        self._ferragens_no_desenho()
        self._ferragens_arrastadas()
        self._agrupar_pecas()
        self._fixacoes()
        self._listas()
        self._conferir_vidros()
        return self.r

    def _registrar(self, indice: int, modulo: Modulo, x: int, largura: int, apoio: str) -> None:
        tipo = modulo.tipo_modulo
        peso_em_cima = (
            tipo.peso_em_cima if modulo.peso == "auto" else modulo.peso == "cima"
        ) and tipo.correr
        self.r.modulos.append(
            ModuloCalculado(
                indice,
                tipo,
                x,
                largura,
                self.r.altura_modulos,
                modulo.numero_de_folhas(),
                peso_em_cima,
                apoio,
            )
        )

    def _apoio(self, modulo: Modulo) -> str:
        if not modulo.tipo_modulo.correr:
            return ""
        if self.juncao == "tubo" and modulo.apoio in ("auto", "bandeira", "tubo"):
            return "tubo"  # o tubo fica entre a bandeira e o trilho
        if modulo.apoio == "bandeira" and not self.e.bandeira:
            return "teto"
        if modulo.apoio in ("teto", "pontas", "bandeira"):
            return modulo.apoio
        return "bandeira" if self.e.bandeira else "teto"

    def _painel(self, **dados) -> None:
        self.r.paineis.append(Painel(espessura=self.e.espessura, **dados))

    def _ferragem(self, indice: int, chave: str, quantidade: int, **lugar) -> None:
        """Ferragens que o aplicativo põe numa peça: não entram se a pessoa tirou esta
        ferragem da peça ou escolheu "só as que eu colocar"."""
        if self.e.modo_ferragens == "manual":
            return
        if chave in self.e.modulos[indice].sem_ferragens:
            return
        for _ in range(quantidade):
            self.automaticas.append(_Automatica(chave, indice, **lugar))

    def _perfil(
        self,
        descricao: str,
        comprimento: int,
        quantidade: int = 1,
        perfil: str = "",
        vias: int = 1,
        *,
        beirada: tuple[int, str] | tuple[int, str, int],
    ) -> None:
        """Um perfil automático. Fica de fora se a pessoa escolheu "só os que eu arrastar".

        ``beirada`` (peça, lado[, encontro]): se a pessoa puser o mesmo perfil lá, o dela
        fica no lugar deste (``_tirar_trocados``).
        """
        if self.e.aluminio == "manual" or comprimento <= 0 or quantidade <= 0:
            return
        perfil = perfil_u_do_vidro(perfil, self.e.espessura)
        descricao = descricao_do_perfil(descricao, perfil)
        item = ItemLista(descricao, 1, comprimento, perfil, vias=vias)
        self.perfis += [_PerfilAutomatico(item, *beirada) for _ in range(quantidade)]

    def _modulo(self, indice: int, modulo: Modulo, x: int, largura: int) -> None:
        tipo = modulo.tipo_modulo
        self._registrar(indice, modulo, x, largura, self._apoio(modulo))
        altura = self.r.altura_modulos
        if tipo.chave == "fixo":
            self._fixo(indice, modulo, x, largura, altura)
        elif tipo.chave == "light_holder":
            self._light_holder(indice, modulo, x, largura, altura)
        elif tipo.chave == "pivotante":
            self._pivotante(indice, modulo, x, largura, altura)
        else:
            self._correr_kit(indice, modulo, x, largura, altura)

    def _fixo(self, indice: int, modulo: Modulo, x: int, largura: int, altura: int) -> None:
        tipo = modulo.tipo_modulo
        p = tipo.valores_parametros(self.ajustes_do(tipo.catalogo))
        n = modulo.numero_de_folhas()
        folga, junta = p["folga"], p["junta"]
        cada = (largura - folga - (n - 1) * junta) // n
        alto = altura - folga
        for i in range(n):
            self._painel(
                nome="Vidro fixo",
                modulo=indice,
                x=x + folga // 2 + i * (cada + junta),
                y=folga // 2,
                largura=cada,
                altura=alto,
                papel="fixo",
            )
        self._perfil(
            "Perfil U de piso (vidro fixo)", largura, perfil="perfil_u", beirada=(indice, "baixo")
        )
        em_cima = {
            "": "Perfil U de cima (vidro fixo)",
            "tubo": "Perfil U de cima (vidro fixo, preso no tubo)",
            "perfil_u": "Perfil U de junção com a bandeira (vidro fixo)",
        }
        if self.juncao in em_cima:
            self._perfil(em_cima[self.juncao], largura, perfil="perfil_u", beirada=(indice, "cima"))
        # junção "ferragens": o vidro fixo prende na bandeira pelos conectores (_bandeira)
        for lado, na_parede in (
            ("esquerda", indice == 0),
            ("direita", indice == len(self.e.modulos) - 1),
        ):
            if na_parede:
                self._perfil(
                    "Perfil U na parede (vidro fixo)",
                    altura,
                    perfil="perfil_u",
                    beirada=(indice, lado),
                )

    def _correr_kit(self, indice: int, modulo: Modulo, x: int, largura: int, altura: int) -> None:
        tipo = modulo.tipo_modulo
        modelo = CATALOGO[tipo.catalogo]
        ajustes = self.ajustes_do_modulo(modulo, tipo.catalogo)
        composicao = modelo.compor(
            {"largura": largura, "altura": altura}, ajustes, self.composicao_do(tipo.catalogo)
        )
        p = modelo.parametros_com_ajustes(ajustes)
        moveis = 2 if tipo.folhas_padrao == 4 else 1
        t = p["transpasse"]
        folha = largura_folha_correr(largura, moveis, t)
        fixa = next(peca for peca in composicao.pecas if peca.nome == "Folha fixa")
        movel = next(peca for peca in composicao.pecas if peca.nome == "Folha móvel")
        y_fixa = (altura - fixa.altura_mm) // 2
        y_movel = (altura - movel.altura_mm) // 2
        peso_movel = folha * movel.altura_mm / 1e6 * self.e.espessura * PESO_VIDRO_KG_M2_POR_MM
        folhas: list[FolhaMovel] = []
        if moveis == 1:
            movel_na_direita = modulo.lado != "esquerda"
            x_fixa = 0 if movel_na_direita else largura - folha
            x_movel = largura - folha if movel_na_direita else 0
            self._painel(
                nome="Folha fixa", modulo=indice, x=x + x_fixa, y=y_fixa,
                largura=folha, altura=fixa.altura_mm, papel="fixo",
            )  # fmt: skip
            self._painel(
                nome="Folha móvel", modulo=indice, x=x + x_movel, y=y_movel,
                largura=folha, altura=movel.altura_mm, papel="movel",
                seta="esquerda" if movel_na_direita else "direita",
                furacao=movel.furacao, frente=True,
            )  # fmt: skip
            folhas.append(FolhaMovel(folha, peso_movel, 0, largura - folha, x_fechada=x_movel))
        else:
            posicoes = (0, folha - t, 2 * folha - t, largura - folha)
            for ordem, posicao in enumerate(posicoes):
                eh_movel = ordem in (1, 2)
                self._painel(
                    nome="Folha móvel" if eh_movel else "Folha fixa",
                    modulo=indice, x=x + posicao,
                    y=y_movel if eh_movel else y_fixa, largura=folha,
                    altura=(movel if eh_movel else fixa).altura_mm,
                    papel="movel" if eh_movel else "fixo",
                    seta=("esquerda" if ordem == 1 else "direita") if eh_movel else "",
                    furacao=movel.furacao if eh_movel else "", frente=eh_movel,
                )  # fmt: skip
            folhas.append(FolhaMovel(folha, peso_movel, 0, folha - t, x_fechada=folha - t))
            folhas.append(
                FolhaMovel(
                    folha, peso_movel, 2 * folha - t, largura - folha, x_fechada=2 * folha - t
                )
            )
        self.folhas_moveis[indice] = folhas
        self._composicao(indice, composicao, altura, modulo.lado if moveis == 1 else "")

    def _composicao(self, indice: int, composicao, altura: int = 0, fecha: str = "") -> None:
        """Perfis e ferragens que a composição do modelo deu.

        ``fecha``: a lateral em que a porta de 2 folhas encosta para fechar.
        """
        for trecho in composicao.perfis:
            descricao = trecho.descricao or self.nome_perfil(trecho.perfil)
            for lado, encontro in self._lugares_do_perfil(indice, trecho, altura, fecha):
                if fecha and lado == fecha and trecho.perfil == "perfil_u_10":
                    self.fecha_no_perfil_u = True
                self._perfil(
                    descricao,
                    trecho.comprimento_mm,
                    perfil=trecho.perfil,
                    beirada=(indice, lado, encontro),
                )
        for uso in composicao.ferragens:
            self._ferragem(indice, uso.ferragem, uso.quantidade)

    def _lugares_do_perfil(
        self, indice: int, trecho: TrechoPerfil, altura: int, fecha: str
    ) -> list[tuple[str, int]]:
        """A beirada (lado, encontro) de cada pedaço de um perfil da composição.

        Os perfis U da altura da peça ficam nas laterais: o de 10 mm onde a porta fecha,
        o outro na folha fixa; se são dois, um em cada lateral. Os da largura de um vidro,
        embaixo. A cadeirinha vai onde as folhas que correm fecham no meio; a mão amiga e o
        transpasse, nos outros encontros. Lado "" = não dá para saber.
        """
        n = trecho.quantidade
        vidros = [self.r.paineis[i] for i in self.r.vidros_da_peca(indice)]
        if trecho.perfil in PERFIS_U:
            if trecho.comprimento_mm == altura:
                if n == 2:
                    return [("esquerda", 0), ("direita", 0)]
                if n == 1 and fecha:
                    fixa = "direita" if fecha == "esquerda" else "esquerda"
                    return [(fecha if trecho.perfil == "perfil_u_10" else fixa, 0)]
            elif trecho.comprimento_mm in (self.r.larguras[indice], *(v.largura for v in vidros)):
                return [("baixo", 0)] * n
        elif trecho.perfil in PERFIS_DEITADOS:
            return [("baixo" if trecho.perfil in PERFIS_DE_BAIXO else "cima", 0)] * n
        elif trecho.perfil in PERFIS_EM_PE and len(vidros) > 1:
            no_meio, outros = [], []
            for numero_encontro, (a, b) in enumerate(zip(vidros, vidros[1:], strict=False), 1):
                fecham = a.papel == b.papel == "movel"
                (no_meio if fecham else outros).append(numero_encontro)
            ordem = no_meio + outros if trecho.perfil == "cadeirinha" else outros + no_meio
            return [("entre", ordem[i % len(ordem)]) for i in range(n)]
        return [("", 0)] * n

    def _light_holder(self, indice: int, modulo: Modulo, x: int, largura: int, altura: int):
        tipo = modulo.tipo_modulo
        p = tipo.valores_parametros(self.ajustes_do_modulo(modulo, tipo.chave))
        n = modulo.numero_de_folhas()
        t = p["transpasse"]
        folha = (largura + (n - 1) * t) // n
        alto = altura - p["desconto_altura"]
        y = (altura - alto) // 2
        peso = folha * alto / 1e6 * self.e.espessura * PESO_VIDRO_KG_M2_POR_MM
        folhas: list[FolhaMovel] = []
        for i in range(n):
            posicao = i * (folha - t)
            if modulo.abertura == "centro":
                seta = "esquerda" if i < n / 2 else "direita"
            else:
                seta = modulo.abertura
            self._painel(
                nome="Folha Light Holder", modulo=indice, x=x + posicao, y=y,
                largura=folha, altura=alto, papel="movel", seta=seta,
                furacao="sem furos (vidro preso no leito)", frente=i % 2 == 1,
            )  # fmt: skip
            folhas.append(FolhaMovel(folha, peso, 0, largura - folha, x_fechada=posicao))
        self.folhas_moveis[indice] = folhas
        self._perfil(
            f"Trilho superior Light Holder ({n} vias)",
            largura,
            perfil="lh_superior",
            vias=n,
            beirada=(indice, "cima"),
        )
        self._perfil(
            f"Trilho inferior Light Holder 7 mm ({n} vias)",
            largura,
            perfil="lh_inferior",
            vias=n,
            beirada=(indice, "baixo"),
        )
        self._perfil(
            "Leito Light Holder para vidro (embaixo de cada folha)",
            folha,
            n,
            perfil="lh_leito",
            beirada=(indice, "baixo"),
        )
        if modulo.abertura != "centro":  # fecha na parede do outro lado
            fecha = "direita" if modulo.abertura == "esquerda" else "esquerda"
            self._perfil(
                "Perfil U 10 mm onde a porta fecha",
                altura,
                perfil="perfil_u_10",
                beirada=(indice, fecha),
            )
            self.fecha_no_perfil_u = True
        self._ferragem(indice, "rodizio_lh", 2 * n)
        self._ferragem(indice, "guia_lh", 2 * n)
        self._ferragem(indice, "puxador", max(1, n // 2))
        self._ferragem(indice, "fechadura_correr", 1)

    def _pivotante(self, indice: int, modulo: Modulo, x: int, largura: int, altura: int) -> None:
        tipo = modulo.tipo_modulo
        modelo = CATALOGO[tipo.catalogo]
        composicao = modelo.compor(
            {"largura": largura, "altura": altura},
            self.ajustes_do(tipo.catalogo),
            self.composicao_do(tipo.catalogo),
        )
        peca = composicao.pecas[0]
        lado = "direita" if modulo.lado == "direita" else "esquerda"
        self._painel(
            nome="Porta pivotante", modulo=indice,
            x=x + (largura - peca.largura_mm) // 2, y=(altura - peca.altura_mm) // 2,
            largura=peca.largura_mm, altura=peca.altura_mm, papel="porta",
            pivo=lado, seta="direita" if lado == "esquerda" else "esquerda",
            furacao=peca.furacao,
        )  # fmt: skip
        self._composicao(indice, composicao)

    def _bandeira(self) -> None:
        bandeira = self.e.bandeira
        p = valores_bandeira(self.ajustes_do("bandeira"))
        folga, junta = p["folga"], p["junta"]
        base = self.r.altura_modulos + self.altura_tubo  # com tubo, o vidro fica em cima dele
        faixa = bandeira.altura - self.altura_tubo
        alto = faixa - folga
        y = base + folga // 2
        trechos: list[tuple[int, int]] = []
        if bandeira.divisoes <= 0 and self.r.modulos:
            ultimo = len(self.r.modulos) - 1
            for k, m in enumerate(self.r.modulos):
                esquerda = folga / 2 if k == 0 else junta / 2
                direita = folga / 2 if k == ultimo else junta / 2
                trechos.append(
                    (math.ceil(m.x + esquerda), math.floor(m.largura - esquerda - direita))
                )
        else:
            n = max(1, bandeira.divisoes)
            cada = (self.e.largura - folga - (n - 1) * junta) // n
            trechos = [(folga // 2 + i * (cada + junta), cada) for i in range(n)]
        presos = [m for m in self.r.modulos if m.apoio == "bandeira"]
        for inicio, largura in trechos:
            if largura <= 0:
                continue
            embaixo = any(
                min(inicio + largura, m.x + m.largura) - max(inicio, m.x) > 0 for m in presos
            )
            self._painel(
                nome="Bandeira", modulo=-1, x=inicio, y=y, largura=largura, altura=alto,
                papel="bandeira",
                furacao="furos na beirada de baixo para prender o trilho" if embaixo else "",
            )  # fmt: skip
        self._perfil(
            "Perfil U de cima (bandeira)", self.e.largura, perfil="perfil_u", beirada=(-1, "cima")
        )
        for lado in ("esquerda", "direita"):
            self._perfil(
                "Perfil U das laterais (bandeira)", faixa, perfil="perfil_u", beirada=(-1, lado)
            )
        if self.juncao == "tubo":
            if not bandeira.tubo_arrastado:  # o arrastado já entra na lista (A1...)
                self._perfil(
                    "Tubo 5 × 5 cm entre a bandeira e as peças de baixo",
                    self.e.largura,
                    perfil=PERFIL_TUBO,
                    beirada=(-1, "baixo"),
                )
            self._perfil(
                "Perfil U de baixo da bandeira (em cima do tubo)",
                self.e.largura,
                perfil="perfil_u",
                beirada=(-1, "baixo"),
            )
        elif self.juncao == "ferragens":
            self._conectores()

    def _conectores(self) -> None:
        """Ferragens que prendem cada vidro fixo de baixo na bandeira."""
        bandeira = self.e.bandeira
        fixos = {m.indice for m in self.r.modulos if m.tipo.chave == "fixo"}
        for indice_painel, painel in enumerate(self.r.paineis):
            if painel.modulo not in fixos:
                continue
            n = bandeira.ferragens_por_vidro or quantos_conectores(painel.largura)
            borda = min(100, painel.largura // 5)
            if n == 1:
                posicoes = [painel.largura // 2]
            else:
                passo = (painel.largura - 2 * borda) / (n - 1)
                posicoes = [round(borda + i * passo) for i in range(n)]
            for posicao in posicoes:
                self._ferragem(
                    painel.modulo,
                    bandeira.ferragem,
                    1,
                    painel=indice_painel,
                    x=painel.x + posicao,
                    y=self.r.altura_modulos,
                    na_bandeira=True,
                )

    # ---- colocados pela pessoa --------------------------------------------------------
    def _perfis_arrastados(self) -> None:
        """Perfis que a pessoa arrastou para as beiradas (ou entre os vidros) das peças."""
        donos = [(i, m.perfis) for i, m in enumerate(self.e.modulos)]
        if self.e.bandeira:
            donos.append((-1, self.e.bandeira.perfis))
        for indice, perfis in donos:
            beiradas = {(b.lado, b.encontro): b for b in beiradas_da_peca(self.r, indice)}
            na_beirada: dict[tuple[str, int], int] = {}
            for posicao, manual in enumerate(perfis):
                nome = self.nome_perfil(manual.perfil)
                onde = onde_fica(indice, manual.lado, manual.encontro)
                lugar = (manual.lado, manual.encontro)
                beirada = beiradas.get(lugar)
                if beirada is None:
                    self.r.avisos.append(
                        Aviso(
                            "atencao",
                            f"{nome} {onde}: esse encontro não existe mais. Mude o lugar do "
                            "perfil ou tire.",
                        )
                    )
                    continue
                medida = medida_do_perfil(self.r, manual.perfil, beirada, manual.ajuste_mm)
                if medida.comprimento <= 0:
                    continue
                y, grossura = beirada.y, 0
                if indice == -1 and lugar == ("baixo", 0) and manual.perfil == PERFIL_TUBO:
                    # O tubo da junção: fica embaixo do vidro da bandeira, do tamanho certo.
                    y, grossura = self.r.altura_modulos, TUBO_BANDEIRA.altura_mm
                    onde = "entre a bandeira e as peças de baixo"
                    ordem = 0
                else:
                    ordem = na_beirada.get(lugar, 0)
                    na_beirada[lugar] = ordem + 1
                self.r.perfis_colocados.append(
                    PerfilColocado(
                        f"A{len(self.r.perfis_colocados) + 1}",
                        manual.perfil,
                        f"{nome_com_vias(nome, medida.vias)} {onde}",
                        indice,
                        manual.lado,
                        beirada.x,
                        y,
                        medida.comprimento,
                        beirada.tamanho,
                        beirada.vertical,
                        posicao,
                        manual.encontro,
                        ordem,
                        grossura,
                        medida.quantidade,
                        medida.vias,
                    )  # fmt: skip
                )

    def _ferragens_no_desenho(self) -> None:
        """Dá um lugar no desenho para o puxador, a fechadura e o trinco automáticos."""
        for m in self.r.modulos:
            onde_fecha = fechos(self.r, m.indice)
            usados: dict[str, int] = {}
            for ferragem in self.automaticas:
                familia = familia_da_ferragem(ferragem.ferragem)
                if ferragem.modulo != m.indice or familia not in LUGAR_NO_FECHO or not onde_fecha:
                    continue
                vez = usados.get(familia, 0)
                usados[familia] = vez + 1
                quantos, qual = divmod(vez, len(onde_fecha))
                ferragem.painel, ferragem.lado = onde_fecha[qual]
                manual = ferragem_no_fecho(
                    self.r, ferragem.ferragem, ferragem.painel, ferragem.lado, quantos
                )
                ferragem.x, ferragem.y = ponto_da_ferragem(self.r.paineis[ferragem.painel], manual)

    def _ferragens_arrastadas(self) -> None:
        """Ferragens que a pessoa colocou: cada uma toma o lugar de uma automática parecida."""
        donos = [(i, m.ferragens) for i, m in enumerate(self.e.modulos)]
        if self.e.bandeira:
            donos.append((-1, self.e.bandeira.ferragens))
        for indice, ferragens in donos:
            vidros = self.r.vidros_da_peca(indice)
            if not vidros:
                continue  # a peça não coube no vão
            for posicao, manual in enumerate(ferragens):
                vidro = min(manual.vidro, len(vidros))
                indice_painel = vidros[vidro - 1]
                painel = self.r.paineis[indice_painel]
                x, y = ponto_da_ferragem(painel, manual)
                colocada = FerragemColocada(
                    f"F{len(self.r.ferragens_colocadas) + 1}",
                    manual.ferragem,
                    self.nome_ferragem(manual.ferragem),
                    indice,
                    vidro,
                    indice_painel,
                    x,
                    y,
                    manual.lado,
                    min(manual.distancia_mm, painel.largura),
                    manual.base,
                    min(manual.altura_mm, painel.altura),
                    posicao,
                )  # fmt: skip
                self._tomar_o_lugar(colocada)
                self.r.ferragens_colocadas.append(colocada)
                self._conferir_transpasse(colocada)
        self._furos_das_colocadas()
        self._conferir_conectores()

    def _conferir_conectores(self) -> None:
        """Conectores na junção com a bandeira, que continua com o perfil U: conta os dois."""
        if self.juncao != "perfil_u" or self.e.aluminio == "manual":
            return
        fixos = [m for m in self.r.modulos if m.tipo.chave == "fixo"]
        na_juncao = [
            c.etiqueta
            for c in self.r.ferragens_colocadas
            if familia_da_ferragem(c.ferragem) == "conector"
            and abs(c.y - self.r.altura_modulos) <= ENCOSTAR_MM
            and any(m.x <= c.x <= m.x + m.largura for m in fixos)
        ]
        if na_juncao:
            self.r.avisos.append(
                Aviso(
                    "info",
                    f"{', '.join(na_juncao)}: conector entre o vidro fixo e a bandeira, onde "
                    "também vai um perfil U (os dois entram na lista). Para prender só com "
                    "conectores, clique na bandeira e escolha “Ferragens” na junção com as "
                    "peças de baixo.",
                )
            )

    def _conferir_transpasse(self, colocada: FerragemColocada) -> None:
        """Puxador na faixa em que um vidro passa por cima do outro: a folha bate nele."""
        if familia_da_ferragem(colocada.ferragem) != "puxador":
            return
        for encontro in self.r.encontros_da_peca(colocada.modulo):
            if encontro.transpasse and encontro.inicio < colocada.x < encontro.fim:
                self.r.avisos.append(
                    Aviso(
                        "atencao",
                        f"{colocada.etiqueta} · {colocada.nome} está na faixa do transpasse, onde "
                        "um vidro passa na frente do outro: a folha pode bater nele. Confira o "
                        "lugar antes de furar.",
                    )
                )

    def _tomar_o_lugar(self, colocada: FerragemColocada) -> None:
        """A ferragem colocada substitui a automática igual (ou da mesma família) mais
        perto dela: arrastar o puxador para o lugar certo não conta dois puxadores."""
        candidatas = []
        for ordem, ferragem in enumerate(self.automaticas):
            if not fica_no_lugar(colocada.ferragem, ferragem.ferragem):
                continue
            if ferragem.na_bandeira:  # os conectores ficam entre o vidro fixo e a bandeira
                painel = self.r.paineis[ferragem.painel]
                perto = (
                    abs(colocada.y - ferragem.y) <= 200
                    and painel.x - 50 <= colocada.x <= painel.x + painel.largura + 50
                )
                if not perto:
                    continue
            elif ferragem.modulo != colocada.modulo:
                continue
            distancia = (
                math.hypot(ferragem.x - colocada.x, ferragem.y - colocada.y)
                if ferragem.tem_lugar
                else math.inf
            )
            candidatas.append((ferragem.ferragem != colocada.ferragem, distancia, ordem))
        if candidatas:
            del self.automaticas[min(candidatas)[2]]

    def _furos_das_colocadas(self) -> None:
        """Anota no vidro onde vai cada ferragem colocada: o temperado não se fura depois."""
        por_painel: dict[int, list[str]] = {}
        for colocada in self.r.ferragens_colocadas:
            por_painel.setdefault(colocada.painel, []).append(colocada.furo)
        for indice, textos in por_painel.items():
            painel = self.r.paineis[indice]
            partes = [painel.furacao.replace("sem furos (vidro preso no leito)", "vidro no leito")]
            furacao = "; ".join(filter(None, [*partes, *textos]))
            self.r.paineis[indice] = replace(painel, furacao=furacao)

    # ---- listas ---------------------------------------------------------------
    def _agrupar_pecas(self) -> None:
        grupos: dict[tuple, list[int]] = {}
        for i, painel in enumerate(self.r.paineis):
            chave = (painel.nome, painel.largura, painel.altura, painel.espessura, painel.furacao)
            grupos.setdefault(chave, []).append(i)
        for numero_peca, (chave, indices) in enumerate(grupos.items(), start=1):
            codigo = f"V{numero_peca}"
            nome, largura, altura, espessura, furacao = chave
            self.r.pecas.append(
                Peca(codigo, nome, largura, altura, espessura, len(indices), furacao)
            )
            for i in indices:
                self.r.paineis[i] = replace(self.r.paineis[i], codigo=codigo)

    def _listas(self) -> None:
        self._lista_de_perfis()
        self._lista_de_ferragens()

    def _lista_de_perfis(self) -> None:
        """Os automáticos (menos os que a pessoa trocou por um arrastado) e os arrastados."""
        automaticos = list(self.perfis)
        for colocado in self.r.perfis_colocados:
            self._tirar_trocados(automaticos, colocado)
        juntos: dict[tuple[str, int, str, int, bool], int] = {}

        def juntar(item: ItemLista) -> None:
            chave = (item.descricao, item.comprimento, item.perfil, item.vias, item.manual)
            juntos[chave] = juntos.get(chave, 0) + item.quantidade

        for automatico in automaticos:
            self._desenhar_perfil_u(automatico)
            juntar(automatico.item)
        for colocado in self.r.perfis_colocados:
            juntar(
                ItemLista(
                    f"{colocado.etiqueta} · {colocado.descricao}",
                    colocado.quantidade,
                    colocado.comprimento,
                    colocado.perfil,
                    vias=colocado.vias,
                    manual=True,
                )
            )
        self.r.perfis = [
            ItemLista(d, q, c, p, vias=v, manual=m) for (d, c, p, v, m), q in juntos.items()
        ]

    def _tirar_trocados(
        self, automaticos: list[_PerfilAutomatico], colocado: PerfilColocado
    ) -> None:
        """Tira os automáticos que deram lugar a um perfil que a pessoa colocou.

        São os do mesmo tipo na mesma beirada. Ele cobre a beirada toda: se ali vão vários
        pedaços um ao lado do outro (a base de cada folha fixa), saem todos os que cabem.
        Se nenhum vai ali, sai um dos que não têm lugar certo: colocar é dizer onde vai.
        """
        familia = _familia_do_perfil(colocado.perfil)
        iguais = [
            a
            for a in automaticos
            if a.modulo == colocado.modulo and _familia_do_perfil(a.item.perfil) == familia
        ]
        iguais.sort(key=lambda a: a.item.perfil != colocado.perfil)
        lugar = (colocado.lado, colocado.encontro)
        sobra = colocado.tamanho
        trocados = [a for a in iguais if (a.lado, a.encontro) == lugar]
        for n, automatico in enumerate(trocados or [a for a in iguais if not a.lado][:1]):
            sobra -= automatico.item.comprimento
            if n >= colocado.quantidade and sobra < 0:
                break
            automaticos.remove(automatico)

    def _desenhar_perfil_u(self, automatico: _PerfilAutomatico) -> None:
        """Os perfis U que ocupam uma beirada inteira aparecem no desenho."""
        item = automatico.item
        if item.perfil not in PERFIS_U or not automatico.lado:
            return
        beiradas = beiradas_da_peca(self.r, automatico.modulo)
        onde = next(b for b in beiradas if b.lado == automatico.lado)
        if item.comprimento != onde.tamanho:
            return
        self.r.perfis_automaticos.append(
            PerfilColocado(
                "",
                item.perfil,
                item.descricao,
                onde.modulo,
                onde.lado,
                onde.x,
                onde.y,
                item.comprimento,
                onde.tamanho,
                onde.vertical,
            )
        )

    def _lista_de_ferragens(self) -> None:
        """As automáticas que sobraram, as colocadas e o silicone."""
        totais: dict[str, int] = {}
        for ferragem in self.automaticas:
            totais[ferragem.ferragem] = totais.get(ferragem.ferragem, 0) + 1
            daqui = self.r.automaticas_da_peca.setdefault(ferragem.modulo, {})
            daqui[ferragem.ferragem] = daqui.get(ferragem.ferragem, 0) + 1
            if ferragem.na_bandeira:
                self.r.conectores.append((ferragem.x, ferragem.y))
            elif ferragem.tem_lugar:
                self.r.ferragens_automaticas.append(self._automatica_colocada(ferragem))
        for colocada in self.r.ferragens_colocadas:
            totais[colocada.ferragem] = totais.get(colocada.ferragem, 0) + 1
        if self.r.colagens and self.p.pu_metros_por_tubo > 0:
            tubos = math.ceil(self.r.metros_de_pu / self.p.pu_metros_por_tubo - 1e-9)
            totais[FERRAGEM_PU] = totais.get(FERRAGEM_PU, 0) + tubos
        self.r.ferragens = [
            ItemLista(self.nome_ferragem(chave), q, ferragem=chave) for chave, q in totais.items()
        ]

    def _automatica_colocada(self, ferragem: _Automatica) -> FerragemColocada:
        painel = self.r.paineis[ferragem.painel]
        na_esquerda = ferragem.lado == "esquerda"
        return FerragemColocada(
            "",
            ferragem.ferragem,
            self.nome_ferragem(ferragem.ferragem),
            ferragem.modulo,
            self.r.vidros_da_peca(ferragem.modulo).index(ferragem.painel) + 1,
            ferragem.painel,
            ferragem.x,
            ferragem.y,
            ferragem.lado,
            ferragem.x - painel.x if na_esquerda else painel.x + painel.largura - ferragem.x,
            "baixo",
            ferragem.y - painel.y,
        )  # fmt: skip

    # ---- parafusos e verificações ----------------------------------------------
    def _fixacoes(self) -> None:
        self.carga_bandeira_lateral = {"esquerda": 0.0, "direita": 0.0}
        for m in self.r.modulos:
            if m.tipo.correr:
                if m.apoio == "teto":
                    self._trilho_no_teto(m)
                elif m.apoio == "tubo":
                    self._trilho_no_teto(m, TUBO, "Trilho de cima (no tubo)", "no tubo")
                else:
                    self._trilho_suspenso(m)
            elif m.tipo.chave == "pivotante":
                self._pivo(m)
            elif not self.e.bandeira:
                self._perfil_de_cima(m)
            elif self.juncao == "tubo":
                self._perfil_de_cima(m, TUBO, "Perfil U de cima (no tubo)")
            self._piso(m)
        self._laterais()
        if self.e.bandeira:
            if self.juncao == "tubo":
                self._tubo_da_bandeira()
            self._fixacao_bandeira()

    def _capacidade(self, substrato: Substrato) -> float:
        return substrato.carga_kgf

    def _titulo(self, m: ModuloCalculado, parte: str) -> str:
        return f"{parte} – módulo {m.indice + 1} ({m.tipo.nome})"

    def _conselho(self, substrato: Substrato) -> str:
        if substrato.chave == "forro":
            return (
                "Prenda o trilho na estrutura do forro (perfil de aço ou madeira: escolha "
                "'Metalon' ou 'Madeira' em cima) ou numa travessa presa nas paredes."
            )
        if substrato.chave == "tijolo_furado":
            return "Use bucha química ou chumbador, ou prenda o trilho numa travessa/viga."
        if substrato.chave == "tubo":
            return "Use parafusos mais fortes (ou passantes) no tubo, ou prenda o trilho no teto."
        return "Use bucha 10 ou chumbador, ou prenda o trilho numa travessa/viga."

    def _trilho_no_teto(
        self,
        m: ModuloCalculado,
        substrato: Substrato | None = None,
        local: str = "Trilho de cima",
        onde: str = "",
    ) -> None:
        """Trilho parafusado em cima: no teto/verga ou no tubo da bandeira."""
        p, substrato = self.p, substrato or self.cima
        borda = min(p.borda_trilho, m.largura // 4)  # sempre cabem dois parafusos
        capacidade = self._capacidade(substrato)
        folhas = self.folhas_moveis.get(m.indice, [])
        paineis = self.r.paineis_do_modulo(m.indice)
        altura_folhas = max((pa.altura for pa in paineis), default=m.altura)
        peso_pendurado = sum(f.peso_kg for f in folhas) if m.peso_em_cima else 0.0
        q_trilho = self.perfil.peso_kg_m / 1000
        grupos = grupos_de_carga(folhas, p.distancia_roldana) if m.peso_em_cima else []
        q_horizontal = p.pressao_kgf_m2 / 1_000_000 * altura_folhas / 2  # kgf por mm de trilho

        def forcas(n: int) -> tuple[tuple[int, ...], float, float, float]:
            posicoes = _posicoes_com_quantidade(m.largura, n, borda)
            passo = (posicoes[-1] - posicoes[0]) / (n - 1)
            vertical = max(reacoes_nos_parafusos(posicoes, grupos, q_trilho, m.largura))
            horizontal = q_horizontal * max(passo, passo / 2 + borda)
            return posicoes, passo, vertical, horizontal

        n_minimo, _, _ = distribuir_parafusos(m.largura, p.espacamento_cima, borda)
        n = n_minimo
        posicoes, passo, vertical, horizontal = forcas(n)
        anterior = None
        while p.fator_seguranca * math.hypot(vertical, horizontal) > capacidade:
            if (m.largura - 2 * borda) / n < p.espacamento_minimo:
                break
            anterior = (n, vertical, horizontal)
            n += 1
            posicoes, passo, vertical, horizontal = forcas(n)
        pior = p.fator_seguranca * math.hypot(vertical, horizontal)
        passa = pior <= capacidade and (substrato.aguenta_peso or not m.peso_em_cima)
        if not passa:  # não adianta encher de parafuso: volta para o espaçamento normal
            n = n_minimo
            posicoes, passo, vertical, horizontal = forcas(n)
            anterior = None
        if anterior:
            motivo = (
                f"pela carga (com {anterior[0]} o mais carregado ficaria com "
                f"{numero(p.fator_seguranca * math.hypot(anterior[1], anterior[2]))} kgf)"
            )
        else:
            motivo = f"espaçamento máximo de {centimetros(p.espacamento_cima)}"
        linhas = [
            f"Trilho de {numero(m.largura / 1000, 2)} m preso em cima: {substrato.nome.lower()}, "
            f"{substrato.fixador}, até {numero(capacidade, 0)} kgf por parafuso.",
        ]
        if m.peso_em_cima:
            linhas.append(
                f"Folhas penduradas no trilho: {len(folhas)} × {numero(folhas[0].peso_kg)} kg "
                f"= {numero(peso_pendurado)} kg (cada folha em 2 roldanas)."
            )
        else:
            linhas.append(
                "As folhas correm apoiadas no trilho de baixo: em cima o trilho só guia "
                "(vento e empurrão)."
            )
        juntos = math.hypot(vertical, horizontal)
        linhas.append(
            f"Parafuso mais carregado: {numero(vertical)} kgf de peso e {numero(horizontal)} kgf "
            f"de vento/empurrão ({numero(p.pressao_kgf_m2, 0)} kgf/m²), juntos "
            f"{numero(juntos)} kgf; com o fator {numero(p.fator_seguranca)}: "
            f"{numero(p.fator_seguranca * juntos)} kgf para {numero(capacidade, 0)} kgf."
        )
        if passa:
            linhas.append(f"{n} parafusos: {motivo}.")
            situacao = OK
        else:
            situacao = NAO_PASSA
            if m.peso_em_cima and not substrato.aguenta_peso:
                linhas.append("Forro não aguenta folha pendurada.")
            else:
                linhas.append(
                    f"Não passa nem com parafusos a cada {centimetros(p.espacamento_minimo)}."
                )
            linhas.append(self._conselho(substrato))
        if m.peso_em_cima and folhas:
            ei = MODULO_ELASTICIDADE_ALUMINIO * self.perfil.inercia_cm4 * 1e4
            flecha = self._flecha_entre_parafusos(posicoes, grupos, q_trilho, ei)
            linhas.append(f"Entre os parafusos o trilho desce no máximo {numero(flecha, 2)} mm.")
        self.r.fixacoes.append(
            Fixacao(
                local,
                m.indice,
                substrato,
                n,
                round(passo),
                borda,
                m.x,
                m.altura,
                m.largura,
                False,
                tuple(posicoes),
                motivo,
            )  # fmt: skip
        )
        onde = onde or f"no {substrato.nome.split(' (')[0].split(' ou ')[0].lower()}"
        resumo = f"{n} parafusos a cada {centimetros(passo)} {onde}"
        if not passa:
            resumo = f"NÃO PASSA {onde}: troque a fixação"
        self.r.verificacoes.append(
            Verificacao(
                self._titulo(m, "Trilho de cima"), situacao, resumo, tuple(linhas), m.indice
            )
        )

    @staticmethod
    def _flecha_entre_parafusos(
        posicoes: tuple[int, ...], grupos: list[list[Cargas]], q: float, ei: float
    ) -> float:
        maior = 0.0
        for a, b in zip(posicoes, posicoes[1:], strict=False):

            def das_folhas(cargas: Cargas, a: int = a, b: int = b) -> float:
                no_vao = [(x - a, kgf) for x, kgf in cargas if a < x < b]
                return flecha_viga_apoiada(b - a, no_vao, 0, ei) if no_vao else 0.0

            do_trilho = flecha_viga_apoiada(b - a, [], q, ei)
            maior = max(maior, do_trilho + pior_soma(grupos, das_folhas))
        return maior

    def _trilho_suspenso(self, m: ModuloCalculado) -> None:
        """Trilho sem laje em cima: preso no vidro da bandeira ou só nas pontas."""
        p = self.p
        na_bandeira = m.apoio == "bandeira"
        folhas = self.folhas_moveis.get(m.indice, [])
        grupos = grupos_de_carga(folhas, p.distancia_roldana) if m.peso_em_cima else []
        q_trilho = self.perfil.peso_kg_m / 1000
        peso_bandeira = self._peso_bandeira_sobre(m.x, m.largura)
        q = q_trilho + peso_bandeira / m.largura
        vao = m.largura
        if na_bandeira:
            alto = self.e.bandeira.altura - valores_bandeira(self.ajustes_do("bandeira"))["folga"]
            espessura = self.e.espessura
            ei = MODULO_ELASTICIDADE_ALUMINIO * espessura * alto**3 / 12
            modulo_resistente = espessura * alto**2 / 6
            limite_tensao = TENSAO_VIDRO_TEMPERADO
            viga = f"vidro da bandeira ({alto} mm de altura, {espessura} mm)"
        else:
            ei = MODULO_ELASTICIDADE_ALUMINIO * self.perfil.inercia_cm4 * 1e4
            modulo_resistente = self.perfil.modulo_cm3 * 1e3
            limite_tensao = p.tensao_aluminio
            viga = (
                f"{self.perfil.nome.lower()} (I = {numero(self.perfil.inercia_cm4)} cm⁴, "
                f"W = {numero(self.perfil.modulo_cm3)} cm³)"
            )
        flecha = flecha_viga_apoiada(vao, [], q, ei) + pior_soma(
            grupos, lambda cargas: flecha_viga_apoiada(vao, cargas, 0, ei)
        )
        momento = max(momento_maximo(vao, cargas, q) for cargas in combinar_grupos(grupos))
        tensao = momento * GRAVIDADE / modulo_resistente
        reacao = (
            max(
                pior_soma(grupos, lambda cargas: sum(c * (vao - x) / vao for x, c in cargas)),
                pior_soma(grupos, lambda cargas: sum(c * x / vao for x, c in cargas)),
            )
            + q * vao / 2
        )
        limite = min(vao / p.flecha_divisor, p.flecha_maxima)
        linhas = []
        if na_bandeira:
            linhas.append(
                f"Trilho de {numero(vao / 1000, 2)} m preso com parafusos passantes no "
                f"{viga}: a bandeira trabalha como viga e leva o peso para as laterais."
            )
        else:
            linhas.append(
                f"Trilho de {numero(vao / 1000, 2)} m preso só nas pontas (vão livre): {viga}."
            )
        if m.peso_em_cima and folhas:
            linhas.append(
                f"Folhas penduradas: {len(folhas)} × {numero(folhas[0].peso_kg)} kg; "
                f"bandeira em cima: {numero(peso_bandeira)} kg."
            )
        elif peso_bandeira:
            linhas.append(f"Bandeira em cima: {numero(peso_bandeira)} kg.")
        linhas.append(
            f"Flecha (quanto desce no meio): {numero(flecha, 2 if flecha < 1 else 1)} mm; "
            f"limite {numero(limite, 1)} mm (vão/{p.flecha_divisor}, no máximo "
            f"{numero(p.flecha_maxima, 0)} mm)."
        )
        linhas.append(
            f"Tensão: {numero(tensao, 1)} N/mm²; limite {numero(limite_tensao, 0)} N/mm²."
        )
        situacao = OK
        if flecha > limite or tensao > limite_tensao:
            situacao = NAO_PASSA
            fator = max(flecha / limite, tensao / limite_tensao)
            if na_bandeira:
                linhas.append(
                    f"Não passa: a bandeira precisa ser uns {numero(fator, 1)}× mais forte "
                    "(mais alta ou mais grossa), ou prenda o trilho no teto."
                )
            else:
                linhas.append(
                    f"Não passa: o perfil precisa ser uns {numero(fator, 1)}× mais forte "
                    f"(I de pelo menos {numero(self.perfil.inercia_cm4 * fator, 0)} cm⁴), "
                    "ou prenda o trilho no meio (tirante até a laje) ou no teto."
                )
        elif flecha > 0.8 * limite:
            situacao = ATENCAO
            linhas.append("Passa no limite: confira o perfil no catálogo do fabricante.")
        resumo = (
            f"Preso na bandeira: desce {numero(flecha, 2 if flecha < 1 else 1)} mm"
            if na_bandeira
            else f"Vão livre: desce {numero(flecha, 1)} mm (limite {numero(limite, 1)} mm)"
        )
        self.r.verificacoes.append(
            Verificacao(
                self._titulo(m, "Trilho de cima"), situacao, resumo, tuple(linhas), m.indice
            )
        )
        if na_bandeira:
            # Parafusos passantes do trilho no vidro da bandeira
            n, passo, posicoes = distribuir_parafusos(vao, p.espacamento_cima, p.borda_trilho)
            vertical = max(reacoes_nos_parafusos(posicoes, grupos, q_trilho, vao))
            self.r.fixacoes.append(
                Fixacao(
                    "Trilho preso na bandeira",
                    m.indice,
                    VIDRO_BANDEIRA,
                    n,
                    passo,
                    p.borda_trilho,
                    m.x,
                    m.altura,
                    vao,
                    False,
                    posicoes,
                    f"espaçamento máximo de {centimetros(p.espacamento_cima)}; até "
                    f"{numero(vertical)} kgf por parafuso",
                )  # fmt: skip
            )
        # Pontas: na parede (parafusos na lateral) ou no módulo vizinho
        ultimo = len(self.e.modulos) - 1
        for lado, na_parede in (("esquerda", m.indice == 0), ("direita", m.indice == ultimo)):
            titulo = self._titulo(m, f"Ponta {lado} do trilho")
            if na_parede and na_bandeira:
                self.carga_bandeira_lateral[lado] += reacao
                continue  # entra nos parafusos das laterais da bandeira
            if not na_parede:
                # Em ``r.modulos`` só estão as peças que couberam no vão: a vizinha pode faltar.
                ao_lado = m.indice - 1 if lado == "esquerda" else m.indice + 1
                vizinho = self.e.modulos[ao_lado].tipo_modulo.nome.lower()
                self.r.verificacoes.append(
                    Verificacao(
                        titulo,
                        ATENCAO,
                        f"Ponta em cima do vizinho ({vizinho}): até {numero(reacao)} kgf",
                        (
                            f"Esta ponta do trilho não encosta na parede: até {numero(reacao)} kgf "
                            f"descem pelo módulo vizinho ({vizinho}) até o piso.",
                            "Confira a junção: perfil H/travessa entre a bandeira e o vizinho, "
                            "ou uma coluna, que aguente essa carga.",
                        ),
                        m.indice,
                    )
                )
                continue
            capacidade = self._capacidade(self.lateral)
            n = max(2, math.ceil(p.fator_seguranca * reacao / capacidade - 1e-9))
            x = m.x if lado == "esquerda" else m.x + m.largura
            situacao_ponta = OK if self.lateral.aguenta_peso and n <= 6 else NAO_PASSA
            self.r.fixacoes.append(
                Fixacao(
                    f"Ponta {lado} do trilho",
                    m.indice,
                    self.lateral,
                    n,
                    30,
                    15,
                    x,
                    m.altura - 15 - 30 * (n - 1),
                    30 * (n - 1) + 30,
                    True,
                    tuple(15 + 30 * i for i in range(n)),
                    f"segura {numero(reacao)} kgf × {numero(p.fator_seguranca)}",
                )  # fmt: skip
            )
            linhas_ponta = [
                f"Cada ponta segura até {numero(reacao)} kgf (folhas todas daquele lado).",
                f"{n} parafusos × {numero(capacidade, 0)} kgf ≥ "
                f"{numero(p.fator_seguranca * reacao)} kgf (com o fator "
                f"{numero(p.fator_seguranca)}).",
            ]
            if situacao_ponta == NAO_PASSA:
                linhas_ponta.append(
                    "Muitos parafusos numa ponta só: use cantoneira/suporte com chumbador "
                    "ou bucha química."
                )
            self.r.verificacoes.append(
                Verificacao(
                    titulo,
                    situacao_ponta,
                    f"{n} parafusos na parede ({self.lateral.nome.split(' (')[0].lower()})",
                    tuple(linhas_ponta),
                    m.indice,
                )
            )

    def _peso_bandeira_sobre(self, inicio: int, largura: int) -> float:
        """Peso da bandeira que fica em cima do trecho [inicio, inicio + largura]."""
        fim = inicio + largura
        total = 0.0
        for painel in self.r.paineis:
            if painel.papel != "bandeira":
                continue
            sobra = min(fim, painel.x + painel.largura) - max(inicio, painel.x)
            if sobra > 0:
                total += painel.peso_kg * sobra / painel.largura
        return total

    def _pivo(self, m: ModuloCalculado) -> None:
        p = self.p
        porta = self.r.paineis_do_modulo(m.indice)[0]
        braco = max(porta.largura / 2 - p.distancia_pivo, 0)
        horizontal = porta.peso_kg * braco / porta.altura
        linhas = [
            f"Porta de {numero(porta.peso_kg)} kg: o pivô de baixo segura o peso e o de cima "
            f"segura {numero(horizontal)} kgf para o lado (peso × {numero(braco, 0)} mm ÷ "
            f"{numero(porta.altura, 0)} mm).",
        ]
        if self.e.bandeira and self.juncao == "tubo":
            linhas.append(
                "A placa do pivô de cima vai presa no tubo 5 × 5 da bandeira: ele recebe "
                "essa força para o lado."
            )
            n = 0
        elif self.e.bandeira:
            linhas.append(
                "Com bandeira, o pivô de cima vai numa travessa ou na ferragem da bandeira: "
                "ela tem que aguentar essa força."
            )
            n = 0
        else:
            capacidade = self._capacidade(self.cima)
            n = max(2, math.ceil(p.fator_seguranca * horizontal / capacidade - 1e-9))
            linhas.append(
                f"Placa do pivô de cima: {n} parafusos no {self.cima.nome.split(' (')[0].lower()}."
            )
            eixo = m.x + (
                p.distancia_pivo if porta.pivo == "esquerda" else m.largura - p.distancia_pivo
            )
            self.r.fixacoes.append(
                Fixacao(
                    "Pivô de cima",
                    m.indice,
                    self.cima,
                    n,
                    40,
                    0,
                    eixo - 20,
                    m.altura,
                    40,
                    False,
                    (0, 40)[:n] if n <= 2 else tuple(range(0, 40 * n, 40)),
                    "placa do pivô",
                )  # fmt: skip
            )
        situacao = OK
        if porta.peso_kg > p.capacidade_pivo_kg:
            situacao = NAO_PASSA
            linhas.append(
                f"A porta pesa mais que o kit pivô aguenta ({numero(p.capacidade_pivo_kg, 0)} kg): "
                "use um pivô reforçado ou mola de piso."
            )
        resumo = f"Pivô de cima: {numero(horizontal)} kgf" + (f", {n} parafusos" if n else "")
        self.r.verificacoes.append(
            Verificacao(self._titulo(m, "Pivô"), situacao, resumo, tuple(linhas), m.indice)
        )

    def _parafusos_no_vento(
        self, comprimento: int, q: float, espacamento: int, borda: int, capacidade: float
    ) -> tuple[int, int, tuple[int, ...], float]:
        """Parafusos de um perfil que só segura vento e empurrão (``q`` em kgf por mm).

        Pelo espaçamento e, se a força pedir, mais. Devolve a quantidade, o espaçamento,
        as posições e quantos mm do perfil cada parafuso segura.
        """
        p = self.p
        n, passo, posicoes = distribuir_parafusos(comprimento, espacamento, borda)
        if n == 1:
            return n, passo, posicoes, comprimento
        faixa = max(passo, passo / 2 + borda)
        while p.fator_seguranca * q * faixa > capacidade and passo > p.espacamento_minimo:
            n += 1
            posicoes = _posicoes_com_quantidade(comprimento, n, borda)
            passo = round((posicoes[-1] - posicoes[0]) / (n - 1))
            faixa = max(passo, passo / 2 + borda)
        return n, passo, posicoes, faixa

    def _perfil_de_cima(
        self,
        m: ModuloCalculado,
        substrato: Substrato | None = None,
        local: str = "Perfil U de cima",
    ) -> None:
        """Perfil U de cima do vidro fixo: só vento/empurrão (o peso fica no piso)."""
        p, substrato = self.p, substrato or self.cima
        altura = max((pa.altura for pa in self.r.paineis_do_modulo(m.indice)), default=m.altura)
        capacidade = self._capacidade(substrato)
        q = p.pressao_kgf_m2 / 1_000_000 * altura / 2  # kgf por mm do perfil
        n, passo, posicoes, faixa = self._parafusos_no_vento(
            m.largura, q, p.espacamento_cima, p.borda_trilho, capacidade
        )
        forca = q * faixa
        passa = p.fator_seguranca * forca <= capacidade
        self.r.fixacoes.append(
            Fixacao(
                local,
                m.indice,
                substrato,
                n,
                passo,
                p.borda_trilho,
                m.x,
                m.altura,
                m.largura,
                False,
                posicoes,
                f"espaçamento máximo de {centimetros(p.espacamento_cima)}",
            )  # fmt: skip
        )
        resumo = f"{n} parafusos a cada {centimetros(passo)} em cima"
        self.r.verificacoes.append(
            Verificacao(
                self._titulo(m, "Perfil U de cima"),
                OK if passa else NAO_PASSA,
                resumo if passa else f"NÃO PASSA com {resumo}: troque a fixação",
                (
                    f"Perfil de {numero(m.largura / 1000, 2)} m preso em "
                    f"{substrato.nome.lower()}, {substrato.fixador}. Só segura vento e empurrão: "
                    "o peso do vidro fica no piso.",
                    f"Cada parafuso recebe {numero(forca)} kgf "
                    f"(× {numero(p.fator_seguranca)} = {numero(p.fator_seguranca * forca)} kgf; "
                    f"limite {numero(capacidade, 0)} kgf).",
                ),
                m.indice,
            )
        )

    def _piso(self, m: ModuloCalculado) -> None:
        """O trilho ou perfil de baixo: parafusos, silicone ou nada."""
        if m.tipo.chave == "pivotante":
            return  # o pivô de baixo é chumbado no piso
        paineis = self.r.paineis_do_modulo(m.indice)
        if not paineis:
            return
        observacao = ""
        if m.tipo.chave.startswith("janela"):
            local, trechos = "Trilho de baixo (peitoril)", [(m.x, 0, m.largura)]
        elif m.tipo.chave == "light_holder":
            local, trechos = "Trilho de baixo (7 mm)", [(m.x, 0, m.largura)]
        elif m.tipo.correr:
            # Na porta o perfil do piso só vai embaixo da folha fixa.
            paineis = [painel for painel in paineis if painel.papel == "fixo"]
            local = "Perfil U de piso (folha fixa)"
            trechos = [(painel.x, 0, painel.largura) for painel in paineis]
            observacao = "A folha que corre fica na guia de piso, presa à parte."
        else:
            local, trechos = "Perfil U de piso", [(m.x, 0, m.largura)]
        self._prender(
            "baixo",
            self._titulo(m, "Embaixo"),
            m,
            local,
            trechos,
            max(painel.altura for painel in paineis) / 2,
            PISO,
            self.e.fixar_baixo,
            # Vidro que pesa neste perfil: as folhas penduradas em cima não contam.
            sum(pa.peso_kg for pa in paineis if pa.papel != "movel" or not m.peso_em_cima),
            observacao,
        )

    def _laterais(self) -> None:
        """Os perfis encostados nas paredes: parafusos, silicone ou nada."""
        if not self.r.modulos:
            return
        for lado, m in (("esquerda", self.r.modulos[0]), ("direita", self.r.modulos[-1])):
            if m.tipo.chave == "pivotante":
                continue  # porta encostada na parede: só o batente/fechadura
            vidros = self.r.vidros_da_peca(m.indice)
            if not vidros:
                continue
            painel = self.r.paineis[vidros[0] if lado == "esquerda" else vidros[-1]]
            self._prender(
                "laterais",
                f"Lateral {lado} – módulo {m.indice + 1} ({m.tipo.nome})",
                m,
                f"Lateral {lado}",
                [(0 if lado == "esquerda" else self.e.largura, 0, m.altura)],
                painel.largura / 2,
                self.lateral,
                self.e.fixar_laterais,
            )

    def _prender(
        self,
        onde: str,
        titulo: str,
        m: ModuloCalculado | None,
        local: str,
        trechos: list[tuple[int, int, int]],
        empurra: float,
        substrato: Substrato,
        escolhida: str,
        peso_kg: float = 0.0,
        observacao: str = "",
        borda: int | None = None,
    ) -> None:
        """Prende um perfil que só segura vento e empurrão, do jeito escolhido.

        Faz a conta dos três jeitos (com parafusos, só com silicone e sem nada), para
        a pessoa ver se a estrutura aguenta com e sem parafuso.

        ``onde``: "baixo", "laterais" ou "bandeira" (as laterais dela).
        ``trechos``: x, y e comprimento de cada pedaço do perfil.
        ``empurra``: quantos mm de vidro empurram cada mm do perfil (metade do vidro).
        ``peso_kg``: o vidro que pesa em cima do perfil (só segura pelo atrito).
        """
        p = self.p
        em_pe = onde != "baixo"
        espacamento = p.espacamento_lateral if em_pe else p.espacamento_piso
        if borda is None:
            borda = p.borda_lateral if em_pe else p.borda_trilho
        comprimento = sum(tamanho for _, _, tamanho in trechos)
        if comprimento <= 0:
            return
        indice = m.indice if m else -1
        pressao = p.pressao_kgf_m2
        q = pressao / 1_000_000 * empurra  # kgf por mm do perfil
        forca = q * comprimento
        # kgf que cada mm precisa segurar para cada kgf/m² de vento (com o fator)
        por_pressao = max(p.fator_seguranca * empurra / 1_000_000, 1e-12)

        # 1) Com parafusos
        capacidade = self._capacidade(substrato)
        grupos = [
            self._parafusos_no_vento(tamanho, q, espacamento, borda, capacidade)
            for _, _, tamanho in trechos
        ]
        n = sum(grupo[0] for grupo in grupos)
        pior = max(grupos, key=lambda grupo: grupo[3])
        passo, faixa = pior[1], pior[3]
        com_parafuso = capacidade / (por_pressao * faixa)
        # 2) Só com silicone
        area_cm2 = p.pu_cordao * comprimento / 100
        segura_pu = area_cm2 * p.pu_empurrao_kgf_cm2
        com_pu = segura_pu / (por_pressao * comprimento)
        # 3) Sem nada: só o atrito do vidro que pesa em cima
        sem_nada = p.atrito * peso_kg / (por_pressao * comprimento)

        def situacao(aguenta: float) -> str:
            return OK if aguenta >= pressao - 1e-9 else NAO_PASSA

        def veredito(aguenta: float) -> str:
            passa = "passa" if situacao(aguenta) == OK else "NÃO PASSA"
            return f"{passa}, aguenta até {numero(aguenta, 0)} kgf/m²"

        metros = f"{numero(comprimento / 1000, 2)} m"
        parafusos = f"{n} a cada {centimetros(passo)}" if passo else f"{n}"
        comparacao = ComparacaoFixacao(
            onde,
            titulo,
            escolhida,
            (
                OpcaoFixacao("parafuso", situacao(com_parafuso), parafusos, com_parafuso),
                OpcaoFixacao("pu", situacao(com_pu), f"{metros} de cordão", com_pu),
                OpcaoFixacao("nada", ATENCAO, "beirada solta")
                if em_pe
                else OpcaoFixacao("nada", situacao(sem_nada), "só o atrito", sem_nada),
            ),
            indice,
        )
        self.r.comparacoes.append(comparacao)

        fator = p.fator_seguranca
        linhas = [
            f"{local}, {metros}, {NOMES_FIXAR[escolhida]}. Recebe metade do vento e do empurrão "
            f"no vidro: {numero(pressao, 0)} kgf/m² × {numero(empurra / 1000, 2)} m × {metros} = "
            f"{numero(forca)} kgf (× {numero(fator)} = {numero(fator * forca)} kgf).",
            f"Com parafusos: {parafusos} ({substrato.nome.lower()}, {substrato.fixador}, até "
            f"{numero(capacidade, 0)} kgf). Cada um recebe {numero(q * faixa)} kgf "
            f"(× {numero(fator)} = {numero(fator * q * faixa)} kgf): {veredito(com_parafuso)}.",
            f"Só com silicone: cordão de {p.pu_cordao} mm × {metros} = "
            f"{numero(area_cm2, 0)} cm² × {numero(p.pu_empurrao_kgf_cm2, 2)} kgf/cm² = "
            f"{numero(segura_pu, 0)} kgf: {veredito(com_pu)}.",
        ]
        if em_pe:
            linhas.append(
                "Sem nada: a beirada fica solta e o vidro só fica preso em cima e embaixo (as "
                "contas de lá já contam o empurrão inteiro). Balança mais e passa vento e água."
            )
        elif peso_kg:
            linhas.append(
                f"Sem nada: só o atrito de {numero(peso_kg)} kg de vidro (× {numero(p.atrito)} = "
                f"{numero(p.atrito * peso_kg)} kgf): {veredito(sem_nada)}."
            )
        else:
            linhas.append("Sem nada: nenhum vidro pesa em cima deste perfil, então nada segura.")
        if observacao:
            linhas.append(observacao)

        opcao = comparacao.opcao(escolhida)
        aguenta = f"{numero(opcao.aguenta or 0, 0)} kgf/m² (precisa de {numero(pressao, 0)})"
        if escolhida == "parafuso":
            resumo = f"{n} parafusos{f' a cada {centimetros(passo)}' if passo else ''} " + (
                "na parede" if em_pe else "no piso"
            )
            resumo = _resumo(opcao, resumo, "com ")
            for (x, y, tamanho), (quantos, cada, posicoes, _) in zip(trechos, grupos, strict=True):
                self.r.fixacoes.append(
                    Fixacao(
                        local,
                        indice,
                        substrato,
                        quantos,
                        cada,
                        borda,
                        x,
                        y,
                        tamanho,
                        em_pe,
                        posicoes,
                        f"espaçamento máximo de {centimetros(espacamento)}",
                    )  # fmt: skip
                )
        elif escolhida == "pu":
            resumo = _resumo(opcao, f"só com silicone: aguenta {aguenta}")
            for x, y, tamanho in trechos:
                self.r.colagens.append(Colagem(local, indice, x, y, tamanho, em_pe))
        elif em_pe:
            resumo = "Sem nada: o vidro fica preso só em cima e embaixo"
        else:
            resumo = _resumo(opcao, f"sem nada: o atrito segura {aguenta}")
        self.r.verificacoes.append(
            Verificacao(titulo, opcao.situacao, resumo, tuple(linhas), indice)
        )

    def _apoio_no_fixo(self, x: int) -> str:
        for m in self.r.modulos:
            if m.tipo.chave == "fixo" and x in (m.x, m.x + m.largura):
                return f"o vidro fixo da peça {m.indice + 1}"
        return "o vidro fixo"

    def _tubo_da_bandeira(self) -> None:
        """Tubo 5 × 5 entre a bandeira e as peças de baixo: viga de parede a parede.

        Apoia nas paredes e em cima dos vidros fixos (o peso desce pelo vidro até o
        piso). Cada trecho sem vidro fixo embaixo é uma viga apoiada nas pontas, com
        o peso da bandeira, das folhas penduradas no trilho preso nele e o dele.
        """
        p, tubo = self.p, TUBO_BANDEIRA
        largura = self.e.largura
        base = self.r.altura_modulos
        ei = MODULO_ELASTICIDADE_ALUMINIO * tubo.inercia_cm4 * 1e4
        modulo_resistente = tubo.modulo_cm3 * 1e3
        q_tubo = tubo.peso_kg_m / 1000  # kgf por mm
        q_trilho = PERFIS_TRILHO["kit"].peso_kg_m / 1000
        sobre = (
            f"{tubo.nome.lower()} (I = {numero(tubo.inercia_cm4)} cm⁴, "
            f"W = {numero(tubo.modulo_cm3, 2)} cm³)"
        )
        # Trechos sem apoio embaixo: tudo o que não está em cima de vidro fixo.
        trechos: list[tuple[int, int]] = []
        x = 0
        for m in sorted((m for m in self.r.modulos if m.tipo.chave == "fixo"), key=lambda m: m.x):
            if m.x - x >= 50:
                trechos.append((x, m.x))
            x = max(x, m.x + m.largura)
        if largura - x >= 50:
            trechos.append((x, largura))
        reacoes = {"esquerda": 0.0, "direita": 0.0}
        if not trechos:
            self.r.verificacoes.append(
                Verificacao(
                    "Tubo 5 × 5 da bandeira",
                    OK,
                    "Apoiado nos vidros fixos",
                    (
                        f"O {sobre} fica em cima dos vidros fixos: o peso da bandeira desce pelo "
                        "vidro até o piso (use calço de apoio no perfil U).",
                    ),
                )
            )
        for inicio, fim in trechos:
            vao = fim - inicio
            dentro = [
                m
                for m in self.r.modulos
                if m.tipo.chave != "fixo" and m.x < fim and m.x + m.largura > inicio
            ]
            peso_bandeira = self._peso_bandeira_sobre(inicio, vao)
            com_trilho = sum(
                min(fim, m.x + m.largura) - max(inicio, m.x) for m in dentro if m.apoio == "tubo"
            )
            q = q_tubo + q_trilho * com_trilho / vao + peso_bandeira / vao
            por_modulo: list[list[Cargas]] = []
            penduradas: list[FolhaMovel] = []
            for m in dentro:
                folhas = self.folhas_moveis.get(m.indice, [])
                if m.apoio == "tubo" and m.peso_em_cima and folhas:
                    penduradas.extend(folhas)
                    desloca = m.x - inicio
                    grupos = grupos_de_carga(folhas, p.distancia_roldana)
                    por_modulo.append(
                        [
                            [(xc + desloca, carga) for xc, carga in cargas]
                            for cargas in combinar_grupos(grupos)
                        ]
                    )
            configuracoes = _combinar(por_modulo)
            flecha = max(flecha_viga_apoiada(vao, c, q, ei) for c in configuracoes)
            momento = max(momento_maximo(vao, c, q) for c in configuracoes)
            tensao = momento * GRAVIDADE / modulo_resistente
            if inicio == 0:
                reacoes["esquerda"] = (
                    max(sum(c * (vao - xc) / vao for xc, c in cargas) for cargas in configuracoes)
                    + q * vao / 2
                )
            if fim == largura:
                reacoes["direita"] = (
                    max(sum(c * xc / vao for xc, c in cargas) for cargas in configuracoes)
                    + q * vao / 2
                )
            limite = min(vao / p.flecha_divisor, p.flecha_maxima)
            onde_inicio = "a parede esquerda" if inicio == 0 else self._apoio_no_fixo(inicio)
            onde_fim = "a parede direita" if fim == largura else self._apoio_no_fixo(fim)
            linhas = [
                f"Trecho de {numero(vao / 1000, 2)} m sem vidro fixo embaixo, entre "
                f"{onde_inicio} e {onde_fim}: {sobre}.",
                f"Bandeira em cima: {numero(peso_bandeira)} kg; o tubo pesa "
                f"{numero(tubo.peso_kg_m, 2)} kg/m.",
            ]
            if penduradas:
                linhas.append(
                    f"Folhas penduradas no trilho preso no tubo: {len(penduradas)} × "
                    f"{numero(penduradas[0].peso_kg)} kg (cada folha em 2 roldanas)."
                )
            linhas += [
                f"Flecha (quanto desce no meio): {numero(flecha, 2 if flecha < 1 else 1)} mm; "
                f"limite {numero(limite, 1)} mm (vão/{p.flecha_divisor}, no máximo "
                f"{numero(p.flecha_maxima, 0)} mm).",
                f"Tensão: {numero(tensao, 1)} N/mm²; limite {numero(p.tensao_aluminio, 0)} N/mm².",
            ]
            if inicio > 0 or fim < largura:
                linhas.append(
                    "Ponta em cima de vidro fixo: o peso desce pelo vidro até o piso (use calço "
                    "de apoio no perfil U)."
                )
            situacao = OK
            if flecha > limite or tensao > p.tensao_aluminio:
                situacao = NAO_PASSA
                fator = max(flecha / limite, tensao / p.tensao_aluminio)
                linhas.append(
                    f"Não passa: o tubo precisa ser uns {numero(fator, 1)}× mais forte (I de pelo "
                    f"menos {numero(tubo.inercia_cm4 * fator, 0)} cm⁴). Ponha um vidro fixo ou "
                    "uma coluna no meio, use um tubo maior ou prenda o trilho no teto."
                )
            elif flecha > 0.8 * limite:
                situacao = ATENCAO
                linhas.append("Passa no limite: confira o tubo no catálogo do fabricante.")
            pecas = sorted(m.indice + 1 for m in dentro)
            titulo = "Tubo 5 × 5 da bandeira"
            if len(pecas) == 1:
                titulo += f" – em cima da peça {pecas[0]}"
            elif pecas:
                titulo += f" – em cima das peças {pecas[0]} a {pecas[-1]}"
            resumo = f"Desce {numero(flecha, 1)} mm (limite {numero(limite, 1)} mm)"
            if situacao == NAO_PASSA:
                resumo = f"NÃO PASSA: desce {numero(flecha, 1)} mm (limite {numero(limite, 1)} mm)"
            self.r.verificacoes.append(Verificacao(titulo, situacao, resumo, tuple(linhas)))
        # Pontas do tubo: presas nas paredes (cantoneira com parafusos na lateral)
        capacidade = self._capacidade(self.lateral)
        parede = self.lateral.nome.split(" (")[0].lower()
        for lado, x in (("esquerda", 0), ("direita", largura)):
            reacao = reacoes[lado]
            n = max(2, math.ceil(p.fator_seguranca * reacao / capacidade - 1e-9))
            situacao = OK if self.lateral.aguenta_peso and n <= 6 else NAO_PASSA
            self.r.fixacoes.append(
                Fixacao(
                    f"Ponta {lado} do tubo",
                    -1,
                    self.lateral,
                    n,
                    30,
                    15,
                    x,
                    base + 10 - 15 * (n - 1),
                    30 * n,
                    True,
                    tuple(15 + 30 * i for i in range(n)),
                    f"segura {numero(reacao)} kgf × {numero(p.fator_seguranca)}"
                    if reacao
                    else "prende o tubo na parede",
                )  # fmt: skip
            )
            if reacao:
                linhas_ponta = [
                    f"Esta ponta segura até {numero(reacao)} kgf (peso do trecho junto da parede).",
                    f"{n} parafusos × {numero(capacidade, 0)} kgf ≥ "
                    f"{numero(p.fator_seguranca * reacao)} kgf (com o fator "
                    f"{numero(p.fator_seguranca)}), numa cantoneira presa em {parede}.",
                ]
            else:
                linhas_ponta = [
                    "A ponta fica em cima de vidro fixo: na parede o tubo só precisa ficar preso "
                    f"(cantoneira com {n} parafusos em {parede})."
                ]
            if situacao == NAO_PASSA:
                linhas_ponta.append(
                    "Muitos parafusos numa ponta só: use cantoneira com chumbador ou bucha "
                    "química, ou ponha um apoio no meio."
                )
            self.r.verificacoes.append(
                Verificacao(
                    f"Ponta {lado} do tubo 5 × 5",
                    situacao,
                    f"{n} parafusos na parede ({parede})",
                    tuple(linhas_ponta),
                )
            )

    def _fixacao_bandeira(self) -> None:
        p = self.p
        bandeira = self.e.bandeira
        base = self.r.altura_modulos + self.altura_tubo
        faixa = bandeira.altura - self.altura_tubo
        peso = sum(pa.peso_kg for pa in self.r.paineis if pa.papel == "bandeira")
        # Em cima: perfil U no teto (só vento; o peso fica embaixo)
        n, passo, posicoes = distribuir_parafusos(
            self.e.largura, p.espacamento_cima, p.borda_trilho
        )
        self.r.fixacoes.append(
            Fixacao(
                "Perfil U de cima (bandeira)",
                -1,
                self.cima,
                n,
                passo,
                p.borda_trilho,
                0,
                self.e.altura,
                self.e.largura,
                False,
                posicoes,
                f"espaçamento máximo de {centimetros(p.espacamento_cima)}",
            )  # fmt: skip
        )
        # Peso da bandeira que não está em cima de trilho: metade em cada lateral
        sobre_trilhos = sum(
            self._peso_bandeira_sobre(m.x, m.largura)
            for m in self.r.modulos
            if m.apoio in ("pontas", "bandeira")
        )
        resto = max(peso - sobre_trilhos, 0.0)
        cargas = {
            lado: resto / 2 + self.carga_bandeira_lateral.get(lado, 0.0)
            for lado in ("esquerda", "direita")
        }
        if self.juncao == "tubo":
            cargas = {lado: 0.0 for lado in cargas}
        if self.e.fixar_laterais != "parafuso" and max(cargas.values()) < 0.5:
            self._laterais_da_bandeira_sem_peso(peso, base, faixa)
            return
        capacidade = self._capacidade(self.lateral)
        linhas = [f"Bandeira: {numero(peso)} kg de vidro."]
        if self.juncao == "tubo":
            linhas.append(
                "O peso fica no tubo 5 × 5 embaixo dela (veja a conta do tubo): as laterais só "
                "seguram o vento."
            )
        elif sobre_trilhos:
            linhas.append(
                f"{numero(sobre_trilhos)} kg ficam em cima dos trilhos (contados nos trilhos)."
            )
        situacao = OK
        quantidades = []
        borda = min(p.borda_lateral, faixa // 4)
        for lado, x in (("esquerda", 0), ("direita", self.e.largura)):
            carga = cargas[lado]
            n, passo, posicoes = distribuir_parafusos(faixa, p.espacamento_lateral, borda)
            pela_carga = math.ceil(p.fator_seguranca * carga / capacidade - 1e-9)
            motivo = f"espaçamento máximo de {centimetros(p.espacamento_lateral)}"
            if pela_carga > n:
                n = pela_carga
                posicoes = _posicoes_com_quantidade(faixa, n, borda)
                passo = round((posicoes[-1] - posicoes[0]) / (n - 1))
                motivo = f"pela carga ({numero(carga)} kgf × {numero(p.fator_seguranca)})"
                if passo < 40:
                    situacao = NAO_PASSA
            quantidades.append(n)
            linhas.append(
                f"Lateral {lado}: segura {numero(carga)} kgf → {n} parafusos "
                f"({self.lateral.nome.lower()}, até {numero(capacidade, 0)} kgf cada)."
            )
            self.r.fixacoes.append(
                Fixacao(
                    f"Lateral {lado} (bandeira)",
                    -1,
                    self.lateral,
                    n,
                    passo,
                    borda,
                    x,
                    base,
                    faixa,
                    True,
                    posicoes,
                    motivo,
                )  # fmt: skip
            )
        if situacao == NAO_PASSA:
            linhas.append(
                "A parede não segura tanto peso só pelas laterais da bandeira: use "
                "cantoneira de apoio com chumbador, bucha química, ou prenda o trilho no teto."
            )
        carga = max(cargas.values())
        if carga >= 0.5:
            self._comparar_com_peso(carga, faixa, situacao, quantidades)
            area_cm2 = p.pu_cordao * faixa / 100
            linhas.append(
                f"Só com silicone não passa: {p.pu_cordao} mm × {centimetros(faixa)} × "
                f"{numero(p.pu_peso_kgf_cm2, 2)} kgf/cm² = {numero(area_cm2 * p.pu_peso_kgf_cm2)} "
                f"kgf de peso, e precisa de {numero(p.fator_seguranca * carga)} kgf. A cola não "
                "segura peso pendurado o tempo todo."
                if area_cm2 * p.pu_peso_kgf_cm2 < p.fator_seguranca * carga
                else "Mesmo com silicone, aqui vão parafusos: a cola não segura peso pendurado "
                "o tempo todo."
            )
            if self.e.fixar_laterais != "parafuso":
                linhas.append(
                    f"Nas laterais você escolheu {NOMES_FIXAR[self.e.fixar_laterais]}, mas nas da "
                    "bandeira continuam os parafusos, porque o peso fica pendurado neles."
                )
        resumo = f"{numero(peso)} kg; parafusos nas laterais: {quantidades[0]} e {quantidades[1]}"
        self.r.verificacoes.append(Verificacao("Bandeira", situacao, resumo, tuple(linhas), -1))

    def _comparar_com_peso(
        self, carga: float, faixa: int, situacao: str, quantidades: list[int]
    ) -> None:
        """Laterais que seguram a bandeira pendurada: só parafuso serve."""
        self.r.comparacoes.append(
            ComparacaoFixacao(
                "bandeira",
                "Laterais da bandeira",
                "parafuso",
                (
                    OpcaoFixacao(
                        "parafuso",
                        situacao,
                        f"{quantidades[0]} de cada lado"
                        if quantidades[0] == quantidades[1]
                        else f"{quantidades[0]} à esquerda e {quantidades[1]} à direita",
                    ),
                    OpcaoFixacao("pu", NAO_PASSA, "não segura o peso"),
                    OpcaoFixacao("nada", NAO_PASSA, "não segura o peso"),
                ),
            )
        )

    def _laterais_da_bandeira_sem_peso(self, peso: float, base: int, faixa: int) -> None:
        """O peso da bandeira está no tubo ou nos trilhos: as laterais só seguram o vento."""
        vidros = self.r.vidros_da_peca(-1)
        for lado, x in (("esquerda", 0), ("direita", self.e.largura)):
            painel = self.r.paineis[vidros[0] if lado == "esquerda" else vidros[-1]]
            self._prender(
                "bandeira",
                f"Lateral {lado} da bandeira",
                None,
                f"Lateral {lado} (bandeira)",
                [(x, base, faixa)],
                painel.largura / 2,
                self.lateral,
                self.e.fixar_laterais,
                observacao=f"A bandeira pesa {numero(peso)} kg, mas o peso não fica nas laterais.",
                borda=min(self.p.borda_lateral, faixa // 4),
            )

    # ---- vidros ---------------------------------------------------------------
    def _conferir_vidros(self) -> None:
        p = self.p
        maior_lado, menor_lado = p.vidro_lado_maior, p.vidro_lado_menor
        vistos = set()
        for painel in self.r.paineis:
            if painel.codigo in vistos:
                continue
            vistos.add(painel.codigo)
            grande, pequeno = max(painel.largura, painel.altura), min(painel.largura, painel.altura)
            if grande > maior_lado or pequeno > menor_lado:
                self.r.avisos.append(
                    Aviso(
                        "erro",
                        f"{painel.codigo} ({painel.nome}, {painel.largura} × {painel.altura}) é "
                        f"maior que a temperadora faz ({menor_lado} × {maior_lado} mm). "
                        "Divida em mais vidros.",
                    )
                )
            if pequeno < 100:
                self.r.avisos.append(
                    Aviso("erro", f"{painel.codigo} ({painel.nome}) ficou com menos de 100 mm.")
                )
        for m in self.r.modulos:
            paineis = self.r.paineis_do_modulo(m.indice)
            if m.tipo.chave == "light_holder":
                limite = p.capacidade_light_holder_kg
                if self.e.espessura != 8:
                    self.r.avisos.append(
                        Aviso(
                            "atencao",
                            f"Módulo {m.indice + 1}: o leito do Light Holder é para vidro de "
                            "8 mm. Confira o perfil para outra espessura.",
                        )
                    )
            elif m.tipo.correr:
                limite = p.capacidade_roldanas_kg
            else:
                limite = 0
            for painel in paineis:
                if limite and painel.papel == "movel" and painel.peso_kg > limite:
                    self.r.avisos.append(
                        Aviso(
                            "erro",
                            f"Módulo {m.indice + 1}: cada folha pesa {numero(painel.peso_kg)} kg, "
                            f"mais que as roldanas aguentam ({numero(limite, 0)} kg).",
                        )
                    )
                    break
            if m.tipo.chave == "pivotante":
                porta = paineis[0]
                if self.e.espessura < 10:
                    self.r.avisos.append(
                        Aviso(
                            "atencao",
                            f"Módulo {m.indice + 1}: porta pivotante costuma ser de vidro 10 mm.",
                        )
                    )
                if porta.largura > 1200:
                    self.r.avisos.append(
                        Aviso(
                            "atencao",
                            f"Módulo {m.indice + 1}: porta com mais de 1,20 m de largura pede "
                            "pivô reforçado ou mola de piso.",
                        )
                    )
        if self.e.bandeira and any(m.apoio == "teto" for m in self.r.modulos):
            self.r.avisos.append(
                Aviso(
                    "atencao",
                    "Há bandeira e trilho marcado como preso no teto: confira se existe "
                    "uma viga ou travessa para parafusar o trilho.",
                )
            )
        if self.r.colagens:
            self.r.avisos.append(
                Aviso(
                    "info",
                    "Silicone: a conta é de referência e só vale para vento e empurrão. O peso "
                    "do vidro fica no piso, com calço. A ficha do silicone acético diz para "
                    "não usar como colagem estrutural de vidro: na dúvida, use parafusos.",
                )
            )
        if self.e.espessura >= 10 and self.e.aluminio == "auto" and self.fecha_no_perfil_u:
            self.r.avisos.append(
                Aviso(
                    "atencao",
                    f"Vidro de {self.e.espessura} mm: o perfil U de 10 mm onde a porta fecha fica "
                    "sem folga. Veja com o fornecedor um mais largo.",
                )
            )
        if self.cima.observacao and any(m.tipo.correr for m in self.r.modulos):
            self.r.avisos.append(Aviso("info", f"Em cima: {self.cima.observacao}"))


# ---------------------------------------------------------------------------
# Ajudantes
# ---------------------------------------------------------------------------


def nome_do_perfil(chave: str, tabela: TabelaPrecos | None = None, descricao: str = "") -> str:
    """Nome do perfil: o da tabela da empresa (perfis criados), o do aplicativo ou a descrição."""
    if tabela and (chave in PERFIS or chave in tabela.nomes_perfis):
        return tabela.nome_perfil(chave)
    return PERFIS.get(chave) or descricao or chave


def nome_com_vias(nome: str, vias: int) -> str:
    """ "Trilho superior Light Holder (por via)" com 4 vias -> "... Light Holder 4 vias"."""
    if vias <= 1:
        return nome
    return f"{nome.replace(' (por via)', '')} {vias} vias"


def quantos_conectores(largura: int) -> int:
    """Ferragens entre um vidro fixo e a bandeira: 2 até 1 m e mais 1 a cada metro."""
    return 2 if largura <= 1000 else math.ceil(largura / 1000) + 1


def _resumo(opcao: OpcaoFixacao, texto: str, ligacao: str = "") -> str:
    """O texto com maiúscula ou, se não aguenta, depois de um "NÃO PASSA"."""
    if opcao.situacao == NAO_PASSA:
        return f"NÃO PASSA {ligacao}{texto}"
    return f"{texto[:1].upper()}{texto[1:]}"


def _familia_do_perfil(chave: str) -> str:
    """O perfil U de 8 e o de 10 mm são a mesma coisa em tamanhos diferentes."""
    return "perfil_u" if chave in PERFIS_U else chave


def _amostra(itens: list, maximo: int) -> list:
    if len(itens) <= maximo:
        return itens
    passo = (len(itens) - 1) / (maximo - 1)
    return [itens[round(i * passo)] for i in range(maximo)]


def _combinar(por_modulo: list[list[Cargas]], limite: int = 1500) -> list[Cargas]:
    """Posições das folhas de vários módulos juntas (todas, ou uma amostra de cada)."""
    if not por_modulo:
        return [[]]
    maximo = max(2, int(limite ** (1 / len(por_modulo))))
    reduzidas = [_amostra(configuracoes, maximo) for configuracoes in por_modulo]
    return [
        [carga for cargas in combinacao for carga in cargas] for combinacao in product(*reduzidas)
    ]


def calcular_estrutura(
    estrutura: Estrutura,
    ajustes_modelos: dict[str, dict[str, int]] | None = None,
    composicoes: dict[str, ComposicaoModelo] | None = None,
    tabela: TabelaPrecos | None = None,
) -> ResultadoEstrutura:
    """Calcula vidros, perfis, ferragens, parafusos e verificações de uma estrutura.

    ``ajustes_modelos`` são as folgas da empresa (``Regras.ajustes_modelos``) e
    ``composicoes``, os perfis e ferragens que ela escolheu para cada modelo
    (``Regras.composicoes``). A ``tabela`` de preços dá os nomes dos perfis e
    ferragens criados pela empresa.
    """
    return _Calculo(estrutura, ajustes_modelos, composicoes, tabela).calcular()


# ---------------------------------------------------------------------------
# Projeto (várias estruturas) e plano de corte
# ---------------------------------------------------------------------------


def chave_de_corte(item: ItemLista) -> tuple[str, int]:
    """Pedaços que saem da mesma barra: o mesmo perfil (e o mesmo número de vias)."""
    return (item.perfil or item.descricao, item.vias)


def planos_de_corte(
    perfis: list[ItemLista], barra_mm: int, serra_mm: int, tabela: TabelaPrecos | None = None
) -> tuple[list[PlanoDeCorte], list[Aviso]]:
    """Junta os pedaços de cada perfil e calcula as barras (otimização do corte)."""
    grupos: dict[tuple[str, int], tuple[str, list[int]]] = {}
    for item in perfis:
        nome = (
            nome_do_perfil(item.perfil, tabela, item.descricao) if item.perfil else item.descricao
        )
        grupo = grupos.setdefault(chave_de_corte(item), (nome_com_vias(nome, item.vias), []))
        grupo[1].extend([item.comprimento] * item.quantidade)
    planos: list[PlanoDeCorte] = []
    avisos: list[Aviso] = []
    for nome, pedacos in grupos.values():
        plano = otimizar_corte(nome, pedacos, barra_mm, serra_mm)
        planos.append(plano)
        if plano.maiores_que_a_barra:
            maiores = ", ".join(f"{m} mm" for m in plano.maiores_que_a_barra)
            avisos.append(
                Aviso(
                    "atencao",
                    f"{nome}: {maiores} passa da barra de {barra_mm} mm. "
                    "Use barra maior ou emende.",
                )
            )
    return planos, avisos


@dataclass
class ResultadoProjeto:
    projeto: Projeto
    resultados: list[ResultadoEstrutura | None]  # None: a estrutura tem medida errada
    erros: list[str]  # o erro de cada estrutura ("" = sem erro)
    planos_de_corte: list[PlanoDeCorte] = field(default_factory=list)  # comprando em barra
    avisos: list[Aviso] = field(default_factory=list)  # do plano de corte
    erro_aluminio: str = ""  # barra ou serra com medida errada

    @property
    def validos(self) -> list[tuple[int, ResultadoEstrutura]]:
        return [(i, r) for i, r in enumerate(self.resultados) if r is not None]

    @property
    def perfis(self) -> list[ItemLista]:
        """Os perfis de todas as estruturas (para o plano de corte e o resumo)."""
        return [item for _, r in self.validos for item in r.perfis]

    @property
    def situacao(self) -> str:
        if any(self.erros):
            return NAO_PASSA
        pior = max((_GRAVIDADE_SITUACAO[r.situacao] for _, r in self.validos), default=0)
        return next(chave for chave, valor in _GRAVIDADE_SITUACAO.items() if valor == pior)

    def nome_da_estrutura(self, indice: int) -> str:
        estrutura = self.projeto.estruturas[indice]
        return f"Estrutura {indice + 1} ({estrutura.nome})"

    def conferir(self) -> None:
        """Dá erro se alguma estrutura (ou a barra) está com medida errada."""
        for indice, erro in enumerate(self.erros):
            if erro:
                raise ErroDeCalculo(f"{self.nome_da_estrutura(indice)}: {erro}")
        if self.erro_aluminio:
            raise ErroDeCalculo(self.erro_aluminio)


def calcular_projeto(
    projeto: Projeto,
    ajustes_modelos: dict[str, dict[str, int]] | None = None,
    composicoes: dict[str, ComposicaoModelo] | None = None,
    tabela: TabelaPrecos | None = None,
) -> ResultadoProjeto:
    """Calcula todas as estruturas e, comprando em barra, o plano de corte de todas juntas.

    Não dá erro por causa de uma estrutura com medida errada: o erro fica em
    ``ResultadoProjeto.erros`` (use ``conferir()`` antes da prancha ou do orçamento).
    """
    resultados: list[ResultadoEstrutura | None] = []
    erros: list[str] = []
    for estrutura in projeto.estruturas:
        try:
            resultados.append(calcular_estrutura(estrutura, ajustes_modelos, composicoes, tabela))
            erros.append("")
        except ErroDeCalculo as erro:
            resultados.append(None)
            erros.append(str(erro))
    resultado = ResultadoProjeto(projeto, resultados, erros)
    if projeto.corte_aluminio == "barras":
        if projeto.barra_mm < 500:
            resultado.erro_aluminio = "A barra de alumínio precisa ter pelo menos 500 mm."
        elif not 0 <= projeto.serra_mm <= 20:
            resultado.erro_aluminio = "O corte da serra vai de 0 a 20 mm."
        else:
            resultado.planos_de_corte, resultado.avisos = planos_de_corte(
                resultado.perfis, projeto.barra_mm, projeto.serra_mm, tabela
            )
    return resultado
