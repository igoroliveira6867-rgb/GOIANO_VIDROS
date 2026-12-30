"""Aba Preços: tabela de custos (vidro, alumínio, ferragens), margem e instalação."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import (
    FILTRO_INTEIRO,
    aviso,
    campo_decimal,
    cartao,
    numero_para_campo,
    texto_ajuda,
)
from motor import TabelaPrecos, ler_numero
from motor.precos import FERRAGENS, PERFIS, chave_nova

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def ler_preco(campo: ft.TextField, obrigatorio: bool = False) -> Decimal | None:
    """Lê um campo de preço. Vazio devolve ``None`` (ou erro, se obrigatório)."""
    texto = (campo.value or "").strip()
    if not texto:
        campo.error = "Obrigatório" if obrigatorio else None
        if obrigatorio:
            raise ValueError
        return None
    try:
        valor = ler_numero(texto)
    except ValueError:
        campo.error = "Valor inválido"
        raise
    if valor < 0:
        campo.error = "Não pode ser negativo"
        raise ValueError
    campo.error = None
    return valor


class TelaPrecos:
    titulo = "Preços"
    mostra = ("precos",)

    def __init__(self, app: AppGoiano) -> None:
        self.app = app

    def acoes(self) -> list[ft.Control]:
        return [ft.IconButton(ft.Icons.SAVE, tooltip="Salvar preços", on_click=self.salvar)]

    # ---- montagem -------------------------------------------------------------
    def reler(self) -> None:
        """Chegaram preços de outro aparelho: mostra, se a pessoa não estiver mexendo nos daqui.

        Se estiver, as mudanças dos dois se juntam ao salvar.
        """
        if self.app.tabela != self.mostrada and self._ler() == self.como_abriu:
            self.app.mostrar_aba(self.app.aba_atual)

    def construir(self) -> ft.Control:
        t = self.mostrada = self.app.tabela
        self.cores = t.cores()
        self.espessuras = t.espessuras()
        self.valores_vidro = {
            (cor, esp): numero_para_campo(preco)
            for cor, precos in t.vidros.items()
            for esp, preco in precos.items()
        }
        self.perfis = list(t.aluminio)
        self.acabamentos = t.acabamentos()
        self.valores_aluminio = {
            (perfil, acab): numero_para_campo(preco)
            for perfil, precos in t.aluminio.items()
            for acab, preco in precos.items()
        }
        self.nomes_perfis = {chave: t.nome_perfil(chave) for chave in self.perfis}
        self.ferragens = list(t.ferragens)
        self.nomes_ferragens = {chave: t.nome_ferragem(chave) for chave in self.ferragens}
        self.valores_ferragem = {
            chave: numero_para_campo(preco) for chave, preco in t.ferragens.items()
        }
        self.campos_vidro: dict[tuple[str, int], ft.TextField] = {}
        self.campos_aluminio: dict[tuple[str, str], ft.TextField] = {}
        self.campos_ferragem: dict[str, ft.TextField] = {}
        self.area_vidros = ft.Column(spacing=14)
        self.area_aluminio = ft.Column(spacing=14)
        self.area_ferragens = ft.Row(wrap=True, spacing=10, run_spacing=14)
        self._montar_vidros()
        self._montar_aluminio()
        self._montar_ferragens()
        self.margem = campo_decimal(
            "Margem sobre os materiais",
            numero_para_campo(t.margem_pct),
            sufixo="%",
            ajuda="Somada ao custo do vidro, alumínio e ferragens.",
        )
        self.mao_m2 = campo_decimal(
            "Instalação por m²", numero_para_campo(t.mao_de_obra_m2), prefixo="R$ "
        )
        self.mao_minima = campo_decimal(
            "Instalação mínima por peça",
            numero_para_campo(t.mao_de_obra_minima),
            prefixo="R$ ",
            ajuda="Vale quando a área for pequena.",
        )
        self.como_abriu = self._ler()

        conteudo: list[ft.Control] = []
        if self.app.dados.precos_sao_de_exemplo():
            conteudo.append(
                aviso(
                    "Estes preços são EXEMPLOS. Coloque quanto vocês pagam em cada material "
                    "e toque em Salvar.",
                    ft.Icons.WARNING_AMBER,
                )
            )
        conteudo += [
            cartao(
                texto_ajuda(
                    "Quanto vocês pagam no m² do vidro temperado. "
                    "Deixe em branco o que não trabalham."
                ),
                self.area_vidros,
                ft.Row(
                    [
                        ft.OutlinedButton("Nova cor", icon=ft.Icons.ADD, on_click=self._nova_cor),
                        ft.OutlinedButton(
                            "Nova espessura", icon=ft.Icons.ADD, on_click=self._nova_espessura
                        ),
                    ],
                    wrap=True,
                ),
                titulo="Vidro temperado (R$ por m²)",
            ),
            cartao(
                texto_ajuda(
                    "Custo por metro de cada perfil, em cada cor de alumínio. Os perfis que "
                    "cada modelo usa ficam em Ajustes > Modelos."
                ),
                self.area_aluminio,
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Novo perfil", icon=ft.Icons.ADD, on_click=self._novo_perfil
                        ),
                        ft.OutlinedButton(
                            "Nova cor de alumínio",
                            icon=ft.Icons.ADD,
                            on_click=self._novo_acabamento,
                        ),
                    ],
                    wrap=True,
                ),
                titulo="Alumínio (R$ por metro)",
            ),
            cartao(
                self.area_ferragens,
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Nova ferragem", icon=ft.Icons.ADD, on_click=self._nova_ferragem
                        )
                    ]
                ),
                titulo="Ferragens (R$ por unidade)",
            ),
            cartao(self.margem, self.mao_m2, self.mao_minima, titulo="Margem e instalação"),
            ft.FilledButton("Salvar preços", icon=ft.Icons.SAVE, on_click=self.salvar),
            ft.Container(height=24),
        ]
        return ft.ListView(conteudo, padding=ft.Padding.all(16), spacing=12, expand=True)

    def _capturar(self) -> None:
        """Guarda o que foi digitado antes de remontar os campos."""
        for chave, campo in self.campos_vidro.items():
            self.valores_vidro[chave] = campo.value or ""
        for chave, campo in self.campos_aluminio.items():
            self.valores_aluminio[chave] = campo.value or ""
        for chave, campo in self.campos_ferragem.items():
            self.valores_ferragem[chave] = campo.value or ""

    def _montar_vidros(self) -> None:
        self.campos_vidro = {}
        linhas: list[ft.Control] = []
        for cor in self.cores:
            campos = []
            for esp in self.espessuras:
                campo = campo_decimal(
                    f"{esp} mm", self.valores_vidro.get((cor, esp), ""), width=100
                )
                self.campos_vidro[(cor, esp)] = campo
                campos.append(campo)
            linhas.append(
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(cor, weight=ft.FontWeight.W_600, expand=True),
                                ft.IconButton(
                                    ft.Icons.DELETE_OUTLINE,
                                    tooltip=f"Remover {cor}",
                                    on_click=self.app.um_toque(
                                        lambda e, c=cor: self._remover_cor(c)
                                    ),
                                ),
                            ]
                        ),
                        ft.Row(campos, wrap=True, spacing=8, run_spacing=8),
                    ],
                    spacing=4,
                )
            )
        self.area_vidros.controls = linhas

    def _montar_aluminio(self) -> None:
        self.campos_aluminio = {}
        linhas: list[ft.Control] = []
        for perfil in self.perfis:
            campos = []
            for acab in self.acabamentos:
                campo = campo_decimal(
                    acab, self.valores_aluminio.get((perfil, acab), ""), width=100
                )
                self.campos_aluminio[(perfil, acab)] = campo
                campos.append(campo)
            titulo: list[ft.Control] = [
                ft.Text(self.nomes_perfis[perfil], weight=ft.FontWeight.W_600, expand=True)
            ]
            if perfil not in PERFIS:
                titulo.append(
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        tooltip=f"Apagar {self.nomes_perfis[perfil]}",
                        on_click=self.app.um_toque(
                            lambda e, chave=perfil: self._remover_perfil(chave)
                        ),
                    )
                )
            linhas.append(
                ft.Column(
                    [ft.Row(titulo), ft.Row(campos, wrap=True, spacing=8, run_spacing=8)],
                    spacing=8,
                )
            )
        self.area_aluminio.controls = linhas

    def _montar_ferragens(self) -> None:
        self.campos_ferragem = {}
        controles: list[ft.Control] = []
        for chave in self.ferragens:
            campo = campo_decimal(
                self.nomes_ferragens[chave],
                self.valores_ferragem.get(chave, ""),
                prefixo="R$ ",
                width=230,
            )
            self.campos_ferragem[chave] = campo
            if chave in FERRAGENS:
                controles.append(campo)
            else:  # criada pela empresa: dá para apagar
                controles.append(
                    ft.Row(
                        [
                            campo,
                            ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                tooltip=f"Apagar {self.nomes_ferragens[chave]}",
                                on_click=self.app.um_toque(
                                    lambda e, c=chave: self._remover_ferragem(c)
                                ),
                            ),
                        ],
                        spacing=0,
                        tight=True,
                    )
                )
        self.area_ferragens.controls = controles

    # ---- adicionar e remover ----------------------------------------------
    def _pedir_texto(
        self, titulo: str, rotulo: str, ao_confirmar: Callable[[str], None], numerico: bool = False
    ) -> None:
        campo = ft.TextField(
            label=rotulo,
            autofocus=True,
            keyboard_type=ft.KeyboardType.NUMBER if numerico else ft.KeyboardType.TEXT,
            input_filter=FILTRO_INTEIRO if numerico else None,
            capitalization=ft.TextCapitalization.WORDS,
        )

        def confirmar(e=None):
            valor = (campo.value or "").strip()
            if not valor:
                campo.error = "Preencha este campo"
                return
            if dialogo.open:  # Enter duas vezes
                ao_confirmar(valor)
                self.app.fechar_dialogo(dialogo)

        campo.on_submit = confirmar
        dialogo = ft.AlertDialog(
            title=titulo,
            content=campo,
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Adicionar", on_click=confirmar),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _nova_cor(self, e=None) -> None:
        def adicionar(cor: str) -> None:
            if cor in self.cores:
                self.app.avisar(f"A cor {cor} já existe.", erro=True)
                return
            self._capturar()
            self.cores.append(cor)
            self._montar_vidros()

        self._pedir_texto("Nova cor de vidro", "Nome (ex.: Jateado)", adicionar)

    def _nova_espessura(self, e=None) -> None:
        def adicionar(texto: str) -> None:
            espessura = int(texto)
            if espessura in self.espessuras or espessura <= 0:
                self.app.avisar(f"A espessura {espessura} mm já existe.", erro=True)
                return
            self._capturar()
            self.espessuras = sorted([*self.espessuras, espessura])
            self._montar_vidros()

        self._pedir_texto("Nova espessura", "Espessura em mm (ex.: 12)", adicionar, numerico=True)

    def _novo_acabamento(self, e=None) -> None:
        def adicionar(acabamento: str) -> None:
            if acabamento in self.acabamentos:
                self.app.avisar(f"A cor {acabamento} já existe.", erro=True)
                return
            self._capturar()
            self.acabamentos.append(acabamento)
            self._montar_aluminio()

        self._pedir_texto("Nova cor de alumínio", "Nome (ex.: Champanhe)", adicionar)

    def _novo_perfil(self, e=None) -> None:
        def adicionar(nome: str) -> None:
            if nome.lower() in (n.lower() for n in self.nomes_perfis.values()):
                self.app.avisar(f"O perfil {nome} já existe.", erro=True)
                return
            self._capturar()
            chave = chave_nova(nome, set(self.perfis) | set(PERFIS))
            self.perfis.append(chave)
            self.nomes_perfis[chave] = nome
            self._montar_aluminio()
            self.app.avisar(f"{nome} criado: coloque o preço e toque em Salvar.")

        self._pedir_texto("Novo perfil de alumínio", "Nome (ex.: Perfil H)", adicionar)

    def _nova_ferragem(self, e=None) -> None:
        def adicionar(nome: str) -> None:
            if nome.lower() in (n.lower() for n in self.nomes_ferragens.values()):
                self.app.avisar(f"A ferragem {nome} já existe.", erro=True)
                return
            self._capturar()
            chave = chave_nova(nome, set(self.ferragens) | set(FERRAGENS))
            self.ferragens.append(chave)
            self.nomes_ferragens[chave] = nome
            self._montar_ferragens()
            self.app.avisar(f"{nome} criada: coloque o preço e toque em Salvar.")

        self._pedir_texto("Nova ferragem", "Nome (ex.: Contra-fecho)", adicionar)

    def _remover_perfil(self, chave: str) -> None:
        self._capturar()
        nome = self.nomes_perfis[chave]
        self.perfis.remove(chave)
        self._montar_aluminio()
        self.app.avisar(
            f"{nome} apagado. Toque em Salvar para confirmar (e tire dos modelos que o usam)."
        )

    def _remover_ferragem(self, chave: str) -> None:
        self._capturar()
        nome = self.nomes_ferragens[chave]
        self.ferragens.remove(chave)
        self._montar_ferragens()
        self.app.avisar(
            f"{nome} apagada. Toque em Salvar para confirmar (e tire dos modelos que a usam)."
        )

    def _remover_cor(self, cor: str) -> None:
        self._capturar()
        self.cores.remove(cor)
        self._montar_vidros()
        self.app.avisar(f"{cor} removida. Toque em Salvar para confirmar.")

    # ---- salvar -----------------------------------------------------------------
    def _ler(self) -> TabelaPrecos | None:
        """A tabela do jeito que está na tela. ``None``: há valores errados (em vermelho)."""
        erros = 0

        def ler(campo: ft.TextField, obrigatorio: bool = False) -> Decimal | None:
            nonlocal erros
            try:
                return ler_preco(campo, obrigatorio)
            except ValueError:
                erros += 1
                return None

        vidros: dict[str, dict[int, Decimal]] = {}
        for (cor, esp), campo in self.campos_vidro.items():
            valor = ler(campo)
            if valor is not None:
                vidros.setdefault(cor, {})[esp] = valor
        aluminio: dict[str, dict[str, Decimal]] = {perfil: {} for perfil in self.perfis}
        for (perfil, acab), campo in self.campos_aluminio.items():
            valor = ler(campo)
            if valor is not None:
                aluminio[perfil][acab] = valor
        ferragens = {
            chave: ler(campo) or Decimal(0) for chave, campo in self.campos_ferragem.items()
        }
        margem = ler(self.margem) or Decimal(0)
        mao_m2 = ler(self.mao_m2) or Decimal(0)
        mao_minima = ler(self.mao_minima) or Decimal(0)

        if erros:
            return None
        return TabelaPrecos(
            vidros=vidros,
            aluminio=aluminio,
            ferragens=ferragens,
            mao_de_obra_m2=mao_m2,
            mao_de_obra_minima=mao_minima,
            margem_pct=margem,
            nomes_perfis={
                chave: self.nomes_perfis[chave] for chave in self.perfis if chave not in PERFIS
            },
            nomes_ferragens={
                chave: self.nomes_ferragens[chave]
                for chave in self.ferragens
                if chave not in FERRAGENS
            },
        )

    def salvar(self, e=None) -> None:
        tabela = self._ler()
        if tabela is None:
            self.app.avisar("Há valores inválidos (marcados em vermelho).", erro=True)
            return
        if not tabela.vidros:
            self.app.avisar("Cadastre o preço de pelo menos um vidro.", erro=True)
            return
        self.app.atualizar_tabela(tabela, antes=self.como_abriu)
        self.app.avisar("Preços salvos.")
        self.app.mostrar_aba(self.app.aba_atual)  # tira o aviso de "preços de exemplo"
