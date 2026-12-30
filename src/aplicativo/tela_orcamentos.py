"""Aba Orçamentos: lista, edição, envio pelo WhatsApp e aprovação (que leva para a agenda)."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from datetime import date
from itertools import islice
from typing import TYPE_CHECKING

import flet as ft

from aplicativo.estilo import (
    COR_ERRO,
    COR_PRINCIPAL,
    POR_VEZ,
    SE_FOR_ENGANO,
    botao_mostrar_mais,
    campo_decimal,
    cartao,
    linha_valor,
    mostrar_o_que_mudou,
    numero_para_campo,
    texto_ajuda,
)
from aplicativo.formulario_item import FormularioItem
from aplicativo.sincronia import juntar_digitado, nome_do_registro
from aplicativo.tela_agenda import cor_da_fase, linha_do_servico, mudar_fase
from motor import (
    SITUACOES,
    ErroDeCalculo,
    ItemOrcamento,
    Orcamento,
    ResultadoOrcamento,
    agenda,
    calcular_item,
    calcular_orcamento,
    formatar_percentual,
    formatar_reais,
    ler_numero,
    link_whatsapp,
    texto_balanco,
    texto_orcamento_cliente,
    texto_pedido_temperadora,
)
from motor.agenda import FASES, Servico
from motor.dinheiro import ZERO

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

CORES_DAS_SITUACOES = {
    "Aprovado": ft.Colors.GREEN_700,
    "Recusado": ft.Colors.RED_700,
    "Concluído": ft.Colors.BLUE_GREY_700,
}


def situacao_colorida(orcamento: Orcamento, servicos: list[Servico]) -> list[ft.TextSpan]:
    """A situação do orçamento e, se ele está na agenda, a fase do serviço."""
    negrito = ft.FontWeight.W_600
    trechos = [
        ft.TextSpan(
            orcamento.situacao,
            style=ft.TextStyle(
                color=CORES_DAS_SITUACOES.get(orcamento.situacao, ft.Colors.AMBER_900),
                weight=negrito,
            ),
        )
    ]
    servico = agenda.principal_do_orcamento(servicos, orcamento.numero)
    if servico is not None and not servico.encerrado:
        trechos += [
            ft.TextSpan(" · "),
            ft.TextSpan(
                FASES[servico.fase].nome,
                style=ft.TextStyle(color=cor_da_fase(servico.fase), weight=negrito),
            ),
        ]
    return trechos


def numero_do_orcamento(orcamento: Orcamento) -> str:
    """O número e, se ele precisou mudar, o que está no papel do cliente."""
    antigo = f" (era nº {orcamento.numero_antigo})" if orcamento.numero_antigo else ""
    return f"{orcamento.numero}{antigo}"


class TelaOrcamentos:
    titulo = "Orçamentos"
    mostra = ("orcamentos", "agenda", "precos", "regras")

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.busca = ft.TextField(
            hint_text="Buscar por cliente ou número",
            prefix_icon=ft.Icons.SEARCH,
            on_change=lambda e: self._mostrar(POR_VEZ),
            dense=True,
        )
        self.lista = ft.Column(spacing=8)
        self.quantos = POR_VEZ

    def botao_flutuante(self) -> ft.FloatingActionButton:
        return ft.FloatingActionButton(
            icon=ft.Icons.ADD,
            content="Novo",
            tooltip="Novo orçamento",
            on_click=lambda e: self.app.abrir_orcamento(Orcamento()),
        )

    def construir(self) -> ft.Control:
        self._mostrar(POR_VEZ)
        return ft.ListView(
            [self.busca, self.lista, ft.Container(height=80)],
            padding=ft.Padding.all(16),
            spacing=12,
            expand=True,
        )

    def _total(self, orcamento: Orcamento) -> str:
        try:
            resultado = calcular_orcamento(orcamento, self.app.tabela, self.app.regras)
        except ValueError:
            return "—"
        return formatar_reais(resultado.total)

    def _mostrar(self, quantos: int) -> None:
        self.quantos = quantos
        self.reler()

    def reler(self) -> None:
        achados = self.app.dados.procurar_orcamentos(self.busca.value or "")
        orcamentos = list(islice(achados, self.quantos))
        if not orcamentos:
            mensagem = (
                "Nenhum orçamento encontrado."
                if self.busca.value
                else "Nenhum orçamento ainda.\nToque em “Novo” para criar o primeiro."
            )
            self.lista.controls = [
                ft.Container(
                    ft.Column(
                        [
                            ft.Icon(ft.Icons.RECEIPT_LONG, size=48, color=ft.Colors.OUTLINE),
                            ft.Text(mensagem, text_align=ft.TextAlign.CENTER),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    padding=ft.Padding.all(32),
                    alignment=ft.Alignment.CENTER,
                )
            ]
            return
        servicos = self.app.dados.listar_servicos()
        self.lista.controls = [self._cartao(o, servicos) for o in orcamentos]
        if next(achados, None):
            mais = botao_mostrar_mais(lambda: self._mostrar(self.quantos + POR_VEZ))
            self.lista.controls.append(mais)

    def _cartao(self, orcamento: Orcamento, servicos: list[Servico]) -> ft.Control:
        quantidade = len(orcamento.itens)
        return ft.Card(
            content=ft.ListTile(
                title=ft.Text(
                    f"Nº {numero_do_orcamento(orcamento)} · "
                    f"{orcamento.cliente.nome or 'Cliente sem nome'}",
                    weight=ft.FontWeight.W_600,
                ),
                subtitle=ft.Text(
                    spans=[
                        ft.TextSpan(
                            f"{orcamento.data:%d/%m/%Y} · {quantidade} "
                            f"{'item' if quantidade == 1 else 'itens'} · "
                        ),
                        *situacao_colorida(orcamento, servicos),
                    ]
                ),
                trailing=ft.Text(self._total(orcamento), weight=ft.FontWeight.BOLD),
                on_click=lambda e, o=orcamento: self.app.abrir_orcamento(o),
            )
        )


class EditorItem:
    """Tela para adicionar ou editar um item dentro de um orçamento."""

    def __init__(
        self,
        app: AppGoiano,
        item: ItemOrcamento | None,
        ao_salvar: Callable[[ItemOrcamento], None],
    ) -> None:
        self.app = app
        self.ao_salvar = ao_salvar
        self.form = FormularioItem(app, item)
        self.titulo = "Editar item" if item else "Novo item"

    def view(self) -> ft.View:
        return ft.View(
            route="/item",
            appbar=ft.AppBar(title=ft.Text(self.titulo)),
            padding=0,
            controls=[
                ft.SafeArea(
                    ft.ListView(
                        [
                            self.form.controle,
                            self.form.painel.controle,
                            ft.FilledButton(
                                "Salvar item", icon=ft.Icons.CHECK, on_click=self._salvar
                            ),
                            ft.Container(height=24),
                        ],
                        padding=ft.Padding.all(16),
                        spacing=12,
                        expand=True,
                    ),
                    expand=True,
                )
            ],
        )

    def _salvar(self, e=None) -> None:
        if self.form.resultado is None:
            self.app.avisar("Corrija as medidas antes de salvar.", erro=True)
            return
        self.ao_salvar(self.form.resultado.item)
        self.app.fechar_view()

    def reler(self) -> bool:
        """Os preços podem ter mudado em outro aparelho."""
        self.form.atualizar_opcoes()
        return True


class EditorOrcamento:
    def __init__(self, app: AppGoiano, orcamento: Orcamento) -> None:
        self.app = app
        self.orc = orcamento
        self.salvo = deepcopy(orcamento)  # como ele está no arquivo
        self.resultado: ResultadoOrcamento | None = None
        self.excluido = False

        self.nome = ft.TextField(
            label="Nome do cliente",
            capitalization=ft.TextCapitalization.WORDS,
            on_change=self._mudou,
            on_blur=self.guardar,
            dense=True,
        )
        self.telefone = ft.TextField(
            label="Telefone / WhatsApp",
            keyboard_type=ft.KeyboardType.PHONE,
            on_change=self._mudou,
            on_blur=self.guardar,
            dense=True,
        )
        self.endereco = ft.TextField(
            label="Endereço da obra",
            on_change=self._mudou,
            on_blur=self.guardar,
            dense=True,
        )
        self.lista_itens = ft.Column(spacing=8)
        self.desconto = campo_decimal(
            "Desconto",
            sufixo="%",
            on_change=self._mudou,
            on_blur=self.guardar,
            expand=True,
        )
        self.deslocamento = campo_decimal(
            "Deslocamento",
            prefixo="R$ ",
            on_change=self._mudou,
            on_blur=self.guardar,
            expand=True,
        )
        self.observacoes = ft.TextField(
            label="Observações para o cliente",
            multiline=True,
            min_lines=2,
            on_change=self._mudou,
            on_blur=self.guardar,
            dense=True,
        )
        self.campos = (
            (self.nome, lambda o: o.cliente.nome),
            (self.telefone, lambda o: o.cliente.telefone),
            (self.endereco, lambda o: o.cliente.endereco),
            (self.observacoes, lambda o: o.observacoes),
            (self.desconto, lambda o: numero_para_campo(o.desconto_pct) if o.desconto_pct else ""),
            (
                self.deslocamento,
                lambda o: numero_para_campo(o.deslocamento) if o.deslocamento else "",
            ),
        )
        self.situacoes = {
            situacao: ft.Chip(situacao, on_select=lambda e, s=situacao: self._escolher_situacao(s))
            for situacao in SITUACOES
        }
        self.agenda = ft.Column(
            spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH, tight=True
        )
        self.totais = ft.Column(spacing=6)
        self.balanco = ft.Column(spacing=6, visible=False)
        self.botao_balanco = ft.TextButton(
            "Ver balanço (uso interno)", icon=ft.Icons.INSIGHTS, on_click=self._alternar_balanco
        )
        self.titulo = ft.Text()
        mostrar_o_que_mudou(self.campos, None, orcamento)
        self._atualizar()

    def _atualizar(self) -> None:
        """Desenha de novo tudo o que não é campo de digitar."""
        self.titulo.value = self._titulo()
        self._atualizar_itens()
        self._atualizar_totais()
        self._atualizar_aprovacao()

    def _titulo(self) -> str:
        if not self.orc.numero:
            return "Novo orçamento"
        return f"Orçamento nº {numero_do_orcamento(self.orc)}"

    # ---- tela -------------------------------------------------------------
    def view(self) -> ft.View:
        envio = ft.Column(
            [
                ft.FilledButton(
                    "Enviar ao cliente pelo WhatsApp",
                    icon=ft.Icons.SEND,
                    on_click=self._enviar_whatsapp,
                ),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Compartilhar",
                            icon=ft.Icons.SHARE,
                            on_click=self._compartilhar,
                            expand=True,
                        ),
                        ft.OutlinedButton(
                            "Pedido de vidro",
                            icon=ft.Icons.FACTORY,
                            on_click=self._pedido_temperadora,
                            expand=True,
                        ),
                    ],
                    spacing=8,
                ),
            ],
            spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        conteudo = [
            cartao(self.nome, self.telefone, self.endereco, titulo="Cliente"),
            cartao(
                self.lista_itens,
                ft.OutlinedButton("Adicionar item", icon=ft.Icons.ADD, on_click=self._novo_item),
                titulo="Itens",
            ),
            cartao(
                ft.Row([self.desconto, self.deslocamento], spacing=10),
                self.observacoes,
                titulo="Condições",
            ),
            cartao(self.totais, self.botao_balanco, self.balanco, titulo="Totais"),
            envio,
            cartao(
                ft.Row(list(self.situacoes.values()), wrap=True, spacing=8, run_spacing=8),
                self.agenda,
                titulo="O cliente aprovou?",
            ),
            ft.Container(height=24),
        ]
        return ft.View(
            route=f"/orcamento/{self.orc.numero}",
            appbar=ft.AppBar(
                title=self.titulo,
                actions=[
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        tooltip="Excluir orçamento",
                        on_click=self._confirmar_exclusao,
                    )
                ],
            ),
            padding=0,
            controls=[
                ft.SafeArea(
                    ft.ListView(conteudo, padding=ft.Padding.all(16), spacing=12, expand=True),
                    expand=True,
                )
            ],
        )

    # ---- itens --------------------------------------------------------------
    def _atualizar_itens(self) -> None:
        if not self.orc.itens:
            self.lista_itens.controls = [texto_ajuda("Nenhum item. Toque em “Adicionar item”.")]
            return
        controles: list[ft.Control] = []
        for indice, item in enumerate(self.orc.itens):
            try:
                resultado = calcular_item(item, self.app.tabela, self.app.regras)
                valor = formatar_reais(resultado.total)
                descricao = resultado.descricao_medidas
                titulo = resultado.nome
                cor_valor = None
            except ValueError as erro:
                titulo = item.projeto.nome if item.projeto else item.modelo
                valor, descricao, cor_valor = "—", str(erro), COR_ERRO
            detalhes = [f"vidro {item.cor.lower()} {item.espessura} mm"]
            if item.projeto is not None:
                forma = "barras inteiras" if item.projeto.aluminio == "barra" else "kit"
                detalhes.append(f"alumínio {item.acabamento.lower()} em {forma}")
                detalhes.append("do projeto")
            if item.quantidade > 1:
                detalhes.insert(0, f"{item.quantidade} un.")
            if item.ambiente:
                detalhes.insert(0, item.ambiente)
            controles.append(
                ft.Container(
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Text(
                                        f"{indice + 1}) {titulo}",
                                        weight=ft.FontWeight.W_600,
                                        expand=True,
                                    ),
                                    ft.Text(valor, weight=ft.FontWeight.BOLD, color=cor_valor),
                                ]
                            ),
                            texto_ajuda(descricao),
                            texto_ajuda(" · ".join(detalhes)),
                            ft.Row(
                                [
                                    ft.TextButton(
                                        "Editar",
                                        on_click=lambda e, i=indice: self._editar_item(i),
                                    ),
                                    ft.TextButton(
                                        "Duplicar",
                                        on_click=lambda e, i=indice: self._duplicar_item(i),
                                    ),
                                    ft.TextButton(
                                        "Remover",
                                        on_click=self.app.um_toque(
                                            lambda e, i=indice: self._remover_item(i)
                                        ),
                                    ),
                                ],
                                wrap=True,
                                spacing=0,
                            ),
                        ],
                        spacing=2,
                    ),
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    border_radius=ft.BorderRadius.all(10),
                    padding=ft.Padding.only(left=12, right=12, top=10, bottom=4),
                )
            )
        self.lista_itens.controls = controles

    def _novo_item(self, e=None) -> None:
        editor = EditorItem(self.app, None, self._por_item)
        self.app.abrir_view(editor.view(), editor=editor)

    def _editar_item(self, indice: int) -> None:
        item = self.orc.itens[indice]
        if item.projeto is not None:
            self._editar_item_do_projeto(item)
            return
        editor = EditorItem(
            self.app, item, lambda novo: self._por_item(replace(novo, id=item.id), antes=item)
        )
        self.app.abrir_view(editor.view(), editor=editor)

    def _por_item(self, item: ItemOrcamento, antes: ItemOrcamento | None = None) -> None:
        """Põe o item no lugar dele. Um novo, ou o que tiraram enquanto isso, vai para o fim.

        ``antes``: como ele estava ao abrir. Se mudou outra coisa nele em outro aparelho, ficam as
        duas mudanças.
        """
        itens = self.orc.itens
        posicao = next((i for i, outro in enumerate(itens) if outro.id == item.id), None)
        if posicao is None:
            itens.append(item)
        else:
            itens[posicao] = juntar_digitado(antes, item, itens[posicao])
        self._depois_de_mudar_itens()

    def _editar_item_do_projeto(self, item: ItemOrcamento) -> None:
        """Item que veio da aba Projetos: muda o nome, a quantidade e a instalação.

        As medidas e os materiais ficam como no projeto (para mudar, mude o projeto
        e gere o orçamento de novo).
        """
        materiais = item.projeto
        ambiente = ft.TextField(label="Ambiente (ex.: Sala)", value=item.ambiente, dense=True)
        quantidade = ft.TextField(
            label="Quantidade",
            value=str(item.quantidade),
            keyboard_type=ft.KeyboardType.NUMBER,
            input_filter=ft.NumbersOnlyInputFilter(),
            dense=True,
            width=140,
        )
        instalacao = ft.Switch(label="Com instalação", value=item.com_instalacao)
        linhas: list[ft.Control] = [ft.Text("Vidros", weight=ft.FontWeight.W_600)]
        for peca in materiais.pecas:
            linhas.append(
                texto_ajuda(
                    f"{peca.quantidade}× {peca.nome}: {peca.largura_mm} × {peca.altura_mm} mm"
                )
            )
        if materiais.perfis:
            linhas.append(ft.Text("Alumínio", weight=ft.FontWeight.W_600))
            for trecho in materiais.perfis:
                linhas.append(
                    texto_ajuda(
                        f"{trecho.quantidade}× {trecho.descricao}: {trecho.comprimento_mm} mm"
                    )
                )
        if materiais.ferragens:
            linhas.append(ft.Text("Ferragens", weight=ft.FontWeight.W_600))
            for uso in materiais.ferragens:
                nome = self.app.tabela.nome_ferragem(uso.ferragem)
                linhas.append(texto_ajuda(f"{uso.quantidade}× {nome}"))

        def salvar(e=None) -> None:
            try:
                numero = int(quantidade.value or "0")
            except ValueError:
                numero = 0
            if numero < 1:
                self.app.avisar("A quantidade precisa ser pelo menos 1.", erro=True)
                return
            self._por_item(
                replace(
                    item,
                    ambiente=(ambiente.value or "").strip(),
                    quantidade=numero,
                    com_instalacao=bool(instalacao.value),
                )
            )
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title=ft.Text(materiais.nome, size=16),
            content=ft.Column(
                [
                    texto_ajuda(
                        "Item do projeto: as medidas e os materiais são os do projeto. "
                        "Para mudar, mude o projeto e gere o orçamento de novo."
                    ),
                    ambiente,
                    quantidade,
                    instalacao,
                    ft.Divider(height=8),
                    *linhas,
                ],
                tight=True,
                spacing=6,
                width=460,
                scroll=ft.ScrollMode.AUTO,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.FilledButton("Salvar", on_click=salvar),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _duplicar_item(self, indice: int) -> None:
        original = self.orc.itens[indice]
        self.orc.itens.insert(indice + 1, original.copiar())
        self._depois_de_mudar_itens()

    def _remover_item(self, indice: int) -> None:
        del self.orc.itens[indice]
        self._depois_de_mudar_itens()
        self.app.avisar("Item removido.")

    def _depois_de_mudar_itens(self) -> None:
        self._atualizar_itens()
        self._atualizar_totais()
        self.guardar()
        self.app.page.update()

    # ---- campos e totais -----------------------------------------------------
    def _ler_valor(self, campo: ft.TextField):
        texto = (campo.value or "").strip()
        if not texto:
            campo.error = None
            return ZERO
        try:
            valor = ler_numero(texto)
        except ValueError:
            campo.error = "Número inválido"
            return None
        campo.error = None
        return valor

    def _ler_campos(self) -> None:
        self.orc.cliente.nome = (self.nome.value or "").strip()
        self.orc.cliente.telefone = (self.telefone.value or "").strip()
        self.orc.cliente.endereco = (self.endereco.value or "").strip()
        self.orc.observacoes = self.observacoes.value or ""
        desconto = self._ler_valor(self.desconto)
        if desconto is not None:
            self.orc.desconto_pct = desconto
        deslocamento = self._ler_valor(self.deslocamento)
        if deslocamento is not None:
            self.orc.deslocamento = deslocamento

    def _atualizar_totais(self) -> None:
        try:
            r = calcular_orcamento(self.orc, self.app.tabela, self.app.regras)
        except ErroDeCalculo as erro:
            self.resultado = None
            self.totais.controls = [ft.Text(str(erro), color=COR_ERRO)]
            self.balanco.controls = []
            return
        self.resultado = r
        linhas: list[ft.Control] = []
        if r.desconto or r.deslocamento:
            linhas.append(linha_valor("Subtotal", formatar_reais(r.subtotal)))
        if r.desconto:
            linhas.append(
                linha_valor(
                    f"Desconto ({formatar_percentual(self.orc.desconto_pct)})",
                    f"-{formatar_reais(r.desconto)}",
                )
            )
        if r.deslocamento:
            linhas.append(linha_valor("Deslocamento", formatar_reais(r.deslocamento)))
        linhas.append(
            linha_valor("Total", formatar_reais(r.total), destaque=True, cor=COR_PRINCIPAL)
        )
        if r.desconto_avista_pct:
            linhas.append(
                linha_valor(
                    f"À vista ({formatar_percentual(r.desconto_avista_pct)} de desconto)",
                    formatar_reais(r.total_avista),
                )
            )
        if r.parcelas > 1:
            linhas.append(
                linha_valor(f"Ou {r.parcelas}x sem juros de", formatar_reais(r.valor_parcela))
            )
        self.totais.controls = linhas
        self.balanco.controls = [
            ft.Divider(),
            linha_valor("Custo dos materiais", formatar_reais(r.custo_materiais)),
            linha_valor(
                f"Margem ({formatar_percentual(self.app.tabela.margem_pct)})",
                formatar_reais(r.margem),
            ),
            linha_valor("Instalação", formatar_reais(r.mao_de_obra)),
            linha_valor(
                "Lucro bruto estimado",
                f"{formatar_reais(r.lucro_bruto)} ({formatar_percentual(r.lucro_bruto_pct)})",
                destaque=True,
            ),
            texto_ajuda("Inclui a instalação. Antes de impostos, comissões e despesas fixas."),
            ft.TextButton(
                "Compartilhar balanço", icon=ft.Icons.SHARE, on_click=self._compartilhar_balanco
            ),
        ]

    def _mudou(self, e=None) -> None:
        self._ler_campos()
        self._atualizar_totais()

    def _alternar_balanco(self, e=None) -> None:
        self.balanco.visible = not self.balanco.visible
        self.botao_balanco.content = (
            "Esconder balanço" if self.balanco.visible else "Ver balanço (uso interno)"
        )

    # ---- aprovação e agenda ---------------------------------------------------
    def _servicos(self) -> list[Servico]:
        return agenda.do_orcamento(self.app.dados.listar_servicos(), self.orc.numero)

    def _atualizar_aprovacao(self) -> None:
        """A situação escolhida e, embaixo, o que este orçamento tem na agenda."""
        for situacao, opcao in self.situacoes.items():
            opcao.selected = situacao == self.orc.situacao
        servicos = self._servicos()
        controles: list[ft.Control] = [
            linha_do_servico(s, date.today(), lambda s=s: self.app.abrir_servico(s))
            for s in servicos
        ]
        if self.orc.situacao == "Aprovado":
            if servicos:
                controles.append(
                    ft.TextButton(
                        "Marcar outro serviço (medição, manutenção...)",
                        icon=ft.Icons.ADD,
                        on_click=self._marcar_outro,
                    )
                )
            else:
                controles += [
                    texto_ajuda("Aprovado, mas ainda não está na agenda."),
                    ft.FilledButton(
                        "Marcar na agenda", icon=ft.Icons.EVENT, on_click=self._marcar_na_agenda
                    ),
                ]
        elif self.orc.situacao == SITUACOES[0] and not servicos:
            controles.append(texto_ajuda("Quando aprovar, o serviço vai para a agenda."))
        self.agenda.controls = controles

    def _escolher_situacao(self, situacao: str) -> None:
        mudou = situacao != self.orc.situacao
        self.orc.situacao = situacao
        self._mudou()
        self.guardar()
        self._atualizar_aprovacao()
        if not mudou or not self.orc.numero:
            return
        abertos = [s for s in self._servicos() if not s.encerrado]
        if situacao == "Aprovado" and not self._servicos():
            self._perguntar(
                "Marcar na agenda?",
                "O serviço entra na agenda com o cliente, o endereço e os itens deste "
                "orçamento, na fase “Pedir o vidro”. O dia pode ser escolhido depois.",
                "Marcar na agenda",
                self._marcar_na_agenda,
            )
        elif situacao == "Recusado" and abertos:
            self._perguntar(
                "Cancelar também na agenda?",
                "Este orçamento tem serviço marcado na agenda.",
                "Cancelar o serviço",
                lambda: self._encerrar(abertos, "cancelado"),
            )
        elif situacao == "Concluído" and abertos:
            self._perguntar(
                "Concluir também na agenda?",
                "Este orçamento tem serviço em andamento na agenda.",
                "Concluir o serviço",
                lambda: self._encerrar(abertos, "concluido"),
            )

    def _perguntar(
        self, titulo: str, texto: str, sim: str, ao_confirmar: Callable[[], None]
    ) -> None:
        dialogo = ft.AlertDialog(
            title=titulo,
            content=ft.Text(texto),
            actions=[
                ft.TextButton("Agora não", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.FilledButton(
                    sim, on_click=lambda e: self.app.fechar_dialogo(dialogo, ao_confirmar)
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _encerrar(self, servicos: list[Servico], fase: str) -> None:
        for servico in servicos:
            mudar_fase(self.app, servico, fase)
        self._atualizar_aprovacao()

    def _marcar_na_agenda(self, e=None) -> None:
        """Aprovou: cria o serviço com os dados do orçamento e abre para escolher o dia."""
        self.guardar()
        if not self.orc.numero:
            self.app.avisar("Preencha o cliente ou os itens antes de marcar.", erro=True)
            return
        if self._servicos():
            return  # toque duplo no botão
        servico = agenda.servico_do_orcamento(self.orc)
        self.app.dados.salvar_servico(servico)
        self.app.abrir_servico(servico)
        self.app.avisar("O serviço está na agenda. Escolha o dia.")

    def _marcar_outro(self, e=None) -> None:
        self.guardar()
        servico = agenda.servico_do_orcamento(self.orc)
        servico.tipo, servico.descricao = "medicao", ""
        servico.comecar_em(agenda.CRONOGRAMA[0])
        self.app.abrir_servico(servico, novo=True)

    @property
    def o_que_e(self) -> str:
        return nome_do_registro("orcamentos", self.orc.para_dict())

    def reler(self) -> bool:
        """Pega o que mudou fora desta tela: na agenda, em cima dela, ou em outro aparelho.

        O que está digitado e ainda não foi salvo continua nos campos. Devolve se o orçamento
        ainda existe.
        """
        if not self.orc.numero:
            return True  # ainda não foi salvo
        agora = self.app.dados.orcamento_de_id(self.orc.id)
        if agora is None:
            self.excluido = True
            return False
        mostrar_o_que_mudou(self.campos, self.salvo, agora)
        self.salvo, self.orc = deepcopy(agora), agora
        self._ler_campos()
        self._atualizar()
        return True

    # ---- salvar, excluir e enviar ------------------------------------------
    def tem_conteudo(self) -> bool:
        return bool(self.orc.itens or self.orc.cliente.nome or self.orc.cliente.telefone)

    def guardar(self, e=None) -> None:
        self._ler_campos()
        if self.excluido or not self.tem_conteudo():
            return
        self.app.dados.salvar_orcamento(self.orc)
        self.titulo.value = self._titulo()
        if self.orc.cliente != self.salvo.cliente:
            for servico in self._servicos():
                if agenda.acompanhar_cliente(servico, self.salvo.cliente, self.orc.cliente):
                    self.app.dados.salvar_servico(servico)
        self.salvo = deepcopy(self.orc)

    def ao_fechar(self) -> None:
        self.guardar()

    def _confirmar_exclusao(self, e=None) -> None:
        def excluir() -> None:
            self.excluido = True
            if self.orc.numero:
                self.app.dados.excluir_orcamento(self.orc.numero)
            self.app.fechar_view()
            self.app.avisar("Orçamento excluído.")

        texto = SE_FOR_ENGANO
        if self._servicos():
            texto = f"O serviço marcado na agenda continua lá. {texto}"
        dialogo = ft.AlertDialog(
            title="Excluir orçamento?",
            content=ft.Text(texto),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton(
                    "Excluir",
                    on_click=lambda e: self.app.fechar_dialogo(dialogo, excluir),
                    style=ft.ButtonStyle(color=COR_ERRO),
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _pronto_para_enviar(self) -> bool:
        self._ler_campos()
        self._atualizar_totais()
        if self.resultado is None or not self.orc.itens:
            self.app.avisar("Adicione itens válidos antes de enviar.", erro=True)
            return False
        self.guardar()
        return True

    def _texto_cliente(self) -> str:
        assert self.resultado is not None
        return texto_orcamento_cliente(self.orc, self.resultado, self.app.empresa, self.app.regras)

    async def _enviar_whatsapp(self, e=None) -> None:
        if not self._pronto_para_enviar():
            return
        await self.app.abrir_link(link_whatsapp(self.orc.cliente.telefone, self._texto_cliente()))

    async def _compartilhar(self, e=None) -> None:
        if self._pronto_para_enviar():
            await self.app.compartilhar(self._texto_cliente())

    async def _pedido_temperadora(self, e=None) -> None:
        if not self._pronto_para_enviar():
            return
        assert self.resultado is not None
        await self.app.compartilhar(
            texto_pedido_temperadora(self.orc, self.resultado, self.app.empresa)
        )

    async def _compartilhar_balanco(self, e=None) -> None:
        if self._pronto_para_enviar():
            assert self.resultado is not None
            await self.app.compartilhar(texto_balanco(self.orc, self.resultado, self.app.tabela))
