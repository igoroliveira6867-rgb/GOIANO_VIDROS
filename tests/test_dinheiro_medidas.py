from decimal import Decimal

import pytest

from motor.dinheiro import (
    dinheiro,
    formatar_numero,
    formatar_percentual,
    formatar_reais,
    ler_numero,
    porcentagem,
)
from motor.medidas import area_m2, arredondar_para_cima, ler_medida_mm, metros


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("1.234,56", "1234.56"),
        ("1234,56", "1234.56"),
        ("1234.56", "1234.56"),
        ("R$ 80", "80"),
        (" 12,5 ", "12.5"),
        ("1.234.567", "1234567"),
        ("5%", "5"),
    ],
)
def test_ler_numero_aceita_formatos_brasileiros(texto, esperado):
    assert ler_numero(texto) == Decimal(esperado)


@pytest.mark.parametrize("texto", ["", "abc", "1,2,3", "NaN", "1" * 40, "-1e30"])
def test_ler_numero_recusa_texto_invalido(texto):
    with pytest.raises(ValueError):
        ler_numero(texto)


def test_dinheiro_arredonda_meio_centavo_para_cima():
    assert dinheiro("10.005") == Decimal("10.01")
    assert dinheiro(0.1) == Decimal("0.10")
    assert porcentagem(Decimal("284.152") * 20, 5) == Decimal("284.15")


def test_formatacao_brasileira():
    assert formatar_reais(Decimal("1234.5")) == "R$ 1.234,50"
    assert formatar_reais(Decimal("-10")) == "-R$ 10,00"
    assert formatar_reais(0) == "R$ 0,00"
    assert formatar_numero(Decimal("1234567.891"), 2) == "1.234.567,89"
    assert formatar_percentual(Decimal("5")) == "5%"
    assert formatar_percentual(Decimal("2.50")) == "2,5%"


@pytest.mark.parametrize(
    ("valor", "passo", "esperado"),
    [(1230, 50, 1250), (1250, 50, 1250), (1, 50, 50), (625, 50, 650), (1234, 0, 1234)],
)
def test_arredondar_para_cima(valor, passo, esperado):
    assert arredondar_para_cima(valor, passo) == esperado


def test_area_e_metros():
    assert area_m2(1200, 1000) == Decimal("1.2")
    assert area_m2(650, 1900) == Decimal("1.235")
    assert metros(2400) == Decimal("2.4")


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("1200", 1200), ("1.200", 1200), ("1200 mm", 1200), ("965,6", 966), ("  80 ", 80)],
)
def test_ler_medida_mm(texto, esperado):
    assert ler_medida_mm(texto) == esperado
