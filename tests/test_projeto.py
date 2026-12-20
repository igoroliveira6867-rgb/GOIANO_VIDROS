"""Projeto com várias estruturas: tubo 5 × 5, ferragens da bandeira, alumínio
arrastado, plano de corte do projeto todo e orçamento (kit ou barra)."""

import re
import zlib

import pytest

from motor import (
    ErroDeCalculo,
    ItemOrcamento,
    Orcamento,
    Regras,
    calcular_item,
    calcular_orcamento,
    tabela_exemplo,
    texto_orcamento_cliente,
    texto_pedido_temperadora,
)
from motor.empresa import Empresa
from motor.estrutura import (
    Bandeira,
    Estrutura,
    Modulo,
    PerfilManual,
    Projeto,
    calcular_estrutura,
    calcular_projeto,
    descrever_estrutura,
    itens_do_projeto,
    orcamento_do_projeto,
)
from motor.estrutura.calculo import quantos_conectores
from motor.estrutura.orcamento import aluminio_cobrado
from motor.estrutura.prancha import gerar_prancha
from motor.estrutura.tipos import TUBO_BANDEIRA


def _texto_do_pdf(pdf: bytes) -> str:
    textos = [
        zlib.decompress(fluxo).decode("cp1252")
        for fluxo in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.S)
    ]
    return "\n".join(textos).replace("\\(", "(").replace("\\)", ")")


def _sala() -> Estrutura:
    return Estrutura(
        nome="Sala",
        largura=3000,
        altura=2600,
        bandeira=Bandeira(500),
        modulos=[Modulo("fixo"), Modulo("correr_2f", largura=1400), Modulo("fixo")],
    )


def _box() -> Estrutura:
    return Estrutura(nome="Box", largura=1400, altura=1900, modulos=[Modulo("correr_2f")])


def _descricoes(resultado) -> list[str]:
    return [item.descricao for item in resultado.perfis]


# ---------------------------------------------------------------------------
# Projeto: o que se salva
# ---------------------------------------------------------------------------


def test_projeto_vai_e_volta_do_json():
    sala = _sala()
    sala.bandeira.juncao = "ferragens"
    sala.bandeira.ferragens_por_vidro = 3
    sala.bandeira.perfis = [PerfilManual("perfil_u", "baixo", -5)]
    sala.modulos[0].perfis = [PerfilManual("tubo_50x50", "esquerda")]
    sala.aluminio = "manual"
    projeto = Projeto(
        nome="Casa da Maria",
        cliente="Maria",
        local="Setor Bueno",
        observacoes="Entregar sexta",
        estruturas=[sala, _box()],
        corte_aluminio="barras",
        barra_mm=5000,
        serra_mm=3,
        orcamento=12,
    )
    copia = Projeto.de_dict(projeto.para_dict())
    assert copia == projeto
    assert copia.estruturas[0].modulos[0].perfis[0].perfil == "tubo_50x50"


def test_projeto_antigo_vira_uma_estrutura():
    antigo = _sala().para_dict()
    antigo.update(cliente="João", local="Centro", observacoes="Obs", corte_aluminio="barras")
    projeto = Projeto.de_dict(antigo)
    assert projeto.cliente == "João" and projeto.local == "Centro"
    assert projeto.observacoes == "Obs" and projeto.corte_aluminio == "barras"
    [estrutura] = projeto.estruturas
    assert estrutura.nome == "Estrutura 1"
    assert [m.tipo for m in estrutura.modulos] == ["fixo", "correr_2f", "fixo"]
    assert estrutura.bandeira.juncao == "perfil_u" and estrutura.aluminio == "auto"


def test_dados_estragados_abrem_com_padroes():
    projeto = Projeto.de_dict(
        {
            "estruturas": [
                {
                    "modulos": [{"tipo": "fixo", "perfis": [{"lado": "marte"}, "lixo"]}],
                    "bandeira": {"juncao": "cola", "ferragens_por_vidro": "x"},
                    "aluminio": "talvez",
                }
            ],
            "corte_aluminio": "serrote",
        }
    )
    estrutura = projeto.estruturas[0]
    assert estrutura.bandeira.juncao == "perfil_u"
    assert estrutura.bandeira.ferragens_por_vidro == 0
    assert estrutura.aluminio == "auto" and projeto.corte_aluminio == "medidas"
    assert all(
        p.lado in ("cima", "baixo", "esquerda", "direita") for p in estrutura.modulos[0].perfis
    )
    assert Projeto.de_dict({"estruturas": []}).estruturas  # nunca fica sem estrutura


def test_copiar_projeto_e_nome_da_nova_estrutura():
    projeto = Projeto(nome="Obra", estruturas=[_sala(), _box()], orcamento=7)
    copia = projeto.copiar()
    assert copia.id != projeto.id and copia.nome == "Obra (cópia)" and copia.orcamento == 0
    assert {e.id for e in copia.estruturas}.isdisjoint({e.id for e in projeto.estruturas})
    assert Projeto(estruturas=[Estrutura(nome="Estrutura 2")]).nome_nova_estrutura() == (
        "Estrutura 3"
    )


# ---------------------------------------------------------------------------
# Cálculo do projeto
# ---------------------------------------------------------------------------


def test_estrutura_com_medida_errada_nao_derruba_as_outras():
    ruim = Estrutura(nome="Cozinha", largura=50, altura=2000, modulos=[Modulo("fixo")])
    resultado = calcular_projeto(Projeto(estruturas=[_sala(), ruim, _box()]))
    assert resultado.resultados[1] is None and resultado.erros[1]
    assert [i for i, _ in resultado.validos] == [0, 2]
    with pytest.raises(ErroDeCalculo, match=r"Estrutura 2 \(Cozinha\)"):
        resultado.conferir()
    with pytest.raises(ErroDeCalculo):
        gerar_prancha(resultado)


def test_barra_curta_demais_da_erro_no_projeto():
    projeto = Projeto(estruturas=[_sala()], corte_aluminio="barras", barra_mm=300)
    resultado = calcular_projeto(projeto)
    assert resultado.erro_aluminio and not resultado.planos_de_corte
    with pytest.raises(ErroDeCalculo, match="500 mm"):
        resultado.conferir()


def test_junta_com_perfil_u_como_antes():
    resultado = calcular_estrutura(_sala())
    descricoes = _descricoes(resultado)
    assert descricoes.count("Perfil U de junção com a bandeira (vidro fixo)") == 1
    assert not any("Tubo" in d for d in descricoes)
    assert not resultado.conectores


def test_tubo_5x5_entre_a_bandeira_e_as_pecas():
    sala = _sala()
    sala.bandeira.juncao = "tubo"
    resultado = calcular_estrutura(sala)
    tubo = [i for i in resultado.perfis if i.perfil == "tubo_50x50"]
    assert len(tubo) == 1 and tubo[0].comprimento == sala.largura
    descricoes = _descricoes(resultado)
    assert "Perfil U de baixo da bandeira (em cima do tubo)" in descricoes
    assert "Perfil U de cima (vidro fixo, preso no tubo)" in descricoes
    # a bandeira fica em cima do tubo: o vidro é mais baixo
    sem_tubo = calcular_estrutura(_sala())
    alto = max(p.altura for p in resultado.paineis if p.papel == "bandeira")
    alto_sem_tubo = max(p.altura for p in sem_tubo.paineis if p.papel == "bandeira")
    assert alto == alto_sem_tubo - TUBO_BANDEIRA.altura_mm
    # o trilho da porta é parafusado no tubo, e o tubo é conferido
    assert any("no tubo" in f.local for f in resultado.fixacoes if f.modulo == 1)
    titulos = [v.titulo for v in resultado.verificacoes]
    assert any(t.startswith("Tubo 5 × 5 da bandeira") for t in titulos)
    assert "Ponta esquerda do tubo 5 × 5" in titulos and "Ponta direita do tubo 5 × 5" in titulos


def test_tubo_precisa_de_bandeira_alta_o_bastante():
    sala = _sala()
    sala.bandeira = Bandeira(150, juncao="tubo")
    with pytest.raises(ErroDeCalculo, match="200"):
        calcular_estrutura(sala)


@pytest.mark.parametrize(
    ("largura", "esperado"), [(500, 2), (1000, 2), (1001, 3), (2000, 3), (2500, 4)]
)
def test_quantos_conectores(largura, esperado):
    assert quantos_conectores(largura) == esperado


def test_ferragens_ligam_o_vidro_fixo_na_bandeira():
    sala = _sala()
    sala.bandeira.juncao = "ferragens"
    resultado = calcular_estrutura(sala)
    fixos = [p for p in resultado.paineis if p.modulo in (0, 2)]
    esperado = sum(quantos_conectores(p.largura) for p in fixos)
    assert len(resultado.conectores) == esperado
    assert all(y == resultado.altura_modulos for _, y in resultado.conectores)
    conector = [f for f in resultado.ferragens if f.ferragem == "conector_bandeira"]
    assert conector and conector[0].quantidade == esperado
    assert "Perfil U de junção com a bandeira (vidro fixo)" not in _descricoes(resultado)

    sala.bandeira.ferragens_por_vidro = 4
    sala.bandeira.ferragem = "minha_ferragem"
    resultado = calcular_estrutura(sala)
    assert len(resultado.conectores) == 4 * len(fixos)
    assert any(f.ferragem == "minha_ferragem" for f in resultado.ferragens)


def test_aluminio_arrastado_entra_na_lista_com_etiqueta():
    sala = _sala()
    sala.modulos[0].perfis = [PerfilManual("tubo_50x50", "esquerda", -10)]
    sala.modulos[2].perfis = [PerfilManual("perfil_u", "cima", -5000)]  # some: medida <= 0
    sala.bandeira.perfis = [PerfilManual("perfil_u", "baixo")]
    resultado = calcular_estrutura(sala)
    colocados = resultado.perfis_colocados
    assert [p.etiqueta for p in colocados] == ["A1", "A2"]
    a1, a2 = colocados
    assert a1.modulo == 0 and a1.vertical and a1.comprimento == resultado.altura_modulos - 10
    assert a1.posicao == 0 and a1.descricao == "Tubo 5 × 5 cm na lateral esquerda da peça 1"
    assert a2.modulo == -1 and not a2.vertical and a2.comprimento == sala.largura
    manuais = [i for i in resultado.perfis if i.manual]
    assert [i.descricao.split(" · ")[0] for i in manuais] == ["A1", "A2"]
    assert len(resultado.perfis) > len(manuais)  # os automáticos continuam

    sala.aluminio = "manual"
    so_arrastados = calcular_estrutura(sala)
    assert so_arrastados.perfis and all(i.manual for i in so_arrastados.perfis)
    assert so_arrastados.fixacoes == resultado.fixacoes  # os parafusos não mudam


def test_light_holder_usa_os_perfis_e_ferragens_cadastrados():
    estrutura = Estrutura(largura=3000, altura=2400, modulos=[Modulo("light_holder", folhas=4)])
    resultado = calcular_estrutura(estrutura)
    vias = {i.perfil: i.vias for i in resultado.perfis if i.perfil.startswith("lh_")}
    assert vias["lh_superior"] == 4 and vias["lh_inferior"] == 4
    chaves = {f.ferragem for f in resultado.ferragens}
    assert {"rodizio_lh", "guia_lh"} <= chaves


def test_plano_de_corte_e_do_projeto_todo():
    projeto = Projeto(estruturas=[_sala(), _box()], corte_aluminio="barras")
    resultado = calcular_projeto(projeto)
    pedacos = sorted(i.comprimento for i in resultado.perfis for _ in range(i.quantidade))
    cortes = sorted(
        c for plano in resultado.planos_de_corte for barra in plano.barras for c in barra.cortes
    )
    assert cortes == pedacos
    texto = _texto_do_pdf(gerar_prancha(resultado))
    assert "TODAS AS ESTRUTURAS JUNTAS" in texto
    assert "× perfil U" in texto  # só a primeira letra fica minúscula


# ---------------------------------------------------------------------------
# Orçamento a partir do projeto
# ---------------------------------------------------------------------------


def test_orcamento_tem_um_item_por_estrutura_com_vidro():
    vazia = Estrutura(nome="Ainda não")
    projeto = Projeto(cliente="Maria", local="Rua 1", estruturas=[_sala(), vazia, _box()])
    orcamento = orcamento_do_projeto(calcular_projeto(projeto))
    assert orcamento.cliente.nome == "Maria" and orcamento.cliente.endereco == "Rua 1"
    assert [i.ambiente for i in orcamento.itens] == ["Sala", "Box"]
    item = orcamento.itens[0]
    assert item.modelo == "projeto" and item.medidas == {"largura": 3000, "altura": 2600}
    assert item.projeto.nome == descrever_estrutura(projeto.estruturas[0])
    assert item.projeto.nome == "Vidro fixo (×2) + Porta de correr 2 folhas + bandeira"
    # vai e volta do JSON com os materiais
    assert ItemOrcamento.de_dict(item.para_dict()) == item
    assert Orcamento.de_dict(orcamento.para_dict()).itens == orcamento.itens


def test_orcamento_de_projeto_vazio_ou_errado_da_erro():
    with pytest.raises(ErroDeCalculo, match="vazio"):
        itens_do_projeto(calcular_projeto(Projeto()))
    ruim = Projeto(estruturas=[Estrutura(largura=10, modulos=[Modulo("fixo")])])
    with pytest.raises(ErroDeCalculo):
        itens_do_projeto(calcular_projeto(ruim))
    with pytest.raises(ErroDeCalculo, match="kit ou barra"):
        itens_do_projeto(calcular_projeto(Projeto(estruturas=[_box()])), aluminio="rolo")


def test_aluminio_em_kit_e_em_barra():
    resultado = calcular_projeto(Projeto(estruturas=[_sala(), _box()]))
    validos = resultado.validos
    kit = aluminio_cobrado(validos, "kit")
    for indice, r in validos:
        for perfil in {i.perfil for i in r.perfis}:
            assert kit[indice][perfil] == sum(i.total_mm for i in r.perfis if i.perfil == perfil)
    barra = aluminio_cobrado(validos, "barra", 6000, 4)
    # as barras inteiras do plano de todas as estruturas, divididas entre elas
    for perfil in {i.perfil for _, r in validos for i in r.perfis}:
        total = sum(barra[indice].get(perfil, 0) for indice, _ in validos)
        assert total % 6000 == 0 and total >= sum(kit[i].get(perfil, 0) for i, _ in validos)

    tabela, regras = tabela_exemplo(), Regras()
    em_kit = calcular_orcamento(orcamento_do_projeto(resultado, "kit"), tabela, regras)
    em_barra = calcular_orcamento(orcamento_do_projeto(resultado, "barra"), tabela, regras)
    assert em_barra.total > em_kit.total
    for item_kit, item_barra in zip(em_kit.itens, em_barra.itens, strict=True):
        assert item_kit.custo_vidro == item_barra.custo_vidro
        assert item_kit.custo_ferragens == item_barra.custo_ferragens
        assert item_barra.custo_aluminio >= item_kit.custo_aluminio


def test_item_do_projeto_no_calculo_e_nos_textos():
    resultado = calcular_projeto(Projeto(cliente="Maria", estruturas=[_sala()]))
    orcamento = orcamento_do_projeto(resultado, "kit", com_instalacao=False)
    tabela, regras = tabela_exemplo(), Regras()
    item = calcular_item(orcamento.itens[0], tabela, regras)
    assert item.modelo is None and item.mao_de_obra == 0
    assert item.descricao_medidas == "Vão 3000 × 2600 mm"
    assert item.nome == orcamento.itens[0].projeto.nome
    pecas = resultado.resultados[0].pecas
    assert sum(p.quantidade for p in item.pecas) == sum(p.quantidade for p in pecas)

    calculado = calcular_orcamento(orcamento, tabela, regras)
    cliente = texto_orcamento_cliente(orcamento, calculado, Empresa(), regras)
    assert "Vidro fixo (×2) + Porta de correr 2 folhas + bandeira" in cliente
    pedido = texto_pedido_temperadora(orcamento, calculado, Empresa())
    for peca in pecas:
        assert f"{peca.largura} × {peca.altura}" in pedido


# ---------------------------------------------------------------------------
# Prancha com várias estruturas
# ---------------------------------------------------------------------------


def test_prancha_com_duas_estruturas():
    sala = _sala()
    sala.bandeira.juncao = "tubo"
    sala.modulos[0].perfis = [PerfilManual("tubo_50x50", "esquerda")]
    box = _box()
    cozinha = Estrutura(
        nome="Cozinha",
        largura=2000,
        altura=2400,
        bandeira=Bandeira(400, juncao="ferragens"),
        modulos=[Modulo("fixo"), Modulo("fixo")],
    )
    projeto = Projeto(
        nome="Casa da Maria",
        cliente="Maria",
        observacoes="Entregar sexta.",
        estruturas=[sala, box, cozinha],
        corte_aluminio="barras",
    )
    texto = _texto_do_pdf(gerar_prancha(calcular_projeto(projeto)))
    for esperado in (
        "Casa da Maria",
        "Cliente: Maria",
        "1. SALA",
        "2. BOX",
        "3. COZINHA",
        "ESTRUTURAS DO PROJETO",
        "TUBO 5 × 5",
        "A1",
        "Conector de vidro (vidro fixo com bandeira)",
        "FERRAGENS DO PROJETO",
        "Entregar sexta.",
    ):
        assert esperado in texto, esperado
