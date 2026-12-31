"""Os mesmos dados em todos os aparelhos, sozinho: a hora de falar com a página e o que avisar.

``Sincronia`` é quem conversa com a página da empresa, sempre nesta ordem: primeiro os dados
(``aplicativo.sincronia``), depois os links dos clientes (``aplicativo.tela_acompanhamento``), que
só são publicados por um aparelho em dia. A conversa acontece:

* logo depois de cada coisa salva;
* de tempos em tempos, com o aplicativo na tela, para receber o que mudou nos outros aparelhos;
* quando ele volta para a tela e, se faltou internet, quando ela volta.

``CartaoDosAparelhos`` fica em Ajustes. Quem mexe nos dados espera a sua vez em ``um_por_vez``; um
botão de janelinha que precise dela tem que fechar a janelinha antes, porque juntar os dados espera
as janelinhas fecharem.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import date
from typing import TYPE_CHECKING, Any

import flet as ft

from aplicativo import acompanhamento, sincronia
from aplicativo.acompanhamento import (
    DADOS_APAGADOS,
    ENDERECO_DA_EMPRESA,
    FORMATO_DO_CODIGO,
    NAO_ESTA_EM_DIA,
    RESPOSTA_ESTRANHA,
    ErroDaPagina,
    Ligacao,
    ler_codigo,
    ler_endereco,
    nova_chave,
)
from aplicativo.copias_guardadas import LIGAR
from aplicativo.estilo import COR_ERRO, cartao, linha_de_aviso, texto_ajuda
from aplicativo.sincronia import (
    DA_EMPRESA,
    DESTE_APARELHO,
    Chegada,
    Disputa,
    PrecisaEscolher,
    RespostaEstranha,
)
from motor.agenda import FASES

if TYPE_CHECKING:
    from aplicativo.app import AppGoiano

JUNTAR_MUDANCAS = 0.5  # segundos: várias mudanças seguidas vão de uma vez
TENTAR_DE_NOVO = (10, 30, 60)  # segundos entre as tentativas; a última se repete
OLHAR_JA, OLHAR_DEPOIS = 15, 60  # segundos entre uma conversa e outra, com e sem movimento
MOVIMENTO = 120  # segundos desde a última novidade
ESPERAR_JANELINHA = 0.3
MOSTRAR_NO_AVISO = 8  # linhas; o resto é "e mais 12"

FALTA_ESCOLHER = "Falta escolher se ficam os preços e os ajustes da empresa ou os deste aparelho."


class Sincronia:
    def __init__(self, app: AppGoiano) -> None:
        self.app = app
        self.erro: ErroDaPagina | None = None  # por que os dados não estão em dia
        self.a_escolher: list[str] = []  # o que este aparelho já tinha, diferente da empresa
        self.na_tela = True  # em segundo plano, só termina de mandar
        self.um_por_vez = asyncio.Lock()
        self._escolha = ""
        self._chamado = asyncio.Event()
        self._conversando = False
        self._ultima_novidade = float("-inf")
        self._mostrado: tuple[Any, ...] = ()
        app.dados.ao_salvar = self.mudou

    @property
    def ligada(self) -> bool:
        """Este aparelho manda e recebe os dados da empresa."""
        return self.app.dados.carregar_ligacao().copia

    @property
    def em_dia(self) -> bool:
        """Tudo o que está aqui está nos outros aparelhos, e o contrário."""
        dados = self.app.dados
        return bool(self.erro is None and dados.origem and not dados.mudados and not dados.enviando)

    # ---- a hora de falar com a página -------------------------------------------------
    def mudou(self) -> None:
        """Salvou alguma coisa que os outros aparelhos também têm."""
        if self.ligada:
            self._ultima_novidade = time.monotonic()
            self.chamar()

    def chamar(self) -> None:
        """Fala com a página daqui a pouco, sem atrapalhar a tela."""
        if not self.app.dados.carregar_ligacao().endereco:
            return
        self._chamado.set()
        if not self._conversando:
            self._conversando = True
            self.app.page.run_task(self._conversar_sempre)

    @property
    def chamada(self) -> bool:
        """Mudou mais alguma coisa enquanto conversava: ela vai primeiro."""
        return self._chamado.is_set()

    def mudou_de_estado(self, e: ft.AppLifecycleStateChangeEvent) -> None:
        """O aplicativo saiu da tela (ou foi minimizado), ou voltou."""
        estado = ft.AppLifecycleState
        if e.state in (estado.SHOW, estado.RESUME, estado.RESTART):
            self.na_tela = True
            self.chamar()
            self.app.conferir_o_dia()
        elif e.state in (estado.HIDE, estado.PAUSE, estado.DETACH):
            self.na_tela = False
            self.app.guardar_tela()  # o Android pode fechar o aplicativo a qualquer momento

    async def _conversar_sempre(self) -> None:
        falhas = 0
        try:
            while self.app.dados.carregar_ligacao().endereco:
                await asyncio.sleep(JUNTAR_MUDANCAS)
                self._chamado.clear()
                await self.conversar()
                erro = self.app.acompanhamento.erro  # o dos dados também aparece nele
                falhas = falhas + 1 if erro is not None and erro.temporario else 0
                espera = self._ate_a_proxima(falhas)
                if espera is None and not self.chamada:
                    return
                with suppress(TimeoutError):
                    await asyncio.wait_for(self._chamado.wait(), espera)
        finally:
            self._conversando = False

    def _ate_a_proxima(self, falhas: int) -> float | None:
        """Segundos até conversar de novo. ``None``: só quando alguém chamar."""
        if falhas:
            return TENTAR_DE_NOVO[min(falhas, len(TENTAR_DE_NOVO)) - 1]
        if self.erro is not None or not self.na_tela or not self.ligada:
            return None
        parado = time.monotonic() - self._ultima_novidade
        return OLHAR_JA if parado < MOVIMENTO else OLHAR_DEPOIS

    # ---- a conversa ---------------------------------------------------------------------
    async def conversar(self) -> None:
        """Deixa iguais este aparelho, a cópia da empresa e as páginas dos clientes.

        Se não deu, o motivo fica em ``erro`` (os dados) ou em ``Acompanhamento.erro`` (os links).
        """
        links = self.app.acompanhamento
        antes = (str(self.erro), str(links.erro))
        async with self.um_por_vez:
            for _ in range(5):  # outro aparelho pode mudar alguma coisa entre os dois passos
                self.erro = await self._tentar(self.sincronizar())
                links.erro = self.erro or await self._tentar(links.enviar())
                if links.erro is None or links.erro.codigo != NAO_ESTA_EM_DIA:
                    break
        self._avisar_do_erro(antes)
        self.mostrar()

    async def _tentar(self, passo: Awaitable[None]) -> ErroDaPagina | None:
        """Faz um passo da conversa e devolve o que deu errado."""
        try:
            await passo
        except ErroDaPagina as erro:
            return erro
        except Exception as erro:
            return self._inesperado(erro)
        return None

    @staticmethod
    def _inesperado(erro: Exception) -> ErroDaPagina:
        """Disco cheio, um defeito nosso... A conversa não pode parar sem ninguém saber."""
        logging.getLogger(__name__).error("Ao juntar os dados", exc_info=erro)
        nome = type(erro).__name__
        return ErroDaPagina(f"Deu um erro ao juntar os dados ({nome}: {erro}).", temporario=True)

    async def sincronizar(self) -> None:
        """Manda e recebe os dados, se este aparelho está ligado aos outros.

        Para chamar com ``um_por_vez``.
        """
        await self._terminar_troca_de_chave()
        app = self.app
        ligacao = app.dados.carregar_ligacao()
        if not ligacao.copia:
            return
        if self.a_escolher:
            raise ErroDaPagina(FALTA_ESCOLHER)

        async def pedir(pedido: dict[str, Any]) -> dict[str, Any]:
            resposta = await asyncio.to_thread(
                acompanhamento.trocar_dados, ligacao.endereco, ligacao.chave, pedido
            )
            # Vai juntar, e os dados não podem mudar por baixo de uma janelinha aberta.
            while not resposta["aceito"] and app.tem_janelinha:
                await asyncio.sleep(ESPERAR_JANELINHA)
            return resposta

        try:
            await sincronia.sincronizar(
                app.dados,
                pedir,
                antes_de_juntar=app.guardar_tela,
                depois_de_juntar=self._chegou,
                escolha=self._escolha,
            )
        except PrecisaEscolher as erro:
            self.a_escolher = erro.quais
            self.perguntar_quais_ficam()
            raise ErroDaPagina(FALTA_ESCOLHER) from erro
        except RespostaEstranha as erro:
            raise ErroDaPagina(RESPOSTA_ESTRANHA, temporario=True) from erro
        self._escolha = ""

    def _chegou(self, chegada: Chegada) -> None:
        """Já está gravado: as telas mostram, e a pessoa fica sabendo do que precisa."""
        if chegada.mudaram:
            self._ultima_novidade = time.monotonic()
            self.app.dados_mudaram(chegada)
        if chegada.tem("agenda", "links", "empresa"):
            self.app.acompanhamento.conferir = True
        self._contar_o_que_juntou(chegada)

    # ---- ligar e desligar ------------------------------------------------------------------
    async def ligar(self, colado: str, copia: bool = False) -> None:
        """Liga a página do endereço colado. ``copia``: os dados também vão para ela."""
        endereco, chave = ler_endereco(colado)
        dados = self.app.dados
        ligacao = dados.carregar_ligacao()
        if not chave and not ligacao.chave:
            # Guardada antes de ir: se a resposta se perder, a página já só aceita esta.
            ligacao.chave = nova_chave()
            dados.salvar_ligacao(ligacao)
        await self._entrar(endereco, chave or ligacao.chave, copia)

    async def entrar(self, digitado: str) -> None:
        """Liga este aparelho aos outros, com o código curto ou com o de recuperação."""
        endereco, codigo = ler_codigo(digitado)
        if FORMATO_DO_CODIGO.fullmatch(codigo):
            codigo = await asyncio.to_thread(acompanhamento.entrar, endereco, codigo)
        await self._entrar(endereco, codigo, copia=True)

    async def _entrar(self, endereco: str, chave: str, copia: bool) -> None:
        dados = self.app.dados
        async with self.um_por_vez:
            await asyncio.to_thread(acompanhamento.ligar, endereco, chave, copia)
            if copia:
                try:
                    await self.app.copiador.fazer(LIGAR)  # os preços podem virar os da empresa
                except OSError as erro:
                    raise ErroDaPagina(f"Não consegui guardar uma cópia antes: {erro}") from erro
            ligacao = dados.carregar_ligacao()
            if endereco != ligacao.endereco or chave == ligacao.chave:
                for link in ligacao.links.values():
                    link.publicado = ""  # a página pode ter sido refeita, e estar vazia
            ligacao.endereco, ligacao.chave, ligacao.chave_nova = endereco, chave, ""
            ligacao.copia = copia
            dados.salvar_ligacao(ligacao)
        self._esquecer_erros()
        self.app.acompanhamento.mudou()

    async def convidar(self) -> str:
        """O código curto, para digitar no outro aparelho."""
        async with self.um_por_vez:
            await self._terminar_troca_de_chave()
            ligacao = self.app.dados.carregar_ligacao()
            codigo, _ = await asyncio.to_thread(
                acompanhamento.convidar, ligacao.endereco, ligacao.chave
            )
        return ligacao.codigo_curto(codigo)

    async def trocar_chave(self) -> None:
        """Um aparelho se perdeu: com outra chave, ele não recebe nem muda mais nada."""
        dados = self.app.dados
        async with self.um_por_vez:
            ligacao = dados.carregar_ligacao()
            if not ligacao.chave_nova:
                ligacao.chave_nova = nova_chave()  # guardada antes, como a primeira
                dados.salvar_ligacao(ligacao)
            self.chamar()  # se não der agora, a troca acontece quando a internet voltar
            await self._terminar_troca_de_chave()

    async def _terminar_troca_de_chave(self) -> None:
        dados = self.app.dados
        ligacao = dados.carregar_ligacao()
        if not ligacao.chave_nova:
            return
        endereco, antiga, nova = ligacao.endereco, ligacao.chave, ligacao.chave_nova
        try:
            await asyncio.to_thread(acompanhamento.trocar_chave, endereco, antiga, nova)
        except ErroDaPagina as erro:
            if not erro.chave_recusada:
                raise
            # A página já tinha trocado, e a resposta se perdeu? Então ela aceita a nova.
            await asyncio.to_thread(acompanhamento.ligar, endereco, nova)
        ligacao = dados.carregar_ligacao()
        ligacao.chave, ligacao.chave_nova = nova, ""
        dados.salvar_ligacao(ligacao)
        self.mostrar_recuperacao(trocada=True)

    async def tentar_agora(self) -> None:
        """Não espera a próxima tentativa."""
        if self.a_escolher:
            self.perguntar_quais_ficam()
            return
        links = self.app.acompanhamento
        ligacao = self.app.dados.carregar_ligacao()
        if links.erro is not None and links.erro.chave_recusada and not ligacao.copia:
            # Se a página foi refeita, ela ainda não tem dono.
            await self.ligar(ligacao.codigo_de_recuperacao)
        self.erro = links.erro = None  # o mesmo erro outra vez também tem que aparecer
        await self.conversar()
        if links.erro is None:
            self.app.avisar("Tudo em dia.")
        elif links.erro.temporario:  # dos outros, ``conversar`` já avisou
            self.app.avisar(str(links.erro), erro=True)

    async def desligar(self) -> None:
        """Só este aparelho sai. O que só está nele vai antes para os outros."""
        await self.conversar()
        erro = self.app.acompanhamento.erro
        if erro is not None and not erro.chave_recusada:
            raise erro
        self.esquecer()

    async def apagar_tudo(self) -> None:
        """Tira da internet a cópia dos dados e as páginas dos clientes."""
        async with self.um_por_vez:
            ligacao = self.app.dados.carregar_ligacao()
            await asyncio.to_thread(acompanhamento.apagar_tudo, ligacao.endereco, ligacao.chave)
            self.esquecer(apagou=True)

    def esquecer(self, apagou: bool = False) -> None:
        """Este aparelho não fala mais com a página. A chave fica, para ligar de novo."""
        ligacao = self.app.dados.carregar_ligacao()
        # As páginas dos clientes continuam no ar, por conta dos outros aparelhos.
        links = ligacao.links if ligacao.copia and not apagou else {}
        self.app.dados.salvar_ligacao(
            Ligacao(chave=ligacao.chave, links=links, a_tirar=ligacao.a_tirar)
        )
        self._esquecer_erros()

    def _esquecer_erros(self) -> None:
        self.erro = self.app.acompanhamento.erro = None
        self.a_escolher, self._escolha = [], ""

    # ---- o que a pessoa vê ---------------------------------------------------------------
    def mostrar(self, sempre: bool = False) -> None:
        """A tela da frente e a barra de cima, se alguma coisa mudou desde a última vez."""
        links = self.app.acompanhamento
        agora = (str(self.erro), str(links.erro), self.em_dia, links.enviadas)
        if agora == self._mostrado and not sempre:
            return
        self._mostrado = agora
        self.app.atualizar_barra()
        tela = self.app.tela_da_frente
        if hasattr(tela, "link_mudou"):
            tela.link_mudou()
        self.app.page.update()

    def acao_da_barra(self) -> ft.Control | None:
        """Uma nuvem cortada na barra de cima, quando este aparelho não está em dia."""
        if self.erro is None or not self.ligada:
            return None
        return ft.IconButton(
            ft.Icons.CLOUD_OFF,
            icon_color=ft.Colors.AMBER_300,
            tooltip="Sem falar com os outros aparelhos",
            on_click=lambda e: self.app.abrir_ajustes(),
        )

    def _avisar_do_erro(self, antes: tuple[str, str]) -> None:
        """Sem internet, ninguém precisa fazer nada. Os outros erros aparecem uma vez."""
        links = self.app.acompanhamento
        if self.a_escolher:
            return  # a pergunta já está na tela
        for erro, era, de_que in (
            (self.erro, antes[0], ""),
            (links.erro, antes[1], "Link do cliente: "),
        ):
            if erro is not None:
                if not erro.temporario and str(erro) != era:
                    self.app.avisar(f"{de_que}{erro}", erro=True)
                return

    def _contar_o_que_juntou(self, chegada: Chegada) -> None:
        """Números que mudaram e mudanças que perderam para outra mais nova."""
        linhas: list[ft.Control] = []
        if chegada.renumerados:
            de_quem = self.app.dados.orcamentos_de_numero(chegada.renumerados.values())
            linhas += _lista(
                "Outro aparelho já tinha usado o número destes orçamentos, e eles ganharam outro "
                "(a busca acha pelos dois):",
                [
                    f"{de_quem[novo].cliente.nome or 'Cliente sem nome'}: nº {velho} → nº {novo}"
                    for velho, novo in chegada.renumerados.items()
                ],
            )
        if chegada.disputas:
            linhas += _lista(
                "Isto foi mudado em dois aparelhos antes de um saber do outro. Ficou o que foi "
                "salvo por último:",
                _explicar(chegada.disputas),
            )
        if not linhas:
            return
        dialogo = ft.AlertDialog(
            title=ft.Text("Juntei os aparelhos", size=18),
            content=ft.Column(linhas, tight=True, spacing=8, width=380),
            actions=[
                ft.FilledButton("Entendi", on_click=lambda e: self.app.fechar_dialogo(dialogo))
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def perguntar_quais_ficam(self, e=None) -> None:
        """O aparelho que entrou já tinha preços ou ajustes dele: uns ou outros, por inteiro."""
        nomes = [sincronia.nome_do_registro(tipo, {}) for tipo in self.a_escolher]

        def escolher(qual: str) -> None:
            self._esquecer_erros()
            self._escolha = qual
            self.mostrar()
            self.app.fechar_dialogo(dialogo)
            self.chamar()

        dialogo = ft.AlertDialog(
            title=ft.Text("Quais ficam?", size=18),
            content=ft.Text(
                "O que este aparelho já tinha não é igual ao dos outros aparelhos da empresa: "
                f"{_juntar_nomes(nomes)}.\n\nSe ficar o deste aparelho, muda em todos."
            ),
            actions=[
                ft.TextButton("Usar o deste aparelho", on_click=lambda e: escolher(DESTE_APARELHO)),
                ft.FilledButton("Usar o da empresa", on_click=lambda e: escolher(DA_EMPRESA)),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def mostrar_recuperacao(self, trocada: bool = False) -> None:
        """O código que abre os dados num aparelho novo. ``trocada``: o de antes não vale mais."""
        codigo = self.app.dados.carregar_ligacao().codigo_de_recuperacao

        async def copiar(e=None) -> None:
            if await self.app.copiar(codigo, "Código copiado. Guarde fora dos aparelhos."):
                self.app.fechar_dialogo(dialogo)

        dialogo = ft.AlertDialog(
            title=ft.Text(
                "Chave trocada" if trocada else "Guarde o código de recuperação", size=18
            ),
            content=ft.Column(
                [
                    ft.Text(
                        "Ligue de novo os outros aparelhos, com “Ligar outro aparelho”. E guarde "
                        "este código de recuperação: o de antes não vale mais."
                        if trocada
                        else "Se todos os aparelhos se perderem, é com ele que os dados voltam num "
                        "aparelho novo."
                    ),
                    ft.Text(codigo, selectable=True, size=13, weight=ft.FontWeight.W_600),
                    linha_de_aviso(
                        "Quem tem este código vê e muda tudo. Guarde só para você, fora dos "
                        "aparelhos, e não mande para ninguém."
                    ),
                ],
                tight=True,
                spacing=12,
                width=380,
            ),
            actions=[
                ft.TextButton("Fechar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.FilledButton("Copiar", ft.Icons.CONTENT_COPY, on_click=copiar),
            ],
        )
        self.app.abrir_dialogo(dialogo)

    def perguntar_endereco(self, e=None) -> None:
        """Botão "Ligar a página" (no serviço e em Ajustes): só os links, sem os dados."""
        self.perguntar(
            "Ligar a página do cliente",
            [ft.Text("Este é o endereço da página da empresa na internet.")],
            campo_do_endereco(),
            self.ligar,
            lambda: self.app.avisar(
                "Página ligada. O link de cada cliente fica no serviço, na Agenda."
            ),
        )

    def perguntar(
        self,
        titulo: str,
        explicacao: list[ft.Control],
        campo: ft.TextField,
        ligar: Callable[[str], Awaitable[None]],
        depois: Callable[[], None],
        *embaixo: ft.Control,
    ) -> None:
        """Uma janelinha com um campo. Só fecha quando dá certo; senão, mostra por quê."""

        async def tentar(e=None) -> None:
            if botao.disabled:
                return
            botao.disabled, botao.content, campo.error = True, "Ligando...", None
            self.app.page.update()
            try:
                await ligar(campo.value or "")
            except ErroDaPagina as erro:
                campo.error = str(erro)
                return
            finally:
                botao.disabled, botao.content = False, "Ligar"
                self.app.page.update()
            self.mostrar(sempre=True)
            self.app.fechar_dialogo(dialogo, depois)

        botao = ft.FilledButton("Ligar", on_click=tentar)
        dialogo = ft.AlertDialog(
            title=ft.Text(titulo, size=18),
            content=ft.Column(
                [*explicacao, campo, *embaixo],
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


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------

_NOMES_DOS_CAMPOS = {
    "nome": "nome",
    "cliente.nome": "nome do cliente",
    "cliente.telefone": "telefone do cliente",
    "cliente.endereco": "endereço do cliente",
    "telefone": "telefone",
    "whatsapp": "WhatsApp",
    "endereco": "endereço",
    "cidade": "cidade",
    "instagram": "Instagram",
    "observacoes": "observações",
    "descricao": "o que vai ser feito",
    "situacao": "situação",
    "desconto_pct": "desconto (%)",
    "deslocamento": "deslocamento (R$)",
    "fase+historico": "fase",
    "data+hora": "dia e hora",
    "pedido_tempera": "nº do pedido na têmpera",
    "previsao_tempera": "previsão do vidro",
    "aviso_manutencao": "aviso da manutenção",
    "lembrar_manutencao": "lembrar a manutenção",
    "quantidade": "quantidade",
    "ambiente": "ambiente",
    "cor": "cor do vidro",
    "espessura": "espessura do vidro",
    "acabamento": "cor do alumínio",
}


def _explicar(disputas: list[Disputa]) -> list[str]:
    """Uma linha para cada campo que a pessoa conhece; do resto, só de que registro é."""
    linhas, sem_nome = [], []
    for disputa in disputas:
        campo = disputa.campo.rpartition("].")[2]  # "itens[ab12].quantidade"
        nome = _NOMES_DOS_CAMPOS.get(campo)
        registro = disputa.registro[0].upper() + disputa.registro[1:]
        if nome is not None:
            ficou, saiu = (_valor(campo, valor) for valor in (disputa.ficou, disputa.saiu))
            linhas.append(f"{registro}, {nome}: ficou “{ficou}”, e não “{saiu}”.")
        elif registro not in sem_nome:
            sem_nome.append(registro)
    return linhas + [f"{registro}." for registro in sem_nome]


def _valor(campo: str, valor: Any) -> str:
    if campo == "fase+historico":
        return FASES[valor[0]].nome
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if campo in ("data+hora", "previsao_tempera", "aviso_manutencao"):
        dia, hora = valor if campo == "data+hora" else (valor, "")
        return f"{date.fromisoformat(dia):%d/%m/%Y} {hora}".strip() if dia else "sem dia"
    texto = str(valor).strip()
    return (texto[:60] + "..." if len(texto) > 60 else texto) or "vazio"


def _lista(titulo: str, itens: list[str]) -> list[ft.Control]:
    mostrar = itens[:MOSTRAR_NO_AVISO]
    if len(itens) > len(mostrar):
        mostrar.append(f"e mais {len(itens) - len(mostrar)}")
    return [ft.Text(titulo), *(ft.Text(f"• {item}", size=13) for item in mostrar)]


def _juntar_nomes(nomes: list[str]) -> str:
    return " e ".join([", ".join(nomes[:-1]), nomes[-1]] if len(nomes) > 1 else nomes)


def campo_do_endereco() -> ft.TextField:
    return ft.TextField(
        label="Endereço da página",
        value=ENDERECO_DA_EMPRESA,
        keyboard_type=ft.KeyboardType.URL,
        error_max_lines=5,
        dense=True,
    )


# ---------------------------------------------------------------------------
# Cartões
# ---------------------------------------------------------------------------


def linha_em_dia(texto: str) -> ft.Control:
    icone = ft.Icon(ft.Icons.CHECK_CIRCLE, color=ft.Colors.GREEN_700)
    return ft.Row([icone, ft.Text(texto, expand=True)], spacing=10)


def linha_esperando(texto: str) -> ft.Control:
    roda = ft.ProgressRing(width=20, height=20, stroke_width=3)
    return ft.Row([roda, ft.Text(texto, expand=True)], spacing=10)


class CartaoDaInternet:
    """O que têm em comum os cartões que dependem da página da empresa."""

    ocupado = False

    def __init__(self, app: AppGoiano, titulo: str) -> None:
        self.app = app
        self.corpo = ft.Column(spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.controle = cartao(self.corpo, titulo=titulo)

    def atualizar(self) -> None:
        raise NotImplementedError

    def parou(self, texto: str, erro: ErroDaPagina) -> list[ft.Control]:
        sozinho = " O aplicativo tenta de novo sozinho." if erro.temporario else ""
        return [
            linha_de_aviso(f"{texto} {erro}{sozinho}"),
            ft.Row([ft.OutlinedButton("Tentar agora", ft.Icons.REFRESH, on_click=self._tentar)]),
        ]

    async def _tentar(self, e=None) -> None:
        await self.ocupar(self.app.sincronia.tentar_agora())

    async def ocupar(self, tarefa) -> Any:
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
            self.app.sincronia.mostrar(sempre=True)


class CartaoDosAparelhos(CartaoDaInternet):
    """Em Ajustes: o celular e o computador com os mesmos dados."""

    def __init__(self, app: AppGoiano) -> None:
        super().__init__(app, "Aparelhos da empresa")
        self.atualizar()

    def atualizar(self) -> None:
        if self.ocupado:
            self.corpo.controls = [linha_esperando("Falando com a página da empresa...")]
        elif self.app.sincronia.ligada:
            self.corpo.controls = self._ligado()
        else:
            self.corpo.controls = [
                texto_ajuda(
                    "O celular e o computador ficam com os mesmos orçamentos, projetos, agenda e "
                    "preços, sempre em dia. E, se um deles quebrar, nada se perde."
                ),
                ft.Text("Este é o primeiro aparelho, ou já tem outro ligado?"),
                ft.Row(
                    [
                        ft.OutlinedButton("Este é o primeiro", on_click=self._comecar),
                        ft.OutlinedButton("Já tem outro ligado", on_click=self._digitar_codigo),
                    ],
                    wrap=True,
                    spacing=8,
                    run_spacing=8,
                ),
            ]

    def _ligado(self) -> list[ft.Control]:
        sincronia = self.app.sincronia
        erro = sincronia.erro
        if sincronia.a_escolher:
            return [
                linha_de_aviso(FALTA_ESCOLHER),
                ft.Row(
                    [ft.FilledButton("Escolher", on_click=sincronia.perguntar_quais_ficam)],
                ),
                self._botao_desligar(),
            ]
        if erro is not None and erro.chave_recusada:
            ligar = (
                ft.FilledButton("Ligar de novo", on_click=self._comecar)
                if str(erro) == DADOS_APAGADOS
                else ft.FilledButton("Digitar o código", on_click=self._digitar_codigo)
            )
            return [
                linha_de_aviso(f"{erro} O que está neste aparelho continua."),
                ft.Row(
                    [ligar, self._botao_desligar()],
                    wrap=True,
                    spacing=8,
                    run_spacing=8,
                ),
            ]
        if erro is not None:
            situacao = self.parou("Não está em dia com os outros aparelhos.", erro)
        elif sincronia.em_dia:
            situacao = [linha_em_dia("Em dia com os outros aparelhos.")]
        else:
            situacao = [linha_esperando("Juntando com os outros aparelhos...")]
        return [
            *situacao,
            ft.Row(
                [
                    ft.OutlinedButton(
                        "Ligar outro aparelho", ft.Icons.DEVICES, on_click=self._convidar
                    ),
                    ft.TextButton(
                        "Código de recuperação",
                        on_click=lambda e: self.app.sincronia.mostrar_recuperacao(),
                    ),
                    ft.TextButton("Perdi um aparelho", on_click=self._perdi_um),
                    self._botao_desligar(),
                ],
                wrap=True,
                spacing=4,
                run_spacing=4,
            ),
        ]

    def _botao_desligar(self) -> ft.Control:
        return ft.TextButton(
            "Desligar", style=ft.ButtonStyle(color=COR_ERRO), on_click=self._confirmar_desligar
        )

    # ---- ligar -------------------------------------------------------------------------
    def _comecar(self, e=None) -> None:
        self.app.sincronia.perguntar(
            "Ligar o primeiro aparelho",
            [
                ft.Text(
                    "Os orçamentos, os projetos, a agenda, os preços e os dados dos clientes vão "
                    "ficar guardados também na página da empresa na internet."
                ),
                texto_ajuda(
                    "Só vê quem tem um aparelho ligado, ou a senha da conta da empresa no "
                    "Cloudflare."
                ),
            ],
            campo_do_endereco(),
            lambda endereco: self.app.sincronia.ligar(endereco, copia=True),
            self.app.sincronia.mostrar_recuperacao,
        )

    def _digitar_codigo(self, e=None) -> None:
        campo = ft.TextField(
            label="Código",
            hint_text="8 números",
            keyboard_type=ft.KeyboardType.NUMBER,
            error_max_lines=5,
            autofocus=True,
            dense=True,
        )

        def usar_recuperacao(e=None) -> None:
            campo.label, campo.hint_text = "Código de recuperação", "acompanhe...#..."
            campo.keyboard_type = ft.KeyboardType.TEXT
            campo.multiline = True
            outro.visible = False

        outro = ft.TextButton("Usar o código de recuperação", on_click=usar_recuperacao)
        self.app.sincronia.perguntar(
            "Ligar este aparelho",
            [
                ft.Text(
                    "No aparelho que já está ligado, abra Ajustes e toque em “Ligar outro "
                    "aparelho”. Ele mostra um código de 8 números."
                )
            ],
            campo,
            self.app.sincronia.entrar,
            lambda: self.app.avisar("Ligado. Os dados da empresa estão chegando."),
            ft.Row([outro]),
        )

    async def _convidar(self, e=None) -> None:
        codigo = await self.ocupar(self.app.sincronia.convidar())
        if codigo is None:
            return
        dialogo = ft.AlertDialog(
            title=ft.Text("Ligar outro aparelho", size=18),
            content=ft.Column(
                [
                    ft.Text(
                        "No outro aparelho, abra Ajustes, toque em “Já tem outro ligado” e digite:"
                    ),
                    ft.Text(
                        codigo,
                        size=36 if len(codigo) < 10 else 16,
                        weight=ft.FontWeight.BOLD,
                        text_align=ft.TextAlign.CENTER,
                        selectable=True,
                    ),
                    texto_ajuda("Vale por 10 minutos, para um aparelho só."),
                ],
                tight=True,
                spacing=12,
                width=380,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            actions=[
                ft.FilledButton("Pronto", on_click=lambda e: self.app.fechar_dialogo(dialogo))
            ],
        )
        self.app.abrir_dialogo(dialogo)

    # ---- tirar um aparelho ----------------------------------------------------------------
    def _perguntar_antes(
        self, titulo: str, conteudo: ft.Control, botao: str, tarefa: Callable[[], Awaitable[None]]
    ) -> ft.AlertDialog:
        """A ``tarefa`` só começa depois que a janelinha some (ela espera a vez dos dados)."""

        def fazer() -> None:
            self.app.page.run_task(self.ocupar_com, tarefa)

        dialogo = ft.AlertDialog(
            title=ft.Text(titulo, size=18),
            content=conteudo,
            actions=[
                ft.TextButton("Voltar", on_click=lambda e: self.app.fechar_dialogo(dialogo)),
                ft.TextButton(
                    botao,
                    on_click=lambda e: self.app.fechar_dialogo(dialogo, fazer),
                    style=ft.ButtonStyle(color=COR_ERRO),
                ),
            ],
        )
        self.app.abrir_dialogo(dialogo)
        return dialogo

    async def ocupar_com(self, tarefa: Callable[[], Awaitable[None]]) -> None:
        await self.ocupar(tarefa())

    def _perdi_um(self, e=None) -> None:
        async def trocar() -> None:
            try:
                await self.app.sincronia.trocar_chave()
            except ErroDaPagina as erro:
                if not erro.temporario:
                    raise
                self.app.avisar(f"{erro} A chave muda sozinha assim que der.", erro=True)

        self._perguntar_antes(
            "Perdeu um aparelho?",
            ft.Text(
                "A chave da empresa muda, e o aparelho perdido não recebe nem muda mais nada. O "
                "que já estava nele continua lá.\n\nOs outros aparelhos também precisam ser "
                "ligados de novo, com um código. Nada se perde neles."
            ),
            "Trocar a chave",
            trocar,
        )

    def _confirmar_desligar(self, e=None) -> None:
        def apagar_tudo(e=None) -> None:
            self.app.fechar_dialogo(dialogo, self._confirmar_apagar)

        dialogo = self._perguntar_antes(
            "Desligar este aparelho?",
            ft.Column(
                [
                    ft.Text(
                        "Ele para de mandar e de receber o que muda. O que está nele continua, e "
                        "os outros aparelhos não mudam."
                    ),
                    ft.Row(
                        [ft.TextButton("Quero apagar tudo da internet", on_click=apagar_tudo)],
                    ),
                ],
                tight=True,
                spacing=8,
                width=380,
            ),
            "Desligar",
            self._desligar,
        )

    async def _desligar(self) -> None:
        try:
            await self.app.sincronia.desligar()
        except ErroDaPagina as erro:
            self._desligar_assim_mesmo(erro)

    def _desligar_assim_mesmo(self, erro: ErroDaPagina) -> None:
        async def esquecer() -> None:
            self.app.sincronia.esquecer()

        self._perguntar_antes(
            "Desligar assim mesmo?",
            ft.Text(
                f"{erro} O que mudou neste aparelho e ainda não foi para os outros fica só aqui."
            ),
            "Desligar assim mesmo",
            esquecer,
        )

    def _confirmar_apagar(self) -> None:
        async def apagar() -> None:
            await self.app.sincronia.apagar_tudo()
            self.app.avisar("Não há mais nada da empresa na página da internet.")

        self._perguntar_antes(
            "Apagar tudo da internet?",
            ft.Text(
                "Somem da internet a cópia dos dados e as páginas dos clientes, e os links que "
                "eles receberam param de funcionar.\n\nCada aparelho fica com o que já tem e não "
                "recebe mais nada dos outros. Isso não pode ser desfeito."
            ),
            "Apagar tudo",
            apagar,
        )
