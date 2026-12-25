"""Embaixo e nas laterais: parafuso, silicone ou nada, e o perfil U de 8 e de 10 mm."""

from decimal import Decimal

import pytest

from motor import ItemOrcamento, Regras, calcular_item, tabela_exemplo
from motor.estrutura import (
    ATENCAO,
    NAO_PASSA,
    OK,
    TIPOS_MODULO,
    Bandeira,
    Estrutura,
    Modulo,
    PerfilManual,
    Projeto,
    calcular_estrutura,
    calcular_projeto,
    orcamento_do_projeto,
)
from motor.precos import TabelaPrecos


def _verificacao(resultado, comeco):
    [achada] = [v for v in resultado.verificacoes if v.titulo.startswith(comeco)]
    return achada


def _ferragem(resultado, chave) -> int:
    return sum(i.quantidade for i in resultado.ferragens if i.ferragem == chave)


def _perfis(resultado, chave) -> list[tuple[str, int, int]]:
    return [
        (i.descricao, i.comprimento, i.quantidade) for i in resultado.perfis if i.perfil == chave
    ]


def _comparacao(resultado, onde):
    [comparacao] = [c for c in resultado.com_e_sem_parafuso if c.onde == onde]
    return comparacao


def _light_holder(**dados) -> Estrutura:
    return Estrutura(largura=3000, altura=2400, modulos=[Modulo("light_holder")], **dados)


# ---------------------------------------------------------------------------
# Embaixo
# ---------------------------------------------------------------------------


def test_embaixo_vai_silicone_pu_e_nenhum_parafuso():
    resultado = calcular_estrutura(_light_holder())
    assert not [f for f in resultado.fixacoes if f.y == 0 and not f.vertical]
    [cordao] = resultado.colagens
    assert (cordao.x, cordao.y, cordao.comprimento, cordao.vertical) == (0, 0, 3000, False)
    assert _ferragem(resultado, "silicone_pu") == 1  # 3 m: um tubo dá 3,5 m
    embaixo = _verificacao(resultado, "Embaixo")
    assert embaixo.situacao == OK and embaixo.resumo.startswith("Só com silicone")
    # a conta sai dos três jeitos: com parafuso, só com PU e sem nada
    texto = "\n".join(embaixo.linhas)
    assert "Com parafusos: 7 a cada" in texto
    assert "Só com silicone: cordão de 8 mm × 3,00 m = 240 cm²" in texto
    assert "Sem nada: só o atrito" in texto


def test_projeto_antigo_passa_a_colar_embaixo_e_continua_parafusado_nas_laterais():
    salvo = _light_holder().para_dict()
    for chave in ("fixar_baixo", "fixar_laterais", "modo_ferragens"):
        del salvo[chave]
    antiga = Estrutura.de_dict(salvo)
    assert (antiga.fixar_baixo, antiga.fixar_laterais) == ("pu", "parafuso")
    assert antiga.modo_ferragens == "auto"
    salvo.update(fixar_baixo="chiclete", fixar_laterais=None)
    assert Estrutura.de_dict(salvo) == antiga


def test_com_parafuso_embaixo_volta_a_furar_o_piso():
    resultado = calcular_estrutura(_light_holder(fixar_baixo="parafuso"))
    [piso] = [f for f in resultado.fixacoes if f.substrato.chave == "piso"]
    assert piso.quantidade == 7 and piso.comprimento == 3000
    assert not resultado.colagens and _ferragem(resultado, "silicone_pu") == 0
    assert _verificacao(resultado, "Embaixo").resumo == "7 parafusos a cada 48,3 cm no piso"


def test_conta_do_silicone_pu():
    """30 kgf/m² em meia altura do vidro, contra 8 mm de cordão a 0,85 kgf/cm²."""
    resultado = calcular_estrutura(_light_holder())
    altura = resultado.paineis[0].altura
    por_metro = 30 * altura / 2 / 1000 * 1.5  # kgf em cada metro do trilho, com o fator
    aguenta = 0.8 * 100 * 0.85  # cm² em cada metro × kgf/cm²
    opcao = _comparacao(resultado, "baixo").opcao("pu")
    assert opcao.aguenta == pytest.approx(30 * aguenta / por_metro)


def test_vento_forte_passa_com_parafuso_e_nao_so_com_pu():
    fachada = _light_holder(parametros={"pressao_kgf_m2": 100})
    resultado = calcular_estrutura(fachada)
    assert _verificacao(resultado, "Embaixo").situacao == NAO_PASSA
    assert _verificacao(resultado, "Embaixo").resumo.startswith("NÃO PASSA só com silicone")
    assert resultado.situacao == NAO_PASSA
    comparacao = _comparacao(resultado, "baixo")
    assert comparacao.escolhida == "pu"
    assert [o.situacao for o in comparacao.opcoes] == [OK, NAO_PASSA, NAO_PASSA]
    fachada.fixar_baixo = "parafuso"
    com_parafuso = calcular_estrutura(fachada)
    assert _verificacao(com_parafuso, "Embaixo").situacao == OK
    [piso] = [f for f in com_parafuso.fixacoes if f.substrato.chave == "piso"]
    assert piso.quantidade > 7  # mais perto um do outro, por causa da força


def test_sem_nada_embaixo_so_o_atrito_segura():
    resultado = calcular_estrutura(_light_holder(fixar_baixo="nada"))
    assert _verificacao(resultado, "Embaixo").situacao == NAO_PASSA
    assert not resultado.colagens and _ferragem(resultado, "silicone_pu") == 0
    # folha pendurada não pesa no piso: nem atrito tem
    pendurada = _light_holder(fixar_baixo="nada")
    pendurada.modulos[0].peso = "cima"
    linhas = _verificacao(calcular_estrutura(pendurada), "Embaixo").linhas
    assert any("nenhum vidro pesa" in linha for linha in linhas)
    # vento fraco: o peso do vidro já segura
    leve = _light_holder(fixar_baixo="nada", parametros={"pressao_kgf_m2": 5})
    assert _verificacao(calcular_estrutura(leve), "Embaixo").situacao == OK


def test_na_porta_o_perfil_do_piso_e_so_o_da_folha_fixa():
    for lado in ("direita", "esquerda"):
        porta = Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f", lado=lado)])
        resultado = calcular_estrutura(porta)
        fixa = next(p for p in resultado.paineis if p.papel == "fixo")
        [cordao] = resultado.colagens
        assert (cordao.x, cordao.comprimento) == (fixa.x, fixa.largura)
    quatro = Estrutura(largura=3000, altura=2100, modulos=[Modulo("correr_4f")])
    assert len(calcular_estrutura(quatro).colagens) == 2
    pivotante = Estrutura(largura=900, altura=2100, modulos=[Modulo("pivotante")])
    assert not calcular_estrutura(pivotante).colagens  # o pivô é chumbado


# ---------------------------------------------------------------------------
# Laterais
# ---------------------------------------------------------------------------


def test_laterais_com_parafuso_pu_ou_nada():
    com_parafuso = calcular_estrutura(_light_holder())
    assert [f.local for f in com_parafuso.fixacoes if f.vertical] == [
        "Lateral esquerda",
        "Lateral direita",
    ]
    colada = calcular_estrutura(_light_holder(fixar_laterais="pu"))
    assert not [f for f in colada.fixacoes if f.vertical]
    assert sorted((c.x, c.comprimento) for c in colada.colagens if c.vertical) == [
        (0, 2400),
        (3000, 2400),
    ]
    assert _verificacao(colada, "Lateral esquerda").situacao == OK
    solta = calcular_estrutura(_light_holder(fixar_laterais="nada"))
    assert _verificacao(solta, "Lateral direita").situacao == ATENCAO
    assert solta.situacao == ATENCAO
    assert solta.parafusos_total < com_parafuso.parafusos_total


def test_tubos_de_pu_pelos_metros_de_cordao():
    tudo = _light_holder(fixar_laterais="pu")  # 3 + 2,4 + 2,4 = 7,8 m
    assert calcular_estrutura(tudo).metros_de_pu == pytest.approx(7.8)
    assert _ferragem(calcular_estrutura(tudo), "silicone_pu") == 3  # um tubo dá 3,5 m
    tudo.largura = 2200  # 7 m
    assert _ferragem(calcular_estrutura(tudo), "silicone_pu") == 2
    tudo.parametros = {"pu_metros_por_tubo": 8}
    assert _ferragem(calcular_estrutura(tudo), "silicone_pu") == 1


def test_vidro_alto_so_com_silicone_nao_passa():
    """O acético segura menos que o PU: acima de uns 3 m de altura, só com parafuso."""
    fixo = Estrutura(largura=1500, altura=3200, modulos=[Modulo("fixo")])
    comparacao = _comparacao(calcular_estrutura(fixo), "baixo")
    assert comparacao.opcao("pu").situacao == NAO_PASSA
    assert comparacao.opcao("parafuso").situacao == OK


def _com_bandeira(juncao: str, fixar: str) -> Estrutura:
    return Estrutura(
        largura=2000,
        altura=2600,
        bandeira=Bandeira(500, juncao=juncao),
        fixar_laterais=fixar,
        modulos=[Modulo("fixo")],
    )


def test_bandeira_pendurada_continua_parafusada():
    """O silicone não segura peso o tempo todo: escolher PU não tira estes parafusos."""
    resultado = calcular_estrutura(_com_bandeira("perfil_u", "pu"))
    locais = [f.local for f in resultado.fixacoes]
    assert "Lateral esquerda (bandeira)" in locais and "Lateral esquerda" not in locais
    comparacao = _comparacao(resultado, "bandeira")
    assert comparacao.escolhida == "parafuso"
    assert [o.situacao for o in comparacao.opcoes] == [OK, NAO_PASSA, NAO_PASSA]
    assert any(
        "continuam os parafusos" in linha for linha in _verificacao(resultado, "Bandeira").linhas
    )


def test_bandeira_em_cima_do_tubo_pode_ser_colada():
    """Com o tubo 5 × 5 o peso não fica nas laterais; as pontas do tubo vão parafusadas."""
    resultado = calcular_estrutura(_com_bandeira("tubo", "pu"))
    locais = [f.local for f in resultado.fixacoes]
    assert not any("(bandeira)" in local and "Lateral" in local for local in locais)
    assert "Ponta esquerda do tubo" in locais
    assert _comparacao(resultado, "bandeira").escolhida == "pu"
    assert _verificacao(resultado, "Lateral esquerda da bandeira").situacao == OK
    laterais = [c for c in resultado.colagens if c.vertical]
    assert sum(c.comprimento for c in laterais) == 2 * 2600 - 2 * 50  # tudo menos o tubo


@pytest.mark.parametrize("tipo", sorted(TIPOS_MODULO))
@pytest.mark.parametrize("fixar", ["parafuso", "pu", "nada"])
@pytest.mark.parametrize("bandeira", [None, Bandeira(500), Bandeira(500, juncao="tubo")])
def test_todo_modulo_em_todo_jeito_de_prender(tipo, fixar, bandeira):
    estrutura = Estrutura(
        largura=2400,
        altura=2600,
        bandeira=bandeira,
        fixar_baixo=fixar,
        fixar_laterais=fixar,
        modulos=[Modulo(tipo)],
    )
    resultado = calcular_estrutura(estrutura)
    do_chao = [f for f in resultado.fixacoes if f.substrato.chave == "piso"]
    if tipo == "pivotante":
        assert not do_chao and not resultado.comparacoes == bool(bandeira)
    else:
        assert bool(do_chao) == (fixar == "parafuso")
        assert bool([c for c in resultado.colagens if not c.vertical]) == (fixar == "pu")
    for colagem in resultado.colagens:
        assert colagem.comprimento > 0


# ---------------------------------------------------------------------------
# Perfil U de 8 e de 10 mm
# ---------------------------------------------------------------------------


def test_perfil_u_de_10_onde_a_porta_fecha():
    for lado in ("direita", "esquerda"):
        porta = Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f", lado=lado)])
        resultado = calcular_estrutura(porta)
        assert _perfis(resultado, "perfil_u_10") == [("Perfil U 10 mm onde a porta fecha", 2100, 1)]
        [fecha] = [p for p in resultado.perfis_automaticos if p.perfil == "perfil_u_10"]
        assert fecha.lado == lado
        # na folha fixa, do outro lado, continua o de 8
        [fixa] = [p for p in resultado.perfis_automaticos if p.perfil == "perfil_u"]
        assert fixa.lado != lado and fixa.descricao == "Perfil U 8 mm na lateral da folha fixa"


@pytest.mark.parametrize(
    ("abertura", "fecha"), [("esquerda", "direita"), ("direita", "esquerda"), ("centro", None)]
)
def test_perfil_u_de_10_no_light_holder(abertura, fecha):
    estrutura = _light_holder()
    estrutura.modulos[0].abertura = abertura
    lados = [p.lado for p in calcular_estrutura(estrutura).perfis_automaticos]
    assert lados == ([fecha] if fecha else [])


def test_porta_que_fecha_no_meio_continua_com_cadeirinha():
    porta = Estrutura(largura=3000, altura=2100, modulos=[Modulo("correr_4f")])
    resultado = calcular_estrutura(porta)
    assert len(_perfis(resultado, "cadeirinha")) == 1 and not _perfis(resultado, "perfil_u_10")


def test_vidro_de_10_usa_o_perfil_u_de_10():
    porta = Estrutura(largura=2000, altura=2100, espessura=10, modulos=[Modulo("correr_2f")])
    resultado = calcular_estrutura(porta)
    assert not _perfis(resultado, "perfil_u")
    assert ("Perfil U 10 mm na base da folha fixa", 1025, 1) in _perfis(resultado, "perfil_u_10")
    assert any("sem folga" in aviso.texto for aviso in resultado.avisos)
    porta.espessura = 8
    assert not any("sem folga" in aviso.texto for aviso in calcular_estrutura(porta).avisos)


def test_perfil_u_no_calcular_segue_a_espessura():
    porta = ItemOrcamento("porta_correr_2f", {"largura": 2000, "altura": 2100}, espessura=8)
    perfis = calcular_item(porta, tabela_exemplo(), Regras()).perfis
    assert [t.perfil for t in perfis if "Perfil U" in t.descricao] == [
        "perfil_u",
        "perfil_u",
        "perfil_u_10",
    ]
    porta.espessura = 10
    perfis = calcular_item(porta, tabela_exemplo(), Regras()).perfis
    assert {t.perfil for t in perfis if "Perfil U" in t.descricao} == {"perfil_u_10"}


def test_vidro_fixo_na_parede_leva_perfil_u_na_lateral():
    """Os parafusos (ou o PU) da lateral prendem um perfil: ele entra na lista."""
    vitrine = Estrutura(largura=3000, altura=2400, modulos=[Modulo("fixo"), Modulo("fixo")])
    assert ("Perfil U 8 mm na parede (vidro fixo)", 2400, 2) in _perfis(
        calcular_estrutura(vitrine), "perfil_u"
    )
    vitrine.modulos.insert(1, Modulo("correr_2f", largura=1500))
    assert ("Perfil U 8 mm na parede (vidro fixo)", 2400, 2) in _perfis(
        calcular_estrutura(vitrine), "perfil_u"
    )


def test_arrastar_o_perfil_u_troca_o_automatico():
    porta = Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f")])
    porta.modulos[0].perfis = [PerfilManual("perfil_u_10", "direita")]
    resultado = calcular_estrutura(porta)
    assert _perfis(resultado, "perfil_u_10") == [
        ("A1 · Perfil U 10 mm na lateral direita da peça 1", 2100, 1)
    ]
    # trocar o tamanho: o de 8 no lugar do de 10
    porta.modulos[0].perfis = [PerfilManual("perfil_u", "direita")]
    assert not _perfis(calcular_estrutura(porta), "perfil_u_10")
    # outro perfil na mesma beirada soma
    porta.modulos[0].perfis = [PerfilManual("mao_amiga", "direita")]
    resultado = calcular_estrutura(porta)
    assert _perfis(resultado, "perfil_u_10") and _perfis(resultado, "mao_amiga")


def test_preco_do_perfil_u_de_10_comeca_com_o_da_empresa():
    salvo = tabela_exemplo().para_dict()
    del salvo["aluminio"]["perfil_u_10"]
    del salvo["ferragens"]["silicone_pu"]
    salvo["aluminio"]["perfil_u"]["Preto"] = "21.50"
    tabela = TabelaPrecos.de_dict(salvo)
    assert tabela.preco_aluminio("perfil_u_10", "Preto") == Decimal("21.50")
    assert tabela.preco_ferragem("silicone_pu") > 0
    tabela.aluminio["perfil_u_10"]["Preto"] = Decimal("25")
    volta = TabelaPrecos.de_dict(tabela.para_dict())
    assert volta.preco_aluminio("perfil_u_10", "Preto") == Decimal("25")
    assert volta.preco_aluminio("perfil_u", "Preto") == Decimal("21.50")


def test_silicone_pu_entra_no_orcamento_do_projeto():
    projeto = Projeto(estruturas=[_light_holder()])
    [item] = orcamento_do_projeto(calcular_projeto(projeto)).itens
    linhas = {
        linha.descricao: linha for linha in calcular_item(item, tabela_exemplo(), Regras()).linhas
    }
    assert linhas["Silicone (tubo)"].quantidade == 1
    assert linhas["Silicone (tubo)"].total == Decimal("30.00")
    assert linhas["Perfil U 10 mm preto"].quantidade == Decimal("2.4")
