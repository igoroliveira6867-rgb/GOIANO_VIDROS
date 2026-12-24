"""Composição dos modelos, cadastro de perfis/ferragens e otimização de corte."""

import re
import zlib
from decimal import Decimal

import pytest

from motor import CATALOGO, ErroDeCalculo, Regras, tabela_exemplo
from motor.composicao import ComposicaoModelo, LinhaFerragem, LinhaPerfil
from motor.corte import otimizar_corte
from motor.estrutura import Estrutura, Modulo, Projeto, calcular_estrutura, calcular_projeto
from motor.estrutura.prancha import gerar_prancha
from motor.modelos import aplicar_composicao
from motor.precos import PERFIS, TabelaPrecos, chave_nova

# ---------------------------------------------------------------------------
# Composição
# ---------------------------------------------------------------------------


def test_composicao_vai_e_volta_do_json():
    for modelo in CATALOGO.values():
        composicao = modelo.composicao
        assert ComposicaoModelo.de_dict(composicao.para_dict()) == composicao


def test_composicao_estragada_abre_com_padroes():
    composicao = ComposicaoModelo.de_dict(
        {
            "perfis": [
                {"perfil": "capa", "medida": "inventada", "quantidade": "x", "por": "?"},
                {"perfil": ""},  # sem perfil: some
            ],
            "ferragens": [{"ferragem": "trinco", "quantidade": -3}],
        }
    )
    assert composicao.perfis == (LinhaPerfil("capa", "", "largura", 0, 1, "un"),)
    assert composicao.ferragens == (LinhaFerragem("trinco", 0, "un"),)


def test_aplicar_composicao_multiplica_por_folha_e_pula_zeros():
    composicao = ComposicaoModelo(
        perfis=(
            LinhaPerfil("trilho_superior", medida="largura", ajuste_mm=-10),
            LinhaPerfil("transpasse", medida="altura_folha_movel", por="folha_movel"),
            LinhaPerfil("capa", medida="fixa", ajuste_mm=300, quantidade=2),
            LinhaPerfil("perfil_u", por="folha_fixa"),  # zero folhas fixas: fica de fora
        ),
        ferragens=(LinhaFerragem("roldana", 2, "folha"), LinhaFerragem("trinco", 0)),
    )
    referencias = {"largura": 1200, "altura_folha_movel": 950}
    contagem = {"un": 1, "folha": 2, "folha_movel": 2, "folha_fixa": 0}
    perfis, ferragens = aplicar_composicao(composicao, referencias, contagem)
    assert [(p.perfil, p.comprimento_mm, p.quantidade) for p in perfis] == [
        ("trilho_superior", 1190, 1),
        ("transpasse", 950, 2),
        ("capa", 300, 2),
    ]
    assert [(f.ferragem, f.quantidade) for f in ferragens] == [("roldana", 4)]


def test_composicao_da_empresa_troca_a_do_modelo_no_orcamento():
    modelo = CATALOGO["janela_2f"]
    so_trinco = ComposicaoModelo(ferragens=(LinhaFerragem("trinco", 3),))
    regras = Regras(composicoes={"janela_2f": so_trinco})
    assert regras.composicao_do_modelo("janela_2f") == so_trinco
    assert regras.composicao_do_modelo("porta_correr_2f") == CATALOGO["porta_correr_2f"].composicao
    resultado = modelo.compor({"largura": 1200, "altura": 1000}, None, so_trinco)
    assert resultado.perfis == ()
    assert [(f.ferragem, f.quantidade) for f in resultado.ferragens] == [("trinco", 3)]
    # e volta do JSON
    assert Regras.de_dict(regras.para_dict()).composicoes == {"janela_2f": so_trinco}


def test_todo_modelo_tem_composicao_com_medidas_que_existem():
    for modelo in CATALOGO.values():
        medidas = modelo.medidas_disponiveis()
        for linha in modelo.composicao.perfis:
            assert linha.medida in medidas, (modelo.chave, linha)
            assert linha.perfil in PERFIS


def test_janela_2f_com_transpasse_da_empresa():
    modelo = CATALOGO["janela_2f"]
    padrao = modelo.compor({"largura": 1200, "altura": 1000})
    maior = modelo.compor({"largura": 1200, "altura": 1000}, {"transpasse": 100})
    assert maior.pecas[0].largura_mm == padrao.pecas[0].largura_mm + 25


# ---------------------------------------------------------------------------
# Cadastro de perfis e ferragens
# ---------------------------------------------------------------------------


def test_chave_nova_sem_acento_e_sem_repetir():
    assert chave_nova("Perfil H", {}) == "perfil_h"
    assert chave_nova("Mão Amiga!", {"mao_amiga"}) == "mao_amiga_2"
    assert chave_nova("Mão Amiga", {"mao_amiga", "mao_amiga_2"}) == "mao_amiga_3"
    assert chave_nova("***", set()) == "item"


def test_tabela_com_perfil_e_ferragem_criados_vai_e_volta():
    tabela = tabela_exemplo()
    tabela.aluminio["perfil_h"] = {"Branco": Decimal("25")}
    tabela.nomes_perfis["perfil_h"] = "Perfil H"
    tabela.ferragens["mola"] = Decimal("12.50")
    tabela.nomes_ferragens["mola"] = "Mola aérea"
    volta = TabelaPrecos.de_dict(tabela.para_dict())
    assert volta.nome_perfil("perfil_h") == "Perfil H"
    assert volta.nome_ferragem("mola") == "Mola aérea"
    assert volta.perfil_criado("perfil_h") and not volta.perfil_criado("capa")
    assert volta.ferragem_criada("mola") and not volta.ferragem_criada("trinco")
    assert volta.aluminio["perfil_h"]["Branco"] == Decimal("25")
    assert list(volta.aluminio)[-1] == "perfil_h"  # os criados vêm depois dos do aplicativo


def test_tabela_antiga_com_trilho_vira_trilho_de_cima_e_de_baixo():
    antiga = tabela_exemplo().para_dict()
    antiga["aluminio"] = {
        "trilho": {"Branco": "40.00"},
        "perfil_u": {"Branco": "15.00"},
    }
    antiga.pop("nomes_perfis", None)
    tabela = TabelaPrecos.de_dict(antiga)
    assert "trilho" not in tabela.aluminio
    assert tabela.aluminio["trilho_superior"]["Branco"] == Decimal("40.00")
    assert tabela.aluminio["trilho_inferior"]["Branco"] == Decimal("40.00")
    assert tabela.aluminio["perfil_u"]["Branco"] == Decimal("15.00")
    assert set(PERFIS) <= set(tabela.aluminio)  # os novos entram com o preço de exemplo


# ---------------------------------------------------------------------------
# Otimização de corte
# ---------------------------------------------------------------------------


def test_otimizar_corte_cabe_tudo_e_sobra_pouco():
    plano = otimizar_corte("Perfil U", [2700, 2700, 1500, 1500, 1200, 900, 600], 6000, 4)
    assert plano.total_pedacos == 7
    for barra in plano.barras:
        assert barra.usado <= 6000
    assert sorted(c for b in plano.barras for c in b.cortes) == [
        600,
        900,
        1200,
        1500,
        1500,
        2700,
        2700,
    ]
    assert len(plano.barras) == 2  # 11100 mm + serra cabem em 2 barras
    assert 0.9 < plano.aproveitamento <= 1


def test_otimizar_corte_separa_o_que_nao_cabe_na_barra():
    plano = otimizar_corte("Trilho", [6500, 3000], 6000, 4)
    assert plano.maiores_que_a_barra == (6500,)
    assert len(plano.barras) == 1
    with pytest.raises(ValueError):
        otimizar_corte("Trilho", [100], 0)


# ---------------------------------------------------------------------------
# Projeto: transpasse por peça e plano de corte
# ---------------------------------------------------------------------------


def test_transpasse_da_peca_muda_a_largura_das_folhas():
    def folhas(transpasse):
        projeto = Estrutura(
            largura=2400, altura=2100, modulos=[Modulo("correr_4f", transpasse=transpasse)]
        )
        return sorted({p.largura for p in calcular_estrutura(projeto).paineis})

    assert folhas(80) == [(2400 + 2 * 80) // 4]
    assert folhas(0) == [2400 // 4]


def test_transpasse_vai_e_volta_e_valor_doido_e_erro():
    projeto = Estrutura(modulos=[Modulo("janela_2f", transpasse=70)])
    assert Estrutura.de_dict(projeto.para_dict()).modulos[0].transpasse == 70
    assert (
        Estrutura.de_dict({"modulos": [{"tipo": "janela_2f", "transpasse": 9000}]})
        .modulos[0]
        .transpasse
        is None
    )
    projeto.modulos[0].transpasse = 900
    with pytest.raises(ErroDeCalculo, match="transpasse"):
        calcular_estrutura(projeto)


def test_projeto_com_corte_em_barras_tem_plano_e_sai_na_prancha():
    estrutura = Estrutura(largura=3000, altura=2400, modulos=[Modulo("correr_2f"), Modulo("fixo")])
    projeto = Projeto(estruturas=[estrutura], corte_aluminio="barras", barra_mm=6000)
    assert Projeto.de_dict(projeto.para_dict()).corte_aluminio == "barras"
    resultado = calcular_projeto(projeto, tabela=tabela_exemplo())
    assert resultado.planos_de_corte
    pedidos = sorted(i.comprimento for i in resultado.perfis for _ in range(i.quantidade))
    cortados = sorted(
        c for plano in resultado.planos_de_corte for b in plano.barras for c in b.cortes
    )
    grandes = sorted(g for plano in resultado.planos_de_corte for g in plano.maiores_que_a_barra)
    assert sorted(cortados + grandes) == pedidos
    pdf = gerar_prancha(resultado)
    textos = [
        zlib.decompress(fluxo).decode("cp1252")
        for fluxo in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S)
    ]
    assert "PLANO DE CORTE" in "\n".join(textos)

    projeto.corte_aluminio = "medidas"
    assert calcular_projeto(projeto).planos_de_corte == []


def test_plano_de_corte_junta_todas_as_estruturas_do_projeto():
    """As sobras de uma estrutura servem para a outra: o plano é do projeto todo."""
    # Sala: 2 × 4000 e 2 × 2400 = 3 barras, com sobras de 2 m, 2 m e 1,2 m. Os 4 pedaços
    # de 900 do quarto cabem nelas.
    sala = Estrutura(nome="Sala", largura=4000, altura=2400, modulos=[Modulo("fixo", folhas=2)])
    quarto = Estrutura(nome="Quarto", largura=900, altura=900, modulos=[Modulo("fixo")])
    projeto = Projeto(estruturas=[sala, quarto], corte_aluminio="barras", barra_mm=6000)
    juntos = calcular_projeto(projeto)
    separados = [
        calcular_projeto(Projeto(estruturas=[e], corte_aluminio="barras", barra_mm=6000))
        for e in (sala, quarto)
    ]
    barras = sum(len(plano.barras) for plano in juntos.planos_de_corte)
    barras_separadas = sum(len(pl.barras) for r in separados for pl in r.planos_de_corte)
    assert barras < barras_separadas
    pedidos = sorted(i.comprimento for i in juntos.perfis for _ in range(i.quantidade))
    cortados = sorted(c for plano in juntos.planos_de_corte for b in plano.barras for c in b.cortes)
    assert cortados == pedidos  # todos os pedaços das duas estruturas


def test_composicao_da_empresa_entra_no_projeto():
    projeto = Estrutura(largura=1200, altura=2100, modulos=[Modulo("pivotante")])
    composicao = ComposicaoModelo(ferragens=(LinhaFerragem("puxador", 5),))
    resultado = calcular_estrutura(projeto, composicoes={"porta_pivotante": composicao})
    assert any(i.quantidade == 5 for i in resultado.ferragens)
