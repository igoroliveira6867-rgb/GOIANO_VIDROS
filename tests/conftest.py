"""O aplicativo de verdade com uma página de mentira, para testar as telas sem o Flutter."""

import asyncio
import json
import urllib.request
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import flet as ft
import pytest

from aplicativo import acompanhamento, tela_sincronia
from aplicativo import app as app_goiano
from aplicativo.app import AppGoiano
from aplicativo.armazenamento import Armazenamento
from aplicativo.tela_sincronia import Sincronia
from motor import Cliente, ItemOrcamento, Orcamento
from tests.pagina_falsa import PaginaFalsa


def dentro_de(controle: ft.Control, tipo: type, escondidos: bool = True) -> Iterator:
    """Os controles de um tipo, de cima para baixo."""
    if not (escondidos or controle.visible):
        return
    if isinstance(controle, tipo):
        yield controle
    partes = [
        getattr(controle, parte, None) for parte in ("leading", "title", "subtitle", "content")
    ]
    filhos = [*(getattr(controle, "controls", None) or []), *partes]
    for filho in filhos:
        if isinstance(filho, ft.Control):
            yield from dentro_de(filho, tipo, escondidos)


def da_frente(app: AppGoiano) -> Any:
    """O editor aberto por cima de tudo."""
    return app._abertas[-1][1]


def avisos(app: AppGoiano) -> list[str]:
    return [j.content.value for j in app.page.janelinhas if isinstance(j, ft.SnackBar)]


def ultimo_aviso(app: AppGoiano) -> str:
    return avisos(app)[-1]


def janelinha(app: AppGoiano) -> ft.AlertDialog:
    """A última janelinha que abriu (os avisos não contam)."""
    return [j for j in app.page.janelinhas if not isinstance(j, ft.SnackBar)][-1]


def textos(raiz: ft.Control) -> str:
    """O que dá para ler ali."""
    return "\n".join(str(texto.value) for texto in dentro_de(raiz, ft.Text, escondidos=False))


def botao(raiz: ft.Control, texto: str) -> ft.Control:
    """O botão com esse texto, na tela ou numa janelinha."""
    return next(
        controle
        for controle in [*dentro_de(raiz, ft.Control), *getattr(raiz, "actions", ())]
        if getattr(controle, "on_click", None) and getattr(controle, "content", None) == texto
    )


def tocar(app: AppGoiano, raiz: ft.Control, texto: str) -> None:
    """Toca no botão e espera tudo o que ele começou."""
    app.page.esperar(botao(raiz, texto).on_click(None))


def orcamento_salvo(app: AppGoiano, situacao: str = "Em aberto") -> Orcamento:
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha")
    return app.dados.salvar_orcamento(
        Orcamento(cliente=Cliente("Maria", endereco="Rua 1"), itens=[item], situacao=situacao)
    )


class PaginaDeMentira:
    """O pedaço da página do Flet que as telas usam, sem abrir janela nenhuma."""

    web = False
    platform = ft.PagePlatform.ANDROID
    width, height = 412, 880  # um celular; no computador, ``de_computador``

    def __init__(self) -> None:
        self.views = ["a tela das abas"]
        self.janelinhas: list[ft.DialogControl] = []  # todas as que já abriram
        self._na_tela: list[ft.DialogControl] = []
        self._tarefas: list[Coroutine] = []
        self._laco: asyncio.Runner | None = None

    def de_computador(self) -> None:
        self.width, self.height = 1440, 900

    def add(self, *controles) -> None:
        pass

    def update(self, *controles) -> None:
        """A janelinha que fechou some da tela, e só aí vem o que ficou para depois dela."""
        for sumiu in [janelinha for janelinha in self._na_tela if not janelinha.open]:
            self._na_tela.remove(sumiu)
            self._tarefas.append(sumiu.on_dismiss(None))

    def run_task(self, funcao, *valores) -> None:
        """Só anda quando o teste chama ``esperar``."""
        self._tarefas.append(funcao(*valores))

    def esperar(self, tarefa: Coroutine | None = None) -> Any:
        """Roda a ``tarefa`` (o que um botão devolveu) e o que ficou para depois."""

        async def tudo() -> Any:
            resultado = await tarefa if tarefa is not None else None
            while self._tarefas:
                await self._tarefas.pop(0)
            return resultado

        self._laco = self._laco or asyncio.Runner()
        return self._laco.run(tudo())

    def fechar(self) -> None:
        """O que não andou até o fim do teste não anda mais."""
        for tarefa in self._tarefas:
            tarefa.close()
        if self._laco is not None:
            self._laco.close()

    def show_dialog(self, janelinha: ft.DialogControl) -> None:
        async def tirar_da_lista(e) -> None:
            pass

        janelinha.open = True
        janelinha.on_dismiss = tirar_da_lista  # o Flet põe a função dele aqui
        self.janelinhas.append(janelinha)
        self._na_tela.append(janelinha)


@pytest.fixture(autouse=True)
def memoria_igual_ao_arquivo(monkeypatch) -> None:
    """O que o ``Armazenamento`` guarda na memória tem que ser sempre o que está no arquivo.

    Se alguém mudar por engano um registro que leu, o teste que passou por ali falha.
    """
    ler = Armazenamento._ler

    def ler_e_conferir(dados: Armazenamento, nome: str) -> Any:
        lido = ler(dados, nome)
        if lido is not None and nome not in dados._gravando:
            assert lido == json.loads((dados.pasta / nome).read_text(encoding="utf-8")), nome
        return lido

    monkeypatch.setattr(Armazenamento, "_ler", ler_e_conferir)


@pytest.fixture(autouse=True)
def sem_internet(monkeypatch) -> None:
    """Nenhum teste sai deste computador: a página de verdade da empresa está lá fora."""
    abrir = urllib.request.OpenerDirector.open

    def abrir_daqui(conexao: Any, pedido: Any, *args, **opcoes) -> Any:
        url = pedido if isinstance(pedido, str) else pedido.full_url
        assert urlsplit(url).hostname in ("localhost", "127.0.0.1"), f"O teste ia abrir {url}"
        return abrir(conexao, pedido, *args, **opcoes)

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", abrir_daqui)


def _repetir(erro: Exception) -> None:
    raise erro


@pytest.fixture
def abrir_app(monkeypatch) -> Iterator[Callable[[Path], AppGoiano]]:
    """Abre o aplicativo numa pasta de dados (outra pasta: outro aparelho)."""
    for servico_do_celular in ("Share", "UrlLauncher", "Clipboard", "FilePicker"):
        monkeypatch.setattr(ft, servico_do_celular, object)  # só funcionam com o app aberto
    monkeypatch.setattr(app_goiano, "JANELINHA_SUMINDO", 0)
    monkeypatch.setattr(tela_sincronia, "JUNTAR_MUDANCAS", 0)
    monkeypatch.setattr(tela_sincronia, "ESPERAR_JANELINHA", 0.001)
    monkeypatch.setattr(tela_sincronia, "TENTAR_DE_NOVO", (0.01,))
    monkeypatch.setattr(Sincronia, "_inesperado", staticmethod(_repetir))
    abertos: list[AppGoiano] = []

    def abrir(pasta: Path) -> AppGoiano:
        aplicativo = AppGoiano(PaginaDeMentira(), Armazenamento(pasta))
        aplicativo.sincronia.na_tela = False  # na tela, a conversa com a página não acaba nunca
        abertos.append(aplicativo)
        aplicativo.iniciar()
        return aplicativo

    yield abrir
    for aplicativo in abertos:
        aplicativo.page.fechar()


@pytest.fixture
def app(tmp_path, abrir_app) -> AppGoiano:
    return abrir_app(tmp_path)


@pytest.fixture
def pagina(monkeypatch) -> PaginaFalsa:
    """A página da empresa na internet, de mentira."""
    falsa = PaginaFalsa()
    monkeypatch.setattr(acompanhamento, "pedir", falsa.pedir)
    return falsa
