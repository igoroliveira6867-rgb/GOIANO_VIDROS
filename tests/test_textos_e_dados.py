import json
from datetime import date
from decimal import Decimal

from motor import (
    Cliente,
    Empresa,
    ItemOrcamento,
    Orcamento,
    Regras,
    TabelaPrecos,
    calcular_orcamento,
    link_whatsapp,
    numero_whatsapp,
    tabela_exemplo,
    texto_balanco,
    texto_orcamento_cliente,
    texto_pedido_temperadora,
)


def _orcamento():
    return Orcamento(
        numero=7,
        data=date(2026, 12, 12),
        cliente=Cliente("Maria", "62 98888-7777"),
        itens=[
            ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha"),
            ItemOrcamento("porta_pivotante", {"largura": 1000, "altura": 2100}, espessura=10),
        ],
        desconto_pct=Decimal("10"),
        observacoes="Instalação em até 10 dias úteis.",
    )


def test_texto_para_o_cliente_nao_mostra_custos():
    orcamento, tabela, regras = _orcamento(), tabela_exemplo(), Regras()
    resultado = calcular_orcamento(orcamento, tabela, regras)
    texto = texto_orcamento_cliente(
        orcamento, resultado, Empresa(telefone="(62) 3333-4444"), regras
    )
    assert "Orçamento nº 7 – 12/12/2026" in texto
    assert "Cliente: Maria" in texto
    assert "*1) Janela de correr 2 folhas* – Cozinha" in texto
    assert "Desconto (10%)" in texto
    assert "válido até 27/12/2026" in texto
    assert "Instalação em até 10 dias úteis." in texto
    assert "(62) 3333-4444" in texto
    assert "Custo" not in texto and "Margem" not in texto and "Lucro" not in texto
    # A porta pivotante não leva alumínio.
    assert "Vidro temperado incolor 10 mm\n" in texto


def test_pedido_para_temperadora_tem_as_medidas_de_corte():
    orcamento = _orcamento()
    resultado = calcular_orcamento(orcamento, tabela_exemplo(), Regras())
    texto = texto_pedido_temperadora(orcamento, resultado, Empresa())
    assert "*Incolor 8 mm*" in texto and "*Incolor 10 mm*" in texto
    assert "1 pç 625 × 985 mm – Janela de correr 2 folhas, folha fixa (Cozinha)" in texto
    assert "1 pç 990 × 2085 mm – Porta pivotante – recortes" in texto
    assert "Total: 3 peças" in texto


def test_balanco_mostra_custo_e_lucro():
    orcamento, tabela = _orcamento(), tabela_exemplo()
    resultado = calcular_orcamento(orcamento, tabela, Regras())
    texto = texto_balanco(orcamento, resultado, tabela)
    assert "Custo dos materiais" in texto and "Lucro bruto estimado" in texto


def test_whatsapp():
    assert numero_whatsapp("(62) 99999-0000") == "5562999990000"
    assert numero_whatsapp("+55 62 99999-0000") == "5562999990000"
    assert numero_whatsapp("") == ""
    assert link_whatsapp("62 99999-0000", "Olá, tudo bem?") == (
        "https://wa.me/5562999990000?text=Ol%C3%A1%2C%20tudo%20bem%3F"
    )
    assert link_whatsapp(texto="oi") == "https://wa.me/?text=oi"


def test_orcamento_vai_e_volta_do_json():
    original = _orcamento()
    copia = Orcamento.de_dict(json.loads(json.dumps(original.para_dict())))
    assert copia == original


def test_tabela_e_regras_vao_e_voltam_do_json():
    tabela = tabela_exemplo()
    assert TabelaPrecos.de_dict(json.loads(json.dumps(tabela.para_dict()))) == tabela
    regras = Regras(arredondamento_mm=100, ajustes_modelos={"janela_2f": {"transpasse": 60}})
    assert Regras.de_dict(json.loads(json.dumps(regras.para_dict()))) == regras


def test_tabela_antiga_ganha_itens_novos_com_preco_de_exemplo():
    dados = tabela_exemplo().para_dict()
    del dados["ferragens"]["dobradica"]
    tabela = TabelaPrecos.de_dict(dados)
    assert tabela.ferragens["dobradica"] == tabela_exemplo().ferragens["dobradica"]


def test_empresa_ignora_campos_desconhecidos():
    empresa = Empresa.de_dict({"nome": "Goiano Vidros", "campo_velho": "x"})
    assert empresa.nome == "Goiano Vidros"
