"""Motor de cálculo de orçamentos da Goiano Vidros (vidro temperado).

Python puro, sem dependências: é usado pelo aplicativo e pelo site.

Exemplo::

    from motor import ItemOrcamento, Regras, calcular_item, tabela_exemplo

    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000})
    resultado = calcular_item(item, tabela_exemplo(), Regras())
    print(resultado.total)
"""

from motor.calculo import (
    LinhaCusto,
    PecaCalculada,
    ResultadoItem,
    ResultadoOrcamento,
    calcular_item,
    calcular_orcamento,
)
from motor.dinheiro import dinheiro, formatar_percentual, formatar_reais, ler_numero
from motor.empresa import Empresa, link_whatsapp, numero_whatsapp
from motor.erros import ErroDeCalculo
from motor.medidas import formatar_area, formatar_metros, ler_medida_mm
from motor.modelos import CATALOGO, Modelo, categorias, modelos_da_categoria, obter_modelo
from motor.orcamento import SITUACOES, Cliente, ItemOrcamento, Orcamento
from motor.precos import FERRAGENS, PERFIS, Regras, TabelaPrecos, tabela_exemplo
from motor.textos import (
    texto_aviso_servico,
    texto_balanco,
    texto_item_rapido,
    texto_link_do_cliente,
    texto_manutencao,
    texto_orcamento_cliente,
    texto_pedido_temperadora,
)

__all__ = [
    "CATALOGO",
    "FERRAGENS",
    "PERFIS",
    "SITUACOES",
    "Cliente",
    "Empresa",
    "ErroDeCalculo",
    "ItemOrcamento",
    "LinhaCusto",
    "Modelo",
    "Orcamento",
    "PecaCalculada",
    "Regras",
    "ResultadoItem",
    "ResultadoOrcamento",
    "TabelaPrecos",
    "calcular_item",
    "calcular_orcamento",
    "categorias",
    "dinheiro",
    "formatar_area",
    "formatar_metros",
    "formatar_percentual",
    "formatar_reais",
    "ler_medida_mm",
    "ler_numero",
    "link_whatsapp",
    "modelos_da_categoria",
    "numero_whatsapp",
    "obter_modelo",
    "tabela_exemplo",
    "texto_aviso_servico",
    "texto_balanco",
    "texto_item_rapido",
    "texto_link_do_cliente",
    "texto_manutencao",
    "texto_orcamento_cliente",
    "texto_pedido_temperadora",
]
