"""Projeto estrutural: vidros, parafusos e verificações."""

import math
import random
import time

import pytest

from motor import ErroDeCalculo
from motor.estrutura import (
    ATENCAO,
    LIMITES_PARAMETROS,
    NAO_PASSA,
    OK,
    ROTULOS_PARAMETROS,
    TIPOS_MODULO,
    Bandeira,
    Estrutura,
    Modulo,
    calcular_estrutura,
    distribuir_larguras,
    distribuir_parafusos,
    numero,
)
from motor.estrutura.calculo import (
    FolhaMovel,
    combinar_grupos,
    flecha_viga_apoiada,
    grupos_de_carga,
    momento_maximo,
    pior_soma,
    reacoes_nos_parafusos,
)
from motor.estrutura.projeto import APOIOS, PESOS
from motor.estrutura.tipos import GRAVIDADE, PERFIS_TRILHO, SUBSTRATOS


def _fixacao(resultado, local, modulo=None):
    for fixacao in resultado.fixacoes:
        if fixacao.local == local and (modulo is None or fixacao.modulo == modulo):
            return fixacao
    raise AssertionError(f"sem fixação {local!r}: {[f.local for f in resultado.fixacoes]}")


def _verificacao(resultado, comeco):
    for verificacao in resultado.verificacoes:
        if verificacao.titulo.startswith(comeco):
            return verificacao
    raise AssertionError(f"sem verificação {comeco!r}")


# ---------------------------------------------------------------------------
# Contas soltas
# ---------------------------------------------------------------------------


def test_numero_no_jeito_brasileiro():
    assert numero(1234.5) == "1.234,5"
    assert numero(0.256, 2) == "0,26"
    assert numero(80, 0) == "80"


def test_parafusos_respeitam_o_espacamento_maximo():
    for comprimento in (300, 999, 1000, 2000, 3150, 6000):
        quantidade, passo, posicoes = distribuir_parafusos(comprimento, 400, 50)
        assert len(posicoes) == quantidade >= 2
        assert posicoes[0] == 50 and posicoes[-1] == comprimento - 50
        assert all(b - a <= 400 for a, b in zip(posicoes, posicoes[1:], strict=False))
        assert quantidade == math.ceil((comprimento - 100) / 400) + 1


def test_reacoes_somam_a_carga():
    posicoes = (50, 450, 850, 1250)
    cargas = [(100, 20.0), (700, 30.0), (1300, 5.0)]
    reacoes = reacoes_nos_parafusos(posicoes, [[cargas]], q=0.01, comprimento=1300)
    assert sum(reacoes) == pytest.approx(55 + 0.01 * 1300)
    # carga em cima de um parafuso vai toda para ele
    assert reacoes_nos_parafusos(posicoes, [[[(450, 10.0)]]], 0, 1300) == [0, 10, 0, 0]


@pytest.mark.parametrize("quantas", [0, 1, 2, 4])
def test_pior_caso_e_o_mesmo_de_testar_todas_as_combinacoes(quantas):
    """Somar o pior de cada folha tem que dar o pior de todas as posições juntas."""
    folhas = [
        FolhaMovel(900, 30.0 + 7 * i, x_min=i * 300, x_max=1200 + i * 200, x_fechada=i * 800)
        for i in range(quantas)
    ]
    grupos = grupos_de_carga(folhas, 100)
    todas = list(combinar_grupos(grupos))
    assert len(todas) == math.prod(len(grupo) for grupo in grupos)
    assert all(sum(kgf for _, kgf in cargas) == sum(f.peso_kg for f in folhas) for cargas in todas)

    posicoes = (50, 430, 810, 1190, 1570, 1950, 2330, 2710)
    um_por_um = [reacoes_nos_parafusos(posicoes, [[cargas]], 0.01, 2760) for cargas in todas]
    assert reacoes_nos_parafusos(posicoes, grupos, 0.01, 2760) == pytest.approx(
        [max(forcas) for forcas in zip(*um_por_um, strict=True)]
    )

    def flecha(cargas):
        return flecha_viga_apoiada(2760, cargas, 0, 1e9)

    assert pior_soma(grupos, flecha) == pytest.approx(max(flecha(cargas) for cargas in todas))


def test_flecha_e_momento_batem_com_as_formulas():
    ei = 70_000 * 9e4  # alumínio, I = 9 cm⁴
    # carga no meio: P L³ / 48 EI e P L / 4
    flecha = flecha_viga_apoiada(2000, [(1000, 50)], 0, ei)
    assert flecha == pytest.approx(50 * GRAVIDADE * 2000**3 / (48 * ei))
    assert momento_maximo(2000, [(1000, 50)], 0) == pytest.approx(50 * 2000 / 4)
    # carga espalhada: 5 q L⁴ / 384 EI e q L² / 8
    assert flecha_viga_apoiada(2000, [], 0.01, ei) == pytest.approx(
        5 * 0.01 * GRAVIDADE * 2000**4 / (384 * ei)
    )
    assert momento_maximo(2000, [], 0.01) == pytest.approx(0.01 * 2000**2 / 8)


def test_larguras_automaticas_dividem_o_que_sobra():
    modulos = [Modulo("fixo"), Modulo("pivotante", largura=1000), Modulo("fixo")]
    larguras, aviso = distribuir_larguras(3601, modulos)
    assert larguras == [1300, 1000, 1301] and aviso == ""


def test_larguras_fixas_que_nao_fecham_o_vao_geram_aviso():
    larguras, aviso = distribuir_larguras(3000, [Modulo("fixo", largura=1000)])
    assert larguras == [1000] and "3000" in aviso


def test_larguras_que_nao_cabem_avisam_sem_parar_o_desenho():
    larguras, aviso = distribuir_larguras(2000, [Modulo("fixo", largura=2100), Modulo("fixo")])
    assert larguras == [2100, 0] and "Não cabe" in aviso
    larguras, aviso = distribuir_larguras(1700, [Modulo("correr_4f"), Modulo("correr_2f")])
    assert sum(larguras) == 1700 and "1800 mm" in aviso


def test_larguras_automaticas_respeitam_o_minimo_de_cada_modulo():
    larguras, aviso = distribuir_larguras(2000, [Modulo("correr_4f"), Modulo("correr_2f")])
    assert larguras == [1200, 800] and aviso == ""
    larguras, _ = distribuir_larguras(3000, [Modulo("correr_4f"), Modulo("fixo")])
    assert larguras == [1500, 1500]


# ---------------------------------------------------------------------------
# Projeto salvo
# ---------------------------------------------------------------------------


def test_projeto_vai_e_volta_do_json():
    estrutura = Estrutura(
        nome="Loja",
        largura=3600,
        altura=2800,
        espessura=10,
        bandeira=Bandeira(500, 2),
        modulos=[Modulo("fixo", folhas=2), Modulo("pivotante", 1000, lado="esquerda")],
        parametros={"fator_seguranca": 2.0},
    )
    copia = Estrutura.de_dict(estrutura.para_dict())
    assert copia == estrutura


def test_projeto_antigo_ou_estragado_abre_com_padroes():
    estrutura = Estrutura.de_dict(
        {
            "largura": "abc",
            "fixacao_cima": "marte",
            "modulos": [
                {"tipo": "nave"},
                {"tipo": "correr_2f", "largura": "0", "apoio": "x"},
                {"tipo": "light_holder", "largura": 1500},
                "lixo",
            ],
            "parametros": {"fator_seguranca": "muito"},
        }
    )
    assert estrutura.largura == 2000 and estrutura.fixacao_cima == "concreto"
    assert [m.tipo for m in estrutura.modulos] == ["fixo", "correr_2f", "light_holder"]
    assert estrutura.modulos[1].largura is None and estrutura.modulos[1].apoio == "auto"
    assert estrutura.modulos[2].largura == 1500
    assert estrutura.parametros == {}


def test_parametro_absurdo_no_arquivo_volta_para_o_limite():
    """0,4 mm entre parafusos dava divisão por zero, e um fator enorme travava a tela."""
    estrutura = Estrutura(largura=3000, altura=2400, modulos=[Modulo("correr_4f")])
    dados = estrutura.para_dict()
    dados["parametros"] = {
        "espacamento_cima": 0.4,
        "fator_seguranca": 1e12,
        "pressao_kgf_m2": float("nan"),
        "de_uma_versao_futura": 0.5,
    }
    aberta = Estrutura.de_dict(dados)
    assert aberta.parametros == {
        "espacamento_cima": 100,
        "fator_seguranca": 10,
        "de_uma_versao_futura": 0.5,
    }
    estrutura.parametros = dados["parametros"]  # sem passar pelo arquivo dá no mesmo
    for e in (aberta, estrutura):
        p = calcular_estrutura(e).parametros
        assert (p.espacamento_cima, p.fator_seguranca, p.pressao_kgf_m2) == (100, 10, 30)
    # medida em mm é inteira; o resto guarda a vírgula
    estrutura.parametros = {"espacamento_cima": 350.9, "pu_metros_por_tubo": 7.5}
    p = calcular_estrutura(estrutura).parametros
    assert (p.espacamento_cima, p.pu_metros_por_tubo) == (350, 7.5)


def test_copiar_muda_id_e_nome():
    original = Estrutura(nome="Box")
    copia = original.copiar()
    assert copia.id != original.id and copia.nome == "Box (cópia)"


# ---------------------------------------------------------------------------
# Cálculo
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tipo", sorted(TIPOS_MODULO))
@pytest.mark.parametrize("espessura", [6, 8, 10, 12])
@pytest.mark.parametrize("bandeira", [None, Bandeira(450)])
def test_todo_modulo_calcula_e_cabe_no_vao(tipo, espessura, bandeira):
    estrutura = Estrutura(
        largura=2400, altura=2600, espessura=espessura, bandeira=bandeira, modulos=[Modulo(tipo)]
    )
    resultado = calcular_estrutura(estrutura)
    assert resultado.paineis
    for painel in resultado.paineis:
        assert 0 <= painel.x and painel.x + painel.largura <= estrutura.largura
        assert 0 <= painel.y and painel.y + painel.altura <= estrutura.altura
        assert painel.codigo.startswith("V")
    assert sum(p.quantidade for p in resultado.pecas) == len(resultado.paineis)
    assert resultado.peso_total_kg == pytest.approx(sum(p.peso_kg for p in resultado.paineis))
    assert resultado.parafusos_total == sum(f.quantidade for f in resultado.fixacoes)
    assert resultado.situacao in (OK, ATENCAO, NAO_PASSA)


def test_vidro_temperado_pesa_2_5_kg_por_m2_por_mm():
    resultado = calcular_estrutura(
        Estrutura(largura=1010, altura=2010, espessura=8, modulos=[Modulo("fixo")])
    )
    (painel,) = resultado.paineis
    assert (painel.largura, painel.altura) == (1000, 2000)
    assert painel.peso_kg == pytest.approx(2 * 8 * 2.5)


def test_porta_de_correr_no_concreto_passa():
    resultado = calcular_estrutura(
        Estrutura(largura=2000, altura=2200, espessura=8, modulos=[Modulo("correr_2f")])
    )
    trilho = _fixacao(resultado, "Trilho de cima")
    assert trilho.quantidade == math.ceil((2000 - 100) / 400) + 1
    assert trilho.espacamento <= 400
    assert _verificacao(resultado, "Trilho de cima").situacao == OK
    assert resultado.situacao == OK
    assert [f.local for f in resultado.fixacoes].count("Lateral esquerda") == 1


@pytest.mark.parametrize("porta_primeiro", [True, False])
def test_trilho_ao_lado_de_peca_que_nao_coube_calcula_e_avisa(porta_primeiro):
    """A porta toma o vão inteiro e a peça do lado fica sem lugar: explica, não quebra."""
    porta, fixo = Modulo("correr_4f", largura=3000, apoio="pontas"), Modulo("fixo")
    r = calcular_estrutura(
        Estrutura(
            largura=3000,
            altura=2500,
            modulos=[porta, fixo] if porta_primeiro else [fixo, porta],
            bandeira=Bandeira(400),
        )
    )
    assert r.situacao == NAO_PASSA
    assert any("Não cabe" in aviso.texto for aviso in r.avisos)
    ponta = _verificacao(r, f"Ponta {'direita' if porta_primeiro else 'esquerda'} do trilho")
    assert ponta.situacao == ATENCAO and "vidro fixo" in ponta.resumo


def test_vao_enorme_nao_deixa_a_tela_parada():
    """Um zero a mais na largura (20 m): a conta sai na hora, mesmo com as folhas penduradas."""
    comeco = time.perf_counter()
    for apoio in ("teto", "pontas"):
        lh = Modulo("light_holder", folhas=2, peso="cima", apoio=apoio)
        r = calcular_estrutura(
            Estrutura(largura=20_000, altura=2600, modulos=[lh], fixacao_cima="tijolo_furado")
        )
        assert r.situacao == NAO_PASSA
    assert time.perf_counter() - comeco < 8  # leva 0,3 s; testando todas as posições, minutos


def test_qualquer_combinacao_calcula_ou_explica():
    """Estruturas sorteadas: ou sai a conta, ou um aviso em português. Nunca um erro."""
    sorte = random.Random(2026)
    calculadas = 0
    for _ in range(250):
        modulos = [
            Modulo(
                sorte.choice(list(TIPOS_MODULO)),
                largura=sorte.choice([None, None, 200, 900, 3000]),
                folhas=sorte.choice([0, 1, 2, 5]),
                lado=sorte.choice(["esquerda", "direita"]),
                apoio=sorte.choice(APOIOS),
                peso=sorte.choice(PESOS),
                transpasse=sorte.choice([None, 0, 150]),
            )
            for _ in range(sorte.choice([1, 2, 3]))
        ]
        bandeira = Bandeira(
            sorte.choice([200, 400]), juncao=sorte.choice(["perfil_u", "ferragens", "tubo"])
        )
        estrutura = Estrutura(
            largura=sorte.randrange(300, 7000),
            altura=sorte.randrange(400, 4000),
            espessura=sorte.choice([8, 10]),
            modulos=modulos,
            bandeira=sorte.choice([None, bandeira]),
            fixacao_cima=sorte.choice(list(SUBSTRATOS)),
            fixacao_lateral=sorte.choice(list(SUBSTRATOS)),
            fixar_baixo=sorte.choice(["parafuso", "pu", "nada"]),
            fixar_laterais=sorte.choice(["parafuso", "pu", "nada"]),
            perfil_trilho=sorte.choice(list(PERFIS_TRILHO)),
        )
        try:
            r = calcular_estrutura(estrutura)
        except ErroDeCalculo:
            continue
        calculadas += 1
        assert all(p.comprimento > 0 and p.quantidade > 0 for p in r.perfis)
        assert all(v.largura > 0 and v.altura > 0 for v in r.paineis)
    assert calculadas > 150


def test_peca_larga_demais_e_recusada_na_hora():
    lh = Modulo("light_holder", largura=99_999_999)
    with pytest.raises(ErroDeCalculo, match="Peça 1: a largura vai até 20000 mm"):
        calcular_estrutura(Estrutura(largura=3000, altura=2400, modulos=[lh]))


def test_parametros_nos_limites_ainda_calculam():
    """O menor e o maior valor que o aplicativo aceita em cada parâmetro."""
    assert LIMITES_PARAMETROS.keys() == ROTULOS_PARAMETROS.keys()
    pecas = [
        ([Modulo("correr_4f"), Modulo("fixo")], None),
        ([Modulo("correr_2f", largura=620), Modulo("pivotante")], Bandeira(400)),
        ([Modulo("light_holder", folhas=2, peso="cima")], Bandeira(400, juncao="tubo")),
        ([Modulo("correr_4f", apoio="pontas")], None),
    ]
    for chave, limites in LIMITES_PARAMETROS.items():
        for valor in limites:
            for modulos, bandeira in pecas:
                estrutura = Estrutura(largura=2600, altura=2600, modulos=modulos, bandeira=bandeira)
                estrutura.fixar_baixo = "parafuso"
                estrutura.parametros[chave] = valor
                r = calcular_estrutura(estrutura)
                assert getattr(r.parametros, chave) == valor
                assert 0 < r.parafusos_total < 3000, (chave, valor)


def test_vidro_mais_pesado_nunca_pede_menos_parafusos():
    quantidades = []
    for espessura in (6, 8, 10, 12):
        resultado = calcular_estrutura(
            Estrutura(
                largura=3000,
                altura=2400,
                espessura=espessura,
                fixacao_cima="madeira",
                modulos=[Modulo("correr_4f")],
            )
        )
        quantidades.append(_fixacao(resultado, "Trilho de cima").quantidade)
    assert quantidades == sorted(quantidades)
    assert quantidades[-1] > quantidades[0]  # o peso decidiu, não só o espaçamento


def test_tijolo_furado_nao_segura_porta_pesada():
    resultado = calcular_estrutura(
        Estrutura(
            largura=3000,
            altura=2200,
            espessura=10,
            fixacao_cima="tijolo_furado",
            modulos=[Modulo("correr_4f")],
        )
    )
    verificacao = _verificacao(resultado, "Trilho de cima")
    assert verificacao.situacao == NAO_PASSA
    assert "bucha química" in " ".join(verificacao.linhas)
    assert resultado.situacao == NAO_PASSA


def test_forro_nao_segura_folha_pendurada():
    resultado = calcular_estrutura(
        Estrutura(largura=2000, altura=2100, fixacao_cima="forro", modulos=[Modulo("correr_2f")])
    )
    verificacao = _verificacao(resultado, "Trilho de cima")
    assert verificacao.situacao == NAO_PASSA
    assert "Forro não aguenta" in " ".join(verificacao.linhas)


def test_light_holder_tem_o_peso_embaixo():
    estrutura = Estrutura(
        largura=3200, altura=2600, fixacao_cima="metalon", modulos=[Modulo("light_holder")]
    )
    resultado = calcular_estrutura(estrutura)
    folhas = resultado.paineis_do_modulo(0)
    assert len(folhas) == 4 and all(f.papel == "movel" for f in folhas)
    assert all("sem furos" in f.furacao for f in folhas)
    assert not resultado.modulos[0].peso_em_cima
    assert _verificacao(resultado, "Trilho de cima").situacao == OK
    assert _verificacao(resultado, "Embaixo").situacao == OK  # colado com silicone PU
    estrutura.fixar_baixo = "parafuso"
    resultado = calcular_estrutura(estrutura)
    assert _fixacao(resultado, "Trilho de baixo (7 mm)").substrato.chave == "piso"
    # sem peso pendurado, o forro de gesso continua fraco para o empurrão
    estrutura.fixacao_cima = "forro"
    assert _verificacao(calcular_estrutura(estrutura), "Trilho de cima").situacao == NAO_PASSA


def test_light_holder_cobre_o_vao_com_transpasse():
    resultado = calcular_estrutura(
        Estrutura(largura=3000, altura=2500, modulos=[Modulo("light_holder", folhas=6)])
    )
    folhas = sorted(resultado.paineis, key=lambda p: p.x)
    assert len(folhas) == 6
    assert folhas[0].x == 0 and folhas[-1].x + folhas[-1].largura <= 3000
    assert all(b.x < a.x + a.largura for a, b in zip(folhas, folhas[1:], strict=False))


def test_bandeira_segura_o_trilho_e_leva_o_peso_para_as_laterais():
    resultado = calcular_estrutura(
        Estrutura(
            largura=2000,
            altura=2700,
            espessura=10,
            bandeira=Bandeira(500),
            modulos=[Modulo("correr_2f")],
        )
    )
    assert resultado.modulos[0].apoio == "bandeira"
    bandeira = [p for p in resultado.paineis if p.papel == "bandeira"]
    assert len(bandeira) == 1 and "furos" in bandeira[0].furacao
    assert _fixacao(resultado, "Trilho preso na bandeira").substrato.chave == "vidro"
    assert _verificacao(resultado, "Trilho de cima").situacao == OK
    laterais = _verificacao(resultado, "Bandeira")
    folha = next(p for p in resultado.paineis if p.papel == "movel")
    # cada lateral segura mais que a metade da folha pendurada
    texto = " ".join(laterais.linhas)
    assert "Lateral esquerda: segura" in texto
    assert _fixacao(resultado, "Lateral esquerda (bandeira)").quantidade >= 2
    assert folha.peso_kg > 50


def test_trilho_no_vao_livre_desce_demais_com_o_perfil_do_kit():
    estrutura = Estrutura(
        largura=2000,
        altura=2700,
        espessura=10,
        bandeira=Bandeira(500),
        modulos=[Modulo("correr_2f", apoio="pontas")],
    )
    resultado = calcular_estrutura(estrutura)
    assert _verificacao(resultado, "Trilho de cima").situacao == NAO_PASSA
    assert _fixacao(resultado, "Ponta esquerda do trilho").vertical
    # um tubo de 100 × 50 aguenta
    estrutura.perfil_trilho = "tubo_100x50"
    assert _verificacao(calcular_estrutura(estrutura), "Trilho de cima").situacao == OK


def test_pivo_de_cima_segura_a_forca_para_o_lado():
    resultado = calcular_estrutura(
        Estrutura(largura=1000, altura=2200, espessura=10, modulos=[Modulo("pivotante")])
    )
    porta = resultado.paineis[0]
    esperado = porta.peso_kg * (porta.largura / 2 - 70) / porta.altura
    assert f"{numero(esperado)} kgf" in _verificacao(resultado, "Pivô").resumo
    assert _fixacao(resultado, "Pivô de cima").quantidade >= 2


def test_fachada_com_bandeira_dividida():
    resultado = calcular_estrutura(
        Estrutura(
            largura=3600,
            altura=2800,
            espessura=10,
            bandeira=Bandeira(500),
            modulos=[Modulo("fixo"), Modulo("pivotante", largura=1000), Modulo("fixo")],
        )
    )
    bandeiras = sorted((p for p in resultado.paineis if p.papel == "bandeira"), key=lambda p: p.x)
    assert len(bandeiras) == 3
    assert bandeiras[0].largura == bandeiras[2].largura  # simétrica
    assert resultado.situacao == OK


def test_vidro_maior_que_a_temperadora_da_erro():
    resultado = calcular_estrutura(Estrutura(largura=3000, altura=2600, modulos=[Modulo("fixo")]))
    assert any(a.nivel == "erro" and "temperadora" in a.texto for a in resultado.avisos)
    assert resultado.situacao == NAO_PASSA
    dividido = calcular_estrutura(
        Estrutura(largura=3000, altura=2600, modulos=[Modulo("fixo", folhas=2)])
    )
    assert not any("temperadora" in a.texto for a in dividido.avisos)


def test_modulo_estreito_e_vao_vazio_avisam():
    vazio = calcular_estrutura(Estrutura())
    assert vazio.avisos[0].nivel == "info" and not vazio.paineis
    estreito = calcular_estrutura(
        Estrutura(largura=900, modulos=[Modulo("fixo", largura=500), Modulo("correr_2f")])
    )
    assert any("estreito demais" in a.texto for a in estreito.avisos)


@pytest.mark.parametrize(
    "dados",
    [
        {"largura": 100},
        {"altura": 99_999},
        {"bandeira": Bandeira(100)},
        {"altura": 2000, "bandeira": Bandeira(1700)},
    ],
)
def test_medidas_impossiveis_dao_erro_explicado(dados):
    with pytest.raises(ErroDeCalculo):
        calcular_estrutura(Estrutura(modulos=[Modulo("fixo")], **dados))


def test_parametros_do_projeto_trocam_o_padrao():
    base = Estrutura(largura=2000, altura=2200, modulos=[Modulo("correr_2f")])
    padrao = _fixacao(calcular_estrutura(base), "Trilho de cima").quantidade
    base.parametros = {"espacamento_cima": 250}
    assert _fixacao(calcular_estrutura(base), "Trilho de cima").quantidade > padrao
