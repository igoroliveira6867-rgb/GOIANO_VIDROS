"""Cópias de segurança: quando são feitas, quais ficam e como se traz de volta sem perder nada."""

import io
import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from aplicativo import copias_guardadas
from aplicativo.acompanhamento import Ligacao, Link
from aplicativo.armazenamento import Armazenamento
from aplicativo.copias_guardadas import (
    COPIA_DO_FUTURO,
    COPIA_ESTRAGADA,
    EXCLUIR,
    FORA,
    HORA,
    LIGAR,
    NAO_E_COPIA,
    CopiaAberta,
    CopiaInvalida,
    CopiasGuardadas,
    Feita,
    abrir,
    as_que_ficam,
    diferencas,
    empacotar,
    trazer,
)
from aplicativo.sincronia import UNICO, VERSAO_DOS_DADOS
from motor import Cliente, Empresa, ItemOrcamento, Orcamento, tabela_exemplo
from motor.agenda import Servico
from motor.estrutura import Projeto
from tests.aparelhos import Aparelho, Relogio, relogio  # noqa: F401
from tests.pagina_falsa import DadosDaEmpresa


@pytest.fixture(autouse=True)
def mesmo_relogio(monkeypatch, relogio) -> None:  # noqa: F811
    monkeypatch.setattr(copias_guardadas, "datetime", Relogio)


def passar(**tempo) -> None:
    Relogio.agora += timedelta(**tempo)


def aparelho(pasta: Path) -> tuple[Armazenamento, CopiasGuardadas]:
    """Os dados com as cópias ligadas, como no aplicativo (mas gravando na hora)."""
    dados = Armazenamento(pasta)
    copias = CopiasGuardadas(dados)

    def antes_de_mudar(vao_sair) -> None:
        motivo = copias.motivo(vao_sair)
        if motivo:
            copias.fazer(motivo)()

    dados.antes_de_mudar = antes_de_mudar
    return dados, copias


def orcamento(dados: Armazenamento, nome: str, numero: int = 0) -> Orcamento:
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha")
    return dados.salvar_orcamento(Orcamento(numero=numero, cliente=Cliente(nome), itens=[item]))


def fotografia(dados: Armazenamento) -> CopiaAberta:
    return abrir(empacotar(CopiasGuardadas(dados).fotografar(FORA)))


def nomes(dados: Armazenamento) -> dict[int, str]:
    return {o.numero: o.cliente.nome for o in dados.listar_orcamentos()}


def tudo(copia: CopiaAberta, dados: Armazenamento) -> list[tuple[str, str]]:
    return [diferenca.qual for diferenca in diferencas(dados, copia)]


# ---- quando a cópia é feita --------------------------------------------------------------------


def test_uma_por_hora_e_sempre_com_o_que_havia_antes(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    assert copias.feitas == set()  # antes do primeiro não havia nada para guardar
    orcamento(dados, "Bia")
    orcamento(dados, "Caio")
    assert [quantos["orcamentos"] for _, quantos in copias.listar()] == [1]
    passar(hours=1)
    orcamento(dados, "Davi")
    assert [quantos["orcamentos"] for _, quantos in copias.listar()] == [3, 1]
    assert {feita.motivo for feita in copias.feitas} == {HORA}


def test_o_que_nao_e_da_empresa_nao_gera_copia(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    passar(hours=2)
    dados.salvar_ligacao(Ligacao("https://exemplo", "chave"))
    assert copias.feitas == set()


def test_excluir_o_que_nao_esta_em_nenhuma_copia_faz_uma(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    bia = orcamento(dados, "Bia")  # a cópia desta hora só tem a Ana
    dados.excluir_orcamento(bia.numero)
    assert sorted(feita.motivo for feita in copias.feitas) == [EXCLUIR, HORA]
    dados.excluir_orcamento(1)  # a Ana está na que acabou de ser feita
    assert len(copias.feitas) == 2
    ultima = copias.abrir(max(copias.feitas))
    assert {o["cliente"]["nome"] for o in ultima.registros["orcamentos"].values()} == {"Ana", "Bia"}


def test_excluir_o_que_mudou_depois_da_copia_faz_outra(tmp_path):
    dados, copias = aparelho(tmp_path)
    ana = orcamento(dados, "Ana")
    ana.observacoes = "Vidro fumê"  # a cópia é de antes disto
    dados.salvar_orcamento(ana)
    dados.excluir_orcamento(ana.numero)
    [diferenca] = diferencas(dados, copias.abrir(max(copias.feitas)))
    assert diferenca.era["observacoes"] == "Vidro fumê"


def test_excluir_nao_confia_na_copia_que_vai_sair_amanha(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    orcamento(dados, "Bia")
    passar(hours=1)
    orcamento(dados, "Caio")  # a Bia está só na desta hora, que dura um dia
    dados.excluir_orcamento(2)
    assert EXCLUIR in {feita.motivo for feita in copias.feitas}


def test_duas_no_mesmo_segundo_ficam_as_duas(tmp_path, monkeypatch):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    parado = Relogio(2026, 12, 30, 9)
    monkeypatch.setattr(Relogio, "now", classmethod(lambda cls, tz=None: parado))
    copias.fazer(LIGAR)()
    copias.fazer(LIGAR)()
    assert len(copias.listar()) == 2


def test_relogio_que_esteve_adiantado_nao_faz_copia_a_cada_toque(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    Relogio.diferenca = timedelta(days=900)
    orcamento(dados, "Bia")
    Relogio.diferenca = timedelta()
    orcamento(dados, "Caio")
    orcamento(dados, "Davi")
    assert len(copias.feitas) == 2


def test_ao_abrir_de_novo_continua_de_onde_parou(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    orcamento(dados, "Bia")
    (copias.pasta / ".pela_metade.tmp").write_bytes(b"PK")
    (copias.pasta / "foto.zip").write_bytes(b"de outra coisa")
    dados, copias = aparelho(tmp_path)
    assert len(copias.feitas) == 1
    assert not list(copias.pasta.glob("*.tmp"))
    orcamento(dados, "Caio")
    assert len(copias.feitas) == 1  # ainda é a mesma hora


# ---- quais ficam -------------------------------------------------------------------------------


def test_quais_ficam_com_o_tempo():
    agora = datetime(2026, 12, 30, 18)
    de_hora_em_hora = {
        Feita(datetime(2024, 12, 1, 8) + timedelta(days=dia, hours=hora))
        for dia in range(760)
        for hora in range(10)
        if datetime(2024, 12, 1, 8) + timedelta(days=dia, hours=hora) <= agora
    }
    antes_de_excluir = {
        Feita(datetime(2026, 12, 10, 15, 30), EXCLUIR),
        Feita(datetime(2026, 11, 2, 15, 30), EXCLUIR),
    }
    ficam = as_que_ficam(de_hora_em_hora | antes_de_excluir, agora)
    assert {f for f in ficam if f.motivo == EXCLUIR} == {
        Feita(datetime(2026, 12, 10, 15, 30), EXCLUIR)
    }
    de_hoje = {f for f in ficam if f.em.date() == agora.date()}
    assert len(de_hoje) == 10
    por_dia = {f.em.date() for f in ficam if agora - f.em < timedelta(days=30)}
    assert len(por_dia) == 30
    assert all(
        f.em.hour == 8 for f in ficam if agora - f.em > timedelta(days=2) and f.motivo == HORA
    )
    assert min(ficam).em == datetime(2026, 1, 1, 8)  # a primeira de cada mês, por um ano
    assert len(ficam) < 60


def test_loja_fechada_por_dois_meses_nao_perde_as_copias():
    feitas = {Feita(datetime(2026, 10, dia, 8), EXCLUIR) for dia in range(1, 21)}
    volta = Feita(datetime(2026, 12, 30, 8))
    assert as_que_ficam(feitas | {volta}, volta.em) == feitas | {volta}


def test_as_velhas_saem_da_pasta(tmp_path):
    dados, copias = aparelho(tmp_path)
    for dia in range(40):
        orcamento(dados, f"Cliente {dia}")
        passar(hours=2)
        orcamento(dados, f"Outro {dia}")
        passar(hours=22)
    na_pasta = {Feita.do_arquivo(arquivo.name) for arquivo in copias.pasta.iterdir()}
    assert na_pasta == copias.feitas
    assert len(copias.feitas) < 40


# ---- o arquivo ---------------------------------------------------------------------------------


def test_a_copia_nao_leva_a_chave_nem_os_links(tmp_path):
    dados, _ = aparelho(tmp_path)
    orcamento(dados, "Ana")
    dados.salvar_ligacao(Ligacao("https://exemplo", "CHAVE-SECRETA", {"s": Link("CODIGO-DO-LINK")}))
    pacote = zipfile.ZipFile(io.BytesIO(empacotar(CopiasGuardadas(dados).fotografar(FORA))))
    dentro = b"".join(pacote.read(nome) for nome in pacote.namelist())
    assert "contador.json" in pacote.namelist()
    assert b"SECRETA" not in dentro and b"CODIGO" not in dentro
    assert b"Ana" in dentro


def _zip(**arquivos) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w") as pacote:
        for nome, conteudo in arquivos.items():
            pacote.writestr(f"{nome}.json", conteudo)
    return saida.getvalue()


def _descricao(**campos) -> str:
    certa = {"aplicativo": "Goiano Vidros", "formato": 1, "feita_em": "2026-12-30T08:00:00"}
    return json.dumps({**certa, **campos})


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (b"", NAO_E_COPIA),
        (b"%PDF-1.4 um orcamento", NAO_E_COPIA),
        (_zip(foto="{}"), NAO_E_COPIA),
        (_zip(copia="{}"), NAO_E_COPIA),
        (_zip(copia="isto nao e json"), NAO_E_COPIA),
        (_zip(copia=_descricao(aplicativo="Outro")), NAO_E_COPIA),
        (_zip(copia=_descricao(formato=VERSAO_DOS_DADOS + 1)), COPIA_DO_FUTURO),
        (_zip(copia=_descricao(formato="um")), COPIA_ESTRAGADA),
        (_zip(copia=_descricao(feita_em="ontem")), COPIA_ESTRAGADA),
        (_zip(copia=_descricao(), orcamentos="[{"), COPIA_ESTRAGADA),
        (_zip(copia=_descricao(), orcamentos="7"), COPIA_ESTRAGADA),
        (_zip(copia=_descricao())[:-30], COPIA_ESTRAGADA),
    ],
)
def test_arquivo_que_nao_serve(conteudo, mensagem):
    with pytest.raises(CopiaInvalida) as erro:
        abrir(conteudo)
    assert str(erro.value) == mensagem


def test_arquivo_que_ficaria_enorme_ao_abrir_nao_e_aberto(monkeypatch):
    conteudo = _zip(copia=_descricao(), orcamentos="[" + " " * 1000 + "]")
    assert abrir(conteudo).registros["orcamentos"] == {}
    monkeypatch.setattr(copias_guardadas, "TAMANHO_NO_MAXIMO", 1000)
    with pytest.raises(CopiaInvalida, match=NAO_E_COPIA):
        abrir(conteudo)


def test_registro_sem_sentido_dentro_da_copia_e_avisado(tmp_path):
    dados, _ = aparelho(tmp_path)
    copia = abrir(_zip(copia=_descricao(), orcamentos='[{"id": "a", "cliente": 7}]'))
    with pytest.raises(CopiaInvalida):
        diferencas(dados, copia)


# ---- trazer de volta ---------------------------------------------------------------------------


def test_volta_o_excluido_e_o_que_foi_feito_depois_fica(tmp_path):
    dados, _ = aparelho(tmp_path)
    ana = orcamento(dados, "Ana")
    orcamento(dados, "Bia")
    copia = fotografia(dados)
    dados.excluir_orcamento(1)
    orcamento(dados, "Caio")
    [diferenca] = diferencas(dados, copia)
    assert (diferenca.tipo, diferenca.chave, diferenca.agora) == ("orcamentos", ana.id, None)
    chegada = trazer(dados, copia, [diferenca.qual])
    assert nomes(dados) == {3: "Caio", 2: "Bia", 1: "Ana"}
    assert chegada.mudaram == {("orcamentos", ana.id)}
    assert diferencas(dados, copia) == []
    assert orcamento(dados, "Davi").numero == 4


def test_volta_a_ser_como_era_so_o_que_a_pessoa_marcou(tmp_path):
    dados, _ = aparelho(tmp_path)
    ana, bia = orcamento(dados, "Ana"), orcamento(dados, "Bia")
    dados.salvar_empresa(Empresa(telefone="65 1111-1111"))
    copia = fotografia(dados)
    ana.itens, bia.observacoes = [], "Mudou"
    dados.salvar_orcamento(ana)
    dados.salvar_orcamento(bia)
    dados.salvar_empresa(Empresa(telefone="65 2222-2222"))
    assert [d.tipo for d in diferencas(dados, copia)] == ["empresa", "orcamentos", "orcamentos"]
    dados.mudados = set()
    avisos = []
    dados.ao_salvar, dados.ao_mudar_agenda = (
        lambda: avisos.append("salvou"),
        lambda: avisos.append("agenda"),
    )
    trazer(dados, copia, [("orcamentos", ana.id), ("empresa", UNICO)])
    assert len(dados.obter_orcamento(1).itens) == 1
    assert dados.obter_orcamento(2).observacoes == "Mudou"
    assert dados.carregar_empresa().telefone == "65 1111-1111"
    assert dados.mudados == {"orcamentos", "empresa"}  # vai para os outros aparelhos
    assert avisos == ["salvou", "agenda"]  # e para a página dos clientes


def test_o_numero_que_mudou_ao_juntar_os_aparelhos_continua_o_novo(tmp_path):
    dados, _ = aparelho(tmp_path)
    ana = orcamento(dados, "Ana")
    dados.salvar_servico(Servico(id="s", orcamento=ana.numero, cliente=Cliente("Ana")))
    dados.salvar_projeto(Projeto(id="p", nome="Box", orcamento=ana.numero))
    copia = fotografia(dados)
    registros = dados.registros("orcamentos")
    novo = {**registros[ana.id], "numero": 8, "numero_antigo": 1}
    dados._salvar("orcamentos", [novo])
    dados.excluir_servico("s")
    dados.excluir_projeto("p")
    # O número novo não conta como diferença.
    assert [d.tipo for d in diferencas(dados, copia)] == ["projetos", "agenda"]
    trazer(dados, copia, tudo(copia, dados))
    assert dados.obter_servico("s").orcamento == dados.obter_projeto("p").orcamento == 8
    assert nomes(dados) == {8: "Ana"}


def test_copia_de_outro_aparelho_com_os_mesmos_numeros(tmp_path):
    outro, _ = aparelho(tmp_path / "outro")
    for nome in ("Ana", "Bia"):
        feito = orcamento(outro, nome)
        outro.salvar_servico(Servico(id=nome, orcamento=feito.numero, cliente=Cliente(nome)))
    copia = fotografia(outro)
    dados, _ = aparelho(tmp_path / "este")
    orcamento(dados, "Zeca")
    faltam = [d.era["numero"] for d in diferencas(dados, copia) if d.tipo == "orcamentos"]
    assert faltam == [2, 1]  # com o número que a pessoa conhece, do mais novo para o mais velho
    chegada = trazer(dados, copia, tudo(copia, dados))
    assert nomes(dados) == {3: "Ana", 2: "Bia", 1: "Zeca"}
    assert chegada.renumerados == {1: 3}
    assert dados.obter_orcamento(3).numero_antigo == 1
    assert dados.obter_servico("Ana").orcamento == 3
    assert dados.obter_servico("Bia").orcamento == 2


def test_servico_sem_o_orcamento_dele_nao_aponta_para_o_de_outro(tmp_path):
    outro, _ = aparelho(tmp_path / "outro")
    orcamento(outro, "Ana")
    outro.salvar_servico(Servico(id="s", orcamento=1, cliente=Cliente("Ana")))
    copia = fotografia(outro)
    dados, _ = aparelho(tmp_path / "este")
    orcamento(dados, "Zeca")  # também é o número 1
    trazer(dados, copia, [("agenda", "s")])
    assert dados.obter_servico("s").orcamento == 0


def test_aparelho_novo_recebe_tudo_e_nao_repete_numeros(tmp_path):
    velho, _ = aparelho(tmp_path / "velho")
    orcamento(velho, "Ana")
    orcamento(velho, "Bia")
    velho.excluir_orcamento(2)  # o 2 já foi para um cliente
    velho.salvar_tabela(tabela_exemplo())
    copia = fotografia(velho)
    dados, _ = aparelho(tmp_path / "novo")
    trazer(dados, copia, tudo(copia, dados))
    assert nomes(dados) == {1: "Ana"}
    assert not dados.precos_sao_de_exemplo()
    assert orcamento(dados, "Caio").numero == 3


def test_trazer_so_os_precos_nao_mexe_nos_numeros(tmp_path):
    velho, _ = aparelho(tmp_path / "velho")
    orcamento(velho, "Ana", numero=50)
    velho.salvar_tabela(tabela_exemplo())
    dados, _ = aparelho(tmp_path / "novo")
    assert trazer(dados, fotografia(velho), [("precos", UNICO)]).mudaram == {("precos", UNICO)}
    assert orcamento(dados, "Zeca").numero == 1


# ---- com os aparelhos ligados ------------------------------------------------------------------


def test_o_que_volta_chega_tambem_nos_outros_aparelhos(tmp_path):
    pagina = DadosDaEmpresa()
    um, outro = Aparelho(tmp_path / "um", pagina), Aparelho(tmp_path / "outro", pagina)
    ana = orcamento(um.dados, "Ana")
    bia = orcamento(um.dados, "Bia")
    um.sincronizar()
    outro.sincronizar()
    copia = fotografia(um.dados)
    um.dados.excluir_orcamento(ana.numero)  # os outros já ficam sabendo
    um.sincronizar()
    outro.sincronizar()
    assert nomes(outro.dados) == {2: "Bia"}
    um.dados.excluir_orcamento(bia.numero)  # e este ainda não saiu daqui
    trazer(um.dados, copia, tudo(copia, um.dados))
    um.sincronizar()
    outro.sincronizar()
    assert nomes(um.dados) == nomes(outro.dados) == {1: "Ana", 2: "Bia"}


def test_o_que_volta_vale_mais_do_que_o_mudado_antes_em_outro_aparelho(tmp_path):
    pagina = DadosDaEmpresa()
    um, outro = Aparelho(tmp_path / "um", pagina), Aparelho(tmp_path / "outro", pagina)
    ana = orcamento(um.dados, "Ana")
    copia = fotografia(um.dados)
    for quem, nome in ((um, "Ana Paula"), (outro, "Ana Lúcia")):
        um.sincronizar()
        outro.sincronizar()
        mudado = quem.dados.orcamento_de_id(ana.id)
        mudado.cliente.nome = nome
        quem.dados.salvar_orcamento(mudado)
    trazer(um.dados, copia, tudo(copia, um.dados))
    for quem in (um, outro, um):
        quem.sincronizar()
    assert nomes(um.dados) == nomes(outro.dados) == {1: "Ana"}


def test_o_que_voltou_nao_conta_mais_como_excluido(tmp_path):
    um = Aparelho(tmp_path, DadosDaEmpresa())
    orcamento(um.dados, "Ana")
    um.sincronizar()
    copia = fotografia(um.dados)
    um.dados.excluir_orcamento(1)
    trazer(um.dados, copia, tudo(copia, um.dados))
    (tmp_path / "orcamentos.json").write_text("[{", encoding="utf-8")  # e aí o disco falhou
    um.abrir()
    um.sincronizar()
    assert nomes(um.dados) == {1: "Ana"}


# ---- quando algo dá errado ---------------------------------------------------------------------


def test_arquivo_que_se_estragou_fica_anotado_e_volta_da_copia(tmp_path):
    dados, _ = aparelho(tmp_path)
    orcamento(dados, "Ana")
    copia = fotografia(dados)
    (tmp_path / "orcamentos.json").write_text("[{", encoding="utf-8")
    dados, _ = aparelho(tmp_path)
    assert dados.listar_orcamentos() == []
    assert dados.estragados == {"orcamentos"}
    trazer(dados, copia, tudo(copia, dados))
    assert nomes(dados) == {1: "Ana"}


def test_copia_que_nao_chegou_a_ser_gravada_nao_aparece(tmp_path):
    dados, copias = aparelho(tmp_path)
    orcamento(dados, "Ana")
    copias.fazer(LIGAR)  # o disco encheu antes de gravar
    assert copias.listar() == []
    with pytest.raises(CopiaInvalida, match="estragada"):
        copias.abrir(max(copias.feitas))
    dados.excluir_orcamento(1)  # não confia nela
    assert [feita.motivo for feita, _ in copias.listar()] == [EXCLUIR]
