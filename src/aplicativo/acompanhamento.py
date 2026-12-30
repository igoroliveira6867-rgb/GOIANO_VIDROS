"""A página onde o cliente acompanha o serviço, vista do lado do aplicativo.

A página fica na internet (pasta ``pagina_acompanhamento``). Aqui está como falar com ela:

1. ``ligar()`` confere o endereço e cadastra a chave da empresa. A primeira chave que chega fica
   sendo a da página, e sem ela ninguém publica nada.
2. ``publicar()`` põe no ar a ficha de um serviço (``motor.acompanhamento``) e ``tirar()`` tira.

``Ligacao`` é o que fica guardado: o endereço, a chave e o link de cada serviço. Quem decide a
hora de publicar é ``aplicativo.tela_acompanhamento``. Este módulo não usa o Flet.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import re
import secrets
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from functools import cache
from typing import Any
from urllib.parse import urlsplit

from aplicativo.rede import CONEXAO_SEGURA_FALHOU, certificado_recusado, contexto_seguro
from aplicativo.versao import VERSAO

QUEM_E_A_PAGINA = "goiano-vidros/acompanhamento"  # o mesmo de pagina_acompanhamento/src/fichas.js
TEMPO_LIMITE = 15  # segundos sem resposta até desistir
FORMATO_DA_CHAVE = re.compile(r"[A-Za-z0-9_-]{43}")

SEM_RESPOSTA = "Não consegui falar com a página. Confira a internet."
FORA_DO_AR = "A página não está respondendo agora."
CHAVE_RECUSADA = "A página não aceita mais a chave deste aparelho."
OUTRA_VERSAO = "A página na internet é de outra versão e precisa ser publicada de novo."
NAO_E_A_PAGINA = "Esse endereço não é o da página de acompanhamento."
JA_LIGADA = (
    "Esta página já está ligada a outro aparelho. Nele, abra Ajustes > Ligar outro aparelho e "
    "cole aqui o código que aparecer."
)


class ErroDaPagina(Exception):
    """A página não fez o que foi pedido (mensagem pronta para mostrar)."""

    def __init__(
        self, mensagem: str, *, temporario: bool = False, chave_recusada: bool = False
    ) -> None:
        super().__init__(mensagem)
        self.temporario = temporario  # vale a pena tentar de novo daqui a pouco
        self.chave_recusada = chave_recusada


# ---- o que fica guardado -----------------------------------------------------------------
@dataclass
class Link:
    """O link de um serviço."""

    codigo: str
    publicado: str = ""  # resumo da última ficha que a página recebeu


@dataclass
class Ligacao:
    """A página da empresa e os links que já existem (arquivo ``acompanhamento.json``)."""

    endereco: str = ""  # vazio: a página não está ligada
    chave: str = ""  # continua guardada ao desligar: a página só aceita esta
    links: dict[str, Link] = field(default_factory=dict)  # id do serviço → link
    a_tirar: list[str] = field(default_factory=list)  # códigos que falta tirar do ar
    copia: bool = False  # os dados também vão para a página (``aplicativo.sincronia``)

    @property
    def codigos(self) -> dict[str, str]:
        """Id do serviço → código do link dele."""
        return {chave: link.codigo for chave, link in self.links.items()}

    def link(self, id_servico: str) -> str:
        """O link do serviço, para mandar ao cliente (vazio se não tem)."""
        link = self.links.get(id_servico)
        return f"{self.endereco}/a/{link.codigo}" if link else ""

    @property
    def codigo_para_outro_aparelho(self) -> str:
        return f"{self.endereco}#{self.chave}"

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
        )


def nova_chave() -> str:
    return secrets.token_urlsafe(32)


def resumo(ficha: dict[str, Any]) -> str:
    """Muda se qualquer coisa que o cliente vê mudar."""
    texto = json.dumps(ficha, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode()).hexdigest()


def ler_endereco(texto: str) -> tuple[str, str]:
    """Separa o que a pessoa colou em endereço e chave.

    A chave só vem no código de "Ligar outro aparelho" (``https://endereço#chave``).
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
        raise ErroDaPagina("O código do outro aparelho veio cortado. Copie e cole ele inteiro.")
    protocolo = "http" if neste_computador else "https"
    return f"{protocolo}://{nome}" + (f":{porta}" if porta else ""), partes.fragment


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
    metodo: str, url: str, chave: str = "", corpo: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Faz um pedido à página e devolve a resposta dela."""
    cabecalhos = {"Accept": "application/json", "User-Agent": f"GoianoVidros/{VERSAO}"}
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
        with _conexao().open(pedido, timeout=TEMPO_LIMITE) as resposta:
            dados = json.load(resposta)
    except urllib.error.HTTPError as erro:
        erro.close()
        raise _traduzir(erro.code) from erro
    except (OSError, http.client.HTTPException) as erro:
        mensagem = CONEXAO_SEGURA_FALHOU if certificado_recusado(erro) else SEM_RESPOSTA
        raise ErroDaPagina(mensagem, temporario=True) from erro
    except ValueError as erro:  # não é a página: talvez o login de um Wi-Fi público
        raise ErroDaPagina(NAO_E_A_PAGINA, temporario=True) from erro
    if not isinstance(dados, dict):
        raise ErroDaPagina(NAO_E_A_PAGINA)
    return dados


def _traduzir(codigo: int) -> ErroDaPagina:
    if codigo == 401:
        return ErroDaPagina(CHAVE_RECUSADA, chave_recusada=True)
    if codigo == 409:
        return ErroDaPagina(OUTRA_VERSAO)
    if codigo == 429 or codigo >= 500:
        return ErroDaPagina(FORA_DO_AR, temporario=True)
    return ErroDaPagina(f"{NAO_E_A_PAGINA} (erro {codigo})")


def ligar(endereco: str, chave: str) -> None:
    """Confere o endereço e cadastra a chave. Pode repetir com a mesma chave."""
    # Primeiro sem a chave: ela não pode ir para um endereço errado.
    if pedir("GET", f"{endereco}/api").get("pagina") != QUEM_E_A_PAGINA:
        raise ErroDaPagina(NAO_E_A_PAGINA)
    try:
        pedir("POST", f"{endereco}/api/ligar", chave)
    except ErroDaPagina as erro:
        if erro.chave_recusada:
            raise ErroDaPagina(JA_LIGADA, chave_recusada=True) from erro
        raise


def publicar(endereco: str, chave: str, codigo: str, ficha: dict[str, Any]) -> None:
    pedir("PUT", f"{endereco}/api/a/{codigo}", chave, ficha)


def tirar(endereco: str, chave: str, codigo: str) -> None:
    pedir("DELETE", f"{endereco}/api/a/{codigo}", chave)
