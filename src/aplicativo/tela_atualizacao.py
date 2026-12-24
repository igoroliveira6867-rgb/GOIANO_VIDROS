"""Botão "Procurar atualização": conversa com o usuário e baixa a versão nova.

A lógica (GitHub, download, instalador) fica em ``aplicativo.atualizacao``.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

import flet as ft

from aplicativo import atualizacao
from aplicativo.atualizacao import ATUALIZADO, NOVA, Busca, ErroAtualizacao
from aplicativo.estilo import COR_PRINCIPAL, cartao, texto_ajuda
from aplicativo.versao import VERSAO

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def _megabytes(quantidade: int) -> str:
    return f"{quantidade / 1_000_000:.1f}".replace(".", ",")


class Atualizador:
    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.ocupado = False
        self.disponivel: Busca | None = None  # versão nova achada ao abrir o aplicativo

    # ---- cartão da aba Ajustes ------------------------------------------------
    def cartao(self) -> ft.Control:
        if atualizacao.pode_instalar_sozinho():
            explicacao = (
                "Procura a versão mais nova no GitHub. Se houver, o aplicativo baixa, "
                "fecha, instala e abre de novo sozinho. Os orçamentos, a agenda e os preços "
                "continuam."
            )
        else:
            explicacao = "Procura a versão mais nova no GitHub e abre a página para baixar."
        return cartao(
            ft.Text(f"Versão instalada: {VERSAO}", weight=ft.FontWeight.BOLD),
            texto_ajuda(explicacao),
            ft.FilledButton(
                "Procurar atualização",
                icon=ft.Icons.SYSTEM_UPDATE,
                on_click=self.procurar,
            ),
            titulo="Atualização do aplicativo",
        )

    def acao_da_barra(self) -> ft.Control | None:
        """Ícone na barra de cima quando há versão nova (achada ao abrir o aplicativo)."""
        if not self.disponivel:
            return None
        return ft.IconButton(
            ft.Icons.SYSTEM_UPDATE,
            icon_color=ft.Colors.AMBER_300,
            tooltip=f"Versão {self.disponivel.versao} disponível",
            on_click=lambda e: self.mostrar_nova(self.disponivel),
        )

    # ---- procurar -------------------------------------------------------------
    async def procurar(self, e=None) -> None:
        """Botão "Procurar atualização"."""
        if self.ocupado:
            return
        self.ocupado = True
        self.app.avisar("Procurando atualização no GitHub...")
        try:
            busca = await asyncio.to_thread(atualizacao.procurar)
        except ErroAtualizacao as erro:
            self.app.avisar(str(erro), erro=True)
            return
        finally:
            self.ocupado = False
        if busca.situacao == NOVA:
            self.mostrar_nova(busca)
        elif busca.situacao == ATUALIZADO:
            self.app.avisar(f"Tudo certo: esta já é a versão mais nova ({VERSAO}).")
        else:
            self.app.avisar("Ainda não há versões publicadas no GitHub (página Releases).")

    async def procurar_ao_abrir(self) -> None:
        """Ao abrir o aplicativo instalado, avisa se há versão nova (sem incomodar se não há)."""
        await asyncio.sleep(3)
        try:
            busca = await asyncio.to_thread(atualizacao.procurar)
        except ErroAtualizacao:
            return
        if busca.situacao != NOVA:
            return
        self.disponivel = busca
        self.app.atualizar_barra()
        self.app.page.show_dialog(
            ft.SnackBar(
                ft.Text(f"Versão nova {busca.versao} disponível."),
                action="Ver",
                on_action=lambda e: self.mostrar_nova(busca),
                duration=10000,
                persist=False,  # some sozinho; o ícone amarelo continua na barra de cima
            )
        )
        self.app.page.update()

    # ---- versão nova ----------------------------------------------------------
    def mostrar_nova(self, busca: Busca | None) -> None:
        if busca is None:
            return
        page = self.app.page
        sozinho = atualizacao.pode_instalar_sozinho()
        notas = busca.notas[:1500] + ("..." if len(busca.notas) > 1500 else "")
        conteudo: list[ft.Control] = [
            ft.Text(f"Você está na versão {VERSAO}. A versão {busca.versao} já está no GitHub.")
        ]
        if notas:
            conteudo.append(
                ft.Container(
                    ft.Column([texto_ajuda(notas, selectable=True)], scroll=ft.ScrollMode.AUTO),
                    height=180,
                    padding=ft.Padding.all(8),
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=ft.BorderRadius.all(8),
                )
            )

        def fechar(e=None) -> None:
            page.pop_dialog()

        async def abrir_pagina(e=None) -> None:
            page.pop_dialog()
            await self.app.abrir_link(busca.pagina)

        acoes: list[ft.Control] = [ft.TextButton("Depois", on_click=fechar)]
        if sozinho and busca.instalador:
            conteudo.append(
                texto_ajuda(
                    "O aplicativo vai baixar a versão nova (uns 30 MB), fechar, instalar "
                    "e abrir de novo sozinho. Os orçamentos, a agenda e os preços continuam."
                )
            )
            acoes.append(
                ft.FilledButton(
                    "Atualizar agora",
                    icon=ft.Icons.DOWNLOAD,
                    on_click=lambda e: page.run_task(self._baixar_e_instalar, busca),
                )
            )
        elif sozinho:
            conteudo.append(
                texto_ajuda(
                    "O GitHub ainda está preparando o instalador desta versão (leva uns "
                    "10 minutos depois de publicar). Tente de novo daqui a pouco."
                )
            )
            acoes.append(ft.TextButton("Abrir a página", on_click=abrir_pagina))
        else:
            acoes.append(
                ft.FilledButton(
                    "Abrir página para baixar", icon=ft.Icons.OPEN_IN_NEW, on_click=abrir_pagina
                )
            )
        self.app.abrir_dialogo(
            ft.AlertDialog(
                title=ft.Text(f"Atualização {busca.versao}"),
                content=ft.Column(conteudo, tight=True, spacing=12, width=420),
                actions=acoes,
            )
        )

    async def _baixar_e_instalar(self, busca: Busca) -> None:
        page = self.app.page
        arquivo = busca.instalador
        if arquivo is None or self.ocupado:
            return  # toque duplo no botão
        self.ocupado = True
        page.pop_dialog()
        barra = ft.ProgressBar(value=0, color=COR_PRINCIPAL)
        situacao = ft.Text("Baixando...")
        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Atualizando para a versão {busca.versao}"),
            content=ft.Column([barra, situacao], tight=True, spacing=12, width=420),
        )
        page.show_dialog(dialogo)
        ultima = 0.0

        def progresso(baixados: int, total: int) -> None:
            nonlocal ultima
            agora = time.monotonic()
            if agora - ultima < 0.25 and baixados != total:
                return
            ultima = agora
            barra.value = baixados / total if total else None
            situacao.value = (
                f"Baixando: {_megabytes(baixados)} de {_megabytes(total)} MB"
                if total
                else f"Baixando: {_megabytes(baixados)} MB"
            )
            dialogo.update()

        try:
            instalador = await asyncio.to_thread(atualizacao.baixar, arquivo, None, progresso)
        except ErroAtualizacao as erro:
            self.ocupado = False
            page.pop_dialog()
            self.app.avisar(str(erro), erro=True)
            return
        barra.value = None
        situacao.value = (
            "Instalando... O aplicativo vai fechar e abrir de novo sozinho em alguns segundos."
        )
        dialogo.update()
        await self.instalar_e_fechar(instalador)

    async def instalar_e_fechar(self, instalador: Path) -> None:
        """Abre o instalador (que espera este aplicativo fechar) e fecha o aplicativo."""
        try:
            atualizacao.abrir_instalador(Path(instalador))
        except ErroAtualizacao as erro:
            self.ocupado = False
            self.app.page.pop_dialog()
            self.app.avisar(str(erro), erro=True)
            return
        await asyncio.sleep(1.5)
        janela = self.app.page.window
        for fechar in (janela.close, janela.destroy):
            try:
                await fechar()
            except Exception:
                pass
            await asyncio.sleep(2)
        os._exit(0)  # garante que o instalador possa trocar os arquivos


def gravar_busca_para_teste(arquivo: Path) -> None:
    """Teste automático do GitHub: grava o resultado de ``procurar()`` num JSON."""
    try:
        busca = atualizacao.procurar()
        resultado = {"situacao": busca.situacao, "versao": busca.versao}
    except ErroAtualizacao as erro:
        resultado = {"erro": str(erro), "limite": erro.limite, "causa": repr(erro.__cause__)}
    Path(arquivo).write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
