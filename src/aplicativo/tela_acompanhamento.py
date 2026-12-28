"""O link do cliente: publica sozinho o que muda na agenda e cuida dos botões da página.

``Acompanhamento`` é avisado toda vez que um serviço ou os dados da empresa são salvos
(``Armazenamento.ao_mudar_agenda``) e manda para a página o que mudou nos serviços que têm
link. Sem internet, tenta de novo sozinho; se o aplicativo fechar antes, manda quando abrir.

``CartaoDoLink`` fica no serviço e ``CartaoDaPagina`` em Ajustes. A conversa com a página está em
``aplicativo.acompanhamento``, e o que o cliente vê em ``motor.acompanhamento``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import flet as ft

from aplicativo import acompanhamento
from aplicativo.acompanhamento import ErroDaPagina, Ligacao, Link, ler_endereco, nova_chave, resumo
from aplicativo.estilo import COR_ERRO, cartao, linha_de_aviso, texto_ajuda
from motor import link_whatsapp, texto_link_do_cliente
from motor.acompanhamento import ficha_do_cliente, nome_para_o_cliente, novo_codigo
from motor.agenda import Servico

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

JUNTAR_MUDANCAS = 0.3  # segundos: várias mudanças seguidas vão de uma vez
TENTAR_DE_NOVO = (10, 30, 60, 300)  # segundos entre as tentativas; a última se repete


class Acompanhamento:
    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.erro: ErroDaPagina | None = None  # por que o último envio não foi
        self._mudou = asyncio.Event()
        self._enviando = False
        self._um_por_vez = asyncio.Lock()
        app.dados.ao_mudar_agenda = self.mudou

    # ---- o que o cliente está vendo -------------------------------------------------
    def link(self, servico: Servico) -> str:
        return self.app.dados.carregar_ligacao().link(servico.id)

    def em_dia(self, servico: Servico, ligacao: Ligacao) -> bool:
        """O cliente já vê o serviço como ele está na agenda (ou não tem link)."""
        link = ligacao.links.get(servico.id)
        return link is None or link.publicado == resumo(self._ficha(servico))

    def aviso(self, servico: Servico, ligacao: Ligacao) -> str:
        """O que contar no serviço quando a última mudança não chegou ao cliente."""
        if self.erro is None or self.em_dia(servico, ligacao):
            return ""
        return "O cliente ainda não vê a última mudança no link."

    def faltam(self, ligacao: Ligacao) -> int:
        """Quantas páginas ainda não mostram a última mudança."""
        servicos = self.app.dados.listar_servicos()
        return len(ligacao.a_tirar) + sum(not self.em_dia(s, ligacao) for s in servicos)

    def _ficha(self, servico: Servico) -> dict[str, Any]:
        return ficha_do_cliente(servico, self.app.empresa)

    # ---- publicar sozinho -----------------------------------------------------------
    def mudou(self) -> None:
        """A agenda ou a empresa mudou: publica daqui a pouco, sem atrapalhar a tela."""
        if not self.app.dados.carregar_ligacao().endereco:
            return
        self._mudou.set()
        if not self._enviando:
            self._enviando = True
            self.app.page.run_task(self._enviar_ate_acabar)

    async def _enviar_ate_acabar(self) -> None:
        falhas = 0
        try:
            while self._mudou.is_set():
                await asyncio.sleep(JUNTAR_MUDANCAS)
                self._mudou.clear()
                antes = str(self.erro or "")
                await self._enviar()
                if self.erro is None or not self.erro.temporario:
                    falhas = 0
                    if self.erro is not None and str(self.erro) != antes:
                        self.app.avisar(f"Link do cliente: {self.erro}", erro=True)
                    continue
                espera = TENTAR_DE_NOVO[min(falhas, len(TENTAR_DE_NOVO) - 1)]
                falhas += 1
                try:
                    await asyncio.wait_for(self._mudou.wait(), espera)
                except TimeoutError:
                    self._mudou.set()
        finally:
            self._enviando = False

    async def _enviar(self) -> None:
        """Deixa a página igual à agenda. Se não deu, o motivo fica em ``erro``."""
        try:
            async with self._um_por_vez:
                dados = self.app.dados
                for codigo in dados.carregar_ligacao().a_tirar:
                    await self._tirar(codigo)
                servicos = {servico.id: servico for servico in dados.listar_servicos()}
                for id_servico in dados.carregar_ligacao().links:
                    if id_servico in servicos:
                        await self._publicar(servicos[id_servico])
            self.erro = None
        except ErroDaPagina as erro:
            self.erro = erro
        self._mostrar()

    async def _publicar(self, servico: Servico) -> None:
        """Manda a ficha do serviço, se o cliente ainda não vê ela assim."""
        dados = self.app.dados
        ligacao = dados.carregar_ligacao()
        if self.em_dia(servico, ligacao):
            return
        codigo, ficha = ligacao.links[servico.id].codigo, self._ficha(servico)
        self._sem_certeza(codigo)
        await self._pedir(acompanhamento.publicar, ligacao, codigo, ficha)
        ligacao = dados.carregar_ligacao()  # pode ter mudado enquanto a página respondia
        if servico.id in ligacao.links:
            ligacao.links[servico.id].publicado = resumo(ficha)
            dados.salvar_ligacao(ligacao)

    async def _tirar(self, codigo: str) -> None:
        dados = self.app.dados
        self._sem_certeza(codigo)
        await self._pedir(acompanhamento.tirar, dados.carregar_ligacao(), codigo)
        ligacao = dados.carregar_ligacao()
        ligacao.a_tirar = [outro for outro in ligacao.a_tirar if outro != codigo]
        ligacao.links = {c: link for c, link in ligacao.links.items() if link.codigo != codigo}
        dados.salvar_ligacao(ligacao)

    def _sem_certeza(self, codigo: str) -> None:
        """Antes de um pedido: se a resposta se perder, não se sabe o que a página mostra.

        Fica marcado que falta publicar, e na próxima vez a ficha vai de novo.
        """
        ligacao = self.app.dados.carregar_ligacao()
        for link in ligacao.links.values():
            if link.codigo == codigo:
                link.publicado = ""
        self.app.dados.salvar_ligacao(ligacao)

    @staticmethod
    async def _pedir(pedido: Callable[..., None], ligacao: Ligacao, *valores: Any) -> None:
        """Fala com a página sem travar a tela."""
        if ligacao.endereco:  # vazio: acabou de ser desligada
            await asyncio.to_thread(pedido, ligacao.endereco, ligacao.chave, *valores)

    def _mostrar(self) -> None:
        """A tela da frente mostra se a página do cliente está em dia."""
        tela = self.app.tela_da_frente
        if hasattr(tela, "link_mudou"):
            tela.link_mudou()
            self.app.page.update()

    # ---- link de um serviço ---------------------------------------------------------
    async def criar_link(self, id_servico: str) -> str:
        """Põe o serviço no ar e devolve o link (o mesmo, se já tem)."""
        dados = self.app.dados
        async with self._um_por_vez:
            servico, ligacao = dados.obter_servico(id_servico), dados.carregar_ligacao()
            if servico is None or not ligacao.endereco:
                raise ErroDaPagina("Este serviço saiu da agenda, ou a página foi desligada.")
            if servico.id in ligacao.links:
                await self._publicar(servico)
                return ligacao.link(servico.id)
            # Só guarda o link depois que a página recebe: ou funciona, ou fica como estava.
            codigo, ficha = novo_codigo(), self._ficha(servico)
            try:
                await self._pedir(acompanhamento.publicar, ligacao, codigo, ficha)
            except ErroDaPagina as erro:
                if erro.temporario:  # pode ter chegado, e só a resposta se perdeu
                    self._tirar_depois(codigo)
                raise
            ligacao = dados.carregar_ligacao()
            ligacao.links[servico.id] = Link(codigo, resumo(ficha))
            dados.salvar_ligacao(ligacao)
        if dados.obter_servico(id_servico) is None:  # foi excluído enquanto a página respondia
            self.tirar_do_ar(id_servico)
        return dados.carregar_ligacao().link(id_servico)

    def tirar_do_ar(self, id_servico: str) -> None:
        """O link para de funcionar (sem internet, assim que ela voltar)."""
        ligacao = self.app.dados.carregar_ligacao()
        link = ligacao.links.pop(id_servico, None)
        if link is not None:
            self.app.dados.salvar_ligacao(ligacao)
            self._tirar_depois(link.codigo)

    def _tirar_depois(self, codigo: str) -> None:
        ligacao = self.app.dados.carregar_ligacao()
        ligacao.a_tirar.append(codigo)
        self.app.dados.salvar_ligacao(ligacao)
        self.mudou()

    # ---- a página da empresa ----------------------------------------------------------
    async def ligar(self, colado: str) -> None:
        """Liga a página do endereço (ou do código de outro aparelho) que a pessoa colou."""
        dados = self.app.dados
        endereco, chave = ler_endereco(colado)
        ligacao = dados.carregar_ligacao()
        if not chave and not ligacao.chave:
            # Guardada antes de ir: se a resposta se perder, a página já só aceita esta.
            ligacao.chave = nova_chave()
            dados.salvar_ligacao(ligacao)
        chave = chave or ligacao.chave
        async with self._um_por_vez:
            await asyncio.to_thread(acompanhamento.ligar, endereco, chave)
            ligacao = dados.carregar_ligacao()
            ligacao.endereco, ligacao.chave = endereco, chave
            for link in ligacao.links.values():
                link.publicado = ""  # se a página foi refeita, ela está vazia: manda tudo
            dados.salvar_ligacao(ligacao)
        self.erro = None
        self.mudou()

    async def tentar_agora(self) -> None:
        """Não espera a próxima tentativa."""
        ligacao = self.app.dados.carregar_ligacao()
        try:
            if self.erro is not None and self.erro.chave_recusada:
                await self.ligar(ligacao.codigo_para_outro_aparelho)
        except ErroDaPagina as erro:
            self.erro = erro
        else:
            await self._enviar()
        if self.erro is None:
            self.app.avisar("Tudo em dia na página dos clientes.")
        else:
            self.app.avisar(str(self.erro), erro=True)

    async def desligar(self) -> None:
        """Tira todos os links do ar e esquece o endereço (a chave fica, para ligar de novo)."""
        ligacao = self.app.dados.carregar_ligacao()
        async with self._um_por_vez:
            for codigo in [*ligacao.a_tirar, *(link.codigo for link in ligacao.links.values())]:
                await self._tirar(codigo)
        self.esquecer()

    def esquecer(self) -> None:
        self.app.dados.salvar_ligacao(Ligacao(chave=self.app.dados.carregar_ligacao().chave))
        self.erro = None

    # ---- janelinhas ---------------------------------------------------------------------
    def perguntar_endereco(self, e=None) -> None:
        """Botão "Ligar a página" (no serviço e em Ajustes)."""
        campo = ft.TextField(
            label="Endereço da página",
            hint_text="goiano-vidros.sua-conta.workers.dev",
            keyboard_type=ft.KeyboardType.URL,
            error_max_lines=5,
            dense=True,
        )

        async def ligar(e=None) -> None:
            if botao.disabled:
                return
            botao.disabled, botao.content, campo.error = True, "Ligando...", None
            self.app.page.update()
            try:
                await self.ligar(campo.value or "")
            except ErroDaPagina as erro:
                campo.error = str(erro)
                return
            finally:
                botao.disabled, botao.content = False, "Ligar"
                self.app.page.update()
            self._mostrar()
            self.app.fechar_dialogo(dialogo)
            self.app.avisar("Página ligada. O link de cada cliente fica no serviço, na Agenda.")

        botao = ft.FilledButton("Ligar", on_click=ligar)
        dialogo = ft.AlertDialog(
            title=ft.Text("Ligar a página do cliente", size=18),
            content=ft.Column(
                [
                    ft.Text(
                        "Cole o endereço da página da empresa. Em outro aparelho da empresa, "
                        "cole o código que o primeiro mostra."
                    ),
                    campo,
                ],
                tight=True,
                spacing=14,
                width=380,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                botao,
            ],
        )
        self.app.abrir_dialogo(dialogo)


def _linha(icone: ft.Control, texto: str) -> ft.Control:
    return ft.Row([icone, ft.Text(texto, expand=True)], spacing=10)


def _em_dia(texto: str) -> ft.Control:
    return _linha(ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_700), texto)


def _esperando(texto: str) -> ft.Control:
    return _linha(ft.ProgressRing(width=20, height=20, stroke_width=3), texto)


def _coluna() -> ft.Column:
    return ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


class _ComTentarAgora:
    """O que os dois cartões têm em comum: mostrar que a página parou e tentar de novo."""

    app: AppGoiano
    ocupado = False

    def atualizar(self) -> None:
        raise NotImplementedError

    def _parada(self, texto: str) -> list[ft.Control]:
        erro = self.app.acompanhamento.erro
        sozinho = " O aplicativo tenta de novo sozinho." if erro.temporario else ""
        return [
            linha_de_aviso(f"{texto} {erro}{sozinho}"),
            ft.Row([ft.OutlinedButton("Tentar agora", ft.Icons.REFRESH, on_click=self._tentar)]),
        ]

    async def _tentar(self, e=None) -> None:
        await self._ocupar(self.app.acompanhamento.tentar_agora())

    async def _ocupar(self, tarefa) -> Any:
        """Mostra que está trabalhando enquanto espera a página (e ignora o segundo toque)."""
        if self.ocupado:
            tarefa.close()
            return None
        self.ocupado = True
        self.atualizar()
        self.app.page.update()
        try:
            return await tarefa
        except ErroDaPagina as erro:
            self.app.avisar(str(erro), erro=True)
            return None
        finally:
            self.ocupado = False
            self.atualizar()
            self.app.page.update()


class CartaoDoLink(_ComTentarAgora):
    """No serviço: manda o link para o cliente e mostra o que ele está vendo."""

    def __init__(
        self, app: AppGoiano, servico: Callable[[], Servico], salvar: Callable[[], None]
    ) -> None:
        self.app = app
        self._servico = servico
        self._salvar = salvar
        self.corpo = _coluna()
        self.controle = cartao(self.corpo, titulo="Link para o cliente acompanhar")
        # Sempre os mesmos: a situação muda sozinha e não pode levar embora o botão tocado.
        self.mandar = [
            ft.FilledButton("Mandar pelo WhatsApp", ft.Icons.SEND, on_click=self._mandar),
            ft.OutlinedButton("Copiar o link", ft.Icons.CONTENT_COPY, on_click=self._copiar),
        ]
        self.outros = ft.Row(
            [
                ft.TextButton("Ver a página", ft.Icons.OPEN_IN_NEW, on_click=self._ver),
                ft.TextButton(
                    "Tirar do ar",
                    style=ft.ButtonStyle(color=COR_ERRO),
                    on_click=self._confirmar_tirar,
                ),
            ],
            wrap=True,
            spacing=4,
            run_spacing=0,
        )

    def atualizar(self) -> None:
        ligacao = self.app.dados.carregar_ligacao()
        if self.ocupado:
            self.corpo.controls = [_esperando("Falando com a página do cliente...")]
        elif not ligacao.endereco:
            self.corpo.controls = self._sem_pagina()
        elif self._servico().id in ligacao.links:
            self.corpo.controls = self._com_link(ligacao)
        else:
            self.corpo.controls = self._sem_link()

    def _sem_pagina(self) -> list[ft.Control]:
        return [
            texto_ajuda(
                "O cliente pode abrir um link e ver em que fase está o serviço, sempre em dia com "
                "a agenda. Para usar, ligue a página da empresa (uma vez só)."
            ),
            ft.OutlinedButton(
                "Ligar a página",
                icon=ft.Icons.LINK,
                on_click=self.app.acompanhamento.perguntar_endereco,
            ),
        ]

    def _sem_link(self) -> list[ft.Control]:
        return [
            texto_ajuda(
                "O cliente vê a fase, o dia e o que vai ser feito. Quando você muda aqui, a "
                "página dele muda sozinha. Preços, endereço e observações não aparecem."
            ),
            *self.mandar,
        ]

    def _com_link(self, ligacao: Ligacao) -> list[ft.Control]:
        servico = self._servico()
        if self.app.acompanhamento.em_dia(servico, ligacao):
            nome = nome_para_o_cliente(servico, servico.fase)
            situacao = [_em_dia(f"No ar. O cliente vê: “{nome}”.")]
        elif self.app.acompanhamento.erro is None:
            situacao = [_esperando("Atualizando a página do cliente...")]
        else:
            situacao = self._parada("O cliente ainda não vê a última mudança.")
        return [*situacao, *self.mandar, self.outros]

    async def _pegar_link(self) -> str:
        """O link do serviço, já no ar. Vazio se não deu (a pessoa já foi avisada)."""
        self._salvar()
        link = self.app.acompanhamento.link(self._servico())
        if link:
            return link  # já existe: abre na hora, mesmo sem internet
        return await self._ocupar(self.app.acompanhamento.criar_link(self._servico().id)) or ""

    async def _mandar(self, e=None) -> None:
        link = await self._pegar_link()
        if link:
            servico = self._servico()
            texto = texto_link_do_cliente(servico, self.app.empresa, link)
            await self.app.abrir_link(link_whatsapp(servico.cliente.telefone, texto))

    async def _copiar(self, e=None) -> None:
        link = await self._pegar_link()
        if link:
            await self.app.copiar(link, "Link copiado. É só colar na conversa com o cliente.")

    async def _ver(self, e=None) -> None:
        await self.app.abrir_link(self.app.acompanhamento.link(self._servico()))

    def _confirmar_tirar(self, e=None) -> None:
        def tirar(e=None) -> None:
            self.app.acompanhamento.tirar_do_ar(self._servico().id)
            self.atualizar()
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title="Tirar a página do ar?",
            content=ft.Text(
                "O link que o cliente recebeu para de funcionar. Se mandar de novo, o link é outro."
            ),
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Tirar do ar", on_click=tirar, style=ft.ButtonStyle(color=COR_ERRO)),
            ],
        )
        self.app.abrir_dialogo(dialogo)


class CartaoDaPagina(_ComTentarAgora):
    """Em Ajustes: liga a página da empresa e mostra se está tudo publicado."""

    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.corpo = _coluna()
        self.controle = cartao(self.corpo, titulo="Página do cliente")
        self.atualizar()

    def atualizar(self) -> None:
        ligacao = self.app.dados.carregar_ligacao()
        if self.ocupado:
            self.corpo.controls = [_esperando("Falando com a página...")]
        elif ligacao.endereco:
            self.corpo.controls = self._ligada(ligacao)
        else:
            self.corpo.controls = [
                texto_ajuda(
                    "O cliente abre um link e vê em que fase está o serviço. Quando você muda a "
                    "fase na Agenda, a página dele muda sozinha."
                ),
                ft.OutlinedButton(
                    "Ligar a página",
                    icon=ft.Icons.LINK,
                    on_click=self.app.acompanhamento.perguntar_endereco,
                ),
            ]

    def _ligada(self, ligacao: Ligacao) -> list[ft.Control]:
        faltam = self.app.acompanhamento.faltam(ligacao)
        com_link = len(ligacao.links)
        if faltam and self.app.acompanhamento.erro is not None:
            paginas = "1 página" if faltam == 1 else f"{faltam} páginas"
            situacao = self._parada(f"Falta atualizar {paginas}.")
        elif faltam:
            situacao = [_esperando("Atualizando a página dos clientes...")]
        elif com_link:
            links = "1 serviço com link" if com_link == 1 else f"{com_link} serviços com link"
            situacao = [_em_dia(f"Ligada. {links}, tudo em dia.")]
        else:
            situacao = [_em_dia("Ligada. O link de cada cliente fica no serviço, na Agenda.")]
        if not self.app.empresa.numero_whatsapp:
            situacao.append(
                linha_de_aviso(
                    "Preencha o telefone em “Dados da empresa”: é por ele que o cliente fala com "
                    "vocês na página."
                )
            )
        return [
            ft.Text(urlsplit(ligacao.endereco).netloc, weight=ft.FontWeight.BOLD, selectable=True),
            *situacao,
            ft.Row(
                [
                    ft.TextButton(
                        "Ligar outro aparelho",
                        ft.Icons.DEVICES,
                        on_click=lambda e: self._mostrar_codigo(ligacao),
                    ),
                    ft.TextButton(
                        "Desligar",
                        style=ft.ButtonStyle(color=COR_ERRO),
                        on_click=lambda e: self._confirmar_desligar(com_link),
                    ),
                ],
                wrap=True,
                spacing=4,
                run_spacing=0,
            ),
        ]

    def _mostrar_codigo(self, ligacao: Ligacao) -> None:
        codigo = ligacao.codigo_para_outro_aparelho

        async def copiar(e=None) -> None:
            if await self.app.copiar(codigo, "Código copiado. Cole no outro aparelho."):
                self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title=ft.Text("Ligar outro aparelho", size=18),
            content=ft.Column(
                [
                    ft.Text(
                        "No outro aparelho, abra Ajustes, toque em “Ligar a página” e cole este "
                        "código:"
                    ),
                    ft.Text(codigo, selectable=True, size=13, weight=ft.FontWeight.W_600),
                    linha_de_aviso(
                        "Só para aparelhos da empresa: o código deixa mudar as páginas."
                    ),
                ],
                tight=True,
                spacing=12,
                width=380,
            ),
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.FilledButton("Copiar", ft.Icons.CONTENT_COPY, on_click=copiar),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def _confirmar_desligar(self, com_link: int) -> None:
        texto = "O aplicativo para de publicar as mudanças da agenda."
        if com_link:
            texto += " Os links que os clientes já receberam param de funcionar."

        def desligar(e=None) -> None:
            # Se não der, abre outra janelinha: esta tem que sumir antes.
            self.app.fechar_dialogo(dialogo, lambda: self.app.page.run_task(self._desligar))

        dialogo = ft.AlertDialog(
            title="Desligar a página?",
            content=ft.Text(texto),
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton("Desligar", on_click=desligar, style=ft.ButtonStyle(color=COR_ERRO)),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    async def _desligar(self) -> None:
        await self._ocupar(self._tentar_desligar())

    async def _tentar_desligar(self) -> None:
        try:
            await self.app.acompanhamento.desligar()
        except ErroDaPagina as erro:
            self._desligar_assim_mesmo(erro)

    def _desligar_assim_mesmo(self, erro: ErroDaPagina) -> None:
        def voltar(e=None) -> None:
            self.app.acompanhamento.mudou()  # os links que chegaram a sair voltam para o ar
            self.app.fechar_dialogo(dialogo)

        def desligar(e=None) -> None:
            self.app.acompanhamento.esquecer()
            self.atualizar()
            self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title="Desligar assim mesmo?",
            content=ft.Text(
                f"{erro} Se desligar agora, quem tem o link continua vendo a página, mas ela não "
                "muda mais."
            ),
            actions=[
                ft.TextButton("Voltar", on_click=voltar),
                ft.TextButton(
                    "Desligar assim mesmo", on_click=desligar, style=ft.ButtonStyle(color=COR_ERRO)
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)
