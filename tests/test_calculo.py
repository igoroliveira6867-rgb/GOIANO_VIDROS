from datetime import date
from decimal import Decimal

import pytest

from motor import (
    Cliente,
    ErroDeCalculo,
    ItemOrcamento,
    Orcamento,
    Regras,
    calcular_item,
    calcular_orcamento,
    tabela_exemplo,
)

D = Decimal


@pytest.fixture
def tabela():
    return tabela_exemplo()


@pytest.fixture
def regras():
    return Regras()


def test_janela_2_folhas_conferida_a_mao(tabela, regras):
    """Mesma conta que a equipe faria no papel, com os preços de exemplo."""
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000})
    r = calcular_item(item, tabela, regras)

    # Folhas 625 × 985 e 625 × 965 são cobradas como 650 × 1000 (múltiplos de 5 cm).
    assert [(p.largura_cobrada_mm, p.altura_cobrada_mm) for p in r.pecas] == [(650, 1000)] * 2
    assert r.area_cobrada_m2 == D("1.30")
    assert r.custo_vidro == D("182.00")  # 1,30 m² × R$ 140
    # Trilho superior 1,2 m × 38 + inferior 1,2 m × 34 + capa 1,2 m × 12
    # + perfil U 2 m × 14 + transpasse 0,965 m × 20
    assert r.custo_aluminio == D("148.10")
    assert r.custo_ferragens == D("61.00")  # 2 roldanas × 18 + trinco 25
    assert r.custo_materiais == D("391.10")
    assert r.margem == D("234.66")  # 60%
    assert r.mao_de_obra == D("80.00")  # 1,30 × 60 = 78, mas o mínimo é 80
    assert r.total == D("705.76")


def test_area_minima_por_peca(tabela, regras):
    item = ItemOrcamento("peca_avulsa", {"largura": 400, "altura": 300}, com_instalacao=False)
    r = calcular_item(item, tabela, regras)
    assert r.pecas[0].area_real_m2 == D("0.12")
    assert r.area_cobrada_m2 == D("0.25")
    assert r.mao_de_obra == 0
    assert r.total == D("56.00")  # 0,25 × 140 = 35 + 60% de margem


def test_quantidade_multiplica_tudo(tabela, regras):
    um = calcular_item(
        ItemOrcamento("box_frontal", {"largura": 1200, "altura": 1900}), tabela, regras
    )
    dois = calcular_item(
        ItemOrcamento("box_frontal", {"largura": 1200, "altura": 1900}, quantidade=2),
        tabela,
        regras,
    )
    assert dois.total == um.total * 2
    assert dois.preco_unitario == um.total
    assert dois.pecas[0].quantidade == 2


def test_modelos_sem_aluminio_nao_cobram_aluminio(tabela, regras):
    item = ItemOrcamento("porta_pivotante", {"largura": 1000, "altura": 2100}, espessura=10)
    r = calcular_item(item, tabela, regras)
    assert r.custo_aluminio == 0
    assert {linha.grupo for linha in r.linhas} == {"Vidro", "Ferragens"}


def test_sem_arredondamento_e_sem_area_minima(tabela):
    regras = Regras(arredondamento_mm=0, area_minima_m2=D("0"))
    item = ItemOrcamento("peca_avulsa", {"largura": 400, "altura": 300})
    assert calcular_item(item, tabela, regras).area_cobrada_m2 == D("0.12")


def test_preco_nao_cadastrado(tabela, regras):
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, cor="Jateado")
    with pytest.raises(ErroDeCalculo, match="Jateado"):
        calcular_item(item, tabela, regras)


def test_quantidade_zero(tabela, regras):
    with pytest.raises(ErroDeCalculo):
        calcular_item(
            ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, quantidade=0),
            tabela,
            regras,
        )


def _orcamento_exemplo():
    return Orcamento(
        numero=12,
        data=date(2026, 12, 12),
        cliente=Cliente("João da Silva", "(62) 99999-0000"),
        itens=[
            ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha"),
            ItemOrcamento(
                "box_frontal",
                {"largura": 1200, "altura": 1900},
                cor="Fumê",
                acabamento="Preto",
                quantidade=2,
            ),
            ItemOrcamento("peca_avulsa", {"largura": 400, "altura": 300}, com_instalacao=False),
        ],
        desconto_pct=D("5"),
        deslocamento=D("50"),
    )


def test_totais_do_orcamento(tabela, regras):
    r = calcular_orcamento(_orcamento_exemplo(), tabela, regras)
    assert r.itens[0].total == D("705.76")  # a janela conferida a mão acima
    assert r.itens[2].total == D("56.00")
    assert r.subtotal == sum(item.total for item in r.itens)
    assert r.desconto == (r.subtotal * D("0.05")).quantize(D("0.01"))  # 5%
    assert r.total == r.subtotal - r.desconto + D("50")
    assert r.total_avista == r.total - (r.total * D("0.05")).quantize(D("0.01"))
    assert r.parcelas == 10
    assert r.valor_parcela == (r.total / 10).quantize(D("0.01"))
    assert r.lucro_bruto == r.total - r.custo_materiais - r.deslocamento


def test_orcamento_vazio(tabela, regras):
    r = calcular_orcamento(Orcamento(), tabela, regras)
    assert r.total == 0 and r.itens == ()


def test_erro_diz_qual_item(tabela, regras):
    orcamento = _orcamento_exemplo()
    orcamento.itens[1].medidas["largura"] = 10
    with pytest.raises(ErroDeCalculo, match="Item 2"):
        calcular_orcamento(orcamento, tabela, regras)


@pytest.mark.parametrize(
    ("desconto", "deslocamento"), [(D("-1"), D("0")), (D("101"), D("0")), (D("0"), D("-5"))]
)
def test_desconto_e_deslocamento_invalidos(tabela, regras, desconto, deslocamento):
    orcamento = _orcamento_exemplo()
    orcamento.desconto_pct = desconto
    orcamento.deslocamento = deslocamento
    with pytest.raises(ErroDeCalculo):
        calcular_orcamento(orcamento, tabela, regras)
