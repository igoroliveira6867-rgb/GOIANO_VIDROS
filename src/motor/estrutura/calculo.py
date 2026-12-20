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

``calcular_projeto`` calcula todas as estruturas do projeto e, se o alumínio é
comprado em barra, faz um plano de corte só com os pedaços de todas elas.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, field
from itertools import product

from motor.composicao import ComposicaoModelo
from motor.corte import PlanoDeCorte, otimizar_corte
from motor.erros import ErroDeCalculo
from motor.estrutura.projeto import Estrutura, Modulo, PerfilManual, Projeto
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
from motor.modelos import CATALOGO, largura_folha_correr
from motor.precos import PERFIS, TabelaPrecos, nome_ferragem

OK = "ok"
ATENCAO = "atencao"
NAO_PASSA = "nao_passa"
_GRAVIDADE_SITUACAO = {OK: 0, ATENCAO: 1, NAO_PASSA: 2}

PISO = Substrato("piso", "Piso", "bucha 6 + parafuso 4,2 × 40 (ou cola PU)", 50)
VIDRO_BANDEIRA = Substrato(
    "vidro", "Vidro da bandeira", "parafuso passante com bucha de nylon (furo no vidro)", 100
)
TUBO = Substrato(
    "tubo", "Tubo 5 × 5 da bandeira", "parafuso autobrocante 4,2 × 16", 30, curto="Tubo 5 × 5"
)
TENSAO_VIDRO_TEMPERADO = 40  # N/mm², admissível para o vidro da bandeira como viga
ALTURA_MINIMA_BANDEIRA_COM_TUBO = 200

# Onde fica cada beirada (para os perfis arrastados).
NOMES_LADO_PERFIL = {
    "cima": "em cima",
    "baixo": "embaixo",
    "esquerda": "na lateral esquerda",
    "direita": "na lateral direita",
}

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
    """Perfil arrastado para uma beirada: onde fica no desenho."""

    etiqueta: str  # A1, A2...
    perfil: str
    descricao: str
    modulo: int  # -1 = bandeira
    lado: str
    x: int
    y: int
    comprimento: int  # medida de corte (com o ajuste)
    tamanho: int  # tamanho da beirada no desenho
    vertical: bool
    posicao: int = 0  # índice em ``Modulo.perfis`` (ou ``Bandeira.perfis``)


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
    modulos: list[ModuloCalculado] = field(default_factory=list)
    paineis: list[Painel] = field(default_factory=list)
    pecas: list[Peca] = field(default_factory=list)
    perfis: list[ItemLista] = field(default_factory=list)
    ferragens: list[ItemLista] = field(default_factory=list)
    fixacoes: list[Fixacao] = field(default_factory=list)
    verificacoes: list[Verificacao] = field(default_factory=list)
    avisos: list[Aviso] = field(default_factory=list)
    perfis_colocados: list[PerfilColocado] = field(default_factory=list)  # arrastados
    conectores: list[tuple[int, int]] = field(default_factory=list)  # ferragens da bandeira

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

    def paineis_do_modulo(self, indice: int) -> list[Painel]:
        return [painel for painel in self.paineis if painel.modulo == indice]

    def verificacoes_do_modulo(self, indice: int) -> list[Verificacao]:
        return [v for v in self.verificacoes if v.modulo == indice]

    def fixacoes_do_modulo(self, indice: int) -> list[Fixacao]:
        return [f for f in self.fixacoes if f.modulo == indice]


# ---------------------------------------------------------------------------
# Folhas que correm (cargas no trilho)
# ---------------------------------------------------------------------------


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


def _roldanas(x: float, folha: FolhaMovel, distancia: int) -> list[tuple[float, float]]:
    d = min(distancia, folha.largura / 4)
    metade = folha.peso_kg / 2
    return [(x + d, metade), (x + folha.largura - d, metade)]


def configuracoes_de_carga(
    folhas: list[FolhaMovel], distancia_roldana: int
) -> list[list[tuple[float, float]]]:
    """Posições das folhas a testar. Cada configuração: lista de (posição, kgf)."""
    if not folhas:
        return [[]]
    if len(folhas) <= 2:
        passo = 20 if len(folhas) == 1 else 40
        opcoes = [_posicoes(f.x_min, f.x_max, passo) for f in folhas]
        configuracoes = []
        for xs in product(*opcoes):
            cargas: list[tuple[float, float]] = []
            for x, folha in zip(xs, folhas, strict=True):
                cargas.extend(_roldanas(x, folha, distancia_roldana))
            configuracoes.append(cargas)
        return configuracoes
    # Muitas folhas (Light Holder): fechadas, ou todas juntas em qualquer ponto.
    fechadas: list[tuple[float, float]] = []
    for folha in folhas:
        fechadas.extend(_roldanas(folha.x_fechada, folha, distancia_roldana))
    configuracoes = [fechadas]
    inicio = min(f.x_min for f in folhas)
    fim = max(f.x_max for f in folhas)
    for x in _posicoes(inicio, fim, 25):
        juntas: list[tuple[float, float]] = []
        for folha in folhas:
            juntas.extend(
                _roldanas(min(max(x, folha.x_min), folha.x_max), folha, distancia_roldana)
            )
        configuracoes.append(juntas)
    return configuracoes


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


def reacoes_nos_parafusos(
    posicoes: tuple[int, ...], cargas: list[tuple[float, float]], q: float, comprimento: int
) -> list[float]:
    """Força em cada parafuso (kgf): cada carga dividida entre os dois vizinhos.

    ``q`` é o peso próprio do trilho (kgf/mm), dividido pela faixa de cada parafuso.
    """
    reacoes = [0.0] * len(posicoes)
    for x, carga in cargas:
        if x <= posicoes[0]:
            reacoes[0] += carga
        elif x >= posicoes[-1]:
            reacoes[-1] += carga
        else:
            k = bisect_right(posicoes, x) - 1
            a, b = posicoes[k], posicoes[k + 1]
            reacoes[k] += carga * (b - x) / (b - a)
            reacoes[k + 1] += carga * (x - a) / (b - a)
    if q:
        for k, posicao in enumerate(posicoes):
            esquerda = posicao if k == 0 else (posicao - posicoes[k - 1]) / 2
            direita = (
                comprimento - posicao if k == len(posicoes) - 1 else (posicoes[k + 1] - posicao) / 2
            )
            reacoes[k] += q * (esquerda + direita)
    return reacoes


def flecha_viga_apoiada(
    vao: float, cargas: list[tuple[float, float]], q: float, ei: float
) -> float:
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


def momento_maximo(vao: float, cargas: list[tuple[float, float]], q: float) -> float:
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
        self.juncao = estrutura.bandeira.juncao if estrutura.bandeira else ""
        # O tubo da junção ocupa a parte de baixo da bandeira.
        self.altura_tubo = TUBO_BANDEIRA.altura_mm if self.juncao == "tubo" else 0
        self.r = ResultadoEstrutura(
            estrutura, self.p, altura_modulos=estrutura.altura - self.altura_bandeira
        )
        self.folhas_moveis: dict[int, list[FolhaMovel]] = {}
        self.perfis: list[ItemLista] = []
        self.ferragens: dict[str, int] = {}  # chave da ferragem -> quantidade
        self.larguras: list[int] = []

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
        self.larguras = larguras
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
        self._agrupar_pecas()
        self._listas()
        self._fixacoes()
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

    def _ferragem(self, chave: str, quantidade: int) -> None:
        if quantidade > 0:
            self.ferragens[chave] = self.ferragens.get(chave, 0) + quantidade

    def _perfil(
        self,
        descricao: str,
        comprimento: int,
        quantidade: int = 1,
        perfil: str = "",
        vias: int = 1,
        manual: bool = False,
    ) -> None:
        """Um perfil da lista. Os automáticos ficam de fora se a pessoa escolheu
        "só os que eu arrastar"."""
        if not manual and self.e.aluminio == "manual":
            return
        if comprimento > 0 and quantidade > 0:
            self.perfis.append(
                ItemLista(descricao, quantidade, comprimento, perfil, vias=vias, manual=manual)
            )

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
        self._perfil("Perfil U de piso (vidro fixo)", largura, perfil="perfil_u")
        if not self.e.bandeira:
            self._perfil("Perfil U de cima (vidro fixo)", largura, perfil="perfil_u")
        elif self.juncao == "tubo":
            self._perfil("Perfil U de cima (vidro fixo, preso no tubo)", largura, perfil="perfil_u")
        elif self.juncao == "perfil_u":
            self._perfil(
                "Perfil U de junção com a bandeira (vidro fixo)", largura, perfil="perfil_u"
            )
        # junção "ferragens": o vidro fixo prende na bandeira pelos conectores (_bandeira)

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
        self._composicao(composicao)

    def _composicao(self, composicao) -> None:
        """Perfis e ferragens que a composição do modelo deu."""
        for trecho in composicao.perfis:
            descricao = trecho.descricao or self.nome_perfil(trecho.perfil)
            self._perfil(descricao, trecho.comprimento_mm, trecho.quantidade, trecho.perfil)
        for uso in composicao.ferragens:
            self._ferragem(uso.ferragem, uso.quantidade)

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
            f"Trilho superior Light Holder ({n} vias)", largura, perfil="lh_superior", vias=n
        )
        self._perfil(
            f"Trilho inferior Light Holder 7 mm ({n} vias)", largura, perfil="lh_inferior", vias=n
        )
        self._perfil(
            "Leito Light Holder para vidro (embaixo de cada folha)", folha, n, perfil="lh_leito"
        )
        self._ferragem("rodizio_lh", 2 * n)
        self._ferragem("guia_lh", 2 * n)
        self._ferragem("puxador", max(1, n // 2))
        self._ferragem("fechadura_correr", 1)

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
        self._composicao(composicao)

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
        self._perfil("Perfil U de cima (bandeira)", self.e.largura, perfil="perfil_u")
        self._perfil("Perfil U das laterais (bandeira)", faixa, 2, perfil="perfil_u")
        if self.juncao == "tubo":
            self._perfil(
                "Tubo 5 × 5 cm entre a bandeira e as peças de baixo",
                self.e.largura,
                perfil="tubo_50x50",
            )
            self._perfil(
                "Perfil U de baixo da bandeira (em cima do tubo)", self.e.largura, perfil="perfil_u"
            )
        elif self.juncao == "ferragens":
            self._conectores()

    def _conectores(self) -> None:
        """Ferragens que prendem cada vidro fixo de baixo na bandeira."""
        bandeira = self.e.bandeira
        fixos = {m.indice for m in self.r.modulos if m.tipo.chave == "fixo"}
        for painel in self.r.paineis:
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
                self.r.conectores.append((painel.x + posicao, self.r.altura_modulos))
            self._ferragem(bandeira.ferragem, n)

    def _perfis_arrastados(self) -> None:
        """Perfis que a pessoa arrastou para as beiradas das peças e da bandeira."""
        e = self.e
        altura = self.r.altura_modulos
        beiradas: list[tuple[int, int, PerfilManual, tuple[int, int, int, bool], str]] = []
        x = 0
        for indice, (modulo, largura) in enumerate(zip(e.modulos, self.larguras, strict=True)):
            for posicao, manual in enumerate(modulo.perfis):
                beirada = _beirada(manual.lado, x, 0, largura, altura)
                onde = f"{NOMES_LADO_PERFIL[manual.lado]} da peça {indice + 1}"
                beiradas.append((indice, posicao, manual, beirada, onde))
            x += largura
        if e.bandeira:
            base = altura + self.altura_tubo
            for posicao, manual in enumerate(e.bandeira.perfis):
                beirada = _beirada(manual.lado, 0, base, e.largura, e.altura - base)
                onde = f"{NOMES_LADO_PERFIL[manual.lado]} da bandeira"
                beiradas.append((-1, posicao, manual, beirada, onde))
        numero_perfil = 0
        for indice, posicao, manual, (x0, y0, tamanho, vertical), onde in beiradas:
            comprimento = tamanho + manual.ajuste_mm
            if comprimento <= 0:
                continue
            numero_perfil += 1
            etiqueta = f"A{numero_perfil}"
            descricao = f"{self.nome_perfil(manual.perfil)} {onde}"
            self._perfil(
                f"{etiqueta} · {descricao}", comprimento, perfil=manual.perfil, manual=True
            )
            self.r.perfis_colocados.append(
                PerfilColocado(
                    etiqueta,
                    manual.perfil,
                    descricao,
                    indice,
                    manual.lado,
                    x0,
                    y0,
                    comprimento,
                    tamanho,
                    vertical,
                    posicao,
                )  # fmt: skip
            )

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
                painel = self.r.paineis[i]
                self.r.paineis[i] = Painel(**{**painel.__dict__, "codigo": codigo})

    def _listas(self) -> None:
        juntos: dict[tuple[str, int, str, int, bool], int] = {}
        for item in self.perfis:
            chave = (item.descricao, item.comprimento, item.perfil, item.vias, item.manual)
            juntos[chave] = juntos.get(chave, 0) + item.quantidade
        self.r.perfis = [
            ItemLista(d, q, c, p, vias=v, manual=m) for (d, c, p, v, m), q in juntos.items()
        ]
        self.r.ferragens = [
            ItemLista(self.nome_ferragem(chave), q, ferragem=chave)
            for chave, q in self.ferragens.items()
        ]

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
        capacidade = self._capacidade(substrato)
        folhas = self.folhas_moveis.get(m.indice, [])
        paineis = self.r.paineis_do_modulo(m.indice)
        altura_folhas = max((pa.altura for pa in paineis), default=m.altura)
        peso_pendurado = sum(f.peso_kg for f in folhas) if m.peso_em_cima else 0.0
        q_trilho = self.perfil.peso_kg_m / 1000
        configuracoes = (
            configuracoes_de_carga(folhas, p.distancia_roldana) if m.peso_em_cima else [[]]
        )
        q_horizontal = p.pressao_kgf_m2 / 1_000_000 * altura_folhas / 2  # kgf por mm de trilho

        def forcas(n: int) -> tuple[tuple[int, ...], float, float, float]:
            posicoes = _posicoes_com_quantidade(m.largura, n, p.borda_trilho)
            passo = (posicoes[-1] - posicoes[0]) / (n - 1)
            vertical = max(
                max(reacoes_nos_parafusos(posicoes, cargas, q_trilho, m.largura))
                for cargas in configuracoes
            )
            horizontal = q_horizontal * max(passo, passo / 2 + p.borda_trilho)
            return posicoes, passo, vertical, horizontal

        n_minimo, _, _ = distribuir_parafusos(m.largura, p.espacamento_cima, p.borda_trilho)
        n = n_minimo
        posicoes, passo, vertical, horizontal = forcas(n)
        anterior = None
        while p.fator_seguranca * math.hypot(vertical, horizontal) > capacidade:
            if (m.largura - 2 * p.borda_trilho) / n < p.espacamento_minimo:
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
            flecha = max(
                self._flecha_entre_parafusos(posicoes, cargas, q_trilho, ei)
                for cargas in configuracoes
            )
            linhas.append(f"Entre os parafusos o trilho desce no máximo {numero(flecha, 2)} mm.")
        self.r.fixacoes.append(
            Fixacao(
                local,
                m.indice,
                substrato,
                n,
                round(passo),
                p.borda_trilho,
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
    def _flecha_entre_parafusos(posicoes, cargas, q: float, ei: float) -> float:
        maior = 0.0
        for a, b in zip(posicoes, posicoes[1:], strict=False):
            no_vao = [(x - a, c) for x, c in cargas if a < x < b]
            maior = max(maior, flecha_viga_apoiada(b - a, no_vao, q, ei))
        return maior

    def _trilho_suspenso(self, m: ModuloCalculado) -> None:
        """Trilho sem laje em cima: preso no vidro da bandeira ou só nas pontas."""
        p = self.p
        na_bandeira = m.apoio == "bandeira"
        folhas = self.folhas_moveis.get(m.indice, [])
        configuracoes = (
            configuracoes_de_carga(folhas, p.distancia_roldana) if m.peso_em_cima else [[]]
        )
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
        flecha = max(flecha_viga_apoiada(vao, c, q, ei) for c in configuracoes)
        momento = max(momento_maximo(vao, c, q) for c in configuracoes)
        tensao = momento * GRAVIDADE / modulo_resistente
        reacao = (
            max(
                max(
                    sum(c * (vao - x) / vao for x, c in cargas), sum(c * x / vao for x, c in cargas)
                )
                for cargas in configuracoes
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
            vertical = max(
                max(reacoes_nos_parafusos(posicoes, cargas, q_trilho, vao))
                for cargas in configuracoes
            )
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
        ultimo = len(self.r.modulos) - 1
        for lado, na_parede in (("esquerda", m.indice == 0), ("direita", m.indice == ultimo)):
            titulo = self._titulo(m, f"Ponta {lado} do trilho")
            if na_parede and na_bandeira:
                self.carga_bandeira_lateral[lado] += reacao
                continue  # entra nos parafusos das laterais da bandeira
            if not na_parede:
                vizinho = self.r.modulos[m.indice - 1 if lado == "esquerda" else m.indice + 1]
                self.r.verificacoes.append(
                    Verificacao(
                        titulo,
                        ATENCAO,
                        f"Ponta em cima do vizinho ({vizinho.tipo.nome.lower()}): até "
                        f"{numero(reacao)} kgf",
                        (
                            f"Esta ponta do trilho não encosta na parede: até {numero(reacao)} kgf "
                            f"descem pelo módulo vizinho ({vizinho.tipo.nome.lower()}) até o piso.",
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

    def _perfil_de_cima(
        self,
        m: ModuloCalculado,
        substrato: Substrato | None = None,
        local: str = "Perfil U de cima",
    ) -> None:
        """Perfil U de cima do vidro fixo: só vento/empurrão (o peso fica no piso)."""
        p, substrato = self.p, substrato or self.cima
        n, passo, posicoes = distribuir_parafusos(m.largura, p.espacamento_cima, p.borda_trilho)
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

    def _piso(self, m: ModuloCalculado) -> None:
        p = self.p
        if m.tipo.chave == "pivotante":
            return  # o pivô de baixo é chumbado no piso
        if m.tipo.chave.startswith("janela"):
            local = "Trilho de baixo (peitoril)"
        elif m.tipo.chave == "light_holder":
            local = "Trilho de baixo (7 mm)"
        else:
            local = "Perfil U de piso"
        n, passo, posicoes = distribuir_parafusos(m.largura, p.espacamento_piso, p.borda_trilho)
        self.r.fixacoes.append(
            Fixacao(
                local,
                m.indice,
                PISO,
                n,
                passo,
                p.borda_trilho,
                m.x,
                0,
                m.largura,
                False,
                posicoes,
                f"espaçamento máximo de {centimetros(p.espacamento_piso)}",
            )  # fmt: skip
        )

    def _laterais(self) -> None:
        if not self.r.modulos:
            return
        p, substrato = self.p, self.lateral
        capacidade = self._capacidade(substrato)
        for lado, m in (("esquerda", self.r.modulos[0]), ("direita", self.r.modulos[-1])):
            if m.tipo.chave == "pivotante":
                continue  # porta encostada na parede: só o batente/fechadura
            paineis = self.r.paineis_do_modulo(m.indice)
            if not paineis:
                continue
            painel = (
                min(paineis, key=lambda pa: pa.x)
                if lado == "esquerda"
                else max(paineis, key=lambda pa: pa.x + pa.largura)
            )
            n, passo, posicoes = distribuir_parafusos(
                m.altura, p.espacamento_lateral, p.borda_lateral
            )
            # Vento/empurrão: metade da largura do vidro encostado na parede.
            q = p.pressao_kgf_m2 / 1_000_000 * painel.largura / 2  # kgf/mm de altura
            forca = q * max(passo, passo / 2 + p.borda_lateral)
            while p.fator_seguranca * forca > capacidade and passo > p.espacamento_minimo:
                n += 1
                posicoes = _posicoes_com_quantidade(m.altura, n, p.borda_lateral)
                passo = round((posicoes[-1] - posicoes[0]) / (n - 1))
                forca = q * max(passo, passo / 2 + p.borda_lateral)
            x = 0 if lado == "esquerda" else self.e.largura
            situacao = OK if p.fator_seguranca * forca <= capacidade else NAO_PASSA
            self.r.fixacoes.append(
                Fixacao(
                    f"Lateral {lado}",
                    m.indice,
                    substrato,
                    n,
                    passo,
                    p.borda_lateral,
                    x,
                    0,
                    m.altura,
                    True,
                    posicoes,
                    f"espaçamento máximo de {centimetros(p.espacamento_lateral)}",
                )  # fmt: skip
            )
            self.r.verificacoes.append(
                Verificacao(
                    f"Lateral {lado} – módulo {m.indice + 1} ({m.tipo.nome})",
                    situacao,
                    f"{n} parafusos a cada {centimetros(passo)} na parede",
                    (
                        f"Perfil da lateral {lado} ({numero(m.altura / 1000, 2)} m) preso em "
                        f"{substrato.nome.lower()}, {substrato.fixador}.",
                        f"Cada parafuso recebe {numero(forca)} kgf de vento/empurrão "
                        f"(× {numero(p.fator_seguranca)} = {numero(p.fator_seguranca * forca)} "
                        f"kgf; limite {numero(capacidade, 0)} kgf).",
                    ),
                    m.indice,
                )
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
            por_modulo: list[list[list[tuple[float, float]]]] = []
            penduradas: list[FolhaMovel] = []
            for m in dentro:
                folhas = self.folhas_moveis.get(m.indice, [])
                if m.apoio == "tubo" and m.peso_em_cima and folhas:
                    penduradas.extend(folhas)
                    desloca = m.x - inicio
                    por_modulo.append(
                        [
                            [(xc + desloca, carga) for xc, carga in cargas]
                            for cargas in configuracoes_de_carga(folhas, p.distancia_roldana)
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
        capacidade = self._capacidade(self.lateral)
        linhas = [f"Bandeira: {numero(peso)} kg de vidro."]
        if self.juncao == "tubo":
            resto = 0.0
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
            carga = resto / 2 + self.carga_bandeira_lateral.get(lado, 0.0)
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
        resumo = f"{numero(peso)} kg; parafusos nas laterais: {quantidades[0]} e {quantidades[1]}"
        self.r.verificacoes.append(Verificacao("Bandeira", situacao, resumo, tuple(linhas), -1))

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


def _beirada(lado: str, x: int, y: int, largura: int, altura: int) -> tuple[int, int, int, bool]:
    """Início (x, y), tamanho e se é em pé, da beirada de um retângulo."""
    if lado == "cima":
        return x, y + altura, largura, False
    if lado == "baixo":
        return x, y, largura, False
    if lado == "esquerda":
        return x, y, altura, True
    return x + largura, y, altura, True


def _amostra(itens: list, maximo: int) -> list:
    if len(itens) <= maximo:
        return itens
    passo = (len(itens) - 1) / (maximo - 1)
    return [itens[round(i * passo)] for i in range(maximo)]


def _combinar(
    por_modulo: list[list[list[tuple[float, float]]]], limite: int = 1500
) -> list[list[tuple[float, float]]]:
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
