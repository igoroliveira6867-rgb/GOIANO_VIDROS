"""Valores em dinheiro (R$) e números digitados no padrão brasileiro.

Todo cálculo de dinheiro usa ``Decimal`` (nunca ``float``), para não ter
diferença de centavos nos orçamentos.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENTAVO = Decimal("0.01")
ZERO = Decimal("0")
CEM = Decimal("100")
MAIOR_NUMERO = Decimal(1_000_000_000)  # acima disso é dedo preso no teclado

Numero = Decimal | int | float | str


def ler_numero(texto: str) -> Decimal:
    """Lê um número digitado pelo usuário.

    Aceita vírgula ou ponto como separador decimal e ponto como separador de
    milhar: ``"1.234,56"``, ``"1234,56"``, ``"1234.56"`` e ``"R$ 80"``.
    """
    limpo = texto.strip().replace("R$", "").replace("%", "")
    limpo = limpo.replace(" ", "").replace(" ", "")
    if not limpo:
        raise ValueError("Informe um número.")
    if "," in limpo:
        # Padrão brasileiro: ponto separa milhar e vírgula separa decimais.
        limpo = limpo.replace(".", "").replace(",", ".")
    elif limpo.count(".") > 1:
        # "1.234.567" só pode ser separador de milhar.
        limpo = limpo.replace(".", "")
    try:
        numero = Decimal(limpo)
    except InvalidOperation:
        raise ValueError(f"Número inválido: {texto.strip()!r}.") from None
    if not numero.is_finite():
        raise ValueError(f"Número inválido: {texto.strip()!r}.")
    if abs(numero) >= MAIOR_NUMERO:
        raise ValueError("Número grande demais.")
    return numero


def para_decimal(valor: Numero) -> Decimal:
    """Converte ``int``, ``float``, ``str`` ou ``Decimal`` em ``Decimal``."""
    if isinstance(valor, bool):
        raise TypeError("Valor lógico (True/False) não é um número.")
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, int):
        return Decimal(valor)
    if isinstance(valor, float):
        # repr() evita a "sujeira" binária: 0.1 vira Decimal("0.1").
        return Decimal(repr(valor))
    if isinstance(valor, str):
        return ler_numero(valor)
    raise TypeError(f"Não sei converter {type(valor).__name__} em número.")


def dinheiro(valor: Numero) -> Decimal:
    """Arredonda para centavos (arredondamento comercial: 0,005 sobe)."""
    return para_decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def porcentagem(valor: Numero, percentual: Numero) -> Decimal:
    """Calcula ``percentual`` % de ``valor``, em centavos."""
    return dinheiro(para_decimal(valor) * para_decimal(percentual) / CEM)


def formatar_numero(valor: Numero, casas: int = 2) -> str:
    """Formata no padrão brasileiro: ``1234.5`` vira ``"1.234,50"``."""
    quantum = Decimal(1).scaleb(-casas)
    numero = para_decimal(valor).quantize(quantum, rounding=ROUND_HALF_UP)
    texto = f"{abs(numero):,.{casas}f}"
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"-{texto}" if numero < 0 else texto


def formatar_reais(valor: Numero) -> str:
    """Formata em reais: ``1234.5`` vira ``"R$ 1.234,50"``."""
    numero = dinheiro(valor)
    texto = f"R$ {formatar_numero(abs(numero))}"
    return f"-{texto}" if numero < 0 else texto


def formatar_percentual(valor: Numero) -> str:
    """Formata percentuais sem zeros inúteis: ``5`` vira ``"5%"``, ``2.5`` vira ``"2,5%"``."""
    numero = para_decimal(valor)
    if numero == numero.to_integral_value():
        texto = str(int(numero))
    else:
        texto = f"{numero.normalize():f}".replace(".", ",")
    return f"{texto}%"
