"""Atualização do aplicativo pelo GitHub (página Releases do repositório).

1. ``procurar()`` pergunta ao GitHub qual é a última versão publicada em Releases
   e compara com a versão instalada (``aplicativo.versao.VERSAO``).
2. ``baixar()`` baixa o instalador do Windows dessa versão para a pasta temporária
   e confere o tamanho e o SHA-256 que o GitHub informa.
3. ``abrir_instalador()`` abre o instalador com ``/S /ATUALIZAR``: ele espera o
   aplicativo fechar, instala sem perguntar nada e abre o aplicativo de novo.
   Os orçamentos e preços ficam em AppData e não são tocados.

Uma versão só aparece aqui depois de publicada em Releases com a tag ``v`` +
versão (ex.: ``v0.2.0``). O workflow "Instalador Windows" anexa o instalador
uns 10 minutos depois.

Este módulo não usa o Flet; a parte da tela fica em ``aplicativo.tela_atualizacao``.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from aplicativo.rede import CONEXAO_SEGURA_FALHOU, certificado_recusado
from aplicativo.versao import VERSAO

REPOSITORIO = "igoroliveira6867-rgb/GOIANO_VIDROS"
URL_ULTIMA_VERSAO = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
URL_VERSOES = f"https://github.com/{REPOSITORIO}/releases"
PADRAO_INSTALADOR = re.compile(r"GoianoVidros-Instalador-[0-9][0-9A-Za-z.\-]*\.exe")
PADRAO_APK = re.compile(r"GoianoVidros-[0-9][0-9.]*\.apk")  # o assinado (sem "-TESTE")
TEMPO_LIMITE = 30  # segundos sem resposta até desistir

# Situações da busca
ATUALIZADO = "atualizado"
NOVA = "nova"
SEM_VERSOES = "sem_versoes"

# Opção do instalador (goiano_vidros.nsi) para a atualização feita pelo aplicativo
OPCAO_ATUALIZAR = "/ATUALIZAR"

Abridor = Callable[[str, str], AbstractContextManager[IO[bytes]]]

# Sem internet, resposta cortada no meio ou que não é do GitHub (Wi-Fi com tela de login)
FALHAS_DE_REDE = (OSError, http.client.HTTPException, ValueError)


class ErroAtualizacao(Exception):
    """Falha ao procurar ou baixar a atualização (mensagem pronta para mostrar)."""

    def __init__(self, mensagem: str, *, limite: bool = False) -> None:
        super().__init__(mensagem)
        self.limite = limite  # o GitHub pediu para esperar (muitas consultas)


@dataclass(frozen=True)
class Arquivo:
    """Um arquivo anexado à versão no GitHub."""

    nome: str
    url: str
    tamanho: int = 0
    sha256: str = ""


@dataclass(frozen=True)
class Busca:
    """Resultado da procura por atualização."""

    situacao: str  # ATUALIZADO, NOVA ou SEM_VERSOES
    versao: str = ""  # a última versão publicada, sem o "v" (ex.: "0.2.0")
    pagina: str = URL_VERSOES  # página da versão no GitHub
    notas: str = ""  # texto da versão
    instalador: Arquivo | None = None  # instalador do Windows
    apk: Arquivo | None = None  # APK do Android (só o assinado)


def numero_da_versao(texto: str) -> tuple[int, ...] | None:
    """``"v0.10.2"`` → ``(0, 10, 2)``. ``"0.2"`` e ``"0.2.0"`` dão o mesmo número."""
    achou = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", texto or "")
    if not achou:
        return None
    numeros = [int(parte) for parte in achou.group(1).split(".")]
    while len(numeros) > 1 and numeros[-1] == 0:
        numeros.pop()
    return tuple(numeros)


def _arquivo(dados: dict) -> Arquivo:
    resumo = str(dados.get("digest") or "")
    return Arquivo(
        nome=str(dados.get("name") or ""),
        url=str(dados.get("browser_download_url") or ""),
        tamanho=int(dados.get("size") or 0),
        sha256=resumo.removeprefix("sha256:").lower() if resumo.startswith("sha256:") else "",
    )


def interpretar(dados: dict | None, versao_atual: str = VERSAO) -> Busca:
    """Transforma a resposta do GitHub (``releases/latest``) numa ``Busca``."""
    if not dados:
        return Busca(SEM_VERSOES)
    tag = str(dados.get("tag_name") or "")
    publicada = numero_da_versao(tag)
    atual = numero_da_versao(versao_atual)
    if publicada is None or atual is None:
        raise ErroAtualizacao(f"A versão publicada no GitHub tem um nome estranho: {tag!r}.")
    versao = tag.strip().lstrip("vV")
    pagina = str(dados.get("html_url") or URL_VERSOES)
    if publicada <= atual:
        return Busca(ATUALIZADO, versao, pagina)
    arquivos = [_arquivo(item) for item in dados.get("assets") or []]
    return Busca(
        NOVA,
        versao,
        pagina,
        notas=str(dados.get("body") or "").strip(),
        instalador=next((a for a in arquivos if PADRAO_INSTALADOR.fullmatch(a.nome)), None),
        apk=next((a for a in arquivos if PADRAO_APK.fullmatch(a.nome)), None),
    )


def _contexto_ssl() -> ssl.SSLContext:
    # No Windows usa os certificados do próprio Windows.
    return ssl.create_default_context()


def abrir_url(url: str, aceitar: str) -> AbstractContextManager[IO[bytes]]:
    """Abre um endereço do GitHub (segue os redirecionamentos do download)."""
    pedido = urllib.request.Request(
        url,
        headers={
            "Accept": aceitar,
            "User-Agent": f"GoianoVidros/{VERSAO}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    return urllib.request.urlopen(pedido, timeout=TEMPO_LIMITE, context=_contexto_ssl())


def procurar(versao_atual: str = VERSAO, abrir: Abridor = abrir_url) -> Busca:
    """Procura no GitHub uma versão mais nova que ``versao_atual``."""
    try:
        with abrir(URL_ULTIMA_VERSAO, "application/vnd.github+json") as resposta:
            dados = json.load(resposta)
    except urllib.error.HTTPError as erro:
        if erro.code == 404:  # nenhuma versão publicada ainda
            return Busca(SEM_VERSOES)
        if erro.code in (403, 429):
            raise ErroAtualizacao(
                "O GitHub pediu para esperar um pouco (muitas consultas). "
                "Tente de novo daqui a uma hora.",
                limite=True,
            ) from erro
        raise ErroAtualizacao(
            f"O GitHub respondeu com erro {erro.code}. Tente de novo mais tarde."
        ) from erro
    except FALHAS_DE_REDE as erro:
        raise ErroAtualizacao(
            CONEXAO_SEGURA_FALHOU
            if certificado_recusado(erro)
            else "Não foi possível falar com o GitHub. Confira a internet e tente de novo."
        ) from erro
    if not isinstance(dados, dict):
        raise ErroAtualizacao("O GitHub mandou uma resposta inesperada. Tente mais tarde.")
    return interpretar(dados, versao_atual)


def pasta_downloads() -> Path:
    return Path(tempfile.gettempdir()) / "GoianoVidros-atualizacao"


def baixar(
    arquivo: Arquivo,
    pasta: Path | None = None,
    ao_progredir: Callable[[int, int], None] | None = None,
    abrir: Abridor = abrir_url,
) -> Path:
    """Baixa o arquivo e confere tamanho e SHA-256. Devolve o caminho dele.

    ``ao_progredir(baixados, total)`` é chamado a cada pedaço (``total`` 0 = não se sabe).
    """
    nome = Path(arquivo.nome).name
    if not nome or nome != arquivo.nome:
        raise ErroAtualizacao("Nome de arquivo inválido na versão do GitHub.")
    pasta = Path(pasta) if pasta else pasta_downloads()
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / nome
    parcial = pasta / f"{nome}.parcial"
    soma = hashlib.sha256()
    baixados = 0
    try:
        with abrir(arquivo.url, "application/octet-stream") as resposta:
            total = arquivo.tamanho or int(resposta.headers.get("Content-Length") or 0)
            with open(parcial, "wb") as saida:
                while bloco := resposta.read(256 * 1024):
                    saida.write(bloco)
                    soma.update(bloco)
                    baixados += len(bloco)
                    if ao_progredir:
                        ao_progredir(baixados, total)
    except FALHAS_DE_REDE as erro:
        parcial.unlink(missing_ok=True)
        raise ErroAtualizacao(
            "O download parou no meio. Confira a internet e tente de novo."
        ) from erro
    if arquivo.tamanho and baixados != arquivo.tamanho:
        parcial.unlink(missing_ok=True)
        raise ErroAtualizacao("O arquivo veio incompleto. Tente de novo.")
    if arquivo.sha256 and soma.hexdigest() != arquivo.sha256:
        parcial.unlink(missing_ok=True)
        raise ErroAtualizacao("O arquivo baixado veio diferente do publicado. Tente de novo.")
    os.replace(parcial, destino)
    return destino


def pode_instalar_sozinho() -> bool:
    """Verdadeiro no aplicativo instalado no Windows (não no ``flet run`` de quem programa)."""
    return sys.platform == "win32" and bool(os.environ.get("FLET_APP_STORAGE_DATA"))


def comando_instalador(instalador: Path) -> list[str]:
    return [str(instalador), "/S", OPCAO_ATUALIZAR]


def ambiente_limpo(ambiente: dict[str, str] | None = None) -> dict[str, str]:
    """Variáveis de ambiente para o instalador (e o aplicativo que ele reabre).

    Tira as do Flet e do Python deste aplicativo (o novo cria as dele) e as dos
    testes automáticos, para o aplicativo reaberto não repetir o teste.
    """
    ambiente = dict(os.environ if ambiente is None else ambiente)
    prefixos = ("FLET_", "PYTHON", "GOIANO_TESTE_")
    return {
        chave: valor for chave, valor in ambiente.items() if not chave.upper().startswith(prefixos)
    }


def abrir_instalador(instalador: Path) -> None:
    """Abre o instalador em modo de atualização. Logo depois o aplicativo deve fechar."""
    if sys.platform != "win32":
        raise ErroAtualizacao("A atualização automática só funciona no Windows.")
    separado = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    fora_do_grupo = 0x01000000  # CREATE_BREAKAWAY_FROM_JOB: sobrevive ao aplicativo
    for opcoes in (separado | fora_do_grupo, separado):
        try:
            subprocess.Popen(
                comando_instalador(instalador),
                creationflags=opcoes,
                close_fds=True,
                cwd=str(instalador.parent),
                env=ambiente_limpo(),
            )
            return
        except OSError:
            continue
    raise ErroAtualizacao("Não foi possível abrir o instalador baixado.")
