"""Tabelas do projeto estrutural: tipos de módulo, paredes e tetos, perfis e parâmetros.

Os números daqui são VALORES DE REFERÊNCIA para uma conferência rápida na
vidraçaria, não um cálculo de engenheiro. Confira sempre o catálogo do fabricante
do kit, da bucha e do perfil (e a NBR 7199 para o vidro). Todos podem ser
trocados no projeto (parâmetros) sem mexer no código.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

from motor.modelos import CATALOGO, Parametro

# Vidro temperado: 2,5 kg por m² a cada mm de espessura (8 mm = 20 kg/m²).
PESO_VIDRO_KG_M2_POR_MM = 2.5
GRAVIDADE = 9.80665  # 1 kgf = 9,80665 N
MODULO_ELASTICIDADE_ALUMINIO = 70_000  # N/mm²


# ---------------------------------------------------------------------------
# Onde os parafusos entram (teto, parede, piso)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Substrato:
    chave: str
    nome: str
    fixador: str  # o parafuso e a bucha considerados
    carga_kgf: float  # carga de trabalho recomendada por parafuso
    aguenta_peso: bool = True  # False: só serve para guia (forro)
    observacao: str = ""
    curto: str = ""  # nome curto para tabelas e desenho

    @property
    def nome_curto(self) -> str:
        return self.curto or self.nome.split(" (")[0]


_SUBSTRATOS = (
    Substrato(
        "concreto",
        "Concreto (laje, viga, verga)",
        "bucha 8 + parafuso 4,8 × 50",
        80,
        curto="Concreto",
    ),
    Substrato(
        "tijolo_macico",
        "Tijolo maciço ou bloco de concreto",
        "bucha 8 + parafuso 4,8 × 50",
        50,
        curto="Tijolo maciço",
    ),
    Substrato(
        "tijolo_furado",
        "Tijolo furado ou bloco cerâmico",
        "bucha 8 longa + parafuso 4,8 × 60",
        20,
        observacao="Para segurar peso, prefira bucha química ou chumbador.",
        curto="Tijolo furado",
    ),
    Substrato("madeira", "Madeira maciça", "parafuso para madeira 4,8 × 50", 40, curto="Madeira"),
    Substrato(
        "metalon",
        "Metalon ou estrutura de aço",
        "parafuso autobrocante 4,8 × 19",
        40,
        curto="Metalon",
    ),
    Substrato(
        "forro",
        "Forro de gesso, drywall ou PVC",
        "bucha para drywall (basculante)",
        8,
        aguenta_peso=False,
        observacao="Forro não segura peso: só guia. Prenda na estrutura do forro.",
        curto="Forro",
    ),
)
SUBSTRATOS: dict[str, Substrato] = {s.chave: s for s in _SUBSTRATOS}


def obter_substrato(chave: str) -> Substrato:
    return SUBSTRATOS.get(chave, SUBSTRATOS["concreto"])


# ---------------------------------------------------------------------------
# Perfil do trilho/travessa (para o trilho preso só nas pontas)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PerfilTrilho:
    chave: str
    nome: str
    inercia_cm4: float  # momento de inércia (flexão para baixo)
    modulo_cm3: float  # módulo resistente
    peso_kg_m: float
    altura_mm: int = 0  # altura do perfil (o tubo da bandeira ocupa essa altura)


_PERFIS = (
    PerfilTrilho("kit", "Trilho superior de kit (aproximado)", 9.0, 3.5, 1.25),
    PerfilTrilho("light_holder", "Trilho Light Holder (aproximado)", 10.0, 4.0, 1.2),
    PerfilTrilho("tubo_50x30", "Tubo de alumínio 50 × 30 × 1,5 mm", 7.9, 3.2, 0.62, 50),
    PerfilTrilho("tubo_50x50", "Tubo de alumínio 50 × 50 × 1,5 mm", 11.4, 4.57, 0.79, 50),
    PerfilTrilho("tubo_76x38", "Tubo de alumínio 76 × 38 × 1,6 mm", 27.1, 7.1, 0.96, 76),
    PerfilTrilho("tubo_100x50", "Tubo de alumínio 100 × 50 × 2 mm", 77.5, 15.5, 1.58, 100),
)
PERFIS_TRILHO: dict[str, PerfilTrilho] = {p.chave: p for p in _PERFIS}

# Tubo entre a bandeira e as peças de baixo (junção "tubo"): o de 5 × 5 cm.
TUBO_BANDEIRA = PERFIS_TRILHO["tubo_50x50"]


def obter_perfil(chave: str) -> PerfilTrilho:
    return PERFIS_TRILHO.get(chave, PERFIS_TRILHO["kit"])


# ---------------------------------------------------------------------------
# Parâmetros do cálculo (podem ser trocados em cada projeto)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Parametros:
    fator_seguranca: float = 1.5  # sobre o peso (batidas, gente empurrando)
    espacamento_cima: int = 400  # mm, máximo entre parafusos do trilho/perfil de cima
    espacamento_lateral: int = 500  # mm, máximo entre parafusos das laterais
    espacamento_piso: int = 500  # mm, máximo entre parafusos no piso
    espacamento_minimo: int = 150  # mm: mais perto que isso não adianta pôr parafuso
    borda_trilho: int = 50  # mm do primeiro parafuso até a ponta do trilho
    borda_lateral: int = 100  # mm do primeiro parafuso até a ponta do perfil lateral
    pressao_kgf_m2: float = 30  # vento e empurrão no vidro (use 60+ em fachada)
    distancia_roldana: int = 100  # mm da roldana até a borda da folha
    capacidade_roldanas_kg: float = 80  # peso máximo por folha no kit de correr
    capacidade_light_holder_kg: float = 150  # peso máximo por folha no Light Holder
    capacidade_pivo_kg: float = 100  # peso máximo da porta no kit pivô
    distancia_pivo: int = 70  # mm do eixo do pivô até a borda da porta
    flecha_divisor: int = 500  # flecha máxima do trilho: vão / 500 ...
    flecha_maxima: float = 4.0  # ... e nunca mais que 4 mm
    tensao_aluminio: float = 70  # N/mm², tensão admissível no perfil
    # Silicone acético, o que a vidraçaria usa (Siloc e Soudal). As chaves "pu" são de quando
    # a conta era de um selante de poliuretano; ficam assim porque estão nos projetos salvos.
    # A ficha do Siloc dá 0,6 MPa (uns 6 kgf/cm²) até rasgar. Para o empurrão (que vem e
    # passa) conta 1/7 disso; para peso pendurado o tempo todo, quase nada, porque a cola vai
    # escorrendo: a mesma proporção das fachadas com silicone estrutural (20 e 1 psi).
    pu_cordao: int = 8  # mm, largura colada do cordão
    pu_empurrao_kgf_cm2: float = 0.85
    pu_peso_kgf_cm2: float = 0.04
    pu_metros_por_tubo: float = 3.5  # cordão de 8 mm, tubo de 280 ml (ficha do Siloc)
    atrito: float = 0.3  # perfil solto no piso: quanto do peso segura para o lado
    vidro_lado_maior: int = 3600  # mm, maior peça que a temperadora faz
    vidro_lado_menor: int = 2400

    @classmethod
    def com_ajustes(cls, ajustes: dict | None) -> Parametros:
        """Padrões, trocados pelos valores do projeto (ignora chaves desconhecidas)."""
        valores = {}
        for campo in fields(cls):
            if ajustes and campo.name in ajustes:
                try:
                    valor = parametro_no_limite(campo.name, float(ajustes[campo.name]))
                except (TypeError, ValueError):
                    continue
                valores[campo.name] = int(valor) if campo.type == "int" else valor
        return cls(**valores)


ROTULOS_PARAMETROS: dict[str, tuple[str, str]] = {
    "fator_seguranca": ("Fator de segurança sobre o peso", "×"),
    "espacamento_cima": ("Espaçamento máximo dos parafusos de cima", "mm"),
    "espacamento_lateral": ("Espaçamento máximo dos parafusos das laterais", "mm"),
    "espacamento_piso": ("Espaçamento máximo dos parafusos do piso", "mm"),
    "borda_trilho": ("Do 1º parafuso até a ponta do trilho", "mm"),
    "pressao_kgf_m2": ("Vento e empurrão no vidro", "kgf/m²"),
    "distancia_roldana": ("Da roldana até a borda da folha", "mm"),
    "capacidade_roldanas_kg": ("Peso máximo por folha (roldanas do kit)", "kg"),
    "capacidade_light_holder_kg": ("Peso máximo por folha (Light Holder)", "kg"),
    "capacidade_pivo_kg": ("Peso máximo da porta (kit pivô)", "kg"),
    "distancia_pivo": ("Do eixo do pivô até a borda da porta", "mm"),
    "pu_cordao": ("Largura do cordão de silicone", "mm"),
    "pu_empurrao_kgf_cm2": ("Silicone: quanto segura de empurrão", "kgf/cm²"),
    "pu_peso_kgf_cm2": ("Silicone: quanto segura de peso", "kgf/cm²"),
    "pu_metros_por_tubo": ("Metros de cordão por tubo de silicone", "m"),
    "atrito": ("Perfil solto no piso: atrito", "× o peso"),
}

# Fora disto o número foi digitado errado (0,4 ou 40 num espaçamento em mm, por exemplo) e a
# conta sairia sem sentido, ou nem sairia.
LIMITES_PARAMETROS: dict[str, tuple[float, float]] = {
    "fator_seguranca": (1, 10),
    "espacamento_cima": (100, 2000),
    "espacamento_lateral": (100, 2000),
    "espacamento_piso": (100, 2000),
    "borda_trilho": (10, 500),
    "pressao_kgf_m2": (1, 1000),
    "distancia_roldana": (10, 1000),
    "capacidade_roldanas_kg": (1, 5000),
    "capacidade_light_holder_kg": (1, 5000),
    "capacidade_pivo_kg": (1, 5000),
    "distancia_pivo": (10, 500),
    "pu_cordao": (1, 100),
    "pu_empurrao_kgf_cm2": (0.01, 50),
    "pu_peso_kgf_cm2": (0.01, 10),
    "pu_metros_por_tubo": (0.5, 100),
    "atrito": (0.01, 1),
}


def parametro_no_limite(chave: str, valor: float) -> float:
    """O valor, trazido para dentro do limite. ``ValueError`` se não for um número."""
    if not math.isfinite(valor):
        raise ValueError(f"{chave}: {valor}")
    minimo, maximo = LIMITES_PARAMETROS.get(chave, (-math.inf, math.inf))
    return min(max(valor, minimo), maximo)


# ---------------------------------------------------------------------------
# Tipos de módulo (as peças que se arrastam para o vão)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TipoModulo:
    chave: str
    nome: str
    descricao: str
    catalogo: str = ""  # modelo do orçamento com as mesmas folgas (Ajustes > Modelos)
    correr: bool = False  # tem trilho em cima e folhas que correm
    peso_em_cima: bool = False  # padrão: folhas penduradas no trilho de cima
    folhas_padrao: int = 1
    folhas_min: int = 1
    folhas_max: int = 1
    largura_minima: int = 200
    parametros_extras: tuple[Parametro, ...] = ()

    @property
    def parametros(self) -> tuple[Parametro, ...]:
        base = CATALOGO[self.catalogo].parametros if self.catalogo else ()
        return (*base, *self.parametros_extras)

    def valores_parametros(self, ajustes: dict | None = None) -> dict[str, int]:
        valores = {p.chave: p.padrao for p in self.parametros}
        for chave, valor in (ajustes or {}).items():
            if chave in valores:
                valores[chave] = int(valor)
        return valores


JUNTA = Parametro("junta", "Espaço entre vidros lado a lado", 3)

_TIPOS = (
    TipoModulo(
        "light_holder",
        "Light Holder",
        "Porta de correr de várias folhas sem furos no vidro: as folhas correm "
        "em rodízios no trilho de baixo (7 mm) e o trilho de cima só guia.",
        correr=True,
        peso_em_cima=False,
        folhas_padrao=4,
        folhas_min=2,
        folhas_max=8,
        largura_minima=600,
        parametros_extras=(
            Parametro("transpasse", "Transpasse entre folhas (Light Holder)", 50),
            Parametro("desconto_altura", "Desconto na altura das folhas (Light Holder)", 70),
        ),
    ),
    TipoModulo(
        "correr_2f",
        "Porta de correr 2 folhas",
        "Uma folha fixa e uma que corre pendurada no trilho de cima.",
        catalogo="porta_correr_2f",
        correr=True,
        peso_em_cima=True,
        folhas_padrao=2,
        folhas_min=2,
        folhas_max=2,
        largura_minima=600,
    ),
    TipoModulo(
        "correr_4f",
        "Porta de correr 4 folhas",
        "Duas folhas fixas nas pontas e duas que correm no meio, penduradas no trilho de cima.",
        catalogo="porta_correr_4f",
        correr=True,
        peso_em_cima=True,
        folhas_padrao=4,
        folhas_min=4,
        folhas_max=4,
        largura_minima=1200,
    ),
    TipoModulo(
        "pivotante",
        "Porta pivotante",
        "Porta que gira num pivô no piso e outro em cima.",
        catalogo="porta_pivotante",
        largura_minima=500,
    ),
    TipoModulo(
        "janela_2f",
        "Janela 2 folhas",
        "Janela de correr: uma folha fixa e uma de correr.",
        catalogo="janela_2f",
        correr=True,
        peso_em_cima=True,
        folhas_padrao=2,
        folhas_min=2,
        folhas_max=2,
        largura_minima=500,
    ),
    TipoModulo(
        "janela_4f",
        "Janela 4 folhas",
        "Janela de correr: duas fixas nas pontas e duas de correr no meio.",
        catalogo="janela_4f",
        correr=True,
        peso_em_cima=True,
        folhas_padrao=4,
        folhas_min=4,
        folhas_max=4,
        largura_minima=1000,
    ),
    TipoModulo(
        "fixo",
        "Vidro fixo",
        "Vidro parado, em perfil U. Pode ser dividido em vários vidros lado a lado.",
        catalogo="vidro_fixo",
        folhas_padrao=1,
        folhas_min=1,
        folhas_max=6,
        parametros_extras=(JUNTA,),
    ),
)
TIPOS_MODULO: dict[str, TipoModulo] = {t.chave: t for t in _TIPOS}

# A bandeira (vidro fixo em cima das portas) tem folgas próprias.
PARAMETROS_BANDEIRA = (
    Parametro("folga", "Folga total na largura e na altura (bandeira)", 10),
    Parametro("junta", "Espaço entre os vidros da bandeira", 3),
)


def valores_bandeira(ajustes: dict | None = None) -> dict[str, int]:
    valores = {p.chave: p.padrao for p in PARAMETROS_BANDEIRA}
    for chave, valor in (ajustes or {}).items():
        if chave in valores:
            valores[chave] = int(valor)
    return valores
