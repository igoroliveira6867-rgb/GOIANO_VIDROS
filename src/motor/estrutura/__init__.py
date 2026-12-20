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

Um ``Projeto`` junta várias estruturas da mesma obra (``calcular_projeto``).

Peças: ``motor.estrutura.tipos`` (tipos de módulo, paredes, perfis e parâmetros),
``projeto`` (o que se salva), ``calculo`` (vidros, parafusos, verificações),
``prancha`` (o PDF) e ``orcamento`` (o orçamento a partir do projeto).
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
    PerfilColocado,
    ResultadoEstrutura,
    ResultadoProjeto,
    Verificacao,
    calcular_estrutura,
    calcular_projeto,
    distribuir_larguras,
    distribuir_parafusos,
    numero,
)
from motor.estrutura.orcamento import descrever_estrutura, itens_do_projeto, orcamento_do_projeto
from motor.estrutura.projeto import (
    ABERTURAS_LIGHT_HOLDER,
    APOIOS,
    ESPESSURAS,
    JUNCOES_BANDEIRA,
    LADOS,
    LADOS_PERFIL,
    MODOS_ALUMINIO,
    PESOS,
    Bandeira,
    Estrutura,
    Modulo,
    PerfilManual,
    Projeto,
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
    "JUNCOES_BANDEIRA",
    "LADOS",
    "LADOS_PERFIL",
    "MODOS_ALUMINIO",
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
    "PerfilColocado",
    "PerfilManual",
    "PerfilTrilho",
    "Projeto",
    "ResultadoEstrutura",
    "ResultadoProjeto",
    "Substrato",
    "TipoModulo",
    "Verificacao",
    "calcular_estrutura",
    "calcular_projeto",
    "descrever_estrutura",
    "distribuir_larguras",
    "distribuir_parafusos",
    "itens_do_projeto",
    "numero",
    "orcamento_do_projeto",
]
