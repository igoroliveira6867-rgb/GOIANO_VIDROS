"""A página da empresa na internet, vista do lado do aplicativo.

A página fica na internet (pasta ``pagina_acompanhamento``). Aqui está como falar com ela:

1. ``ligar()`` confere o endereço e cadastra a chave da empresa. A primeira chave que chega fica
   sendo a da página, e sem ela ninguém lê nem publica nada.
2. ``publicar()`` põe no ar a ficha de um serviço (``motor.acompanhamento``), onde o cliente
   acompanha, e ``tirar()`` tira.
3. ``trocar_dados()`` manda e recebe a cópia dos dados da empresa (``aplicativo.sincronia``).
4. ``convidar()`` dá um código curto e ``entrar()`` troca ele pela chave, em outro aparelho.
   ``trocar_chave()`` deixa de fora um aparelho perdido e ``apagar_tudo()`` tira tudo da internet.

``Ligacao`` é o que fica guardado: o endereço, a chave e o link de cada serviço. Quem decide a
hora é ``aplicativo.tela_acompanhamento`` e ``aplicativo.tela_sincronia``. Este módulo não usa o
Flet.
"""

from __future__ import annotations

import gzip
import hashlib
import http.client
import json
import re
import secrets
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field
from functools import cache
from typing import Any
from urllib.parse import urlsplit

from aplicativo.rede import CONEXAO_SEGURA_FALHOU, certificado_recusado, contexto_seguro
from aplicativo.versao import VERSAO

QUEM_E_A_PAGINA = "goiano-vidros/acompanhamento"  # o mesmo de pagina_acompanhamento/src/fichas.js
ENDERECO_DA_EMPRESA = "acompanhe.goianovidros.com.br"  # o que já vem escrito
TEMPO_LIMITE = 15  # segundos sem resposta até desistir
TEMPO_DOS_DADOS = 60  # os dados são maiores, e a internet da obra pode ser lenta
FORMATO_DA_CHAVE = re.compile(r"[A-Za-z0-9_-]{43}")
FORMATO_DO_CODIGO = re.compile(r"\d{8}")  # o curto, para ligar outro aparelho
DE_OUTRO_APARELHO = "de outro aparelho"  # em ``Link.publicado``: quem pôs no ar foi ele
NAO_ESTA_EM_DIA = 412  # outro aparelho mudou alguma coisa: receber antes de publicar

SEM_RESPOSTA = "Não consegui falar com a página. Confira a internet."
FORA_DO_AR = "A página não está respondendo agora."
CHAVE_RECUSADA = "A página não aceita mais a chave deste aparelho."
FORA_DOS_OUTROS = (
    "Este aparelho não está mais ligado aos outros: a chave da empresa mudou. Para ligar de novo, "
    "peça um código no outro aparelho e digite aqui, em Ajustes."
)
DADOS_APAGADOS = "Os dados da empresa foram apagados da internet."
OUTRA_VERSAO = "A página na internet é de outra versão e precisa ser publicada de novo."
NAO_E_A_PAGINA = "Esse endereço não é o da página de acompanhamento."
JA_LIGADA = (
    "Esta página já está ligada a outro aparelho. Peça um código nele (Ajustes > Ligar outro "
    "aparelho) e digite neste, também em Ajustes."
)
PAGINA_ANTIGA = "A página da empresa ainda não sabe guardar os dados: publique ela de novo."
APLICATIVO_ANTIGO = (
    "Outro aparelho já usa uma versão mais nova do aplicativo. Atualize este também: Ajustes > "
    "Procurar atualização."
)
CODIGO_NAO_VALE = "Esse código não vale mais. Peça outro no aparelho que já está ligado."
RESPOSTA_ESTRANHA = "A página respondeu uma coisa que este aplicativo não entende."
MUDOU_AGORA = "Outro aparelho acabou de mudar alguma coisa."


class ErroDaPagina(Exception):
    """A página não fez o que foi pedido (mensagem pronta para mostrar)."""

    def __init__(
        self,
        mensagem: str,
        *,
        temporario: bool = False,
        chave_recusada: bool = False,
        codigo: int = 0,
    ) -> None:
        super().__init__(mensagem)
        self.temporario = temporario  # vale a pena tentar de novo daqui a pouco
        self.chave_recusada = chave_recusada
        self.codigo = codigo  # o da resposta (404, 412...); 0: não houve resposta


# ---- o que fica guardado -----------------------------------------------------------------
@dataclass
class Link:
    """O link de um serviço."""

    codigo: str
    publicado: str = ""  # resumo da última ficha que a página recebeu; vazio: não se sabe


@dataclass
class Ligacao:
    """A página da empresa e os links que já existem (arquivo ``acompanhamento.json``)."""

    endereco: str = ""  # vazio: a página não está ligada
    chave: str = ""  # continua guardada ao desligar: a página só aceita esta
    links: dict[str, Link] = field(default_factory=dict)  # id do serviço → link
    a_tirar: list[str] = field(default_factory=list)  # códigos que falta tirar do ar
    copia: bool = False  # os dados também vão para a página (``aplicativo.sincronia``)
    chave_nova: str = ""  # a troca de chave foi pedida, e a resposta ainda não chegou

    @property
    def codigos(self) -> dict[str, str]:
        """Id do serviço → código do link dele."""
        return {chave: link.codigo for chave, link in self.links.items()}

    def link(self, id_servico: str) -> str:
        """O link do serviço, para mandar ao cliente (vazio se não tem)."""
        link = self.links.get(id_servico)
        return f"{self.endereco}/a/{link.codigo}" if link and self.endereco else ""

    @property
    def codigo_de_recuperacao(self) -> str:
        """Com ele, qualquer aparelho entra: é o endereço e a própria chave."""
        return f"{self.endereco}#{self.chave}"

    def codigo_curto(self, codigo: str) -> str:
        """O que digitar no outro aparelho. Só leva o endereço se a página não for a da empresa."""
        if self.endereco == f"https://{ENDERECO_DA_EMPRESA}":
            return f"{codigo[:4]} {codigo[4:]}"
        return f"{self.endereco}#{codigo}"

    def para_dict(self) -> dict[str, Any]:
        return {
            "endereco": self.endereco,
            "chave": self.chave,
            "links": {
                chave: {"codigo": link.codigo, "publicado": link.publicado}
                for chave, link in self.links.items()
            },
            "a_tirar": self.a_tirar,
            "copia": self.copia,
            "chave_nova": self.chave_nova,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Ligacao:
        return cls(
            endereco=str(dados.get("endereco", "")),
            chave=str(dados.get("chave", "")),
            links={
                str(chave): Link(str(link["codigo"]), str(link.get("publicado", "")))
                for chave, link in (dados.get("links") or {}).items()
            },
            a_tirar=[str(codigo) for codigo in dados.get("a_tirar") or []],
            copia=bool(dados.get("copia", False)),
            chave_nova=str(dados.get("chave_nova", "")),
        )


def nova_chave() -> str:
    return secrets.token_urlsafe(32)


def resumo(ficha: dict[str, Any]) -> str:
    """Muda se qualquer coisa que o cliente vê mudar."""
    texto = json.dumps(ficha, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode()).hexdigest()


def ler_endereco(texto: str) -> tuple[str, str]:
    """Separa o que a pessoa colou em endereço e chave.

    A chave só vem no código de recuperação (``https://endereço#chave``).
    """
    texto = texto.strip()
    if not texto:
        raise ErroDaPagina("Cole aqui o endereço da página.")
    try:
        partes = urlsplit(texto if "://" in texto else f"https://{texto}")
        nome, porta = partes.hostname or "", partes.port
    except ValueError:
        nome = ""
    neste_computador = nome in ("localhost", "127.0.0.1")  # para testar a página
    if not neste_computador and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", nome):
        raise ErroDaPagina(
            "O endereço está incompleto. Ele é assim: goiano-vidros.sua-conta.workers.dev"
        )
    if partes.fragment and not FORMATO_DA_CHAVE.fullmatch(partes.fragment):
        raise ErroDaPagina("O código veio cortado. Copie e cole ele inteiro.")
    protocolo = "http" if neste_computador else "https"
    return f"{protocolo}://{nome}" + (f":{porta}" if porta else ""), partes.fragment


def ler_codigo(texto: str) -> tuple[str, str]:
    """O endereço da página e o código curto, ou a chave se for o de recuperação.

    O curto (8 números) é da página da empresa. Se ela estiver em outro lugar, o endereço vem junto
    (``endereço#12345678``).
    """
    endereco, tem_endereco, codigo = texto.strip().rpartition("#")
    curto = re.sub(r"[\s.-]", "", codigo)
    if FORMATO_DO_CODIGO.fullmatch(curto):
        return ler_endereco(endereco or ENDERECO_DA_EMPRESA)[0], curto
    if not tem_endereco:
        raise ErroDaPagina("O código tem 8 números. Confira no outro aparelho.")
    return ler_endereco(texto)


# ---- pedidos à página ----------------------------------------------------------------------
class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """A página nunca manda para outro endereço; se mandar, a chave não pode ir junto."""

    def redirect_request(self, *args, **kwargs) -> None:
        return None


@cache
def _conexao() -> urllib.request.OpenerDirector:
    seguranca = urllib.request.HTTPSHandler(context=contexto_seguro())
    return urllib.request.build_opener(seguranca, _SemDesvio)


def pedir(
    metodo: str,
    url: str,
    chave: str = "",
    corpo: dict[str, Any] | None = None,
    tempo: float = TEMPO_LIMITE,
) -> dict[str, Any]:
    """Faz um pedido à página e devolve a resposta dela."""
    cabecalhos = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "User-Agent": f"GoianoVidros/{VERSAO}",
    }
    if chave:
        cabecalhos["Authorization"] = f"Bearer {chave}"
    if corpo is not None:
        cabecalhos["Content-Type"] = "application/json"
    pedido = urllib.request.Request(
        url,
        method=metodo,
        headers=cabecalhos,
        data=None if corpo is None else json.dumps(corpo, ensure_ascii=False).encode(),
    )
    try:
        with _conexao().open(pedido, timeout=tempo) as resposta:
            texto = resposta.read()
            if resposta.headers.get("Content-Encoding") == "gzip":
                texto = gzip.decompress(texto)
        dados = json.loads(texto)
    except urllib.error.HTTPError as erro:
        erro.close()
        raise _traduzir(erro.code) from erro
    except (OSError, EOFError, zlib.error, http.client.HTTPException) as erro:
        mensagem = CONEXAO_SEGURA_FALHOU if certificado_recusado(erro) else SEM_RESPOSTA
        raise ErroDaPagina(mensagem, temporario=True) from erro
    except ValueError as erro:  # não é a página: talvez o login de um Wi-Fi público
        raise ErroDaPagina(NAO_E_A_PAGINA, temporario=True) from erro
    if not isinstance(dados, dict):
        raise ErroDaPagina(NAO_E_A_PAGINA)
    return dados


def _traduzir(codigo: int) -> ErroDaPagina:
    if codigo == 401:
        return ErroDaPagina(CHAVE_RECUSADA, chave_recusada=True, codigo=codigo)
    if codigo == 409:
        return ErroDaPagina(OUTRA_VERSAO, codigo=codigo)
    if codigo == NAO_ESTA_EM_DIA:
        return ErroDaPagina(MUDOU_AGORA, temporario=True, codigo=codigo)
    if codigo == 429 or codigo >= 500:
        return ErroDaPagina(FORA_DO_AR, temporario=True, codigo=codigo)
    return ErroDaPagina(f"{NAO_E_A_PAGINA} (erro {codigo})", codigo=codigo)


def conferir(endereco: str, com_dados: bool = False) -> None:
    """O endereço é o da página? A chave não vai junto: ele pode estar errado."""
    pagina = pedir("GET", f"{endereco}/api")
    if pagina.get("pagina") != QUEM_E_A_PAGINA:
        raise ErroDaPagina(NAO_E_A_PAGINA)
    if com_dados and not pagina.get("dados"):
        raise ErroDaPagina(PAGINA_ANTIGA)


def tem_dono(endereco: str) -> bool:
    """Alguém já cadastrou uma chave? Sem nenhuma, a página está vazia."""
    return bool(pedir("GET", f"{endereco}/api").get("ligada"))


def ligar(endereco: str, chave: str, com_dados: bool = False) -> None:
    """Confere o endereço e cadastra a chave. Pode repetir com a mesma chave."""
    conferir(endereco, com_dados)
    try:
        pedir("POST", f"{endereco}/api/ligar", chave)
    except ErroDaPagina as erro:
        if erro.chave_recusada:
            raise ErroDaPagina(JA_LIGADA, chave_recusada=True) from erro
        raise


def publicar(
    endereco: str, chave: str, codigo: str, ficha: dict[str, Any], copia: str = ""
) -> None:
    """Põe a ficha no ar. ``copia``: de que ponto dos dados da empresa ela saiu.

    Se outro aparelho já mudou alguma coisa depois disso, a página recusa (erro 412): a ficha pode
    estar velha.
    """
    ponto = f"?copia={copia}" if copia else ""
    pedir("PUT", f"{endereco}/api/a/{codigo}{ponto}", chave, ficha)


def tirar(endereco: str, chave: str, codigo: str) -> None:
    pedir("DELETE", f"{endereco}/api/a/{codigo}", chave)


# ---- a cópia dos dados da empresa ---------------------------------------------------------------
def trocar_dados(endereco: str, chave: str, pedido: dict[str, Any]) -> dict[str, Any]:
    """Manda o que mudou aqui e recebe o que mudou nos outros aparelhos.

    Cada registro vai e volta como um texto pronto: a página guarda ele sem abrir.
    """
    mudancas = [{**mudanca, "dados": _escrever(mudanca["dados"])} for mudanca in pedido["mudancas"]]
    corpo = {**pedido, "mudancas": mudancas}
    try:
        resposta = pedir("POST", f"{endereco}/api/dados", chave, corpo, TEMPO_DOS_DADOS)
    except ErroDaPagina as erro:
        if erro.chave_recusada:
            mensagem = FORA_DOS_OUTROS if tem_dono(endereco) else DADOS_APAGADOS
            raise ErroDaPagina(mensagem, chave_recusada=True, codigo=401) from erro
        if erro.codigo == 409:
            raise ErroDaPagina(APLICATIVO_ANTIGO, codigo=409) from erro
        if erro.codigo == 404:
            raise ErroDaPagina(PAGINA_ANTIGA, codigo=404) from erro
        raise
    try:
        return {
            "aceito": bool(resposta["aceito"]),
            "origem": str(resposta["origem"]),
            "versao": int(resposta["versao"]),
            "registros": [
                {"tipo": r["tipo"], "id": r["id"], "dados": _abrir(r["dados"])}
                for r in resposta["registros"]
            ],
            "mais": bool(resposta["mais"]),
        }
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroDaPagina(RESPOSTA_ESTRANHA) from erro


def _escrever(dados: dict[str, Any] | None) -> str | None:
    return None if dados is None else json.dumps(dados, ensure_ascii=False, separators=(",", ":"))


def _abrir(texto: str | None) -> dict[str, Any] | None:
    return None if texto is None else json.loads(texto)


# ---- os aparelhos da empresa --------------------------------------------------------------------
def convidar(endereco: str, chave: str) -> tuple[str, int]:
    """Um código curto para ligar outro aparelho, e por quantos segundos ele vale."""
    resposta = pedir("POST", f"{endereco}/api/convite", chave, {})
    return str(resposta["codigo"]), int(resposta["segundos"])


def entrar(endereco: str, codigo: str) -> str:
    """Troca o código curto, que serve uma vez só, pela chave da empresa."""
    conferir(endereco, com_dados=True)
    try:
        return str(pedir("POST", f"{endereco}/api/entrar", corpo={"codigo": codigo})["chave"])
    except ErroDaPagina as erro:
        if erro.codigo == 403:
            raise ErroDaPagina(CODIGO_NAO_VALE, codigo=403) from erro
        raise


def trocar_chave(endereco: str, chave: str, nova: str) -> None:
    """Dali para a frente só vale a nova: quem tem a antiga fica de fora."""
    pedir("POST", f"{endereco}/api/chave", chave, {"nova": nova})


def apagar_tudo(endereco: str, chave: str) -> None:
    """A página volta ao começo: sem os dados, sem as páginas dos clientes e sem dono."""
    try:
        pedir("DELETE", f"{endereco}/api", chave)
    except ErroDaPagina as erro:
        # Se a resposta de antes se perdeu, ela já está vazia e não conhece mais chave nenhuma.
        if not erro.chave_recusada or tem_dono(endereco):
            raise
