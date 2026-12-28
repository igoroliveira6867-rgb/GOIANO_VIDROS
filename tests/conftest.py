"""O aplicativo de verdade com uma página de mentira, para testar as telas sem o Flutter."""

import asyncio
from collections.abc import Coroutine, Iterator
from types import SimpleNamespace
from typing import Any

import flet as ft
import pytest

from aplicativo.app import AppGoiano
from aplicativo.armazenamento import Armazenamento


def dentro_de(controle: ft.Control, tipo: type) -> Iterator:
    """Os controles de um tipo, de cima para baixo."""
    if isinstance(controle, tipo):
        yield controle
    filhos = [*(getattr(controle, "controls", None) or []), getattr(controle, "content", None)]
    for filho in filhos:
        if isinstance(filho, ft.Control):
            yield from dentro_de(filho, tipo)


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


@pytest.fixture
def app(tmp_path, monkeypatch) -> Iterator[AppGoiano]:
    for servico_do_celular in ("Share", "UrlLauncher", "Clipboard", "FilePicker"):
        monkeypatch.setattr(ft, servico_do_celular, object)  # só funcionam com o app aberto
    page = PaginaDeMentira()
    yield AppGoiano(page, Armazenamento(tmp_path))
    page.fechar()
