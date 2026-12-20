"""Projeto estrutural: montar portas, janelas, vidros fixos e bandeira num vão.

Python puro, sem dependências (como o resto do motor). Exemplo::

    from motor.estrutura import Bandeira, Estrutura, Modulo, calcular_estrutura

    porta = Estrutura(
        largura=3000, altura=2600,
        modulos=[Modulo("light_holder", folhas=4)],
    )
    resultado = calcular_estrutura(porta)
    for verificacao in resultado.verificacoes:
        print(verificacao.titulo, verificacao.resumo)

Peças: ``motor.estrutura.tipos`` (tipos de módulo, paredes, perfis e parâmetros),
``projeto`` (o que se salva), ``calculo`` (vidros, parafusos, verificações) e
``prancha`` (o PDF).
"""

from motor.estrutura.calculo import (
    ATENCAO,
    NAO_PASSA,
    OK,
    Aviso,
    Fixacao,
    ItemLista,
    Painel,
    Peca,
    ResultadoEstrutura,
    Verificacao,
    calcular_estrutura,
    distribuir_larguras,
    distribuir_parafusos,
    numero,
)
from motor.estrutura.projeto import (
    ABERTURAS_LIGHT_HOLDER,
    APOIOS,
    ESPESSURAS,
    LADOS,
    PESOS,
    Bandeira,
    Estrutura,
    Modulo,
)
from motor.estrutura.tipos import (
    PERFIS_TRILHO,
    ROTULOS_PARAMETROS,
    SUBSTRATOS,
    TIPOS_MODULO,
    Parametros,
    PerfilTrilho,
    Substrato,
    TipoModulo,
)

__all__ = [
    "ABERTURAS_LIGHT_HOLDER",
    "APOIOS",
    "ATENCAO",
    "ESPESSURAS",
    "LADOS",
    "NAO_PASSA",
    "OK",
    "PERFIS_TRILHO",
    "PESOS",
    "ROTULOS_PARAMETROS",
    "SUBSTRATOS",
    "TIPOS_MODULO",
    "Aviso",
    "Bandeira",
    "Estrutura",
    "Fixacao",
    "ItemLista",
    "Modulo",
    "Painel",
    "Parametros",
    "Peca",
    "PerfilTrilho",
    "ResultadoEstrutura",
    "Substrato",
    "TipoModulo",
    "Verificacao",
    "calcular_estrutura",
    "distribuir_larguras",
    "distribuir_parafusos",
    "numero",
]
