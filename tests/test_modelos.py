import pytest

from motor.erros import ErroDeCalculo
from motor.modelos import CATALOGO, categorias, largura_folha_correr, obter_modelo
from motor.precos import FERRAGENS, PERFIS


def _medidas_padrao(modelo):
    return {campo.chave: campo.padrao or 1200 for campo in modelo.campos}


@pytest.mark.parametrize("chave", list(CATALOGO))
def test_todos_os_modelos_calculam_com_medidas_comuns(chave):
    modelo = CATALOGO[chave]
    composicao = modelo.compor(_medidas_padrao(modelo))
    assert composicao.pecas
    for peca in composicao.pecas:
        assert peca.largura_mm > 0 and peca.altura_mm > 0 and peca.quantidade >= 1
    # Todo perfil e ferragem usado precisa existir na tabela de preços.
    assert {t.perfil for t in composicao.perfis} <= set(PERFIS)
    assert {u.ferragem for u in composicao.ferragens} <= set(FERRAGENS)
    assert modelo.usa_aluminio == bool(composicao.perfis)


def test_largura_das_folhas_de_correr():
    # 2 folhas: (vão + transpasse) / 2
    assert largura_folha_correr(1200, 1, 50) == 625
    # 4 folhas abrindo no centro: (vão + 2 × transpasse) / 4
    assert largura_folha_correr(2000, 2, 50) == 525
    # Arredonda para baixo ao milímetro
    assert largura_folha_correr(1201, 1, 50) == 625


def test_janela_2_folhas():
    composicao = obter_modelo("janela_2f").compor({"largura": 1200, "altura": 1000})
    fixa, movel = composicao.pecas
    assert (fixa.largura_mm, fixa.altura_mm, fixa.quantidade) == (625, 985, 1)
    assert (movel.largura_mm, movel.altura_mm, movel.quantidade) == (625, 965, 1)
    perfis = {(t.perfil, t.comprimento_mm, t.quantidade) for t in composicao.perfis}
    assert perfis == {
        ("trilho_superior", 1200, 1),
        ("trilho_inferior", 1200, 1),
        ("capa", 1200, 1),
        ("perfil_u", 1000, 2),
        ("transpasse", 965, 1),  # altura da folha móvel, uma por folha móvel
    }


def test_janela_4_folhas_tem_duas_fixas_e_duas_moveis():
    composicao = obter_modelo("janela_4f").compor({"largura": 2000, "altura": 1000})
    assert [(p.nome, p.quantidade, p.largura_mm) for p in composicao.pecas] == [
        ("Folha fixa", 2, 525),
        ("Folha móvel", 2, 525),
    ]
    roldanas = {u.ferragem: u.quantidade for u in composicao.ferragens}["roldana"]
    assert roldanas == 4


def test_ajustes_da_empresa_trocam_os_valores_padrao():
    modelo = obter_modelo("janela_2f")
    composicao = modelo.compor(
        {"largura": 1200, "altura": 1000}, {"transpasse": 70, "desconto_altura_movel": 40}
    )
    assert composicao.pecas[0].largura_mm == 635
    assert composicao.pecas[1].altura_mm == 960
    # Ajuste de um parâmetro que o modelo não tem é ignorado.
    assert modelo.parametros_com_ajustes({"nao_existe": 1}) == modelo.parametros_com_ajustes()


def test_box_de_canto_usa_os_dois_lados():
    composicao = obter_modelo("box_canto").compor(
        {"largura": 1200, "profundidade": 900, "altura": 1900}
    )
    larguras = [p.largura_mm for p in composicao.pecas]
    assert larguras == [625, 625, 475, 475]


def test_guarda_corpo_divide_em_paineis():
    composicao = obter_modelo("guarda_corpo").compor({"largura": 3000, "altura": 1100})
    (painel,) = composicao.pecas
    assert painel.quantidade == 3
    assert painel.largura_mm == 983  # (3000 - 2×10 - 2×15) / 3
    assert painel.largura_mm <= 1200


def test_medida_pequena_demais_explica_que_e_em_milimetros():
    with pytest.raises(ErroDeCalculo, match="milímetros"):
        obter_modelo("janela_2f").compor({"largura": 12, "altura": 10})


def test_medida_faltando():
    with pytest.raises(ErroDeCalculo, match="altura"):
        obter_modelo("janela_2f").compor({"largura": 1200})


def test_folga_maior_que_a_medida_da_erro():
    with pytest.raises(ErroDeCalculo, match="sem medida"):
        obter_modelo("vidro_fixo").compor({"largura": 100, "altura": 500}, {"folga": 150})


def test_modelo_desconhecido():
    with pytest.raises(ErroDeCalculo):
        obter_modelo("nao_existe")


def test_categorias_na_ordem_do_catalogo():
    assert categorias()[0] == "Janelas"
    assert "Box para banheiro" in categorias()
