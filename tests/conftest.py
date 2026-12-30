"""O aplicativo de verdade com uma página de mentira, para testar as telas sem o Flutter."""

import asyncio
import json
from collections.abc import Coroutine, Iterator
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from aplicativo import acompanhamento, tela_acompanhamento
from aplicativo.app import AppGoiano
from aplicativo.armazenamento import Armazenamento
from motor import Cliente, ItemOrcamento, Orcamento
from tests.pagina_falsa import PaginaFalsa


def dentro_de(controle: ft.Control, tipo: type) -> Iterator:
    """Os controles de um tipo, de cima para baixo."""
    if isinstance(controle, tipo):
        yield controle
    filhos = [*(getattr(controle, "controls", None) or []), getattr(controle, "content", None)]
    for filho in filhos:
        if isinstance(filho, ft.Control):
            yield from dentro_de(filho, tipo)


def da_frente(app: AppGoiano) -> Any:
    """O editor aberto por cima de tudo."""
    return app._abertas[-1][1]


def ultimo_aviso(app: AppGoiano) -> str:
    avisos = [j for j in app.page.janelinhas if isinstance(j, ft.SnackBar)]
    return avisos[-1].content.value


def orcamento_salvo(app: AppGoiano, situacao: str = "Em aberto") -> Orcamento:
    item = ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha")
    return app.dados.salvar_orcamento(
        Orcamento(cliente=Cliente("Maria", endereco="Rua 1"), itens=[item], situacao=situacao)
    )


class PaginaDeMentira:
    """O pedaço da página do Flet que as telas usam, sem abrir janela nenhuma."""

    web = False
    width, height = 412, 880  # um celular; no computador, ``de_computador``
    on_resize = None

    def __init__(self) -> None:
        self.views = ["a tela das abas"]
        self.appbar = ft.AppBar(title=ft.Text(""))
        self.navigation_bar = SimpleNamespace(selected_index=0)
        self.floating_action_button = None
        self.janelinhas: list[ft.DialogControl] = []
        self.platform = SimpleNamespace(is_desktop=lambda: False, is_mobile=lambda: True)
        self._tarefas: list[Coroutine] = []
        self._laco: asyncio.Runner | None = None

    def de_computador(self) -> None:
        self.width, self.height = 1440, 900

    def update(self, *controles) -> None:
        pass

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


@pytest.fixture
def app(tmp_path, monkeypatch) -> Iterator[AppGoiano]:
    for servico_do_celular in ("Share", "UrlLauncher", "Clipboard", "FilePicker"):
        monkeypatch.setattr(ft, servico_do_celular, object)  # só funcionam com o app aberto
    page = PaginaDeMentira()
    yield AppGoiano(page, Armazenamento(tmp_path))
    page.fechar()


@pytest.fixture
def pagina(monkeypatch) -> PaginaFalsa:
    """A página da empresa na internet, de mentira."""
    falsa = PaginaFalsa()
    monkeypatch.setattr(acompanhamento, "pedir", falsa.pedir)
    monkeypatch.setattr(tela_acompanhamento, "JUNTAR_MUDANCAS", 0)
    monkeypatch.setattr(tela_acompanhamento, "TENTAR_DE_NOVO", (0.01,))
    return falsa
