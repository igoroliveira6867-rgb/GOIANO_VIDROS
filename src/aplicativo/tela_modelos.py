"""Composição de cada modelo: que perfis de alumínio e que ferragens ele leva.

Abre por cima da aba Ajustes (botão "Alumínio e ferragens" em cada modelo).
Cada linha de perfil diz de que medida sai o comprimento (largura do vão,
altura da folha...), quanto somar ou tirar e quantas vezes entra. O exemplo
embaixo mostra na hora o que sai numa medida de teste.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import COR_ERRO, COR_SECUNDARIA, cartao, texto_ajuda
from motor import ErroDeCalculo
from motor.composicao import MEDIDAS, POR, ComposicaoModelo, LinhaFerragem, LinhaPerfil
from motor.modelos import Modelo

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def _inteiro(texto: str | None, padrao: int | None = None) -> int | None:
    texto = (texto or "").strip().replace(" ", "")
    if texto.lstrip("-").isdigit():
        return int(texto)
    return padrao


def _opcoes(itens: dict[str, str]) -> list[ft.DropdownOption]:
    return [ft.DropdownOption(key=chave, text=texto) for chave, texto in itens.items()]


def resumo_composicao(composicao: ComposicaoModelo, app: AppGoiano) -> str:
    """Ex.: "Alumínio: Trilho superior, Capa... · Ferragens: Roldana, Trinco"."""

    def lista(nomes: list[str]) -> str:
        nomes = list(dict.fromkeys(nomes))  # sem repetir
        return ", ".join(nomes[:4]) + ("..." if len(nomes) > 4 else "")

    perfis = [app.tabela.nome_perfil(linha.perfil) for linha in composicao.perfis]
    ferragens = [app.tabela.nome_ferragem(linha.ferragem) for linha in composicao.ferragens]
    return (
        f"Alumínio: {lista(perfis) if perfis else 'nenhum'} · "
        f"Ferragens: {lista(ferragens) if ferragens else 'nenhuma'}"
    )


class _LinhaPerfilUI:
    def __init__(self, editor: EditorComposicao, linha: LinhaPerfil) -> None:
        self.editor = editor
        self.perfil = ft.Dropdown(
            label="Perfil",
            value=linha.perfil,
            options=_opcoes(editor.opcoes_perfis(linha.perfil)),
            on_select=editor.mudou,
            dense=True,
            text_size=14,
        )
        self.descricao = ft.TextField(
            label="Onde vai (aparece na lista)",
            value=linha.descricao,
            hint_text="ex.: Perfil U nas laterais",
            dense=True,
            text_size=14,
            on_blur=editor.mudou,
        )
        self.medida = ft.Dropdown(
            label="Comprimento sai da",
            value=linha.medida,
            options=_opcoes(editor.opcoes_medidas(linha.medida)),
            on_select=editor.mudou,
            dense=True,
            text_size=14,
        )
        self.ajuste = ft.TextField(
            label="Somar",
            value=str(linha.ajuste_mm),
            suffix="mm",
            width=110,
            dense=True,
            keyboard_type=ft.KeyboardType.NUMBER,
            tooltip="Somado ao comprimento. Use negativo para descontar (ex.: -20).",
            on_blur=editor.mudou,
            on_submit=editor.mudou,
        )
        self.quantidade = ft.TextField(
            label="Quantas",
            value=str(linha.quantidade),
            width=90,
            dense=True,
            keyboard_type=ft.KeyboardType.NUMBER,
            on_blur=editor.mudou,
            on_submit=editor.mudou,
        )
        self.por = ft.Dropdown(
            label="Conta",
            value=linha.por,
            options=_opcoes(POR),
            on_select=editor.mudou,
            dense=True,
            text_size=14,
        )
        self.medida.expand = self.por.expand = True
        self.perfil.expand = True
        self.controle = ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            self.perfil,
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip="Tirar este perfil",
                                icon_color=COR_ERRO,
                                on_click=editor.app.um_toque(lambda e: editor.remover(self)),
                            ),
                        ],
                        spacing=4,
                    ),
                    self.descricao,
                    ft.Row([self.medida, self.ajuste], spacing=8),
                    ft.Row([self.quantidade, self.por], spacing=8),
                ],
                spacing=10,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(8),
            padding=ft.Padding.all(10),
        )

    def ler(self) -> LinhaPerfil | None:
        ajuste = _inteiro(self.ajuste.value, None)
        quantidade = _inteiro(self.quantidade.value, None)
        self.ajuste.error = None if ajuste is not None else "Número"
        self.quantidade.error = None if quantidade is not None and quantidade >= 0 else "Número"
        if ajuste is None or quantidade is None or quantidade < 0 or not self.perfil.value:
            return None
        return LinhaPerfil(
            perfil=self.perfil.value,
            descricao=(self.descricao.value or "").strip(),
            medida=self.medida.value or "largura",
            ajuste_mm=ajuste,
            quantidade=quantidade,
            por=self.por.value or "un",
        )


class _LinhaFerragemUI:
    def __init__(self, editor: EditorComposicao, linha: LinhaFerragem) -> None:
        self.ferragem = ft.Dropdown(
            label="Ferragem",
            value=linha.ferragem,
            options=_opcoes(editor.opcoes_ferragens(linha.ferragem)),
            on_select=editor.mudou,
            dense=True,
            text_size=14,
        )
        self.quantidade = ft.TextField(
            label="Quantas",
            value=str(linha.quantidade),
            width=90,
            dense=True,
            keyboard_type=ft.KeyboardType.NUMBER,
            on_blur=editor.mudou,
            on_submit=editor.mudou,
        )
        self.por = ft.Dropdown(
            label="Conta",
            value=linha.por,
            options=_opcoes(POR),
            on_select=editor.mudou,
            dense=True,
            text_size=14,
        )
        self.ferragem.expand = self.por.expand = True
        self.controle = ft.Container(
            ft.Column(
                [
                    ft.Row(
                        [
                            self.ferragem,
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip="Tirar esta ferragem",
                                icon_color=COR_ERRO,
                                on_click=editor.app.um_toque(lambda e: editor.remover(self)),
                            ),
                        ],
                        spacing=4,
                    ),
                    ft.Row([self.quantidade, self.por], spacing=8),
                ],
                spacing=10,
            ),
            border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
            border_radius=ft.BorderRadius.all(8),
            padding=ft.Padding.all(10),
        )

    def ler(self) -> LinhaFerragem | None:
        quantidade = _inteiro(self.quantidade.value, None)
        valida = quantidade is not None and quantidade >= 0
        self.quantidade.error = None if valida else "Número"
        if not valida or not self.ferragem.value:
            return None
        return LinhaFerragem(self.ferragem.value, quantidade, self.por.value or "un")


class EditorComposicao:
    """Tela para escolher os perfis e as ferragens de um modelo."""

    def __init__(self, app: AppGoiano, modelo: Modelo) -> None:
        self.app = app
        self.modelo = modelo
        self.medidas = modelo.medidas_disponiveis()
        self.exemplo = {campo.chave: campo.padrao or 1500 for campo in modelo.campos}
        self.coluna_perfis = ft.Column(spacing=10)
        self.coluna_ferragens = ft.Column(spacing=10)
        self.coluna_exemplo = ft.Column(spacing=4)
        self.como_abriu = app.regras.composicao_do_modelo(modelo.chave)
        self._mostrar(self.como_abriu)

    def _mostrar(self, composicao: ComposicaoModelo) -> None:
        self.linhas_perfis = [_LinhaPerfilUI(self, linha) for linha in composicao.perfis]
        self.linhas_ferragens = [_LinhaFerragemUI(self, linha) for linha in composicao.ferragens]
        self._montar_linhas()
        self._atualizar_exemplo()

    def reler(self) -> bool:
        """Mudou em outro aparelho: mostra, se a pessoa ainda não mexeu aqui."""
        agora = self.app.regras.composicao_do_modelo(self.modelo.chave)
        if agora != self.como_abriu and self._ler() == self.como_abriu:
            self.como_abriu = agora
            self._mostrar(agora)
        return True

    # ---- opções dos menus -----------------------------------------------------
    def opcoes_perfis(self, atual: str = "") -> dict[str, str]:
        tabela = self.app.tabela
        opcoes = {chave: tabela.nome_perfil(chave) for chave in tabela.aluminio}
        if atual and atual not in opcoes:
            opcoes[atual] = f"{tabela.nome_perfil(atual)} (sem preço)"
        return opcoes

    def opcoes_ferragens(self, atual: str = "") -> dict[str, str]:
        tabela = self.app.tabela
        opcoes = {chave: tabela.nome_ferragem(chave) for chave in tabela.ferragens}
        if atual and atual not in opcoes:
            opcoes[atual] = f"{tabela.nome_ferragem(atual)} (sem preço)"
        return opcoes

    def opcoes_medidas(self, atual: str = "") -> dict[str, str]:
        rotulos = {c.chave: c.rotulo for c in self.modelo.campos}
        opcoes = {
            chave: (f"{rotulos[chave]} do vão" if chave in rotulos else MEDIDAS[chave])
            for chave in self.medidas
        }
        if atual and atual not in opcoes:
            opcoes[atual] = MEDIDAS.get(atual, atual)
        return opcoes

    # ---- tela ----------------------------------------------------------------
    def view(self) -> ft.View:
        conteudo = [
            texto_ajuda(
                "O que este modelo leva de alumínio e de ferragem. Vale para os orçamentos "
                "e para os projetos. Cada perfil tem o comprimento de uma medida (ex.: "
                "largura do vão) mais o que você somar, e a quantidade pode ser no total "
                "ou por folha. Com vidro de 10 mm, o perfil U de 8 vira o de 10 sozinho."
            ),
            cartao(
                self.coluna_perfis,
                ft.OutlinedButton(
                    "Adicionar perfil", icon=ft.Icons.ADD, on_click=self._adicionar_perfil
                ),
                titulo="Alumínio",
            ),
            cartao(
                self.coluna_ferragens,
                ft.OutlinedButton(
                    "Adicionar ferragem", icon=ft.Icons.ADD, on_click=self._adicionar_ferragem
                ),
                texto_ajuda("Para criar um perfil ou uma ferragem nova, use a aba Preços."),
                titulo="Ferragens",
            ),
            cartao(self.coluna_exemplo, titulo="Exemplo"),
            ft.Row(
                [
                    ft.TextButton(
                        "Voltar ao padrão",
                        icon=ft.Icons.RESTART_ALT,
                        on_click=self._padrao,
                    ),
                    ft.FilledButton("Salvar", icon=ft.Icons.SAVE, on_click=self.salvar),
                ],
                alignment=ft.MainAxisAlignment.END,
                wrap=True,
            ),
            ft.Container(height=24),
        ]
        return ft.View(
            route=f"/modelo/{self.modelo.chave}",
            appbar=ft.AppBar(
                title=ft.Text(self.modelo.nome),
                actions=[
                    ft.IconButton(ft.Icons.SAVE, tooltip="Salvar", on_click=self.salvar),
                ],
            ),
            padding=0,
            controls=[
                ft.ListView(
                    [
                        ft.ResponsiveRow(  # no computador não estica a tela inteira
                            [
                                ft.Column(
                                    conteudo,
                                    spacing=12,
                                    col={"xs": 12, "md": 10, "lg": 8, "xl": 6},
                                )
                            ],
                            alignment=ft.MainAxisAlignment.CENTER,
                        )
                    ],
                    padding=ft.Padding.all(16),
                    expand=True,
                )
            ],
        )

    def _montar_linhas(self) -> None:
        self.coluna_perfis.controls = [linha.controle for linha in self.linhas_perfis] or [
            texto_ajuda("Este modelo não leva alumínio.")
        ]
        self.coluna_ferragens.controls = [linha.controle for linha in self.linhas_ferragens] or [
            texto_ajuda("Este modelo não leva ferragem.")
        ]

    # ---- mudanças --------------------------------------------------------------
    def mudou(self, e=None) -> None:
        self._atualizar_exemplo()

    def _adicionar_perfil(self, e=None) -> None:
        perfis = list(self.opcoes_perfis())
        if not perfis:
            self.app.avisar("Cadastre um perfil na aba Preços primeiro.", erro=True)
            return
        self.linhas_perfis.append(_LinhaPerfilUI(self, LinhaPerfil(perfis[0])))
        self._montar_linhas()
        self._atualizar_exemplo()

    def _adicionar_ferragem(self, e=None) -> None:
        ferragens = list(self.opcoes_ferragens())
        if not ferragens:
            self.app.avisar("Cadastre uma ferragem na aba Preços primeiro.", erro=True)
            return
        self.linhas_ferragens.append(_LinhaFerragemUI(self, LinhaFerragem(ferragens[0])))
        self._montar_linhas()
        self._atualizar_exemplo()

    def remover(self, linha: _LinhaPerfilUI | _LinhaFerragemUI) -> None:
        if linha in self.linhas_perfis:
            self.linhas_perfis.remove(linha)
        elif linha in self.linhas_ferragens:
            self.linhas_ferragens.remove(linha)
        self._montar_linhas()
        self._atualizar_exemplo()

    def _padrao(self, e=None) -> None:
        self._mostrar(self.modelo.composicao)
        self.app.avisar("Voltou ao padrão do aplicativo. Toque em Salvar para confirmar.")

    def _ler(self) -> ComposicaoModelo | None:
        perfis = [linha.ler() for linha in self.linhas_perfis]
        ferragens = [linha.ler() for linha in self.linhas_ferragens]
        if any(linha is None for linha in [*perfis, *ferragens]):
            return None
        return ComposicaoModelo(tuple(perfis), tuple(ferragens))  # type: ignore[arg-type]

    def _atualizar_exemplo(self) -> None:
        composicao = self._ler()
        controles: list[ft.Control] = [
            texto_ajuda(f"Numa medida de teste: {self.modelo.descrever_medidas(self.exemplo)}")
        ]
        if composicao is None:
            controles.append(ft.Text("Corrija os campos marcados em vermelho.", color=COR_ERRO))
            self.coluna_exemplo.controls = controles
            return
        try:
            resultado = self.modelo.compor(
                self.exemplo,
                self.app.regras.ajustes_do_modelo(self.modelo.chave),
                composicao,
            )
        except ErroDeCalculo as erro:
            controles.append(ft.Text(str(erro), color=COR_ERRO))
            self.coluna_exemplo.controls = controles
            return
        tabela = self.app.tabela
        folhas = sum(p.quantidade for p in resultado.pecas)
        controles.append(ft.Text(f"{folhas} vidro{'s' if folhas != 1 else ''}", size=13))
        for trecho in resultado.perfis:
            nome = tabela.nome_perfil(trecho.perfil)
            texto = trecho.descricao or nome
            if nome.lower() not in texto.lower():
                texto += f" ({nome})"
            controles.append(
                ft.Text(f"{trecho.quantidade}× {texto}: {trecho.comprimento_mm} mm", size=13)
            )
        for uso in resultado.ferragens:
            controles.append(
                ft.Text(f"{uso.quantidade}× {tabela.nome_ferragem(uso.ferragem)}", size=13)
            )
        if not resultado.perfis and not resultado.ferragens:
            controles.append(
                ft.Text("Nenhum alumínio nem ferragem nesta medida.", color=COR_SECUNDARIA)
            )
        self.coluna_exemplo.controls = controles

    def salvar(self, e=None) -> None:
        composicao = self._ler()
        if composicao is None:
            self._atualizar_exemplo()
            self.app.avisar("Há valores inválidos (marcados em vermelho).", erro=True)
            return
        composicoes = dict(self.app.regras.composicoes)
        if composicao == self.modelo.composicao:
            composicoes.pop(self.modelo.chave, None)  # igual ao padrão: não guarda
        else:
            composicoes[self.modelo.chave] = composicao
        regras = replace(self.app.regras, composicoes=composicoes)
        self.app.atualizar_ajustes(regras, self.app.empresa)
        self.app.fechar_view()
        self.app.avisar(f"{self.modelo.nome}: alumínio e ferragens salvos.")
