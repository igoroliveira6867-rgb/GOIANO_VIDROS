"""O link do cliente: publica sozinho o que muda na agenda e cuida dos botões da página.

``Acompanhamento`` é avisado toda vez que um serviço ou os dados da empresa são salvos
(``Armazenamento.ao_mudar_agenda``) e manda para a página o que mudou nos serviços que têm link.
Quem escolhe a hora é ``aplicativo.tela_sincronia``: sem internet, tenta de novo sozinho; se o
aplicativo fechar antes, manda quando abrir.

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
from aplicativo.acompanhamento import (
    DE_OUTRO_APARELHO,
    NAO_ESTA_EM_DIA,
    ErroDaPagina,
    Ligacao,
    Link,
    resumo,
)
from aplicativo.estilo import COR_ERRO, linha_de_aviso, texto_ajuda
from aplicativo.tela_sincronia import CartaoDaInternet, linha_em_dia, linha_esperando
from motor import Empresa, link_whatsapp, texto_link_do_cliente
from motor.acompanhamento import ficha_do_cliente, nome_para_o_cliente, novo_codigo
from motor.agenda import Servico

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano


class Acompanhamento:
    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.erro: ErroDaPagina | None = None  # por que o último envio não foi
        self.conferir = True  # pode haver alguma página de cliente atrasada
        self.enviadas = 0  # quantas mudaram desde que o aplicativo abriu
        # Id do serviço → (o registro, a empresa, o resumo da ficha que saiu deles).
        self._resumos: dict[str, tuple[Any, Empresa, str]] = {}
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
        return len(ligacao.a_tirar) + len(self._atrasados(ligacao))

    def _atrasados(self, ligacao: Ligacao) -> list[str]:
        """Os serviços com link em que o cliente não vê o que está na agenda."""
        servicos = self.app.dados.registros("agenda")
        return [
            chave
            for chave, link in ligacao.links.items()
            if chave in servicos and link.publicado != self._resumo(chave, servicos[chave])
        ]

    def _ficha(self, servico: Servico) -> dict[str, Any]:
        return ficha_do_cliente(servico, self.app.empresa)

    def _resumo(self, id_servico: str, registro: dict[str, Any]) -> str:
        """O da ficha do serviço. Só monta de novo a que mudou: podem ser milhares."""
        empresa = self.app.empresa
        guardado = self._resumos.get(id_servico)
        if guardado is None or guardado[0] is not registro or guardado[1] is not empresa:
            guardado = (registro, empresa, resumo(self._ficha(Servico.de_dict(registro))))
            self._resumos[id_servico] = guardado
        return guardado[2]

    # ---- publicar sozinho -----------------------------------------------------------
    def mudou(self) -> None:
        """A agenda, a empresa ou um link mudou: publica daqui a pouco, sem atrapalhar a tela."""
        self.conferir = True
        self.app.sincronia.chamar()

    async def enviar(self) -> None:
        """Deixa as páginas dos clientes iguais à agenda.

        Quem chama é a ``Sincronia``, com este aparelho em dia. Se mudar mais alguma coisa no meio,
        para: os dados vão primeiro, e o que faltou das páginas vai logo depois.
        """
        if not self.conferir:
            return
        self.conferir = False
        terminou = False
        dados = self.app.dados
        try:
            for codigo in dados.carregar_ligacao().a_tirar:
                await self._tirar(codigo)
            self._confiar_no_outro_aparelho()
            for id_servico in self._atrasados(dados.carregar_ligacao()):
                if self.app.sincronia.chamada:
                    return
                await self._publicar(id_servico)
            terminou = True
        finally:
            self.conferir = self.conferir or not terminou

    def _confiar_no_outro_aparelho(self) -> None:
        """Dos links que chegaram prontos, publica de novo só os de serviço em andamento.

        O aparelho que fez o link já publicou. Mandar outra vez é uma garantia, se ele parou no
        meio; nos serviços antigos, que são muitos, não vale a pena.
        """
        dados = self.app.dados
        ligacao, servicos = dados.carregar_ligacao(), dados.registros("agenda")
        antigos = [
            chave
            for chave, link in ligacao.links.items()
            if link.publicado == DE_OUTRO_APARELHO
            and chave in servicos
            and Servico.de_dict(servicos[chave]).encerrado
        ]
        for chave in antigos:
            ligacao.links[chave].publicado = self._resumo(chave, servicos[chave])
        if antigos:
            dados.salvar_ligacao(ligacao)

    async def _publicar(self, id_servico: str) -> None:
        """Manda a ficha do serviço, se o cliente ainda não vê ela assim."""
        dados = self.app.dados
        servico, ligacao = dados.obter_servico(id_servico), dados.carregar_ligacao()
        if servico is None or self.em_dia(servico, ligacao):
            return
        codigo, ficha = ligacao.links[id_servico].codigo, self._ficha(servico)
        self._sem_certeza(codigo)
        await self._pedir(acompanhamento.publicar, ligacao, codigo, ficha, self._ponto(ligacao))
        ligacao = dados.carregar_ligacao()  # pode ter mudado enquanto a página respondia
        if id_servico in ligacao.links:
            ligacao.links[id_servico].publicado = resumo(ficha)
            dados.salvar_ligacao(ligacao)
        self.enviadas += 1

    async def _tirar(self, codigo: str) -> None:
        dados = self.app.dados
        self._sem_certeza(codigo)
        await self._pedir(acompanhamento.tirar, dados.carregar_ligacao(), codigo)
        ligacao = dados.carregar_ligacao()
        ligacao.a_tirar = [outro for outro in ligacao.a_tirar if outro != codigo]
        ligacao.links = {c: link for c, link in ligacao.links.items() if link.codigo != codigo}
        dados.salvar_ligacao(ligacao)
        self.enviadas += 1

    def _ponto(self, ligacao: Ligacao) -> str:
        """De que ponto dos dados da empresa a ficha saiu (se este aparelho recebe os dados)."""
        dados = self.app.dados
        return f"{dados.origem}:{dados.desde}" if ligacao.copia else ""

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

    # ---- link de um serviço ---------------------------------------------------------
    async def criar_link(self, id_servico: str) -> str:
        """Põe o serviço no ar e devolve o link (o mesmo, se já tem)."""
        dados, sincronia = self.app.dados, self.app.sincronia
        async with sincronia.um_por_vez:
            for tentativa in range(5):
                await sincronia.sincronizar()  # outro aparelho pode ter criado o link agora
                try:
                    link = await self._criar_link(id_servico)
                    break
                except ErroDaPagina as erro:
                    if erro.codigo != NAO_ESTA_EM_DIA or tentativa == 4:
                        raise
        if dados.obter_servico(id_servico) is None:  # foi excluído enquanto a página respondia
            self.tirar_do_ar(id_servico)
            return ""
        return link

    async def _criar_link(self, id_servico: str) -> str:
        dados = self.app.dados
        servico, ligacao = dados.obter_servico(id_servico), dados.carregar_ligacao()
        if servico is None or not ligacao.endereco:
            raise ErroDaPagina("Este serviço saiu da agenda, ou a página foi desligada.")
        if servico.id in ligacao.links:
            await self._publicar(servico.id)
            return ligacao.link(servico.id)
        # Só guarda o link depois que a página recebe: ou funciona, ou fica como estava.
        codigo, ficha = novo_codigo(), self._ficha(servico)
        try:
            ponto = self._ponto(ligacao)
            await self._pedir(acompanhamento.publicar, ligacao, codigo, ficha, ponto)
        except ErroDaPagina as erro:
            if erro.temporario and erro.codigo != NAO_ESTA_EM_DIA:
                self._tirar_depois(codigo)  # pode ter chegado, e só a resposta se perdeu
            raise
        ligacao = dados.carregar_ligacao()
        ligacao.links[servico.id] = Link(codigo, resumo(ficha))
        dados.salvar_ligacao(ligacao)
        return ligacao.link(servico.id)

    def tirar_do_ar(self, id_servico: str) -> None:
        """O link para de funcionar (sem internet, assim que ela voltar)."""
        self.app.dados.tirar_link(id_servico)
        self.mudou()

    def _tirar_depois(self, codigo: str) -> None:
        ligacao = self.app.dados.carregar_ligacao()
        ligacao.a_tirar.append(codigo)
        self.app.dados.salvar_ligacao(ligacao)
        self.mudou()

    async def desligar(self) -> None:
        """Tira todos os links do ar e esquece o endereço (a chave fica, para ligar de novo).

        Só para quem usa a página sem mandar os dados: com eles, quem cuida é a ``Sincronia``.
        """
        sincronia = self.app.sincronia
        async with sincronia.um_por_vez:
            ligacao = self.app.dados.carregar_ligacao()
            for codigo in [*ligacao.a_tirar, *ligacao.codigos.values()]:
                await self._tirar(codigo)
        sincronia.esquecer()


class CartaoDoLink(CartaoDaInternet):
    """No serviço: manda o link para o cliente e mostra o que ele está vendo."""

    def __init__(
        self, app: AppGoiano, servico: Callable[[], Servico], salvar: Callable[[], None]
    ) -> None:
        super().__init__(app, "Link para o cliente acompanhar")
        self._servico = servico
        self._salvar = salvar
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
            self.corpo.controls = [linha_esperando("Falando com a página do cliente...")]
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
                on_click=self.app.sincronia.perguntar_endereco,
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
            situacao = [linha_em_dia(f"No ar. O cliente vê: “{nome}”.")]
        elif (erro := self.app.acompanhamento.erro) is None:
            situacao = [linha_esperando("Atualizando a página do cliente...")]
        else:
            situacao = self.parou("O cliente ainda não vê a última mudança.", erro)
        return [*situacao, *self.mandar, self.outros]

    async def _pegar_link(self) -> str:
        """O link do serviço, já no ar. Vazio se não deu (a pessoa já foi avisada)."""
        self._salvar()
        link = self.app.acompanhamento.link(self._servico())
        if link:
            return link  # já existe: abre na hora, mesmo sem internet
        return await self.ocupar(self.app.acompanhamento.criar_link(self._servico().id)) or ""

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


class CartaoDaPagina(CartaoDaInternet):
    """Em Ajustes: liga a página da empresa e mostra se está tudo publicado."""

    def __init__(self, app: AppGoiano) -> None:
        super().__init__(app, "Página do cliente")
        self.atualizar()

    def atualizar(self) -> None:
        ligacao = self.app.dados.carregar_ligacao()
        if self.ocupado:
            self.corpo.controls = [linha_esperando("Falando com a página...")]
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
                    on_click=self.app.sincronia.perguntar_endereco,
                ),
            ]

    def _ligada(self, ligacao: Ligacao) -> list[ft.Control]:
        faltam, erro = self.app.acompanhamento.faltam(ligacao), self.app.acompanhamento.erro
        com_link = len(ligacao.links)
        if faltam and erro is not None:
            paginas = "1 página" if faltam == 1 else f"{faltam} páginas"
            situacao = self.parou(f"Falta atualizar {paginas}.", erro)
        elif faltam:
            situacao = [linha_esperando("Atualizando a página dos clientes...")]
        elif com_link:
            links = "1 serviço com link" if com_link == 1 else f"{com_link} serviços com link"
            situacao = [linha_em_dia(f"Ligada. {links}, tudo em dia.")]
        else:
            situacao = [linha_em_dia("Ligada. O link de cada cliente fica no serviço, na Agenda.")]
        if not self.app.empresa.numero_whatsapp:
            situacao.append(
                linha_de_aviso(
                    "Preencha o telefone em “Dados da empresa”: é por ele que o cliente fala com "
                    "vocês na página."
                )
            )
        if not ligacao.copia:  # senão, quem desliga é o cartão dos aparelhos
            situacao.append(
                ft.Row(
                    [
                        ft.TextButton(
                            "Desligar",
                            style=ft.ButtonStyle(color=COR_ERRO),
                            on_click=lambda e: self._confirmar_desligar(com_link),
                        )
                    ]
                )
            )
        return [
            ft.Text(urlsplit(ligacao.endereco).netloc, weight=ft.FontWeight.BOLD, selectable=True),
            *situacao,
        ]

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
        await self.ocupar(self._tentar_desligar())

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
            self.app.sincronia.esquecer()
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
