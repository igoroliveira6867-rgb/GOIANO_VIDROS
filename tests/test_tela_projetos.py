"""A tela de montar projetos sem o Flutter: arrastar, deslizar, janelinhas e desfazer."""

import time
from types import SimpleNamespace

import flet as ft
import pytest

from aplicativo.tela_projetos import EditorProjeto
from motor.estrutura import NAO_PASSA, OK, Bandeira, Estrutura, Modulo, PerfilManual, Projeto
from tests.conftest import dentro_de


def textos(controle: ft.Control) -> list[str]:
    return [texto.value for texto in dentro_de(controle, ft.Text)]


@pytest.fixture
def abrir(app):
    """Abre o editor com uma estrutura, no tamanho de um computador."""

    def abrir_projeto(*modulos: Modulo, largura=3000, altura=2400, **dados) -> EditorProjeto:
        app.page.de_computador()
        estrutura = Estrutura(largura=largura, altura=altura, modulos=list(modulos), **dados)
        app.abrir_projeto(Projeto(nome="Obra", estruturas=[estrutura]))
        return app._abertas[-1][1]

    return abrir_projeto


def light_holder() -> Modulo:
    return Modulo("light_holder", folhas=4)


def da_lista(editor: EditorProjeto, o_que: str, chave: str) -> ft.Draggable:
    editor._abrir_lista(o_que)
    return next(d for d in dentro_de(editor.paleta, ft.Draggable) if d.data.chave == chave)


def do_desenho(editor: EditorProjeto, o_que: str, de: tuple[int, int] | None) -> ft.Draggable:
    """O que já está no desenho: ``de`` = (peça, posição); None = uma ferragem automática."""
    return next(
        d
        for d in dentro_de(editor.desenho.area, ft.Draggable)
        if (d.data.o_que, d.data.de) == (o_que, de)
    )


def arrastar(editor: EditorProjeto, cartao: ft.Draggable, x: float, y: float) -> str:
    """Leva o meio da miniatura até o ponto (x, y) do vão, em mm, e solta.

    Devolve o que a prévia dizia antes de soltar.
    """
    miniatura, arrastado, desenho = cartao.content_feedback, cartao.data, editor.desenho
    # O Flet só diz onde está o canto dela: tem que ser do tamanho que o desenho acha.
    assert (miniatura.width, miniatura.height) == (arrastado.largura, arrastado.altura)
    evento = SimpleNamespace(
        src=cartao,
        local_position=SimpleNamespace(
            x=desenho.px(x) - miniatura.width / 2, y=desenho.py(y) - miniatura.height / 2
        ),
    )
    alvo = desenho.area.content
    alvo.on_move(evento)
    assert desenho._previa.visible
    previa = desenho._texto_previa.value if desenho._balao.visible else ""
    alvo.on_accept(evento)
    return previa


def salvo(app) -> Estrutura:
    (projeto,) = app.dados.listar_projetos()
    return projeto.estruturas[0]


def aviso(app) -> str:
    return next(
        j for j in reversed(app.page.janelinhas) if isinstance(j, ft.SnackBar)
    ).content.value


# ---------------------------------------------------------------------------
# Arrastar o alumínio
# ---------------------------------------------------------------------------


def test_mao_amiga_nas_duas_laterais_e_entre_cada_par_de_vidros(app, abrir):
    editor = abrir(light_holder())
    encontros = [e.x for e in editor.resultado.encontros_da_peca(0)]
    previas = [
        arrastar(editor, da_lista(editor, "perfil", "mao_amiga"), x, 1200)
        for x in (0, 3000, *encontros)
    ]
    assert [(p.lado, p.encontro) for p in salvo(app).modulos[0].perfis] == [
        ("esquerda", 0),
        ("direita", 0),
        ("entre", 1),
        ("entre", 2),
        ("entre", 3),
    ]
    # a prévia já dizia onde ia cair
    assert previas[1] == "Mão amiga: na lateral direita da peça 1"
    assert previas[3] == "Mão amiga: entre os vidros 2 e 3 da peça 1"


def test_mudar_o_aluminio_de_lugar_e_desfazer(app, abrir):
    editor = abrir(light_holder(), Modulo("fixo", largura=600))
    arrastar(editor, da_lista(editor, "perfil", "perfil_u_10"), 0, 1200)
    editor.e.modulos[0].perfis[0].ajuste_mm = -15
    arrastar(editor, do_desenho(editor, "perfil", (0, 0)), 3000, 1200)
    estrutura = salvo(app)
    assert estrutura.modulos[0].perfis == []
    assert estrutura.modulos[1].perfis == [PerfilManual("perfil_u_10", "direita", -15)]
    assert editor.selecionado == 1  # o painel mostra a peça em que caiu
    editor._desfazer()
    assert [len(m.perfis) for m in salvo(app).modulos] == [1, 0]
    editor._desfazer()
    assert [len(m.perfis) for m in salvo(app).modulos] == [0, 0]


def test_tubo_solto_na_juncao_entra_na_conta_e_vai_um_so(app, abrir):
    editor = abrir(Modulo("fixo", largura=1000), Modulo("correr_2f"), bandeira=Bandeira(500))
    assert not any(v.titulo.startswith("Tubo") for v in editor.resultado.verificacoes)
    for y in (1890, 1930):  # logo embaixo e logo em cima da junção
        previa = arrastar(editor, da_lista(editor, "perfil", "tubo_50x50"), 1500, y)
        assert previa == "Tubo 5 × 5 cm: embaixo da bandeira"
    assert aviso(app) == "O tubo 5 × 5 já está entre a bandeira e as peças de baixo."
    assert salvo(app).bandeira.perfis == [PerfilManual("tubo_50x50", "baixo")]
    assert any(v.titulo.startswith("Tubo 5 × 5 da bandeira") for v in editor.resultado.verificacoes)
    # levar o tubo para cima da bandeira desfaz a junção
    arrastar(editor, do_desenho(editor, "perfil", (-1, 0)), 1500, 2390)
    assert salvo(app).bandeira.juncao_usada == "perfil_u"


# ---------------------------------------------------------------------------
# Arrastar as ferragens
# ---------------------------------------------------------------------------


def test_puxador_arrastado_entra_no_orcamento_no_lugar_do_automatico(app, abrir):
    editor = abrir(light_holder())
    assert editor.resultado.automaticas_da_peca[0]["puxador"] == 2
    previa = arrastar(editor, da_lista(editor, "ferragem", "puxador"), 2900, 1050)
    (puxador,) = editor.resultado.ferragens_colocadas
    assert previa == f"Puxador: {puxador.lugar} (vidro V1)"
    arrastar(editor, da_lista(editor, "ferragem", "dobradica"), 1500, 1050)
    editor._gerar_orcamento("kit", False)
    (orcamento,) = app.dados.listar_orcamentos()
    ferragens = {f.ferragem: f.quantidade for f in orcamento.itens[0].projeto.ferragens}
    assert ferragens["puxador"] == 2 and ferragens["dobradica"] == 1


def test_levar_a_ferragem_automatica_para_outro_vidro(app, abrir):
    editor = abrir(light_holder())
    antes = sum(f.quantidade for f in editor.resultado.ferragens)
    arrastar(editor, do_desenho(editor, "ferragem", None), 1500, 1000)
    assert len(salvo(app).modulos[0].ferragens) == 1
    assert sum(f.quantidade for f in editor.resultado.ferragens) == antes  # não conta dois
    arrastar(editor, do_desenho(editor, "ferragem", (0, 0)), 200, 735)  # de novo
    (ferragem,) = salvo(app).modulos[0].ferragens
    assert (ferragem.vidro, ferragem.altura_mm) == (1, 700)  # o vidro começa 35 mm acima


def test_ferragem_sem_vidro_nenhum_avisa(app, abrir):
    editor = abrir()
    assert arrastar(editor, da_lista(editor, "ferragem", "puxador"), 1500, 1000).startswith("Ponha")
    assert aviso(app) == "Ponha antes uma porta, janela ou vidro no vão."
    assert editor.historico == []


def test_nome_da_peca_sai_de_baixo_do_conector(app, abrir):
    def topo_do_nome() -> float:
        return next(
            solto.top
            for solto in dentro_de(editor.desenho.area, ft.TransparentPointer)
            if textos(solto) == ["1. Vidro fixo"]
        )

    editor = abrir(Modulo("fixo"))
    livre = topo_do_nome()
    conector = da_lista(editor, "ferragem", "conector_bandeira")
    arrastar(editor, conector, 2500, 2390)  # no outro canto: o nome fica onde estava
    assert topo_do_nome() == livre
    arrastar(editor, conector, 200, 2390)
    assert topo_do_nome() > livre


def test_tirar_a_automatica_e_por_de_volta(app, abrir):
    editor = abrir(light_holder())
    editor.selecionar(0)

    def botao(dica: str) -> ft.IconButton:
        botoes = dentro_de(editor.secao_peca, ft.IconButton)
        return [b for b in botoes if b.tooltip == dica][-1]

    botao("Tirar desta peça").on_click(None)  # a última: a fechadura
    assert salvo(app).modulos[0].sem_ferragens == ["fechadura_correr"]
    assert "fechadura_correr" not in {f.ferragem for f in editor.resultado.ferragens}
    botao("Pôr de volta").on_click(None)  # toque duplo: o botão apareceu no mesmo lugar
    assert salvo(app).modulos[0].sem_ferragens == ["fechadura_correr"]
    app._ultimo_toque -= 1  # agora sim, um segundo depois
    botao("Pôr de volta").on_click(None)
    assert salvo(app).modulos[0].sem_ferragens == []


def test_so_as_ferragens_que_a_pessoa_colocar(app, abrir):
    editor = abrir(light_holder())
    escolha = SimpleNamespace(control=SimpleNamespace(value="manual"))
    editor.campo_modo_ferragens.on_select(escolha)
    editor.campo_modo_aluminio.on_select(escolha)
    assert editor.resultado.perfis == []
    assert [f.ferragem for f in editor.resultado.ferragens] == ["silicone_pu"]
    arrastar(editor, da_lista(editor, "ferragem", "puxador"), 2900, 1050)
    arrastar(editor, da_lista(editor, "perfil", "lh_superior"), 1500, 2300)
    assert {f.ferragem for f in editor.resultado.ferragens} == {"puxador", "silicone_pu"}
    assert [p.perfil for p in editor.resultado.perfis] == ["lh_superior"]
    assert salvo(app).modo_ferragens == salvo(app).aluminio == "manual"


# ---------------------------------------------------------------------------
# Janelinhas: a medida certa e o "Tirar"
# ---------------------------------------------------------------------------


def botao_da_janelinha(app, texto: str) -> ft.Control:
    janelinha = next(j for j in reversed(app.page.janelinhas) if isinstance(j, ft.AlertDialog))
    return next(b for b in janelinha.actions if b.content == texto)


def campo_da_janelinha(app, rotulo: str) -> ft.Control:
    janelinha = next(j for j in reversed(app.page.janelinhas) if isinstance(j, ft.AlertDialog))
    campos = [*dentro_de(janelinha, ft.TextField), *dentro_de(janelinha, ft.Dropdown)]
    return next(c for c in campos if c.label == rotulo)


def test_janelinha_da_ferragem_acerta_a_medida_e_tira(app, abrir):
    editor = abrir(light_holder())
    arrastar(editor, da_lista(editor, "ferragem", "puxador"), 2900, 1050)
    editor.abrir_ferragem(0, 0)
    janelinha = app.page.janelinhas[-1]
    distancia, altura = (campo_da_janelinha(app, r) for r in ("Distância", "Altura"))
    distancia.value, altura.value = "9999", "1000"
    botao_da_janelinha(app, "Salvar").on_click(None)
    assert janelinha.open and distancia.error and not altura.error  # fora do vidro: não salva
    distancia.value = "75"
    botao_da_janelinha(app, "Salvar").on_click(None)
    assert not janelinha.open
    (ferragem,) = salvo(app).modulos[0].ferragens
    assert (ferragem.vidro, ferragem.lado, ferragem.distancia_mm) == (4, "direita", 75)
    editor.abrir_ferragem(0, 0)
    botao_da_janelinha(app, "Tirar").on_click(None)
    assert salvo(app).modulos[0].ferragens == []


def test_toque_duplo_na_janelinha_vale_por_um(app, abrir):
    def tocar_duas_vezes(texto: str) -> None:
        botao = botao_da_janelinha(app, texto)
        botao.on_click(None)
        botao.on_click(None)  # chega depois de a janelinha fechar

    editor = abrir(light_holder())
    for abrir_janelinha in (editor.abrir_perfil, editor.abrir_ferragem):
        for _ in range(3):
            abrir_janelinha(0)
            tocar_duas_vezes("Pôr")
        abrir_janelinha(0, 0)
        tocar_duas_vezes("Tirar")
    peca = salvo(app).modulos[0]
    assert (len(peca.perfis), len(peca.ferragens)) == (2, 2)

    editor._duplicar_estrutura()
    editor._duplicar_estrutura()
    editor._confirmar_exclusao_estrutura()
    tocar_duas_vezes("Excluir")
    (projeto,) = app.dados.listar_projetos()
    assert len(projeto.estruturas) == 2


def test_por_aluminio_pela_janelinha(app, abrir):
    editor = abrir(light_holder())
    editor.abrir_perfil(0)
    aluminio, onde = (campo_da_janelinha(app, r) for r in ("Alumínio", "Onde"))
    aluminio.value = "mao_amiga"
    aluminio.on_select(None)
    assert onde.value == "entre:1"  # o lugar de costume dela
    campo_da_janelinha(app, "Ajuste na medida").value = "-10"
    botao_da_janelinha(app, "Pôr").on_click(None)
    assert salvo(app).modulos[0].perfis == [PerfilManual("mao_amiga", "entre", -10, 1)]


def test_trilho_e_leito_do_light_holder_mostram_vias_e_pedacos(app, abrir):
    editor = abrir(light_holder())
    folha = editor.resultado.paineis[0].largura
    editor.abrir_perfil(0)
    aluminio, ajuste = (campo_da_janelinha(app, r) for r in ("Alumínio", "Ajuste na medida"))
    assert not any("(por via)" in opcao.text for opcao in aluminio.options)
    for chave, medida in (
        ("lh_superior", "Medida: 3000 mm, 4 vias"),
        ("lh_leito", f"Medida: 4 × {folha} mm"),
        ("mao_amiga", f"Medida: {editor.resultado.paineis[0].altura} mm"),
    ):
        aluminio.value = chave
        aluminio.on_select(None)
        assert medida in textos(app.page.janelinhas[-1])
    aluminio.value = "lh_leito"
    aluminio.on_select(None)
    ajuste.value = "-9999"
    ajuste.on_change(None)
    assert "Escolha outro lugar" in textos(app.page.janelinhas[-1])
    ajuste.value = ""
    botao_da_janelinha(app, "Pôr").on_click(None)
    na_peca = textos(editor.secao_peca)
    assert "Leito Light Holder" in na_peca and f"Embaixo · 4 × {folha} mm" in na_peca
    arrastar(editor, da_lista(editor, "perfil", "lh_superior"), 1500, 2390)
    assert "Trilho superior Light Holder 4 vias" in textos(editor.secao_peca)


# ---------------------------------------------------------------------------
# Transpasse, fixação e peças
# ---------------------------------------------------------------------------


def test_deslizar_o_transpasse_muda_o_desenho_na_hora_e_desfaz_de_uma_vez(app, abrir):
    editor = abrir(light_holder())
    editor.selecionar(0)
    barra = next(dentro_de(editor.secao_peca, ft.Slider))
    assert barra.value == 50 and "transpasse 50" in textos(editor.desenho.area)
    antes = editor.resultado.paineis[0].largura
    for valor in (60.0, 90.0, 120.0):
        barra.value = valor
        barra.on_change(SimpleNamespace(control=barra))
        assert textos(editor.desenho.area).count(f"transpasse {valor:.0f}") == 3
    assert editor.resultado.paineis[0].largura > antes  # a folha cresce junto
    assert editor.historico == []  # enquanto desliza, nada é guardado
    barra.on_change_end(SimpleNamespace(control=barra))
    assert salvo(app).modulos[0].transpasse == 120
    editor._desfazer()
    assert salvo(app).modulos[0].transpasse is None and editor.historico == []


def test_escolher_como_prender_embaixo_e_nas_laterais(app, abrir):
    editor = abrir(light_holder())
    linhas = [c for c in dentro_de(editor.secao_fixacao, ft.Container) if c.on_click]
    assert len(linhas) == 6  # parafuso, PU e nada: embaixo e nas laterais
    assert [i for i, linha in enumerate(linhas) if linha.bgcolor] == [1, 3]
    com_pu = editor.resultado.parafusos_total
    linhas[0].on_click(None)
    assert salvo(app).fixar_baixo == "parafuso" and editor.resultado.situacao == OK
    assert editor.resultado.parafusos_total > com_pu
    linhas[2].on_click(None)
    assert salvo(app).fixar_baixo == "nada" and editor.resultado.situacao == NAO_PASSA
    linhas[1].on_click(None)
    linhas[4].on_click(None)
    assert salvo(app).fixar_laterais == "pu" and editor.resultado.situacao == OK
    assert {c.local for c in editor.resultado.colagens} == {
        "Trilho de baixo (7 mm)",
        "Lateral esquerda",
        "Lateral direita",
    }


def test_parametro_digitado_errado_avisa_e_fica_como_estava(app, abrir):
    editor = abrir(Modulo("correr_4f"))
    campo = editor.campos_parametros["espacamento_cima"]
    parafusos = editor.resultado.parafusos_total
    for errado in ("0,4", "40", "99999999", "quarenta"):  # 40 cm digitado em metros, em cm...
        campo.value = errado
        campo.on_blur(None)
        assert aviso(app) == "Espaçamento máximo dos parafusos de cima: use de 100 a 2000 mm."
        assert (campo.value, editor.e.parametros) == ("400", {})
    campo.value = "1000"
    campo.on_blur(None)
    assert editor.resultado.parafusos_total < parafusos
    # sair do campo sem mexer não muda nada ("1.000" seria lido como 1)
    editor._atualizar_campos()
    campo.on_blur(None)
    assert (campo.value, editor.e.parametros) == ("1000", {"espacamento_cima": 1000})
    assert salvo(app).parametros == {"espacamento_cima": 1000}


@pytest.mark.parametrize("escolhida", [0, 1, -1])
def test_numero_estranho_em_qualquer_campo_nao_quebra_a_tela(app, abrir, escolhida):
    """Zero a mais, vírgula no lugar errado, letra: nenhum campo pode parar ou demorar."""
    editor = abrir(
        Modulo("light_holder", folhas=2, peso="cima"), Modulo("fixo"), bandeira=Bandeira(400)
    )
    editor.selecionar(escolhida)

    def campos() -> list[ft.TextField]:
        return [c for c in dentro_de(editor.corpo, ft.TextField) if not c.read_only]

    assert len(campos()) > 20
    comeco = time.perf_counter()
    for n in range(len(campos())):
        for texto in ("0,4", "99999999", "x"):
            campo = campos()[n]
            certo = campo.value
            for valor in (texto, certo):
                campo.value = valor
                for ao_mudar in (campo.on_change, campo.on_submit or campo.on_blur):
                    if ao_mudar:
                        ao_mudar(SimpleNamespace(control=campo, data=valor))
    assert time.perf_counter() - comeco < 20  # leva 2 s; um número que trava leva muito mais
    assert editor.resultado is not None


def test_trocar_as_pecas_de_lugar(app, abrir):
    editor = abrir(Modulo("fixo"), Modulo("correr_2f"), Modulo("pivotante"))

    def tipos() -> list[str]:
        return [m.tipo for m in salvo(app).modulos]

    # a da esquerda, levada até a beirada dela passar do meio da vizinha
    arrastar(editor, do_desenho(editor, "peca", (0, 0)), 1100, 1000)
    assert tipos() == ["correr_2f", "fixo", "pivotante"]
    arrastar(editor, do_desenho(editor, "peca", (2, 0)), 400, 1000)
    assert tipos() == ["pivotante", "correr_2f", "fixo"]
    arrastar(editor, da_lista(editor, "peca", "janela_2f"), 1050, 1000)
    assert tipos() == ["pivotante", "janela_2f", "correr_2f", "fixo"]


def test_tocar_na_lista_sem_arrastar(app, abrir):
    editor = abrir(light_holder())
    for _ in range(3):  # uma peça só: vai nela, de encontro em encontro
        editor._tocar_na_lista("perfil", "mao_amiga")
    assert [p.encontro for p in salvo(app).modulos[0].perfis] == [1, 2, 3]
    editor._tocar_na_lista("peca", "fixo")
    editor.selecionar(1)  # deixa de escolher
    editor._tocar_na_lista("ferragem", "puxador")
    assert aviso(app).startswith("Escolha antes uma peça no desenho")


def test_no_celular_a_peca_so_anda_para_o_lado(app, abrir):
    """Para cima e para baixo, o dedo rola a página; a lista rola para o lado."""
    app.page.de_computador = lambda: None
    editor = abrir(light_holder())
    assert not editor.largo
    assert do_desenho(editor, "peca", (0, 0)).affinity == ft.Axis.HORIZONTAL
    cartao = da_lista(editor, "perfil", "mao_amiga")
    assert cartao.affinity == ft.Axis.VERTICAL
    arrastar(editor, cartao, 3000, 1200)
    assert salvo(app).modulos[0].perfis == [PerfilManual("mao_amiga", "direita")]
