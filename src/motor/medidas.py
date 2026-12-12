"""Medidas em milímetros (como se pede vidro na temperadora) e áreas em m²."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from motor.dinheiro import formatar_numero, ler_numero

MM2_POR_M2 = Decimal(1_000_000)
MM_POR_M = Decimal(1_000)


def arredondar_para_cima(valor_mm: int, passo_mm: int) -> int:
    """Arredonda para cima até o próximo múltiplo de ``passo_mm``.

    Com passo de 50 mm (5 cm): 1230 vira 1250 e 1250 continua 1250.
    Passo 0 desliga o arredondamento.
    """
    if passo_mm <= 0:
        return valor_mm
    return -(-valor_mm // passo_mm) * passo_mm


def area_m2(largura_mm: int, altura_mm: int) -> Decimal:
    """Área em metros quadrados de uma peça medida em milímetros."""
    return Decimal(largura_mm) * Decimal(altura_mm) / MM2_POR_M2


def metros(comprimento_mm: int) -> Decimal:
    """Converte milímetros em metros."""
    return Decimal(comprimento_mm) / MM_POR_M


def ler_medida_mm(texto: str) -> int:
    """Lê uma medida digitada em milímetros (``"1200"`` ou ``"1.200"``)."""
    limpo = texto.strip().lower().removesuffix("mm").strip()
    if limpo.count(".") == 1 and "," not in limpo:
        inteiro, _, resto = limpo.partition(".")
        if len(resto) == 3 and inteiro.isdigit() and resto.isdigit():
            limpo = inteiro + resto  # "1.200" é milhar, não decimal.
    numero = ler_numero(limpo)
    return int(numero.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def formatar_area(area: Decimal) -> str:
    """Formata uma área: ``Decimal("1.3")`` vira ``"1,30 m²"``."""
    return f"{formatar_numero(area, 2)} m²"


def formatar_metros(comprimento_m: Decimal) -> str:
    """Formata um comprimento: ``Decimal("4.4")`` vira ``"4,40 m"``."""
    return f"{formatar_numero(comprimento_m, 2)} m"
