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
``lugares`` (onde cai o que a pessoa solta no desenho), ``prancha`` (o PDF) e
``orcamento`` (o orçamento a partir do projeto).
"""

from motor.estrutura.calculo import (
    ATENCAO,
    NAO_PASSA,
    NOMES_FIXAR,
    OK,
    Aviso,
    Colagem,
    ComparacaoFixacao,
    Encontro,
    FerragemColocada,
    Fixacao,
    ItemLista,
    OpcaoFixacao,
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
from motor.estrutura.lugares import (
    Beirada,
    beirada_de_costume,
    beirada_no_ponto,
    beiradas_da_peca,
    ferragem_de_costume,
    ferragem_no_ponto,
    medida_do_perfil,
    onde_fica,
    ponto_da_ferragem,
)
from motor.estrutura.orcamento import descrever_estrutura, itens_do_projeto, orcamento_do_projeto
from motor.estrutura.projeto import (
    ABERTURAS_LIGHT_HOLDER,
    APOIOS,
    ESPESSURAS,
    FIXAR,
    JUNCOES_BANDEIRA,
    LADOS,
    LADOS_PERFIL,
    MODOS_ALUMINIO,
    MODOS_FERRAGENS,
    PESOS,
    Bandeira,
    Estrutura,
    FerragemManual,
    Modulo,
    PerfilManual,
    Projeto,
)
from motor.estrutura.tipos import (
    LIMITES_PARAMETROS,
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
    "FIXAR",
    "JUNCOES_BANDEIRA",
    "LADOS",
    "LADOS_PERFIL",
    "MODOS_ALUMINIO",
    "LIMITES_PARAMETROS",
    "MODOS_FERRAGENS",
    "NAO_PASSA",
    "NOMES_FIXAR",
    "OK",
    "PERFIS_TRILHO",
    "PESOS",
    "ROTULOS_PARAMETROS",
    "SUBSTRATOS",
    "TIPOS_MODULO",
    "Aviso",
    "Bandeira",
    "Beirada",
    "Colagem",
    "ComparacaoFixacao",
    "Encontro",
    "Estrutura",
    "FerragemColocada",
    "FerragemManual",
    "Fixacao",
    "ItemLista",
    "Modulo",
    "OpcaoFixacao",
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
    "beirada_de_costume",
    "beirada_no_ponto",
    "beiradas_da_peca",
    "calcular_estrutura",
    "calcular_projeto",
    "descrever_estrutura",
    "distribuir_larguras",
    "distribuir_parafusos",
    "ferragem_de_costume",
    "ferragem_no_ponto",
    "itens_do_projeto",
    "medida_do_perfil",
    "numero",
    "onde_fica",
    "orcamento_do_projeto",
    "ponto_da_ferragem",
]
