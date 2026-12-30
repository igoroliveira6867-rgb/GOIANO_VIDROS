"""Cópias de segurança: quem faz sozinho, o cartão em Ajustes e a escolha do que trazer de volta.

As regras (quando copiar, o que fica guardado e como trazer) estão em
``aplicativo.copias_guardadas``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo.copias_guardadas import (
    EXCLUIR,
    FORA,
    LIGAR,
    LISTAS,
    NAO_E_COPIA,
    TRAZER,
    CopiaAberta,
    CopiaInvalida,
    CopiasGuardadas,
    Diferenca,
    Feita,
    abrir,
    diferencas,
    empacotar,
    trazer,
)
from aplicativo.estilo import (
    POR_VEZ,
    botao_mostrar_mais,
    cartao,
    linha_de_aviso,
    texto_ajuda,
)
from aplicativo.sincronia import Registros
from motor.agenda import FASES
from motor.datas import data_curta, dia_relativo

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

MAIOR_ARQUIVO = 100_000_000  # bytes: maior do que isso não é uma cópia
_NOMES = {
    "orcamentos": "os orçamentos",
    "projetos": "os projetos",
    "agenda": "a agenda",
    "precos": "a tabela de preços",
    "regras": "os ajustes",
    "empresa": "os dados da empresa",
}
_MOTIVOS = {
    EXCLUIR: "antes de excluir",
    LIGAR: "antes de ligar aos outros aparelhos",
    TRAZER: "antes de trazer de volta de outra cópia",
}


class Copiador:
    """Faz as cópias na hora certa e cuida dos botões delas."""

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.guardadas = CopiasGuardadas(app.dados)
        app.dados.antes_de_mudar = self._antes_de_mudar

    # ---- sozinho ------------------------------------------------------------------------
    def _antes_de_mudar(self, vao_sair: dict[str, Registros]) -> None:
        """Não dar para copiar (disco cheio, por exemplo) não pode impedir de salvar."""
        motivo = self.guardadas.motivo(vao_sair)
        if not motivo:
            return
        try:
            gravar = self.guardadas.fazer(motivo)
        except Exception as erro:
            self._nao_deu(erro)
        else:
            self.app.page.run_task(self._gravar, gravar)

    async def _gravar(self, gravar: Callable[[], None]) -> None:
        try:
            await asyncio.to_thread(gravar)
        except Exception as erro:
            self._nao_deu(erro)

    @staticmethod
    def _nao_deu(erro: Exception) -> None:
        logging.getLogger(__name__).error("Ao guardar a cópia de segurança", exc_info=erro)

    async def fazer(self, motivo: str) -> None:
        """Antes de um passo que troca muita coisa. ``OSError``: não deu; melhor não seguir."""
        await asyncio.to_thread(self.guardadas.fazer(motivo))

    def avisar_estragados(self) -> None:
        """Um arquivo de dados não abre mais (o disco falhou): é para isso que as cópias existem.

        Ligado aos outros aparelhos, o que havia nele volta sozinho.
        """
        estragados = self.app.dados.estragados
        quais = [nome for tipo, nome in _NOMES.items() if tipo in estragados]
        estragados.clear()
        if not quais or self.app.sincronia.ligada:
            return
        o_que_houve = f"Não consegui ler {' nem '.join(quais)} neste aparelho."
        if self.guardadas.feitas:
            saida = "As cópias de segurança têm como estava antes: dá para trazer de volta."
            botao, fazer = "Ver as cópias", self.ver
        else:
            saida = (
                "Aqui ainda não há nenhuma cópia de segurança. Se você guardou uma fora daqui, "
                "dá para abrir ela agora ou depois, em Ajustes."
            )
            botao, fazer = "Abrir uma de fora", self.abrir_de_fora
        dialogo = ft.AlertDialog(
            title="Um arquivo se estragou",
            content=ft.Text(f"{o_que_houve} {saida}"),
            actions=[
                ft.TextButton("Agora não", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton(
                    botao,
                    on_click=lambda e: self.app.fechar_dialogo(
                        dialogo, lambda: self.app.page.run_task(fazer)
                    ),
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    # ---- botões ---------------------------------------------------------------------------
    async def ver(self) -> None:
        """As cópias deste aparelho."""
        tela = TelaCopias(self.app, await asyncio.to_thread(self.guardadas.listar))
        self.app.abrir_view(tela.view(), editor=tela)

    async def guardar_fora(self) -> None:
        """Num lugar que a pessoa escolhe: pen drive, Google Drive, Downloads..."""
        foto = self.guardadas.fotografar(FORA)
        if foto.vazia:
            self.app.avisar("Ainda não há nada para guardar.")
            return
        try:
            conteudo = await asyncio.to_thread(empacotar, foto)
            onde = await self.app.servico_arquivos.save_file(
                dialog_title="Guardar a cópia",
                file_name=f"Goiano Vidros {foto.feita.em:%Y-%m-%d}.zip",
                src_bytes=conteudo,
            )
        except Exception as erro:
            self.app.avisar(f"Não consegui guardar a cópia: {erro}", erro=True)
            return
        if onde or self.app.page.web:  # senão, a pessoa desistiu
            self.app.avisar(
                "Cópia guardada. Ela tem os preços de custo e os dados dos clientes: não mande "
                "para ninguém de fora."
            )

    async def abrir_de_fora(self) -> None:
        page = self.app.page
        # No celular, alguns aplicativos dão outro nome para o tipo do .zip, e ele não apareceria.
        qualquer = not page.web and page.platform.is_mobile()
        tipos = {} if qualquer else {"allowed_extensions": ["zip"]}
        try:
            escolhidos = await self.app.servico_arquivos.pick_files(
                dialog_title="Abrir uma cópia",
                file_type=ft.FilePickerFileType.ANY if qualquer else ft.FilePickerFileType.CUSTOM,
                with_data=page.web,
                **tipos,
            )
            if not escolhidos:
                return
            if escolhidos[0].size > MAIOR_ARQUIVO:
                raise CopiaInvalida(NAO_E_COPIA)
            copia = await asyncio.to_thread(_abrir_arquivo, escolhidos[0])
            tela = TelaCopia(self.app, copia)
        except CopiaInvalida as erro:
            self.app.avisar(str(erro), erro=True)
        except Exception as erro:
            self.app.avisar(f"Não consegui abrir o arquivo: {erro}", erro=True)
        else:
            self.app.abrir_view(tela.view(), editor=tela)


def _abrir_arquivo(escolhido: ft.FilePickerFile) -> CopiaAberta:
    return abrir(escolhido.bytes or Path(escolhido.path or "").read_bytes())


class CartaoDasCopias:
    """Em Ajustes."""

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.so_aqui = linha_de_aviso(
            "Se este aparelho quebrar ou o aplicativo for desinstalado, estas cópias se perdem "
            "junto. Ligue outro aparelho ou guarde uma fora daqui (Google Drive, pen drive)."
        )

        def ao_tocar(fazer: Callable[[], Any]) -> Callable[[Any], None]:
            return app.um_toque(lambda e: app.page.run_task(fazer))

        self.controle = cartao(
            texto_ajuda(
                "O aplicativo guarda sozinho, neste aparelho, como estava tudo. Se alguém "
                "excluir ou mudar por engano, dá para trazer de volta por 30 dias."
            ),
            self.so_aqui,
            ft.Row(
                [
                    ft.OutlinedButton(
                        "Ver as cópias", ft.Icons.HISTORY, on_click=ao_tocar(app.copiador.ver)
                    ),
                    ft.OutlinedButton(
                        "Guardar fora daqui",
                        ft.Icons.SAVE_ALT,
                        on_click=ao_tocar(app.copiador.guardar_fora),
                    ),
                    ft.TextButton(
                        "Abrir uma de fora",
                        ft.Icons.FOLDER_OPEN,
                        on_click=ao_tocar(app.copiador.abrir_de_fora),
                    ),
                ],
                wrap=True,
                spacing=8,
                run_spacing=8,
            ),
            titulo="Cópias de segurança",
        )
        self.atualizar()

    def atualizar(self) -> None:
        self.so_aqui.visible = not self.app.sincronia.ligada


# ---------------------------------------------------------------------------
# As cópias deste aparelho
# ---------------------------------------------------------------------------


class TelaCopias:
    def __init__(self, app: AppGoiano, copias: list[tuple[Feita, dict[str, int]]]) -> None:
        self.app = app
        self.copias = copias
        self.abrindo = ft.ProgressBar(visible=False)

    def view(self) -> ft.View:
        hoje = date.today()
        cartoes = [
            ft.Card(
                ft.ListTile(
                    title=ft.Text(quando(feita.em, hoje).capitalize(), weight=ft.FontWeight.W_600),
                    subtitle=ft.Text(
                        " · ".join(filter(None, [contar(quantos), _MOTIVOS.get(feita.motivo)]))
                    ),
                    trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT),
                    on_click=self.app.um_toque(
                        lambda e, feita=feita: self.app.page.run_task(self._abrir, feita)
                    ),
                )
            )
            for feita, quantos in self.copias
        ]
        vazia = texto_ajuda("Ainda não há nenhuma. A primeira é feita antes da próxima mudança.")
        return _view(
            "/copias",
            "Cópias de segurança",
            [
                ft.Text("Toque numa delas para ver o que está diferente de agora."),
                self.abrindo,
                *(cartoes or [vazia]),
            ],
        )

    async def _abrir(self, feita: Feita) -> None:
        if self.abrindo.visible:
            return
        self.abrindo.visible = True
        self.app.page.update()
        try:
            copia = await asyncio.to_thread(self.app.copiador.guardadas.abrir, feita)
            tela = TelaCopia(self.app, copia)
        except CopiaInvalida as erro:
            self.app.avisar(str(erro), erro=True)
            return
        finally:
            self.abrindo.visible = False
            self.app.page.update()
        if self.app.tela_da_frente is self:  # a pessoa pode ter voltado enquanto abria
            self.app.abrir_view(tela.view(), editor=tela)


# ---------------------------------------------------------------------------
# Uma cópia: o que trazer de volta
# ---------------------------------------------------------------------------


class TelaCopia:
    """O que está diferente entre a cópia e agora. A pessoa marca o que volta."""

    def __init__(self, app: AppGoiano, copia: CopiaAberta) -> None:
        self.app = app
        self.copia = copia
        self.trazendo = False
        self.quantos = POR_VEZ
        self.diferencas = diferencas(app.dados, copia)
        self.marcados: set[tuple[str, str]] = set()
        if not any(app.dados.registros(tipo) for tipo in LISTAS):  # é um aparelho novo
            self.marcados = {d.qual for d in self.diferencas if d.agora is None}
        self.conteudo = ft.Column(spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.botao = ft.FloatingActionButton(icon=ft.Icons.RESTORE, on_click=self._trazer)

    def view(self) -> ft.View:
        self._mostrar()
        titulo = titulo_da_copia(self.copia.em, date.today())
        return _view("/copia", titulo, [self.conteudo, ft.Container(height=80)], self.botao)

    def reler(self) -> None:
        """Chegou alguma coisa de outro aparelho: pode não faltar mais."""
        self.diferencas = diferencas(self.app.dados, self.copia)
        self.marcados &= {diferenca.qual for diferenca in self.diferencas}
        self._mostrar()

    def _mostrar(self) -> None:
        faltam = [diferenca for diferenca in self.diferencas if diferenca.agora is None]
        mudaram = [diferenca for diferenca in self.diferencas if diferenca.agora is not None]
        if not self.diferencas:
            self.conteudo.controls = [ft.Text("Está tudo igual a agora: não falta nada.")]
        else:
            explicacao = "Marque o que deve voltar a ser como era nesta cópia. O resto não muda."
            if self.app.sincronia.ligada:
                explicacao += " O que voltar muda também nos outros aparelhos."
            self.conteudo.controls = [ft.Text(explicacao)]
            if faltam:
                self.conteudo.controls.append(self._parte("Não estão aqui", faltam))
            if mudaram:
                ajuda = texto_ajuda("No que voltar, se perde o que foi mudado depois da cópia.")
                self.conteudo.controls.append(self._parte("Estão diferentes agora", mudaram, ajuda))
        self._mostrar_botao()

    def _parte(self, titulo: str, lista: list[Diferenca], *ajuda: ft.Control) -> ft.Control:
        quais = {diferenca.qual for diferenca in lista}

        def marcar_todos(e=None) -> None:
            if quais <= self.marcados:
                self.marcados -= quais
            else:
                self.marcados |= quais
            self._mostrar()

        def mostrar_mais() -> None:
            self.quantos += POR_VEZ
            self._mostrar()

        linhas = [self._linha(diferenca) for diferenca in lista[: self.quantos]]
        if len(lista) > 1:
            texto = "Desmarcar todos" if quais <= self.marcados else f"Marcar todos ({len(lista)})"
            linhas.insert(0, ft.Row([ft.TextButton(texto, on_click=marcar_todos)]))
        if len(lista) > self.quantos:
            linhas.append(botao_mostrar_mais(mostrar_mais))
        return cartao(*ajuda, ft.Column(linhas, spacing=0), titulo=titulo)

    def _linha(self, diferenca: Diferenca) -> ft.Control:
        titulo, detalhe = descrever(diferenca)
        caixa = ft.Checkbox(value=diferenca.qual in self.marcados)

        def virar(e=None) -> None:
            self.marcados ^= {diferenca.qual}
            caixa.value = diferenca.qual in self.marcados
            self._mostrar_botao()

        caixa.on_change = virar
        return ft.ListTile(
            leading=caixa,
            title=ft.Text(titulo),
            subtitle=ft.Text(detalhe) if detalhe else None,
            content_padding=0,
            on_click=virar,
        )

    def _mostrar_botao(self) -> None:
        self.botao.visible = bool(self.marcados)
        self.botao.content = f"Trazer de volta ({len(self.marcados)})"

    async def _trazer(self, e=None) -> None:
        if self.trazendo or not self.marcados:
            return
        self.trazendo = True  # até o fim: a tela fecha, e um segundo toque ainda pode chegar
        try:
            await self.app.copiador.fazer(TRAZER)
            # Daqui até o fim nada espera: ninguém muda os dados no meio.
            escolhidos = [d.qual for d in self.diferencas if d.qual in self.marcados]
            chegada = trazer(self.app.dados, self.copia, escolhidos)
        except OSError as erro:
            self.trazendo = False
            self.app.avisar(f"Não consegui trazer de volta: {erro}", erro=True)
            return
        self.app.voltar_para_a_aba()
        self.app.dados_mudaram(chegada)
        aviso = (
            "Voltou 1 coisa, como estava"
            if len(escolhidos) == 1
            else f"Voltaram {len(escolhidos)} coisas, como estavam"
        )
        aviso += f" em {self.copia.em:%d/%m às %H:%M}."
        if chegada.renumerados:
            aviso += (
                " O orçamento de número repetido ganhou outro, e a busca acha pelos dois."
                if len(chegada.renumerados) == 1
                else " Os orçamentos de número repetido ganharam outro, e a busca acha pelos dois."
            )
        self.app.avisar(aviso)


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------


def _view(
    rota: str,
    titulo: str,
    controles: list[ft.Control],
    botao: ft.FloatingActionButton | None = None,
) -> ft.View:
    coluna = ft.Column(
        controles,
        spacing=12,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        col={"xs": 12, "md": 10, "lg": 8, "xl": 6},  # no computador não estica a tela inteira
    )
    linha = ft.ResponsiveRow([coluna], alignment=ft.MainAxisAlignment.CENTER)
    return ft.View(
        route=rota,
        appbar=ft.AppBar(title=ft.Text(titulo)),
        padding=0,
        controls=[
            ft.SafeArea(ft.ListView([linha], padding=ft.Padding.all(16), expand=True), expand=True)
        ],
        floating_action_button=botao,
    )


def quando(em: datetime, hoje: date) -> str:
    """ "hoje às 14:05", "ter, 29/12 às 08:10"."""
    dia = dia_relativo(em.date(), hoje) or data_curta(em.date(), hoje)
    return f"{dia} às {em:%H:%M}"


def titulo_da_copia(em: datetime, hoje: date) -> str:
    """ "Cópia de 29/12, 08:10": curto, para caber no celular estreito."""
    dia = f"{em:%d/%m}" if em.year == hoje.year else f"{em:%d/%m/%y}"
    return f"Cópia de {dia}, {em:%H:%M}"


def contar(quantos: dict[str, int]) -> str:
    """ "152 orçamentos, 1 projeto, 40 serviços"."""
    nomes = {
        "orcamentos": ("orçamento", "orçamentos"),
        "projetos": ("projeto", "projetos"),
        "agenda": ("serviço", "serviços"),
    }
    return ", ".join(
        f"{quantos.get(tipo, 0)} {um if quantos.get(tipo) == 1 else varios}"
        for tipo, (um, varios) in nomes.items()
    )


def descrever(diferenca: Diferenca) -> tuple[str, str]:
    """O nome do registro e uma linha pequena, para a pessoa saber qual é."""
    era, agora = diferenca.era, diferenca.agora
    if diferenca.tipo == "orcamentos":
        nome = era["cliente"]["nome"] or "Cliente sem nome"
        itens = "1 item" if len(era["itens"]) == 1 else f"{len(era['itens'])} itens"
        titulo = f"Orçamento nº {era['numero']} · {nome}"
        detalhe = f"{date.fromisoformat(era['data']):%d/%m/%Y} · {itens}"
    elif diferenca.tipo == "projetos":
        titulo, detalhe = f"Projeto “{era['nome']}”", era["cliente"]
    elif diferenca.tipo == "agenda":
        titulo = f"Serviço de {era['cliente']['nome'] or 'um cliente'}"
        detalhe = FASES[era["fase"]].nome
    else:
        titulo = {
            "precos": "Tabela de preços",
            "regras": "Ajustes: medidas, pagamento e modelos",
            "empresa": "Dados da empresa",
        }[diferenca.tipo]
        detalhe = ""
    if agora and agora.get("alterado_em"):
        mudou = datetime.fromisoformat(agora["alterado_em"])
        detalhe = f"Mudou em {mudou:%d/%m/%Y às %H:%M}"
    return titulo, detalhe
