"""Aba Ajustes: aparelhos, cópias, página do cliente, empresa, cobrança, manutenção e modelos."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import campo_decimal, campo_inteiro, cartao, numero_para_campo, texto_ajuda
from aplicativo.tela_acompanhamento import CartaoDaPagina
from aplicativo.tela_copias import CartaoDasCopias
from aplicativo.tela_modelos import EditorComposicao, resumo_composicao
from aplicativo.tela_sincronia import CartaoDosAparelhos
from aplicativo.versao import VERSAO
from motor import CATALOGO, Empresa, Regras, ler_numero

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


def _ler_inteiro(campo: ft.TextField, minimo: int = 0) -> int | None:
    texto = (campo.value or "").strip()
    if not texto.isdigit() or int(texto) < minimo:
        campo.error = f"Use um número inteiro a partir de {minimo}"
        return None
    campo.error = None
    return int(texto)


def _ler_decimal(campo: ft.TextField) -> Decimal | None:
    texto = (campo.value or "").strip() or "0"
    try:
        valor = ler_numero(texto)
    except ValueError:
        campo.error = "Valor inválido"
        return None
    if valor < 0:
        campo.error = "Não pode ser negativo"
        return None
    campo.error = None
    return valor


class TelaAjustes:
    titulo = "Ajustes"
    mostra = ("precos", "regras", "empresa", "agenda", "links")

    def __init__(self, app: AppGoiano) -> None:
        self.app = app

    def acoes(self) -> list[ft.Control]:
        return [ft.IconButton(ft.Icons.SAVE, tooltip="Salvar ajustes", on_click=self.salvar)]

    def _o_que_vale(self) -> tuple[Regras, Empresa]:
        """Os ajustes salvos, sem o alumínio e as ferragens dos modelos (são de outra tela)."""
        return replace(self.app.regras, composicoes={}), self.app.empresa

    def reler(self) -> None:
        """Pega o que mudou fora desta tela: num modelo, ou em outro aparelho.

        Se a pessoa estiver mexendo nos campos, as mudanças dos dois se juntam ao salvar.
        """
        for chave, resumo in self.resumos.items():
            resumo.value = resumo_composicao(self.app.regras.composicao_do_modelo(chave), self.app)
        self.link_mudou()
        if self._o_que_vale() != self.mostrados and self._ler() == self.como_abriu:
            self.app.mostrar_aba(self.app.aba_atual)

    def construir(self) -> ft.Control:
        empresa, regras = self.app.empresa, self.app.regras
        self.mostrados = self._o_que_vale()

        def texto(rotulo: str, valor: str, **kwargs) -> ft.TextField:
            return ft.TextField(label=rotulo, value=valor, dense=True, **kwargs)

        self.campos_empresa = {
            "nome": texto("Nome da empresa", empresa.nome),
            "telefone": texto("Telefone", empresa.telefone, keyboard_type=ft.KeyboardType.PHONE),
            "whatsapp": texto(
                "WhatsApp (se for outro número)",
                empresa.whatsapp,
                keyboard_type=ft.KeyboardType.PHONE,
            ),
            "endereco": texto("Endereço", empresa.endereco),
            "cidade": texto("Cidade", empresa.cidade),
            "instagram": texto("Instagram", empresa.instagram, hint_text="@goianovidros"),
        }
        self.arredondamento = campo_inteiro(
            "Arredondar as medidas para cima, de",
            str(regras.arredondamento_mm),
            sufixo="mm",
            ajuda="50 mm = de 5 em 5 cm, como a temperadora cobra. 0 = não arredondar.",
        )
        self.area_minima = campo_decimal(
            "Área mínima cobrada por peça", numero_para_campo(regras.area_minima_m2), sufixo="m²"
        )
        self.desconto_avista = campo_decimal(
            "Desconto à vista", numero_para_campo(regras.desconto_avista_pct), sufixo="%"
        )
        self.parcelas = campo_inteiro(
            "Parcelas sem juros no cartão", str(regras.parcelas_sem_juros), sufixo="x"
        )
        self.validade = campo_inteiro(
            "Validade do orçamento", str(regras.validade_dias), sufixo="dias"
        )

        self.meses_manutencao = campo_inteiro(
            "Lembrar a manutenção a cada",
            str(regras.meses_manutencao),
            sufixo="meses",
            ajuda="Conta da instalação ou da última manutenção. A norma do box pede 12 meses. "
            "0 = não lembrar.",
        )

        self.campos_modelos: dict[tuple[str, str], ft.TextField] = {}
        self.resumos: dict[str, ft.Text] = {}
        blocos: list[ft.Control] = []
        for modelo in CATALOGO.values():
            ajustes = regras.ajustes_do_modelo(modelo.chave)
            campos: list[ft.Control] = []
            for parametro in modelo.parametros:
                campo = campo_inteiro(
                    parametro.rotulo,
                    str(ajustes.get(parametro.chave, parametro.padrao)),
                    sufixo="mm",
                    ajuda=f"Padrão: {parametro.padrao} mm",
                )
                self.campos_modelos[(modelo.chave, parametro.chave)] = campo
                campos.append(campo)
            self.resumos[modelo.chave] = texto_ajuda(
                resumo_composicao(regras.composicao_do_modelo(modelo.chave), self.app)
            )
            campos.append(
                ft.Column(
                    [
                        self.resumos[modelo.chave],
                        ft.Row(
                            [
                                ft.OutlinedButton(
                                    "Alumínio e ferragens",
                                    icon=ft.Icons.VIEW_IN_AR,
                                    on_click=lambda e, m=modelo: self._editar_composicao(m),
                                ),
                            ]
                        ),
                    ],
                    spacing=6,
                )
            )
            blocos.append(
                ft.ExpansionTile(
                    title=modelo.nome,
                    controls=[
                        ft.Container(
                            ft.Column(campos, spacing=14),
                            padding=ft.Padding.only(left=8, right=8, top=10, bottom=12),
                        )
                    ],
                )
            )

        self.como_abriu = self._ler()
        self.aparelhos = CartaoDosAparelhos(self.app)
        self.pagina_do_cliente = CartaoDaPagina(self.app)
        self.copias = CartaoDasCopias(self.app)
        conteudo: list[ft.Control] = [
            self.app.atualizador.cartao(),
            self.aparelhos.controle,
            self.copias.controle,
            self.pagina_do_cliente.controle,
            cartao(*self.campos_empresa.values(), titulo="Dados da empresa"),
            cartao(
                self.arredondamento,
                self.area_minima,
                self.desconto_avista,
                self.parcelas,
                self.validade,
                titulo="Cobrança e pagamento",
            ),
            cartao(self.meses_manutencao, titulo="Manutenção das instalações"),
            cartao(
                texto_ajuda(
                    "Folgas e transpasses usados para calcular as medidas de corte, e o "
                    "alumínio e as ferragens que cada modelo leva. Os valores iniciais são "
                    "uma referência: confira com o kit e o fornecedor de vocês."
                ),
                *blocos,
                ft.TextButton(
                    "Voltar todas as medidas ao padrão",
                    icon=ft.Icons.RESTART_ALT,
                    on_click=self._restaurar_padroes,
                ),
                titulo="Modelos",
            ),
            cartao(
                texto_ajuda(f"Goiano Vidros – versão {VERSAO}"),
                texto_ajuda(f"Dados salvos em: {self.app.dados.pasta}", selectable=True),
                titulo="Sobre",
            ),
            ft.FilledButton("Salvar ajustes", icon=ft.Icons.SAVE, on_click=self.salvar),
            ft.Container(height=24),
        ]
        return ft.ListView(conteudo, padding=ft.Padding.all(16), spacing=12, expand=True)

    def link_mudou(self) -> None:
        """Acabou de falar com a página da empresa (ou não conseguiu)."""
        self.aparelhos.atualizar()
        self.copias.atualizar()
        self.pagina_do_cliente.atualizar()

    def _editar_composicao(self, modelo) -> None:
        editor = EditorComposicao(self.app, modelo)
        self.app.abrir_view(editor.view(), editor=editor)

    def _restaurar_padroes(self, e=None) -> None:
        for (chave_modelo, chave_parametro), campo in self.campos_modelos.items():
            parametro = next(
                p for p in CATALOGO[chave_modelo].parametros if p.chave == chave_parametro
            )
            campo.value = str(parametro.padrao)
            campo.error = None
        self.app.avisar("Medidas voltaram ao padrão. Toque em Salvar para confirmar.")

    def _ler(self) -> tuple[Regras, Empresa] | None:
        """Os ajustes do jeito que estão na tela. ``None``: há valores errados (em vermelho)."""
        arredondamento = _ler_inteiro(self.arredondamento)
        area_minima = _ler_decimal(self.area_minima)
        desconto_avista = _ler_decimal(self.desconto_avista)
        parcelas = _ler_inteiro(self.parcelas, minimo=1)
        validade = _ler_inteiro(self.validade, minimo=1)
        meses_manutencao = _ler_inteiro(self.meses_manutencao)
        ajustes: dict[str, dict[str, int]] = {}
        erros = False
        for (chave_modelo, chave_parametro), campo in self.campos_modelos.items():
            valor = _ler_inteiro(campo)
            if valor is None:
                erros = True
                continue
            parametro = next(
                p for p in CATALOGO[chave_modelo].parametros if p.chave == chave_parametro
            )
            if valor != parametro.padrao:  # guarda só o que mudou
                ajustes.setdefault(chave_modelo, {})[chave_parametro] = valor

        valores = (
            arredondamento,
            area_minima,
            desconto_avista,
            parcelas,
            validade,
            meses_manutencao,
        )
        if erros or any(valor is None for valor in valores):
            return None
        empresa = Empresa(
            **{chave: (campo.value or "").strip() for chave, campo in self.campos_empresa.items()}
        )
        if not empresa.nome:
            empresa.nome = "Goiano Vidros"
        regras = Regras(
            arredondamento_mm=arredondamento,
            area_minima_m2=area_minima,
            desconto_avista_pct=desconto_avista,
            parcelas_sem_juros=parcelas,
            validade_dias=validade,
            meses_manutencao=meses_manutencao,
            ajustes_modelos=ajustes,
        )
        return regras, empresa

    def salvar(self, e=None) -> None:
        lidos = self._ler()
        if lidos is None:
            self.app.avisar("Há valores inválidos (marcados em vermelho).", erro=True)
            return
        if lidos[0].desconto_avista_pct > 100:
            self.desconto_avista.error = "Máximo 100%"
            self.app.avisar("O desconto à vista não pode passar de 100%.", erro=True)
            return
        self.app.atualizar_ajustes(*lidos, antes=self.como_abriu)
        self.como_abriu = self.mostrados = lidos
        self.reler()  # pode ter juntado com o que chegou de outro aparelho
        self.app.avisar("Ajustes salvos.")
