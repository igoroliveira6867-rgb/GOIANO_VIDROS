"""Cópias de segurança nas telas: o cartão em Ajustes, a lista e o que a pessoa traz de volta."""

import asyncio
from datetime import date, datetime
from types import SimpleNamespace

import flet as ft
import pytest

from aplicativo import app as app_goiano
from aplicativo import copias_guardadas
from aplicativo.app import AppGoiano
from aplicativo.copias_guardadas import EXCLUIR, NAO_E_COPIA, empacotar
from aplicativo.tela_copias import MAIOR_ARQUIVO, TelaCopia, TelaCopias, titulo_da_copia
from motor import Cliente, Empresa, Orcamento
from motor.agenda import Servico
from tests.conftest import (
    avisos,
    da_frente,
    dentro_de,
    janelinha,
    orcamento_salvo,
    textos,
    tocar,
    ultimo_aviso,
)

ORCAMENTOS, AJUSTES = 1, 5


class Arquivos:
    """A tela do aparelho de escolher um arquivo, ou onde salvar."""

    def __init__(self) -> None:
        self.guardados: dict[str, bytes] = {}
        self.onde: str | None = "/Download/copia.zip"
        self.escolhidos: list[SimpleNamespace] = []
        self.opcoes: dict = {}  # com que se pediu para escolher
        self.erro: Exception | None = None

    async def save_file(self, *, file_name: str, src_bytes: bytes, **opcoes) -> str | None:
        if self.erro:
            raise self.erro
        if self.onde:
            self.guardados[file_name] = src_bytes
        return self.onde

    async def pick_files(self, **opcoes) -> list[SimpleNamespace]:
        self.opcoes = opcoes
        return self.escolhidos

    def escolher(self, conteudo: bytes, tamanho: int = 0) -> None:
        tamanho = tamanho or len(conteudo)
        self.escolhidos = [SimpleNamespace(bytes=conteudo, path=None, size=tamanho)]


@pytest.fixture
def arquivos(app, monkeypatch) -> Arquivos:
    monkeypatch.setattr(app_goiano, "TOQUE_DUPLO", -1)  # os testes tocam rápido demais
    app.servico_arquivos = Arquivos()
    return app.servico_arquivos


def excluir_por_engano(app: AppGoiano) -> None:
    """O orçamento nº 2, que ainda não estava em nenhuma cópia. Fica o nº 1."""
    orcamento_salvo(app)
    orcamento_salvo(app)
    app.page.esperar()
    app.abrir_orcamento(app.dados.obter_orcamento(2))
    da_frente(app)._confirmar_exclusao()
    assert "por 30 dias" in janelinha(app).content.value
    tocar(app, janelinha(app), "Excluir")
    app.page.esperar()


def ver_as_copias(app: AppGoiano) -> TelaCopias:
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Ver as cópias")
    return da_frente(app)


def abrir_a_primeira(app: AppGoiano) -> TelaCopia:
    view = ver_as_copias(app) and app.page.views[-1]
    next(dentro_de(view, ft.ListTile)).on_click(None)
    app.page.esperar()
    return da_frente(app)


def linhas(tela: TelaCopia) -> list[str]:
    return [linha.title.value for linha in dentro_de(tela.conteudo, ft.ListTile)]


def marcar(tela: TelaCopia, posicao: int = 0) -> None:
    list(dentro_de(tela.conteudo, ft.ListTile))[posicao].on_click(None)


def trazer(app: AppGoiano) -> None:
    app.page.esperar(da_frente(app).botao.on_click(None))


def test_excluir_por_engano_e_trazer_de_volta(app, arquivos):
    excluir_por_engano(app)
    tela = abrir_a_primeira(app)
    assert linhas(tela) == ["Orçamento nº 2 · Maria"]
    assert not tela.botao.visible  # nada marcado ainda
    marcar(tela)
    assert (tela.botao.visible, tela.botao.content) == (True, "Trazer de volta (1)")
    trazer(app)
    assert app.dados.obter_orcamento(2).cliente.nome == "Maria"
    assert app.page.views == ["a tela das abas"]
    assert ultimo_aviso(app).startswith("Voltou 1 coisa, como estava em ")


def test_a_lista_das_copias_diz_quando_e_por_que(app, arquivos):
    excluir_por_engano(app)
    ver_as_copias(app)
    texto = textos(app.page.views[-1])
    assert "Hoje às " in texto
    assert "2 orçamentos, 0 projetos, 0 serviços · antes de excluir" in texto
    assert "1 orçamento, 0 projetos, 0 serviços\n" in texto + "\n"  # a de hora em hora


def test_o_titulo_da_copia_cabe_no_celular():
    em = datetime(2026, 12, 29, 8, 10)
    assert titulo_da_copia(em, date(2026, 12, 30)) == "Cópia de 29/12, 08:10"
    assert titulo_da_copia(em, date(2027, 1, 5)) == "Cópia de 29/12/26, 08:10"


def test_quem_ja_voltou_nao_ve_a_copia_se_abrir(app, arquivos):
    excluir_por_engano(app)
    ver_as_copias(app)
    next(dentro_de(app.page.views[-1], ft.ListTile)).on_click(None)  # ainda está lendo o arquivo
    app.fechar_view()
    app.page.esperar()
    assert app.page.views == ["a tela das abas"]


def test_toque_duplo_numa_copia_abre_uma_vez_so(app, arquivos, monkeypatch):
    excluir_por_engano(app)
    tela = ver_as_copias(app)
    guardadas, lidas = app.copiador.guardadas, []
    abrir = guardadas.abrir
    monkeypatch.setattr(guardadas, "abrir", lambda feita: lidas.append(feita) or abrir(feita))
    feita, _ = tela.copias[0]

    async def dois_toques() -> None:
        await asyncio.gather(tela._abrir(feita), tela._abrir(feita))

    app.page.esperar(dois_toques())
    assert lidas == [feita]
    assert isinstance(da_frente(app), TelaCopia)


def test_sem_nenhuma_copia_ainda(app, arquivos):
    ver_as_copias(app)
    assert "Ainda não há nenhuma" in textos(app.page.views[-1])


def test_o_que_mudou_so_volta_se_a_pessoa_marcar(app, arquivos):
    orc = orcamento_salvo(app)
    app.dados.salvar_empresa(Empresa(telefone="65 1111-1111"))
    app.page.esperar(app.copiador.fazer("ligar"))
    orc.cliente = Cliente("Marina")
    app.dados.salvar_orcamento(orc)
    app.atualizar_ajustes(app.regras, Empresa(telefone="65 2222-2222"))
    tela = abrir_a_primeira(app)
    assert linhas(tela) == ["Dados da empresa", "Orçamento nº 1 · Maria"]
    assert "Mudou em " in textos(tela.conteudo)
    marcar(tela, 0)
    trazer(app)
    assert app.empresa.telefone == "65 1111-1111"  # o que está na memória também
    assert app.dados.obter_orcamento(1).cliente.nome == "Marina"


def test_marcar_todos_e_mostrar_mais(app, arquivos):
    for numero in range(45):
        app.dados.salvar_orcamento(Orcamento(cliente=Cliente(f"Cliente {numero}")))
    app.page.esperar(app.copiador.fazer("ligar"))
    app.dados._excluir("orcamentos", list(app.dados.registros("orcamentos"))[1:])
    tela = TelaCopia(app, app.copiador.guardadas.abrir(max(app.copiador.guardadas.feitas)))
    app.abrir_view(tela.view(), editor=tela)
    assert len(linhas(tela)) == 40
    tocar(app, tela.conteudo, "Mostrar mais")
    assert len(linhas(tela)) == 44
    tocar(app, tela.conteudo, "Marcar todos (44)")
    assert all(caixa.leading.value for caixa in dentro_de(tela.conteudo, ft.ListTile))
    tocar(app, tela.conteudo, "Desmarcar todos")
    assert not tela.marcados
    tocar(app, tela.conteudo, "Marcar todos (44)")
    trazer(app)
    assert len(app.dados.listar_orcamentos()) == 45
    assert ultimo_aviso(app).startswith("Voltaram 44 coisas, como estavam em ")


def test_a_caixinha_e_a_linha_fazem_o_mesmo(app, arquivos):
    excluir_por_engano(app)
    tela = abrir_a_primeira(app)
    caixa = next(dentro_de(tela.conteudo, ft.ListTile)).leading
    caixa.on_change(None)
    assert caixa.value and len(tela.marcados) == 1
    marcar(tela)
    assert not caixa.value and not tela.marcados


def test_o_que_ja_voltou_por_outro_aparelho_sai_da_lista(app, arquivos):
    excluir_por_engano(app)
    tela = abrir_a_primeira(app)
    marcar(tela)
    app.dados.salvar_orcamento(Orcamento.de_dict(tela.diferencas[0].era))
    app.reler_tela()
    assert textos(tela.conteudo) == "Está tudo igual a agora: não falta nada."
    assert not tela.botao.visible


def test_toque_duplo_em_trazer_vale_por_um(app, arquivos, monkeypatch):
    excluir_por_engano(app)
    tela = abrir_a_primeira(app)
    marcar(tela)
    app.page.run_task(tela.botao.on_click, None)
    app.page.esperar(tela.botao.on_click(None))
    assert sum(aviso.startswith("Voltou") for aviso in avisos(app)) == 1


def test_se_nao_der_para_copiar_antes_nao_troca_nada(app, arquivos, monkeypatch):
    excluir_por_engano(app)
    tela = abrir_a_primeira(app)
    marcar(tela)

    def disco_cheio(*args) -> None:
        raise OSError("disco cheio")

    with monkeypatch.context() as enquanto:
        enquanto.setattr(copias_guardadas, "gravar_inteiro", disco_cheio)
        trazer(app)
    assert ultimo_aviso(app) == "Não consegui trazer de volta: disco cheio"
    assert app.dados.obter_orcamento(2) is None
    assert da_frente(app) is tela
    trazer(app)  # liberou espaço e tentou de novo
    assert app.dados.obter_orcamento(2) is not None


@pytest.mark.parametrize("passo", ["fotografar", "gravar"])
def test_copia_que_falha_nao_impede_de_salvar(app, monkeypatch, caplog, passo):
    def disco_ruim(*args) -> None:
        raise OSError("disco ruim")

    orcamento_salvo(app)
    if passo == "fotografar":
        monkeypatch.setattr(app.copiador.guardadas, "fotografar", disco_ruim)
    else:
        monkeypatch.setattr(copias_guardadas, "gravar_inteiro", disco_ruim)
    orcamento_salvo(app)
    app.page.esperar()
    assert len(app.dados.listar_orcamentos()) == 2
    assert "Ao guardar a cópia de segurança" in caplog.text


# ---- fora do aparelho --------------------------------------------------------------------------


def test_guardar_fora_e_abrir_num_aparelho_novo(app, arquivos, tmp_path, abrir_app):
    orcamento_salvo(app)
    app.dados.salvar_servico(Servico(id="s", orcamento=1, cliente=Cliente("Maria")))
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Guardar fora daqui")
    [(nome, conteudo)] = arquivos.guardados.items()
    assert nome.startswith("Goiano Vidros 20") and nome.endswith(".zip")
    assert "não mande" in ultimo_aviso(app)
    novo = abrir_app(tmp_path / "novo")
    novo.servico_arquivos = arquivos
    arquivos.escolher(conteudo)
    novo.mostrar_aba(AJUSTES)
    tocar(novo, novo.conteudo, "Abrir uma de fora")
    tela = da_frente(novo)
    assert tela.botao.content == "Trazer de volta (2)"  # num aparelho vazio, já vem tudo marcado
    trazer(novo)
    assert novo.dados.obter_orcamento(1).cliente.nome == "Maria"
    assert novo.dados.obter_servico("s").orcamento == 1


def test_numero_repetido_ganha_outro_e_a_pessoa_fica_sabendo(app, arquivos, tmp_path, abrir_app):
    velho = abrir_app(tmp_path / "velho")
    for _ in range(3):
        orcamento_salvo(velho)
    arquivos.escolher(empacotar(velho.copiador.guardadas.fotografar("fora")))
    orcamento_salvo(app)
    orcamento_salvo(app)
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Abrir uma de fora")
    assert linhas(da_frente(app)) == [f"Orçamento nº {numero} · Maria" for numero in (3, 2, 1)]
    marcar(da_frente(app), 2)
    trazer(app)
    assert ultimo_aviso(app).startswith("Voltou 1 coisa, como estava em ")
    assert ultimo_aviso(app).endswith(
        "O orçamento de número repetido ganhou outro, e a busca acha pelos dois."
    )
    tocar(app, app.conteudo, "Abrir uma de fora")
    marcar(da_frente(app), 0)
    marcar(da_frente(app), 1)
    trazer(app)
    assert "número repetido" in ultimo_aviso(app)
    assert sorted(o.numero for o in app.dados.listar_orcamentos()) == [1, 2, 3, 4, 5]


def test_guardar_fora_quando_a_pessoa_desiste_ou_nao_da(app, arquivos):
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Guardar fora daqui")
    assert ultimo_aviso(app) == "Ainda não há nada para guardar."
    orcamento_salvo(app)
    antes = len(avisos(app))
    arquivos.onde = None
    tocar(app, app.conteudo, "Guardar fora daqui")
    assert len(avisos(app)) == antes
    arquivos.erro = RuntimeError("sem permissão")
    tocar(app, app.conteudo, "Guardar fora daqui")
    assert ultimo_aviso(app) == "Não consegui guardar a cópia: sem permissão"


def test_abrir_um_arquivo_que_nao_serve(app, arquivos):
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Abrir uma de fora")  # desistiu
    assert app.page.views == ["a tela das abas"]
    arquivos.escolher(b"%PDF")
    tocar(app, app.conteudo, "Abrir uma de fora")
    assert ultimo_aviso(app) == NAO_E_COPIA
    arquivos.escolher(b"PK", tamanho=MAIOR_ARQUIVO + 1)
    tocar(app, app.conteudo, "Abrir uma de fora")
    assert ultimo_aviso(app) == NAO_E_COPIA
    assert app.page.views == ["a tela das abas"]


def test_no_celular_da_para_escolher_qualquer_arquivo(app, arquivos):
    """Alguns aplicativos dão outro nome para o tipo do .zip, e ele não apareceria na lista."""
    app.mostrar_aba(AJUSTES)
    tocar(app, app.conteudo, "Abrir uma de fora")
    assert arquivos.opcoes["file_type"] == ft.FilePickerFileType.ANY
    assert "allowed_extensions" not in arquivos.opcoes
    app.page.platform = ft.PagePlatform.WINDOWS
    tocar(app, app.conteudo, "Abrir uma de fora")
    assert arquivos.opcoes["file_type"] == ft.FilePickerFileType.CUSTOM
    assert arquivos.opcoes["allowed_extensions"] == ["zip"]


def test_arquivo_estragado_leva_para_as_copias(app, arquivos, tmp_path, abrir_app):
    orcamento_salvo(app)
    app.page.esperar(app.copiador.fazer("ligar"))
    (tmp_path / "orcamentos.json").write_text("[{", encoding="utf-8")
    de_novo = abrir_app(tmp_path)
    de_novo.mostrar_aba(ORCAMENTOS)
    assert "Não consegui ler os orçamentos" in janelinha(de_novo).content.value
    tocar(de_novo, janelinha(de_novo), "Ver as cópias")
    de_novo.page.esperar()
    assert isinstance(da_frente(de_novo), TelaCopias)
    quantas = len(de_novo.page.janelinhas)
    de_novo.voltar_para_a_aba()
    de_novo.mostrar_aba(ORCAMENTOS)
    assert len(de_novo.page.janelinhas) == quantas  # só avisa uma vez


def test_arquivo_estragado_sem_nenhuma_copia_aqui(app, arquivos, tmp_path, abrir_app):
    orcamento_salvo(app)
    app.page.esperar()
    conteudo = empacotar(app.copiador.guardadas.fotografar("fora"))
    (tmp_path / "orcamentos.json").write_text("[{", encoding="utf-8")
    de_novo = abrir_app(tmp_path)
    de_novo.servico_arquivos = arquivos
    arquivos.escolher(conteudo)
    de_novo.mostrar_aba(ORCAMENTOS)
    assert "ainda não há nenhuma cópia" in janelinha(de_novo).content.value
    tocar(de_novo, janelinha(de_novo), "Abrir uma de fora")
    de_novo.page.esperar()
    assert linhas(da_frente(de_novo)) == ["Orçamento nº 1 · Maria"]


def test_a_copia_da_exclusao_tem_o_que_foi_excluido(app, arquivos):
    excluir_por_engano(app)
    guardadas = app.copiador.guardadas
    [feita] = [feita for feita in guardadas.feitas if feita.motivo == EXCLUIR]
    assert len(guardadas.abrir(feita).registros["orcamentos"]) == 2
