"""Celulares e computadores da empresa, sem tela, para testar os dados iguais em todos."""

import asyncio
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from aplicativo import armazenamento
from aplicativo.acompanhamento import Ligacao
from aplicativo.armazenamento import Armazenamento
from aplicativo.sincronia import TIPOS, Chegada, normalizar, sincronizar
from tests.pagina_falsa import DadosDaEmpresa


class SemInternet(Exception):
    pass


class Fechou(BaseException):
    """O aplicativo foi fechado bem no meio de uma gravação."""


class Relogio(datetime):
    """Anda sozinho; o de cada aparelho pode estar adiantado ou atrasado."""

    agora = datetime(2026, 12, 30, 8)
    diferenca = timedelta()

    @classmethod
    def now(cls, tz=None):
        Relogio.agora += timedelta(seconds=1)
        return Relogio.agora + Relogio.diferenca


@pytest.fixture(autouse=True)
def relogio(monkeypatch):
    monkeypatch.setattr(Relogio, "agora", datetime(2026, 12, 30, 8))
    monkeypatch.setattr(Relogio, "diferenca", timedelta())
    monkeypatch.setattr(armazenamento, "datetime", Relogio)
    monkeypatch.setattr(os, "fsync", lambda descritor: None)  # o disco não está em teste


class Aparelho:
    """Um celular ou computador da empresa, com a pasta dele."""

    def __init__(self, pasta: Path, pagina: DadosDaEmpresa) -> None:
        self.pasta, self.pagina = pasta, pagina
        self.chegadas: list[Chegada] = []
        self.pedidos = 0
        self.cair_em: int | None = None  # daqui a quantas gravações o aplicativo fecha
        self.abrir()
        self.dados.salvar_ligacao(Ligacao("https://exemplo", "chave", copia=True))

    def abrir(self) -> None:
        self.cair_em = None
        self.dados = Armazenamento(self.pasta)
        trocar = self.dados._trocar_arquivo

        def trocar_ou_cair(nome: str, conteudo) -> None:
            if self.cair_em == 0:
                raise Fechou
            if self.cair_em:
                self.cair_em -= 1
            trocar(nome, conteudo)

        self.dados._trocar_arquivo = trocar_ou_cair

    async def _pedir(self, pedido: dict) -> dict:
        self.pedidos += 1
        return self.pagina.atender(pedido)

    def sincronizar(self, pedir=None, escolha: str = "") -> Chegada:
        """Devolve tudo o que chegou."""
        antes = len(self.chegadas)
        asyncio.run(
            sincronizar(
                self.dados,
                pedir or self._pedir,
                depois_de_juntar=self.chegadas.append,
                escolha=escolha,
            )
        )
        junto = Chegada()
        for chegada in self.chegadas[antes:]:
            junto.mudaram |= chegada.mudaram
            junto.renumerados |= chegada.renumerados
            junto.disputados += chegada.disputados
        return junto

    def tudo(self) -> dict:
        """Todos os registros, do jeito que esta versão grava."""
        return {
            tipo: {
                chave: normalizar(tipo, dados)
                for chave, dados in self.dados.registros(tipo).items()
            }
            for tipo in TIPOS
        }
