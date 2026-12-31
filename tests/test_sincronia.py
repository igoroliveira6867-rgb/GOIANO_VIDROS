"""Os mesmos dados em todos os aparelhos: as regras de juntar e a conversa com a página."""

import shutil
from datetime import datetime
from decimal import Decimal

import pytest

from aplicativo import sincronia
from aplicativo.acompanhamento import DE_OUTRO_APARELHO, Link
from aplicativo.sincronia import (
    DA_EMPRESA,
    DESTE_APARELHO,
    TIPOS,
    VERSAO_DOS_DADOS,
    Copia,
    Copias,
    Disputa,
    PrecisaEscolher,
    RespostaEstranha,
    juntar_registros,
    normalizar,
)
from motor import Cliente, Empresa, ItemOrcamento, Orcamento, Regras, tabela_exemplo
from motor.agenda import MudancaDeFase, Servico
from motor.composicao import ComposicaoModelo, LinhaFerragem, LinhaPerfil
from motor.estrutura import Estrutura, Projeto
from motor.estrutura.projeto import Bandeira, FerragemManual, Modulo, PerfilManual
from motor.ids import id_do_conteudo
from motor.modelos import Peca, TrechoPerfil, UsoFerragem
from motor.orcamento import MateriaisProjeto
from tests.aparelhos import Aparelho, SemInternet, relogio  # noqa: F401
from tests.pagina_falsa import DadosDaEmpresa, ErroDoServidor


@pytest.fixture
def pagina() -> DadosDaEmpresa:
    return DadosDaEmpresa()


@pytest.fixture
def aparelhos(tmp_path, pagina):
    """Dois aparelhos já ligados."""
    dois = [Aparelho(tmp_path / nome, pagina) for nome in ("computador", "celular")]
    for aparelho in dois:
        aparelho.sincronizar()
    return dois


# ---- juntar um registro mudado em dois aparelhos -----------------------------------------------


def _orcamento(**campos) -> dict:
    """Como estava nos dois aparelhos antes de alguém mexer."""
    orc = Orcamento(1, cliente=Cliente("Ana"), id="orc", alterado_em="2026-12-30T08:00:00")
    orc.itens = [
        ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente=nome, id=nome)
        for nome in ("sala", "quarto")
    ]
    for campo, valor in campos.items():
        setattr(orc, campo, valor)
    return orc.para_dict()


def _mais_tarde(dados: dict, minuto: int) -> dict:
    return {**dados, "alterado_em": f"2026-12-30T09:{minuto:02}:00"}


def test_campos_diferentes_ficam_os_dois():
    meu = _mais_tarde(_orcamento(observacoes="Ligar antes"), 1)
    outro = _mais_tarde(_orcamento(situacao="Aprovado", cliente=Cliente("Ana", "9999")), 2)
    junto, disputas = juntar_registros("orcamentos", _orcamento(), meu, outro)
    assert (junto["observacoes"], junto["situacao"]) == ("Ligar antes", "Aprovado")
    assert junto["cliente"] == {"nome": "Ana", "telefone": "9999", "endereco": ""}
    assert junto["alterado_em"] == outro["alterado_em"]
    assert disputas == []


def test_mesmo_campo_fica_o_mais_novo():
    cedo = _mais_tarde(_orcamento(observacoes="cedo"), 1)
    tarde = _mais_tarde(_orcamento(observacoes="tarde"), 2)
    for meu, outro in ((cedo, tarde), (tarde, cedo)):
        junto, disputas = juntar_registros("orcamentos", _orcamento(), meu, outro)
        assert junto["observacoes"] == "tarde"
        assert disputas == [Disputa("observacoes", ficou="tarde", saiu="cedo")]


def test_itens_do_orcamento_um_a_um():
    meu, outro = _orcamento(), _orcamento()
    meu["itens"].append({**meu["itens"][0], "id": "cozinha", "ambiente": "cozinha"})
    meu["itens"][0]["quantidade"] = 3
    outro["itens"].pop()  # tirou o do quarto
    outro["itens"][0]["cor"] = "Fumê"
    junto, disputas = juntar_registros("orcamentos", _orcamento(), meu, outro)
    sala, cozinha = junto["itens"]
    assert (sala["quantidade"], sala["cor"], cozinha["ambiente"]) == (3, "Fumê", "cozinha")
    assert disputas == []

    # Um tirou e o outro mudou o mesmo item: ele fica.
    meu, outro = _orcamento(), _orcamento()
    meu["itens"].pop()
    outro["itens"][1]["quantidade"] = 2
    junto, _ = juntar_registros("orcamentos", _orcamento(), meu, outro)
    assert [item["quantidade"] for item in junto["itens"]] == [1, 2]


def test_modelo_e_medidas_sao_do_mesmo_aparelho():
    """O modelo de um com as medidas do outro daria um item que não existe."""
    meu, outro = _mais_tarde(_orcamento(), 1), _mais_tarde(_orcamento(), 2)
    meu["itens"][0] |= {"modelo": "box_frontal", "medidas": {"largura": 900, "altura": 1900}}
    outro["itens"][0]["medidas"] = {"largura": 1500, "altura": 1000}
    junto, disputas = juntar_registros("orcamentos", _orcamento(), meu, outro)
    assert junto["itens"][0] == outro["itens"][0]
    assert len(disputas) == 1


def test_fase_e_historico_sao_do_mesmo_aparelho():
    servico = Servico(id="s", criado_em=datetime(2026, 12, 1), alterado_em=datetime(2026, 12, 1))
    base = servico.para_dict()
    servico.mudar_fase("na_tempera", quando=datetime(2026, 12, 2))
    meu = _mais_tarde(servico.para_dict(), 1)
    servico = Servico.de_dict(base)
    servico.mudar_fase("cancelado", quando=datetime(2026, 12, 3))
    servico.observacoes = "Desistiu"
    outro = _mais_tarde(servico.para_dict(), 2)
    junto, disputas = juntar_registros("agenda", base, meu, outro)
    assert junto["fase"] == "cancelado" == junto["historico"][-1]["fase"]
    assert junto["observacoes"] == "Desistiu"
    (disputa,) = disputas
    assert (disputa.campo, disputa.ficou[0], disputa.saiu[0]) == (
        "fase+historico",
        "cancelado",
        "na_tempera",
    )


def test_ferragem_tirada_num_aparelho_sai_por_inteiro():
    """O nome dela fica num lugar e o preço em outro: não pode sobrar só um."""
    com = tabela_exemplo()
    com.ferragens["trinco_novo"] = Decimal(10)
    com.nomes_ferragens["trinco_novo"] = "Trinco novo"
    base = {**com.para_dict(), "alterado_em": ""}
    com.ferragens["trinco_novo"] = Decimal(12)
    com.margem_pct = Decimal(45)
    mudou_o_preco = {**com.para_dict(), "alterado_em": "2026-12-30T10:00:00"}
    tirou = {**tabela_exemplo().para_dict(), "alterado_em": "2026-12-30T09:00:00"}
    junto, _ = juntar_registros("precos", base, mudou_o_preco, tirou)
    assert "trinco_novo" not in junto["ferragens"] and "trinco_novo" not in junto["nomes_ferragens"]
    assert junto["margem_pct"] == "45"


# ---- o que é gravado ---------------------------------------------------------------------------

_PERFIL, _FERRAGEM = PerfilManual("perfil_u"), FerragemManual("puxador")
# Um registro de cada tipo, com tudo o que pode ter dentro.
COMPLETOS = {
    "contador": {"ultimo_numero": 3},
    "orcamentos": Orcamento(
        itens=[
            ItemOrcamento(
                "projeto",
                {"largura": 1200},
                projeto=MateriaisProjeto(
                    "Porta",
                    (Peca("Vidro", 1, 1, 1),),
                    (TrechoPerfil("perfil_u", "Embaixo", 1, 1),),
                    (UsoFerragem("puxador", 1),),
                    aluminio_mm=(("perfil_u", 1),),
                ),
            )
        ]
    ).para_dict(),
    "projetos": Projeto(
        estruturas=[
            Estrutura(
                bandeira=Bandeira(perfis=[_PERFIL], ferragens=[_FERRAGEM]),
                modulos=[Modulo("fixo", perfis=[_PERFIL], ferragens=[_FERRAGEM])],
            )
        ]
    ).para_dict(),
    "agenda": Servico(historico=[MudancaDeFase("agendado", datetime(2026, 1, 1))]).para_dict(),
    "links": {"codigo": "abc"},
    "precos": tabela_exemplo().para_dict() | {"alterado_em": ""},
    "regras": Regras(
        ajustes_modelos={"janela_2f": {"folga": 1}},
        composicoes={
            "janela_2f": ComposicaoModelo((LinhaPerfil("perfil_u"),), (LinhaFerragem("puxador"),))
        },
    ).para_dict()
    | {"alterado_em": ""},
    "empresa": Empresa().para_dict() | {"alterado_em": ""},
}
# Aqui as chaves são dados (modelos, cores, ferragens...), e não campos.
_CHAVES_LIVRES = "vidros aluminio ferragens nomes_perfis nomes_ferragens ajustes_modelos".split()
_CHAVES_LIVRES += ["itens[].medidas", "estruturas[].parametros"]


def _campos(dados, onde: str = "") -> set[str]:
    if onde == "composicoes":
        dados = list(dados.values())
    if isinstance(dados, list) and dados and isinstance(dados[0], dict):
        return _campos(dados[0], f"{onde}[]")
    if not isinstance(dados, dict) or onde in _CHAVES_LIVRES:
        return {onde}
    return set().union(*(_campos(v, f"{onde}.{c}".strip(".")) for c, v in dados.items()))


def test_campo_novo_pede_versao_nova():
    """O aplicativo antigo apagaria um campo que não conhece, em todos os aparelhos.

    Se este teste falhou, algum registro ganhou, perdeu ou trocou um campo: aumente
    ``VERSAO_DOS_DADOS`` e copie para cá os valores novos.
    """
    campos = {tipo: id_do_conteudo(sorted(_campos(dados))) for tipo, dados in COMPLETOS.items()}
    assert (VERSAO_DOS_DADOS, campos) == (
        2,
        {
            "contador": "003037fe6ce0",
            "orcamentos": "437a5d863a40",
            "projetos": "6ec68e56ec69",
            "agenda": "3d38e22aa2cd",
            "links": "ac0cc001d3b1",
            "precos": "3cd3ff1abe3d",
            "regras": "f7e46168efad",
            "empresa": "acf2f4f2377a",
        },
    )


@pytest.mark.parametrize("tipo", TIPOS)
def test_ler_e_gravar_nao_muda_nada(tipo):
    """Senão o aparelho mandaria o mesmo registro para sempre."""
    assert normalizar(tipo, COMPLETOS[tipo]) == COMPLETOS[tipo]


def test_registro_da_versao_de_antes_nao_conta_como_mudanca():
    """Senão, quem atualiza o aplicativo mandaria a agenda toda, por cima do que os outros têm."""
    agora = COMPLETOS["agenda"]
    novos = ("aviso_manutencao", "lembrar_manutencao", "manutencao_de")
    antes = {campo: valor for campo, valor in agora.items() if campo not in novos}
    copias = Copias(
        aparelho=Copia(lambda tipo: {"s": agora}), base=Copia(lambda tipo: {"s": antes})
    )
    assert copias.mudancas(["agenda"]) == []
    junto, disputas = juntar_registros("agenda", antes, agora, antes | {"observacoes": "Portão"})
    assert (junto, disputas) == (agora | {"observacoes": "Portão"}, [])


def test_registros_de_antes_ganham_sempre_o_mesmo_id():
    antigo = _orcamento()
    for dados in (antigo, *antigo["itens"]):
        del dados["id"]
    assert normalizar("orcamentos", antigo) == normalizar("orcamentos", antigo)
    ids = {item["id"] for item in normalizar("orcamentos", antigo)["itens"]}
    assert len(ids) == 2


# ---- dois aparelhos e a página -----------------------------------------------------------------


def _iguais(*aparelhos: Aparelho) -> bool:
    return all(aparelho.tudo() == aparelhos[0].tudo() for aparelho in aparelhos)


def _novo(aparelho: Aparelho, cliente: str, **campos) -> Orcamento:
    return aparelho.dados.salvar_orcamento(Orcamento(cliente=Cliente(cliente), **campos))


def _clientes(aparelho: Aparelho) -> dict[str, int]:
    return {o.cliente.nome: o.numero for o in aparelho.dados.listar_orcamentos()}


async def _sem_internet(pedido: dict) -> dict:
    raise SemInternet


def _cai_depois_da_primeira_resposta(pagina: DadosDaEmpresa):
    pedidos = []

    async def pedir(pedido: dict) -> dict:
        pedidos.append(pedido)
        if len(pedidos) > 1:
            raise SemInternet
        return pagina.atender(pedido)

    return pedir


def test_o_que_um_faz_aparece_no_outro(aparelhos):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    computador.dados.salvar_empresa(Empresa(telefone="65 99999-0000"))
    computador.sincronizar()
    chegada = celular.sincronizar()
    assert chegada.tem("orcamentos") and chegada.tem("empresa") and not chegada.tem("agenda")
    assert _clientes(celular) == {"Ana": 1}
    assert celular.dados.carregar_empresa().telefone == "65 99999-0000"
    assert _novo(celular, "Bruno").numero == 2  # a contagem continua


def test_sem_nada_novo_um_pedido_e_nenhuma_gravacao(aparelhos):
    computador, _ = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    arquivos = {a: a.stat().st_mtime_ns for a in computador.pasta.iterdir()}
    computador.pedidos = 0
    computador.sincronizar()
    assert computador.pedidos == 1
    assert {a: a.stat().st_mtime_ns for a in computador.pasta.iterdir()} == arquivos


def test_mesmo_numero_nos_dois_o_segundo_ganha_outro(tmp_path, pagina):
    """Como a empresa trabalhou até aqui: cada aparelho com a contagem dele."""
    computador, celular = (Aparelho(tmp_path / nome, pagina) for nome in ("pc", "cel"))
    _novo(computador, "Ana")
    _novo(computador, "Bruno")
    carla = _novo(celular, "Carla")
    projeto = Projeto(nome="Loja", orcamento=carla.numero)
    celular.dados.salvar_projeto(projeto)
    celular.dados.salvar_servico(Servico(id="s", orcamento=carla.numero))
    computador.sincronizar()

    chegada = celular.sincronizar()
    assert chegada.renumerados == {1: 3}
    assert _clientes(celular) == {"Ana": 1, "Bruno": 2, "Carla": 3}
    assert celular.dados.obter_orcamento(3).numero_antigo == 1
    assert celular.dados.obter_projeto(projeto.id).orcamento == 3
    assert celular.dados.obter_servico("s").orcamento == 3
    computador.sincronizar()
    assert _iguais(computador, celular)
    assert _novo(computador, "Davi").numero == 4


def test_numero_de_orcamento_excluido_nao_volta(aparelhos):
    """O cliente do nº 1 tem o papel com esse número, mesmo que ele não exista mais aqui."""
    computador, celular = aparelhos
    _novo(celular, "Ana")
    _novo(computador, "Bruno")
    computador.dados.excluir_orcamento(1)
    computador.sincronizar()
    celular.sincronizar()
    assert _clientes(celular) == {"Ana": 2}


def test_na_pagina_o_numero_nao_muda_mais(tmp_path, pagina, aparelhos):
    """A página começou de novo, e o orçamento ganhou outro número antes de o celular voltar."""
    computador, celular = aparelhos
    _novo(computador, "Ana")
    for aparelho in (computador, celular):
        aparelho.sincronizar()
    pagina.apagar()
    tablet = Aparelho(tmp_path / "tablet", pagina)
    _novo(tablet, "Bruno")
    tablet.sincronizar()
    computador.sincronizar()
    assert _clientes(computador) == {"Ana": 2, "Bruno": 1}
    ana = celular.dados.obter_orcamento(1)
    ana.observacoes = "Ligar sexta"  # o celular ainda não sabe, e salva por último
    celular.dados.salvar_orcamento(ana)
    for aparelho in (celular, computador, tablet):
        aparelho.sincronizar()
    assert _clientes(celular) == {"Ana": 2, "Bruno": 1}
    assert celular.dados.obter_orcamento(2).observacoes == "Ligar sexta"
    assert _iguais(computador, celular, tablet)


def test_excluir_vale_para_todos_mas_nao_apaga_o_que_mudou(aparelhos):
    computador, celular = aparelhos
    for cliente in ("Ana", "Bruno"):
        _novo(computador, cliente)
    computador.sincronizar()
    celular.sincronizar()
    bruno = celular.dados.obter_orcamento(2)
    bruno.situacao = "Aprovado"
    celular.dados.salvar_orcamento(bruno)
    computador.dados.excluir_orcamento(1)
    computador.dados.excluir_orcamento(2)
    computador.sincronizar()
    assert _clientes(computador) == {}
    celular.sincronizar()
    computador.sincronizar()
    assert _clientes(computador) == {"Bruno": 2}  # alguém trabalhou nele depois: volta
    assert _iguais(computador, celular)


def _por_e_tirar_um_item(aparelho, numero):
    """O orçamento volta a ser o que era, só que salvo em outra hora."""
    orcamento = aparelho.dados.obter_orcamento(numero)
    orcamento.itens.append(ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}))
    aparelho.dados.salvar_orcamento(orcamento)
    orcamento.itens.pop()
    aparelho.dados.salvar_orcamento(orcamento)


def test_mexer_e_voltar_ao_que_era_fica_igual_nos_dois(aparelhos):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    celular.sincronizar()
    _por_e_tirar_um_item(celular, 1)
    assert not _iguais(computador, celular)
    celular.sincronizar()
    computador.sincronizar()
    assert _iguais(computador, celular)


@pytest.mark.parametrize("quem_manda_primeiro", [0, 1])
def test_mexer_e_voltar_ao_que_era_nao_traz_o_excluido_de_volta(aparelhos, quem_manda_primeiro):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    celular.sincronizar()
    _por_e_tirar_um_item(celular, 1)
    computador.dados.excluir_orcamento(1)
    aparelhos[quem_manda_primeiro].sincronizar()
    aparelhos[1 - quem_manda_primeiro].sincronizar()
    aparelhos[quem_manda_primeiro].sincronizar()
    assert _clientes(computador) == _clientes(celular) == {}


def test_excluido_nos_dois_e_mudado_num_terceiro(tmp_path, pagina, aparelhos):
    computador, celular = aparelhos
    tablet = Aparelho(tmp_path / "tablet", pagina)
    _novo(computador, "Ana")
    for aparelho in (computador, celular, tablet):
        aparelho.sincronizar()
    ana = tablet.dados.obter_orcamento(1)
    ana.observacoes = "Ligar sexta"
    tablet.dados.salvar_orcamento(ana)
    for aparelho in (computador, celular):
        aparelho.dados.excluir_orcamento(1)
    computador.sincronizar()
    with pytest.raises(SemInternet):  # soube que já tinham excluído, e a internet caiu
        celular.sincronizar(_cai_depois_da_primeira_resposta(pagina))
    for aparelho in (tablet, celular, computador):
        aparelho.sincronizar()
    assert _clientes(celular) == {"Ana": 1}
    assert _iguais(computador, celular, tablet)


def test_excluido_num_e_mudado_em_outros_dois(tmp_path, pagina, aparelhos):
    computador, celular = aparelhos
    tablet = Aparelho(tmp_path / "tablet", pagina)
    _novo(computador, "Ana")
    for aparelho in (computador, celular, tablet):
        aparelho.sincronizar()
    for aparelho, campo, valor in (
        (celular, "observacoes", "Ligar sexta"),
        (tablet, "situacao", "Aprovado"),
    ):
        ana = aparelho.dados.obter_orcamento(1)
        setattr(ana, campo, valor)
        aparelho.dados.salvar_orcamento(ana)
    computador.dados.excluir_orcamento(1)
    computador.sincronizar()
    with pytest.raises(SemInternet):
        celular.sincronizar(_cai_depois_da_primeira_resposta(pagina))
    for aparelho in (tablet, celular, computador, tablet):  # o tablet devolve primeiro
        aparelho.sincronizar()
    ana = computador.dados.obter_orcamento(1)
    assert (ana.observacoes, ana.situacao) == ("Ligar sexta", "Aprovado")
    assert _iguais(computador, celular, tablet)


def test_resposta_perdida_nao_engana(aparelhos, pagina):
    """O envio chegou, o aplicativo não soube, e o registro mudou de novo dos dois lados."""
    computador, celular = aparelhos

    async def resposta_perdida(pedido: dict) -> dict:
        pagina.atender(pedido)
        raise SemInternet

    ana = _novo(computador, "Ana", observacoes="primeira")
    with pytest.raises(SemInternet):
        computador.sincronizar(resposta_perdida)
    ana.observacoes = "segunda"
    computador.dados.salvar_orcamento(ana)

    celular.sincronizar()
    dela = celular.dados.obter_orcamento(1)
    dela.situacao = "Aprovado"
    celular.dados.salvar_orcamento(dela)  # mais tarde: num empate, ganharia
    celular.sincronizar()

    computador.abrir()
    chegada = computador.sincronizar()
    assert chegada.disputas == []
    fim = computador.dados.obter_orcamento(1)
    assert (fim.observacoes, fim.situacao) == ("segunda", "Aprovado")


def test_celular_novo_com_os_dados_de_ontem(tmp_path, pagina, aparelhos):
    """O backup do Android põe no celular novo a pasta inteira, como o velho estava de noite."""
    computador, velho = aparelhos

    async def resposta_perdida(pedido: dict) -> dict:
        pagina.atender(pedido)
        raise SemInternet

    for cliente in ("Ana", "Bia", "Caio"):
        _novo(velho, cliente)
    velho.sincronizar()
    _novo(velho, "Davi")
    with pytest.raises(SemInternet):
        velho.sincronizar(resposta_perdida)
    shutil.copytree(velho.pasta, tmp_path / "novo")

    velho.sincronizar()  # no outro dia, ele ainda trabalhou
    ana = velho.dados.obter_orcamento(1)
    ana.observacoes = "Mudou de ideia"
    velho.dados.salvar_orcamento(ana)
    velho.dados.excluir_orcamento(2)
    _novo(velho, "Edu")
    velho.sincronizar()

    novo = Aparelho(tmp_path / "novo", pagina)
    assert _clientes(novo) == {"Ana": 1, "Bia": 2, "Caio": 3, "Davi": 4}
    _novo(novo, "Fábio")  # ainda sem internet: sai com o mesmo número do Edu
    for aparelho in (novo, velho, computador):  # o velho pode continuar em uso
        assert aparelho.sincronizar().disputas == []
    assert _iguais(novo, velho, computador)
    assert _clientes(novo) == {"Ana": 1, "Caio": 3, "Davi": 4, "Edu": 5, "Fábio": 6}
    assert novo.dados.obter_orcamento(1).observacoes == "Mudou de ideia"


def test_disputa_e_avisada(aparelhos):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    for aparelho in (computador, celular):
        aparelho.sincronizar()
    for aparelho, texto in ((computador, "do computador"), (celular, "do celular")):
        orc = aparelho.dados.obter_orcamento(1)
        orc.observacoes = texto
        aparelho.dados.salvar_orcamento(orc)
    computador.sincronizar()
    assert celular.sincronizar().disputas == [
        Disputa("observacoes", "do celular", "do computador", "o orçamento nº 1 (Ana)")
    ]
    computador.sincronizar()
    assert computador.dados.obter_orcamento(1).observacoes == "do celular"


def test_muita_coisa_vai_e_vem_em_partes(tmp_path, monkeypatch):
    monkeypatch.setattr(sincronia, "LETRAS_POR_ENVIO", 2000)
    pagina = DadosDaEmpresa(letras_por_resposta=2000)
    computador, celular = (Aparelho(tmp_path / nome, pagina) for nome in ("pc", "cel"))
    for n in range(40):
        _novo(computador, f"Cliente {n}")
    computador.sincronizar()
    assert computador.pedidos == pagina.versao > 5
    celular.sincronizar()
    assert celular.pedidos > 3
    assert _iguais(computador, celular) and len(_clientes(celular)) == 40


# ---- entrar com um aparelho que já tinha preços ------------------------------------------------


@pytest.mark.parametrize(("escolha", "margem"), [(DA_EMPRESA, 40), (DESTE_APARELHO, 25)])
def test_precos_diferentes_pergunta_quais_ficam(tmp_path, pagina, escolha, margem):
    computador, celular = (Aparelho(tmp_path / nome, pagina) for nome in ("pc", "cel"))
    for aparelho, valor in ((computador, 40), (celular, 25)):
        tabela = tabela_exemplo()
        tabela.margem_pct = Decimal(valor)
        aparelho.dados.salvar_tabela(tabela)
    _novo(computador, "Ana")
    _novo(celular, "Bruno")
    computador.sincronizar()
    with pytest.raises(PrecisaEscolher) as pergunta:
        celular.sincronizar()
    assert pergunta.value.quais == ["precos"]
    assert _clientes(celular) == {"Bruno": 1}  # enquanto não responde, nada muda
    assert celular.dados.origem == ""

    celular.sincronizar(escolha=escolha)
    computador.sincronizar()
    assert _iguais(computador, celular)
    assert computador.dados.carregar_tabela().margem_pct == margem


@pytest.mark.parametrize("ja_tinha", [False, True])
def test_aparelho_sem_nada_diferente_nao_pergunta_nada(tmp_path, pagina, aparelhos, ja_tinha):
    computador, _ = aparelhos
    computador.dados.salvar_regras(Regras(validade_dias=30))
    computador.sincronizar()
    novo = Aparelho(tmp_path / "novo", pagina)
    if ja_tinha:  # os mesmos ajustes, salvos em outra hora
        novo.dados.salvar_regras(Regras(validade_dias=30))
    novo.sincronizar()
    assert novo.dados.carregar_regras().validade_dias == 30


def test_os_dois_saindo_dos_valores_de_fabrica(aparelhos):
    """Ninguém tinha salvo os ajustes ainda: cada um muda uma coisa, e ficam as duas."""
    computador, celular = aparelhos
    computador.dados.salvar_regras(Regras(validade_dias=30))
    celular.dados.salvar_regras(Regras(parcelas_sem_juros=6))
    computador.sincronizar()
    assert celular.sincronizar().disputas == []
    regras = celular.dados.carregar_regras()
    assert (regras.validade_dias, regras.parcelas_sem_juros) == (30, 6)


# ---- quando alguma coisa dá errado -------------------------------------------------------------


def test_sem_internet_continua_depois(aparelhos):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    with pytest.raises(SemInternet):
        computador.sincronizar(_sem_internet)
    computador.sincronizar()
    celular.sincronizar()
    assert _clientes(celular) == {"Ana": 1}


def test_arquivo_estragado_com_o_aplicativo_aberto_volta(aparelhos):
    computador, _ = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    (computador.pasta / "orcamentos.json").write_text("{", encoding="utf-8")
    assert _clientes(computador) == {}
    _novo(computador, "Bruno")
    with pytest.raises(SemInternet):
        computador.sincronizar(_sem_internet)  # volta mesmo sem internet
    assert _clientes(computador) == {"Ana": 1, "Bruno": 2}
    assert computador.chegadas[-1].tem("orcamentos")  # e a tela fica sabendo


def test_base_estragada_recebe_tudo_e_nao_desfaz_exclusao(aparelhos):
    computador, celular = aparelhos
    for cliente in ("Ana", "Bruno"):
        _novo(computador, cliente)
    computador.sincronizar()
    celular.sincronizar()
    celular.dados.excluir_orcamento(1)
    (celular.pasta / "base-orcamentos.json").unlink()
    celular.sincronizar()
    computador.sincronizar()
    assert _clientes(computador) == _clientes(celular) == {"Bruno": 2}


def test_copia_que_voltou_no_tempo_recebe_o_que_faltou(aparelhos, pagina):
    """A cópia da internet foi trocada por uma de antes: os aparelhos completam o que falta."""
    computador, celular = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    antes = pagina.fotografar()
    _novo(computador, "Bruno")
    computador.sincronizar()
    celular.sincronizar()
    pagina.voltar(antes)
    celular.sincronizar()
    computador.sincronizar()
    assert _iguais(computador, celular)
    assert {
        dados["cliente"]["nome"]
        for (tipo, _), (_, dados) in pagina.registros.items()
        if tipo == "orcamentos"
    } == {"Ana", "Bruno"}


def test_pagina_apagada_recebe_tudo_de_novo(aparelhos, pagina):
    computador, celular = aparelhos
    _novo(computador, "Ana")
    computador.sincronizar()
    celular.sincronizar()
    pagina.apagar()
    celular.sincronizar()
    assert len([1 for tipo, _ in pagina.registros if tipo == "orcamentos"]) == 1
    computador.sincronizar()
    assert _iguais(computador, celular)


def test_aplicativo_antigo_nao_apaga_campos_novos(aparelhos, monkeypatch):
    computador, celular = aparelhos
    monkeypatch.setattr(sincronia, "VERSAO_DOS_DADOS", VERSAO_DOS_DADOS + 1)
    _novo(computador, "Ana")
    computador.sincronizar()
    monkeypatch.setattr(sincronia, "VERSAO_DOS_DADOS", VERSAO_DOS_DADOS)
    with pytest.raises(ErroDoServidor):
        celular.sincronizar()
    assert _clientes(celular) == {}


def test_recusa_sem_motivo_nao_vira_repeticao_sem_fim(aparelhos):
    computador, _ = aparelhos

    async def sempre_nao(pedido: dict) -> dict:
        dados = computador.dados
        nada = {"registros": [], "mais": False}
        return {"aceito": False, "origem": dados.origem, "versao": dados.desde, **nada}

    with pytest.raises(RespostaEstranha):
        computador.sincronizar(sempre_nao)


def test_link_criado_nos_dois_fica_o_da_pagina(aparelhos):
    """O cliente do outro já recebeu aquele. O que sobra tem que sair do ar."""
    for aparelho, codigo in zip(aparelhos, ("codigo-pc", "codigo-celular"), strict=True):
        ligacao = aparelho.dados.carregar_ligacao()
        ligacao.links["servico"] = Link(codigo, publicado="resumo")
        aparelho.dados.salvar_ligacao(ligacao)
        aparelho.sincronizar()
    computador, celular = (aparelho.dados.carregar_ligacao() for aparelho in aparelhos)
    assert computador.links == {"servico": Link("codigo-pc", publicado="resumo")}
    assert celular.links == {"servico": Link("codigo-pc", DE_OUTRO_APARELHO)}
    assert (computador.a_tirar, celular.a_tirar) == ([], ["codigo-celular"])
    assert celular.endereco and celular.chave and celular.copia
