"""O que a pessoa coloca no desenho: ferragens nos vidros e perfis entre eles."""

from dataclasses import replace
from decimal import Decimal

import pytest

from motor import Regras, calcular_item, tabela_exemplo
from motor.composicao import LinhaPerfil
from motor.estrutura import (
    Bandeira,
    Estrutura,
    FerragemManual,
    Modulo,
    PerfilManual,
    Projeto,
    beirada_de_costume,
    beirada_no_ponto,
    calcular_estrutura,
    calcular_projeto,
    ferragem_de_costume,
    ferragem_no_ponto,
    orcamento_do_projeto,
    ponto_da_ferragem,
)
from motor.estrutura.lugares import fica_no_lugar
from motor.estrutura.tipos import TIPOS_MODULO
from motor.modelos import CATALOGO
from motor.precos import FERRAGENS


def _light_holder(folhas=4, **dados) -> Estrutura:
    return Estrutura(
        largura=3000, altura=2400, modulos=[Modulo("light_holder", folhas=folhas)], **dados
    )


def _porta(**dados) -> Estrutura:
    return Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f")], **dados)


def _quantas(resultado, chave) -> int:
    return sum(i.quantidade for i in resultado.ferragens if i.ferragem == chave)


def _vitrine(juncao="perfil_u", **dados) -> Estrutura:
    """Um vidro fixo e uma porta, com bandeira em cima."""
    return Estrutura(
        largura=3000,
        altura=2600,
        bandeira=Bandeira(500, juncao=juncao),
        modulos=[Modulo("fixo", largura=1000), Modulo("correr_2f")],
        **dados,
    )


# ---------------------------------------------------------------------------
# Perfis: em que beirada cai o que a pessoa solta
# ---------------------------------------------------------------------------


def test_mao_amiga_cai_entre_os_vidros_do_light_holder():
    resultado = calcular_estrutura(_light_holder())
    encontros = resultado.encontros_da_peca(0)
    assert [e.numero for e in encontros] == [1, 2, 3]
    for encontro in encontros:
        for desvio in (-150, 0, 150):
            beirada = beirada_no_ponto(resultado, "mao_amiga", encontro.x + desvio, 1200)
            assert (beirada.modulo, beirada.lado, beirada.encontro) == (0, "entre", encontro.numero)
    # e nas duas laterais
    assert beirada_no_ponto(resultado, "mao_amiga", 80, 1200).lado == "esquerda"
    assert beirada_no_ponto(resultado, "mao_amiga", 2920, 1200).lado == "direita"
    # fora do vão, vale a parede mais perto
    assert beirada_no_ponto(resultado, "perfil_u", -90, 1200).lado == "esquerda"
    assert beirada_no_ponto(resultado, "perfil_u", 3090, 1200).lado == "direita"


def test_perfil_que_so_vai_em_pe_ou_deitado():
    resultado = calcular_estrutura(_light_holder())
    meio = resultado.encontros_da_peca(0)[1].x
    assert beirada_no_ponto(resultado, "mao_amiga", meio, 5).lado == "entre"  # solto no piso
    assert beirada_no_ponto(resultado, "perfil_u", meio, 5).lado == "baixo"  # este vai no piso
    assert beirada_no_ponto(resultado, "lh_superior", 10, 1300).lado == "cima"
    assert beirada_no_ponto(resultado, "lh_inferior", 10, 300).lado == "baixo"


def test_perfil_solto_na_peca_certa():
    sala = Estrutura(
        largura=3000,
        altura=2600,
        bandeira=Bandeira(500),
        modulos=[Modulo("fixo"), Modulo("correr_2f", largura=1400), Modulo("fixo")],
    )
    resultado = calcular_estrutura(sala)
    assert beirada_no_ponto(resultado, "perfil_u", 820, 1000).modulo == 1
    assert beirada_no_ponto(resultado, "perfil_u", 780, 1000).modulo == 0
    assert beirada_no_ponto(resultado, "perfil_u", 2500, 2300).modulo == -1
    assert beirada_no_ponto(resultado, "perfil_u", 1500, 2590).lado == "cima"
    vazia = calcular_estrutura(Estrutura(largura=1000, altura=1000))
    assert beirada_no_ponto(vazia, "perfil_u", 500, 500) is None


def test_mao_amiga_entre_os_vidros_entra_na_lista_e_no_desenho():
    estrutura = _light_holder()
    estrutura.modulos[0].perfis = [
        PerfilManual("mao_amiga", "entre", encontro=1),
        PerfilManual("mao_amiga", "entre", -20, encontro=3),
    ]
    resultado = calcular_estrutura(estrutura)
    a1, a2 = resultado.perfis_colocados
    encontros = resultado.encontros_da_peca(0)
    altura = resultado.paineis[0].altura
    assert (a1.x, a1.y, a1.vertical, a1.comprimento) == (encontros[0].x, 35, True, altura)
    assert (a2.x, a2.encontro, a2.comprimento) == (encontros[2].x, 3, altura - 20)
    descricoes = [i.descricao for i in resultado.perfis if i.manual]
    assert descricoes == [
        "A1 · Mão amiga entre os vidros 1 e 2 da peça 1",
        "A2 · Mão amiga entre os vidros 3 e 4 da peça 1",
    ]
    # o transpasse mexe: ela vai junto com o encontro
    estrutura.modulos[0].transpasse = 150
    mexido = calcular_estrutura(estrutura)
    assert mexido.perfis_colocados[0].x == mexido.encontros_da_peca(0)[0].x != a1.x
    # tirou folhas: o encontro 3 não existe mais; avisa e não some calado
    estrutura.modulos[0].folhas = 3
    menos = calcular_estrutura(estrutura)
    assert [p.encontro for p in menos.perfis_colocados] == [1]
    assert any("não existe mais" in aviso.texto for aviso in menos.avisos)


def _metros(resultado) -> dict[str, int]:
    """Quanto vai de cada perfil (mm), como se paga no kit."""
    soma: dict[str, int] = {}
    for item in resultado.perfis:
        soma[item.perfil] = soma.get(item.perfil, 0) + item.total_mm
    return soma


@pytest.mark.parametrize(
    ("tipo", "perfil", "lado", "encontro"),
    [
        ("correr_2f", "transpasse", "entre", 1),
        ("correr_2f", "trilho_superior", "cima", 0),
        ("correr_2f", "capa", "cima", 0),
        ("correr_2f", "perfil_u", "esquerda", 0),
        ("correr_2f", "perfil_u_10", "direita", 0),
        ("correr_4f", "transpasse", "entre", 1),
        ("correr_4f", "cadeirinha", "entre", 2),
        ("correr_4f", "transpasse", "entre", 3),
        ("janela_2f", "trilho_inferior", "baixo", 0),
        ("janela_4f", "cadeirinha", "entre", 2),
        ("light_holder", "lh_superior", "cima", 0),
        ("light_holder", "lh_inferior", "baixo", 0),
        ("light_holder", "lh_leito", "baixo", 0),
        ("light_holder", "perfil_u_10", "direita", 0),
        ("fixo", "perfil_u", "cima", 0),
    ],
)
def test_perfil_posto_onde_o_modelo_ja_leva_nao_conta_duas_vezes(tipo, perfil, lado, encontro):
    def calcular(perfis):
        peca = Modulo(tipo, perfis=perfis)
        return calcular_estrutura(Estrutura(largura=3000, altura=2100, modulos=[peca]))

    um = PerfilManual(perfil, lado, encontro=encontro)
    sozinho, posto = calcular([]), calcular([um])
    assert _metros(posto) == _metros(sozinho)
    (a1,) = [i for i in posto.perfis if i.manual]
    assert a1.perfil == perfil
    # um segundo no mesmo lugar é a mais
    assert _metros(calcular([um, um]))[perfil] == _metros(sozinho)[perfil] + a1.total_mm


def test_perfil_u_embaixo_cobre_a_base_das_folhas_fixas():
    porta = Estrutura(largura=3000, altura=2100, modulos=[Modulo("correr_4f")])
    na_base = [i for i in calcular_estrutura(porta).perfis if "na base" in i.descricao]
    assert [(i.quantidade, i.comprimento) for i in na_base] == [(2, 775)]
    porta.modulos[0].perfis = [PerfilManual("perfil_u", "baixo")]
    postos = [i for i in calcular_estrutura(porta).perfis if i.perfil == "perfil_u"]
    assert [(i.quantidade, i.comprimento, i.manual) for i in postos] == [
        (2, 2100, False),  # as laterais continuam
        (1, 3000, True),  # um inteiro, no lugar dos dois pedaços
    ]


def test_dois_perfis_no_mesmo_encontro_trocam_um_de_cada_vez():
    """A empresa pôs duas mãos amigas por folha (uma em cada vidro): colocar a primeira
    tira só uma das automáticas."""
    modelo = CATALOGO["porta_correr_2f"].composicao
    maos = LinhaPerfil("mao_amiga", "Mão amiga", "altura_folha_movel", 0, 2, "folha_movel")
    composicoes = {"porta_correr_2f": replace(modelo, perfis=(*modelo.perfis, maos))}
    porta = _porta()
    for postas, automaticas in ((0, 2), (1, 1), (2, 0), (3, 0)):
        porta.modulos[0].perfis = [PerfilManual("mao_amiga", "entre", encontro=1)] * postas
        itens = calcular_estrutura(porta, composicoes=composicoes).perfis
        maos_amigas = [i for i in itens if i.perfil == "mao_amiga"]
        assert sum(i.quantidade for i in maos_amigas if i.manual) == postas
        assert sum(i.quantidade for i in maos_amigas if not i.manual) == automaticas


def test_trilho_e_leito_do_light_holder_seguem_as_folhas():
    """Colocados à mão: uma via por folha no trilho e um pedaço de leito por folha."""
    estrutura = _light_holder(aluminio="manual")
    estrutura.modulos[0].perfis = [
        PerfilManual("lh_superior", "cima"),
        PerfilManual("lh_leito", "baixo", -5),
    ]
    trilho, leito = calcular_estrutura(estrutura).perfis
    folha = calcular_estrutura(estrutura).paineis[0].largura
    assert trilho.descricao == "A1 · Trilho superior Light Holder 4 vias em cima da peça 1"
    assert (trilho.quantidade, trilho.comprimento, trilho.vias) == (1, 3000, 4)
    assert (leito.quantidade, leito.comprimento, leito.vias) == (4, folha - 5, 1)
    assert calcular_estrutura(estrutura).perfis_colocados[1].medida == f"4 × {folha - 5} mm"
    # e continuam seguindo quando muda o número de folhas
    estrutura.modulos[0].folhas = 3
    trilho, leito = calcular_estrutura(estrutura).perfis
    assert (trilho.vias, leito.quantidade) == (3, 3)
    # numa porta comum é um perfil como os outros
    porta = _porta(aluminio="manual")
    porta.modulos[0].perfis = [PerfilManual("lh_superior", "cima")]
    assert [(i.quantidade, i.vias) for i in calcular_estrutura(porta).perfis] == [(1, 1)]


def test_perfil_da_empresa_na_lista_do_modelo_nao_soma():
    """O aplicativo não sabe onde vai um perfil que a empresa criou: colocar é dizer onde."""
    modelo = CATALOGO["porta_correr_2f"].composicao
    escova = LinhaPerfil("escova", "Escova de vedação", "altura", 0, 2)
    composicoes = {"porta_correr_2f": replace(modelo, perfis=(*modelo.perfis, escova))}
    porta = _porta()
    sozinha = calcular_estrutura(porta, composicoes=composicoes)
    porta.modulos[0].perfis = [PerfilManual("escova", "direita")]
    posta = calcular_estrutura(porta, composicoes=composicoes)
    assert _metros(posta) == _metros(sozinha) and _metros(posta)["escova"] == 2 * 2100
    # os que têm lugar conhecido não saem por causa dela
    assert _metros(posta)["perfil_u_10"] == 2100


def test_tubo_arrastado_para_baixo_da_bandeira_vira_a_juncao():
    """Fica igual a escolher "Tubo 5 × 5" na junção: a conta toda muda."""
    vitrine = _vitrine()
    sem_tubo = calcular_estrutura(vitrine)
    for x, y in ((1500, 2120), (400, 2050), (2900, 2080)):  # logo em cima ou logo embaixo
        beirada = beirada_no_ponto(sem_tubo, "tubo_50x50", x, y)
        assert (beirada.modulo, beirada.lado, beirada.tamanho) == (-1, "baixo", 3000)
    assert beirada_de_costume(sem_tubo, 1, "tubo_50x50") == beirada

    vitrine.bandeira.perfis = [PerfilManual("tubo_50x50", "baixo")]
    assert vitrine.bandeira.juncao == "perfil_u" and vitrine.bandeira.juncao_usada == "tubo"
    arrastado, escolhido = calcular_estrutura(vitrine), calcular_estrutura(_vitrine("tubo"))
    medidas = [(p.nome, p.largura, p.altura, p.y) for p in arrastado.paineis]
    assert medidas == [(p.nome, p.largura, p.altura, p.y) for p in escolhido.paineis]
    assert [v.titulo for v in arrastado.verificacoes] == [v.titulo for v in escolhido.verificacoes]
    assert any(v.titulo.startswith("Tubo 5 × 5 da bandeira") for v in arrastado.verificacoes)
    tubos = [
        (p.quantidade, p.comprimento, p.manual) for p in arrastado.perfis if "5 × 5" in p.descricao
    ]
    assert tubos[0] == (1, 3000, True)  # um só: o arrastado (A1)
    (a1,) = arrastado.perfis_colocados
    assert (a1.y, a1.grossura) == (arrastado.altura_modulos, 50)

    vitrine.bandeira.trocar_juncao("ferragens")
    assert vitrine.bandeira.perfis == [] and vitrine.bandeira.juncao_usada == "ferragens"


def test_tubo_arrastado_para_outro_lugar_e_so_um_perfil():
    vitrine = _vitrine()
    vitrine.bandeira.perfis = [PerfilManual("tubo_50x50", "cima")]
    resultado = calcular_estrutura(vitrine)
    assert vitrine.bandeira.juncao_usada == "perfil_u"
    assert not any(v.titulo.startswith("Tubo") for v in resultado.verificacoes)
    # sem bandeira, o tubo em cima da porta fica nela
    porta = calcular_estrutura(_porta())
    assert beirada_no_ponto(porta, "tubo_50x50", 1000, 2090).modulo == 0


def test_varios_perfis_na_mesma_beirada_ficam_lado_a_lado():
    porta = _porta()
    porta.modulos[0].perfis = [
        PerfilManual("perfil_u", "direita"),
        PerfilManual("mao_amiga", "direita"),
        PerfilManual("perfil_u", "esquerda"),
    ]
    assert [p.ordem for p in calcular_estrutura(porta).perfis_colocados] == [0, 1, 0]


def test_perfil_tocado_na_lista_vai_na_beirada_de_costume():
    """Sem arrastar: cada toque põe na próxima beirada em que ele costuma ir."""

    def tocar(estrutura, perfil, vezes, peca=0):
        onde = []
        dona = estrutura.bandeira if peca == -1 else estrutura.modulos[peca]
        for _ in range(vezes):
            beirada = beirada_de_costume(calcular_estrutura(estrutura), peca, perfil)
            dona.perfis.append(PerfilManual(perfil, beirada.lado, encontro=beirada.encontro))
            onde.append(f"{beirada.lado}{beirada.encontro or ''}")
        return onde

    # a mão amiga vai de encontro em encontro, depois nas laterais e volta ao primeiro
    entre = ["entre1", "entre2", "entre3", "esquerda", "direita", "entre1"]
    assert tocar(_light_holder(), "mao_amiga", 6) == entre
    # o perfil U de 10 mm, onde a porta fecha (a folha que corre é a da direita)
    assert tocar(_porta(), "perfil_u_10", 2) == ["direita", "esquerda"]
    quatro = Estrutura(largura=3000, altura=2100, modulos=[Modulo("correr_4f")])
    assert tocar(quatro, "cadeirinha", 1) == ["entre2"]  # fecha no meio
    assert tocar(_porta(), "perfil_u", 4) == ["cima", "baixo", "esquerda", "direita"]
    assert tocar(_porta(), "lh_leito", 2) == ["baixo", "cima"]
    assert tocar(_porta(), "corrimao", 2) == ["cima", "baixo"]
    com_bandeira = _porta(bandeira=Bandeira(400))
    assert tocar(com_bandeira, "tubo_50x50", 2, peca=-1) == ["baixo", "cima"]


# ---------------------------------------------------------------------------
# Ferragens: o lugar no vidro
# ---------------------------------------------------------------------------


def test_ferragem_cai_onde_foi_solta():
    resultado = calcular_estrutura(_porta())
    fixa, movel = resultado.paineis
    peca, manual = ferragem_no_ponto(resultado, "puxador", movel.x + movel.largura - 83, 1012)
    assert peca == 0
    assert (manual.vidro, manual.lado, manual.distancia_mm) == (2, "direita", 80)
    assert (manual.base, manual.altura_mm) == ("baixo", 1000)
    # perto do alto do vidro a altura sai de cima
    _, em_cima = ferragem_no_ponto(resultado, "trinco", 100, 2060)
    assert (em_cima.vidro, em_cima.lado, em_cima.distancia_mm) == (1, "esquerda", 100)
    assert (em_cima.base, em_cima.altura_mm) == ("cima", 30)
    # no transpasse, o vidro da frente
    meio = resultado.encontros_da_peca(0)[0].x
    assert ferragem_no_ponto(resultado, "puxador", meio, 900)[1].vidro == 2
    # fora do vão, no vidro mais perto, encostada na beirada
    _, fora = ferragem_no_ponto(resultado, "puxador", 2300, 1015)
    assert (fora.vidro, fora.lado, fora.distancia_mm) == (2, "direita", 0)
    assert ferragem_no_ponto(calcular_estrutura(Estrutura()), "puxador", 10, 10) is None


def test_conector_encosta_na_beirada_do_vidro():
    """Ele liga dois vidros: perto da beirada, fica em cima dela."""
    vitrine = calcular_estrutura(
        Estrutura(largura=2000, altura=2100, modulos=[Modulo("fixo", folhas=2)])
    )
    _, em_cima = ferragem_no_ponto(vitrine, "conector_bandeira", 300, 2060)
    assert (em_cima.base, em_cima.altura_mm, em_cima.distancia_mm) == ("cima", 0, 300)
    assert em_cima.lugar == "300 mm da esquerda, na beirada de cima"
    _, entre = ferragem_no_ponto(vitrine, "conector_bandeira", 960, 1000)
    assert (entre.vidro, entre.lado, entre.distancia_mm) == (1, "direita", 0)
    assert entre.lugar == "1000 mm de baixo, na beirada direita"
    _, no_meio = ferragem_no_ponto(vitrine, "conector_bandeira", 500, 1005)
    assert no_meio.distancia_mm > 80 and no_meio.altura_mm == 1000


@pytest.mark.parametrize("tipo", sorted(TIPOS_MODULO))
def test_o_lugar_no_desenho_e_o_mesmo_em_que_soltou(tipo):
    estrutura = Estrutura(largura=2400, altura=2600, bandeira=Bandeira(500), modulos=[Modulo(tipo)])
    resultado = calcular_estrutura(estrutura)
    for x in range(100, 2400, 170):
        for y in range(60, 2560, 230):
            peca, manual = ferragem_no_ponto(resultado, "puxador", x, y)
            painel = resultado.paineis[resultado.vidros_da_peca(peca)[manual.vidro - 1]]
            if not (painel.x < x < painel.x + painel.largura):
                continue  # caiu numa junta ou num vão entre vidros
            if not (painel.y < y < painel.y + painel.altura):
                continue
            no_desenho = ponto_da_ferragem(painel, manual)
            assert abs(no_desenho[0] - x) <= 5 and abs(no_desenho[1] - y) <= 5


def test_ferragem_vai_junto_quando_a_medida_muda():
    porta = _porta()
    porta.modulos[0].ferragens = [FerragemManual("puxador", 2, "direita", 80, "baixo", 1000)]
    [antes] = calcular_estrutura(porta).ferragens_colocadas
    porta.largura = 2600
    [depois] = calcular_estrutura(porta).ferragens_colocadas
    assert 2000 - antes.x == 2600 - depois.x == 80
    porta.altura = 700  # o vidro ficou mais baixo que a altura do puxador
    [baixa] = calcular_estrutura(porta).ferragens_colocadas
    assert baixa.y <= 700
    # um vidro que não existe mais: fica no último
    porta.modulos[0].ferragens[0].vidro = 9
    assert calcular_estrutura(porta).ferragens_colocadas[0].vidro == 2


# ---------------------------------------------------------------------------
# Ferragens: quantas entram na lista
# ---------------------------------------------------------------------------


def test_colocar_o_puxador_no_lugar_nao_conta_dois():
    porta = _porta()
    assert _quantas(calcular_estrutura(porta), "puxador") == 1
    porta.modulos[0].ferragens = [FerragemManual("puxador", 2, "direita", 80)]
    assert _quantas(calcular_estrutura(porta), "puxador") == 1
    porta.modulos[0].ferragens.append(FerragemManual("puxador", 2, "direita", 80, altura_mm=500))
    resultado = calcular_estrutura(porta)
    assert _quantas(resultado, "puxador") == 2  # o segundo é a mais
    assert [f.etiqueta for f in resultado.ferragens_colocadas] == ["F1", "F2"]
    assert _quantas(resultado, "roldana") == 2  # as outras automáticas continuam
    assert not [f for f in resultado.ferragens_automaticas if f.ferragem == "puxador"]


def test_puxador_da_empresa_toma_o_lugar_do_automatico():
    tabela = tabela_exemplo()
    tabela.ferragens["puxador_tubular"] = Decimal("89.90")
    tabela.nomes_ferragens["puxador_tubular"] = "Puxador tubular 60 cm"
    porta = _porta()
    porta.modulos[0].ferragens = [FerragemManual("puxador_tubular", 2, "direita", 60)]
    resultado = calcular_estrutura(porta, tabela=tabela)
    assert _quantas(resultado, "puxador") == 0 and _quantas(resultado, "puxador_tubular") == 1
    [colocada] = resultado.ferragens_colocadas
    assert colocada.nome == "Puxador tubular 60 cm"
    # outra ferragem qualquer só soma
    porta.modulos[0].ferragens = [FerragemManual("dobradica", 1, "esquerda", 60)]
    resultado = calcular_estrutura(porta, tabela=tabela)
    assert _quantas(resultado, "dobradica") == 1 and _quantas(resultado, "puxador") == 1


def test_modo_manual_so_conta_as_colocadas():
    porta = _porta(modo_ferragens="manual")
    resultado = calcular_estrutura(porta)
    assert [f.ferragem for f in resultado.ferragens] == ["silicone_pu"]  # vem da fixação
    assert not resultado.ferragens_automaticas
    porta.fixar_baixo = "parafuso"
    assert calcular_estrutura(porta).ferragens == []
    porta.modulos[0].ferragens = [
        FerragemManual("puxador", 2, "direita", 80),
        FerragemManual("puxador", 2, "direita", 80, altura_mm=300),
    ]
    resultado = calcular_estrutura(porta)
    assert [(f.ferragem, f.quantidade) for f in resultado.ferragens] == [("puxador", 2)]


@pytest.mark.parametrize("juncao", ["", "ferragens"])
@pytest.mark.parametrize("tipo", TIPOS_MODULO)
def test_por_a_ferragem_que_a_peca_ja_leva_nao_conta_duas_vezes(tipo, juncao):
    """Tocando na lista até passar da quantidade automática: só o que passa soma."""

    def ferragens(postas):
        return calcular_estrutura(
            Estrutura(
                largura=2000,
                altura=2600,
                bandeira=Bandeira(450, juncao=juncao) if juncao else None,
                modulos=[Modulo(tipo, ferragens=list(postas))],
            )
        )

    def contar(resultado, chave):
        """Quantas da família dela (a fechadura de vidro troca a de correr) e as outras."""
        dela, outras = 0, {}
        for item in resultado.ferragens:
            if fica_no_lugar(chave, item.ferragem):
                dela += item.quantidade
            else:
                outras[item.ferragem] = item.quantidade
        return dela, outras

    assert not fica_no_lugar("guia_piso", "guia_lh")  # nome parecido, outro serviço
    for chave in FERRAGENS:
        if chave == "silicone_pu":  # sai da fixação, não se coloca no vidro
            continue
        tinha, outras = contar(ferragens([]), chave)
        postas = []
        for quantas in range(1, 5):
            postas.append(ferragem_de_costume(ferragens(postas), 0, chave))
            assert contar(ferragens(postas), chave) == (max(tinha, quantas), outras), chave


def test_tirar_uma_ferragem_automatica():
    porta = _porta()
    porta.modulos[0].sem_ferragens = ["fechadura_correr"]
    resultado = calcular_estrutura(porta)
    assert _quantas(resultado, "fechadura_correr") == 0 and _quantas(resultado, "puxador") == 1
    assert resultado.automaticas_da_peca[0] == {"roldana": 2, "puxador": 1, "guia_piso": 1}
    # a que a pessoa coloca conta mesmo assim
    porta.modulos[0].ferragens = [FerragemManual("fechadura_correr", 2, "direita", 40)]
    assert _quantas(calcular_estrutura(porta), "fechadura_correr") == 1


def test_conector_colocado_no_lugar_do_automatico():
    vitrine = Estrutura(
        largura=1500,
        altura=2600,
        bandeira=Bandeira(500, juncao="ferragens"),
        modulos=[Modulo("fixo")],
    )
    antes = calcular_estrutura(vitrine)
    quantos = len(antes.conectores)
    assert quantos == _quantas(antes, "conector_bandeira") == 3
    # arrastar um conector para a beirada de cima do vidro troca o mais perto
    vitrine.modulos[0].ferragens = [
        FerragemManual("conector_bandeira", 1, "esquerda", 200, "cima", 20)
    ]
    depois = calcular_estrutura(vitrine)
    assert _quantas(depois, "conector_bandeira") == 3 and len(depois.conectores) == 2
    assert min(antes.conectores) not in depois.conectores
    # longe da bandeira ele é um a mais (prende em outro vidro)
    vitrine.modulos[0].ferragens = [
        FerragemManual("conector_bandeira", 1, "esquerda", 40, "baixo", 900)
    ]
    assert _quantas(calcular_estrutura(vitrine), "conector_bandeira") == 4


def test_conector_onde_ja_vai_perfil_u_avisa():
    def avisos(vitrine) -> list[str]:
        return [a.texto for a in calcular_estrutura(vitrine).avisos if "conector" in a.texto]

    vitrine = _vitrine()
    solto = calcular_estrutura(vitrine)
    for x in (100, 900):  # solto perto da junção, encosta nela
        _, manual = ferragem_no_ponto(solto, "conector_bandeira", x, 2085)
        vitrine.modulos[0].ferragens.append(manual)
    assert len(avisos(vitrine)) == 1 and avisos(vitrine)[0].startswith("F1, F2:")
    vitrine.bandeira.juncao = "ferragens"
    assert not avisos(vitrine)
    assert _quantas(calcular_estrutura(vitrine), "conector_bandeira") == 2  # no lugar dos 2


def test_furacao_do_vidro_diz_onde_vai_a_ferragem():
    porta = _porta()
    porta.modulos[0].ferragens = [FerragemManual("puxador", 2, "direita", 80, "baixo", 1000)]
    movel = calcular_estrutura(porta).paineis[1]
    assert movel.furacao.endswith("puxador a 80 mm da direita e 1000 mm de baixo")
    # folhas iguais com furo em lugar diferente são duas linhas na lista de corte
    lh = _light_holder()
    lh.modulos[0].ferragens = [FerragemManual("puxador", 1, "esquerda", 50, "baixo", 1000)]
    pecas = calcular_estrutura(lh).pecas
    assert sorted(p.quantidade for p in pecas) == [1, 3]


@pytest.mark.parametrize("tipo", sorted(TIPOS_MODULO))
@pytest.mark.parametrize(
    "chave", ["puxador", "fechadura_correr", "conector_bandeira", "dobradica", "roldana", "outra"]
)
def test_tocar_na_lista_poe_cada_uma_num_lugar(tipo, chave):
    estrutura = Estrutura(largura=2400, altura=2100, modulos=[Modulo(tipo)])
    lugares = set()
    for _ in range(5):
        resultado = calcular_estrutura(estrutura)
        manual = ferragem_de_costume(resultado, 0, chave)
        painel = resultado.paineis[resultado.vidros_da_peca(0)[manual.vidro - 1]]
        x, y = ponto_da_ferragem(painel, manual)
        assert painel.x <= x <= painel.x + painel.largura
        assert painel.y <= y <= painel.y + painel.altura
        lugares.add((x, y))
        estrutura.modulos[0].ferragens.append(manual)
    assert len(lugares) == 5  # nenhuma em cima da outra


def test_puxador_na_faixa_do_transpasse_avisa():
    """Ali a outra folha passa na frente do vidro e bate no puxador."""
    porta = _light_holder()
    faixa = calcular_estrutura(porta).encontros_da_peca(0)[0]
    for x, ferragem, avisa in (
        (faixa.x, "puxador", True),
        (faixa.fim + 100, "puxador", False),
        (faixa.x, "trinco", False),  # o trinco prende uma folha na outra
    ):
        porta.modulos[0].ferragens = []
        _, manual = ferragem_no_ponto(calcular_estrutura(porta), ferragem, x, 1000)
        porta.modulos[0].ferragens = [manual]
        avisos = [a.texto for a in calcular_estrutura(porta).avisos if "transpasse" in a.texto]
        assert bool(avisos) == avisa, (x, ferragem)


def test_puxador_tocado_na_lista_vai_na_beirada_que_fecha():
    for lado in ("esquerda", "direita"):
        porta = Estrutura(largura=2000, altura=2100, modulos=[Modulo("correr_2f", lado=lado)])
        resultado = calcular_estrutura(porta)
        manual = ferragem_de_costume(resultado, 0, "puxador")
        painel = resultado.paineis[resultado.vidros_da_peca(0)[manual.vidro - 1]]
        assert painel.papel == "movel" and manual.lado == lado


# ---------------------------------------------------------------------------
# Salvar e orçamento
# ---------------------------------------------------------------------------


def test_ferragens_vao_e_voltam_do_json():
    estrutura = _light_holder(fixar_baixo="nada", fixar_laterais="pu", modo_ferragens="manual")
    estrutura.bandeira = Bandeira(400, ferragens=[FerragemManual("conector_bandeira", 2)])
    estrutura.modulos[0].ferragens = [FerragemManual("puxador", 3, "direita", 70, "cima", 900)]
    estrutura.modulos[0].sem_ferragens = ["guia_lh"]
    estrutura.modulos[0].perfis = [PerfilManual("mao_amiga", "entre", 0, 2)]
    projeto = Projeto(estruturas=[estrutura])
    assert Projeto.de_dict(projeto.para_dict()) == projeto
    estragada = FerragemManual.de_dict(
        {"ferragem": "puxador", "vidro": -4, "lado": "x", "distancia_mm": "abc", "base": 3}
    )
    assert estragada == FerragemManual("puxador")
    assert Modulo.de_dict({"tipo": "fixo", "ferragens": [{"vidro": 1}, "lixo"]}).ferragens == []


def test_ferragem_colocada_entra_no_orcamento():
    porta = _porta()
    projeto = Projeto(estruturas=[porta])
    antes = orcamento_do_projeto(calcular_projeto(projeto)).itens[0]
    porta.modulos[0].ferragens = [
        FerragemManual("puxador", 2, "direita", 80),
        FerragemManual("conector_bandeira", 1, "esquerda", 60),
        FerragemManual("conector_bandeira", 1, "esquerda", 60, "cima", 60),
    ]
    porta.modulos[0].perfis = [PerfilManual("mao_amiga", "entre", encontro=1)]
    depois = orcamento_do_projeto(calcular_projeto(projeto)).itens[0]
    tabela = tabela_exemplo()

    def linhas(item):
        return {ln.descricao: ln.quantidade for ln in calcular_item(item, tabela, Regras()).linhas}

    antes, depois = linhas(antes), linhas(depois)
    assert depois["Puxador"] == antes["Puxador"] == 1
    assert "Conector de vidro" not in antes and depois["Conector de vidro"] == 2
    mao_amiga = {d: q for d, q in depois.items() if d.startswith("Mão amiga")}
    assert list(mao_amiga.values()) == [Decimal("2.07")]
