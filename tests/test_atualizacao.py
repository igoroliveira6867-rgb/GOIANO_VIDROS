"""Botão de atualização: leitura da resposta do GitHub e download do instalador."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import ssl
import tomllib
import urllib.error
from contextlib import contextmanager
from pathlib import Path

import pytest

from aplicativo import atualizacao
from aplicativo.atualizacao import (
    ATUALIZADO,
    NOVA,
    SEM_VERSOES,
    Arquivo,
    ErroAtualizacao,
    ambiente_limpo,
    baixar,
    comando_instalador,
    interpretar,
    numero_da_versao,
    procurar,
)
from aplicativo.versao import VERSAO

RAIZ = Path(__file__).resolve().parent.parent


class Resposta(io.BytesIO):
    def __init__(self, dados: bytes, headers: dict | None = None) -> None:
        super().__init__(dados)
        self.headers = headers or {}


def abridor(dados: bytes = b"", erro: Exception | None = None):
    chamadas: list[tuple[str, str]] = []

    @contextmanager
    def abrir(url: str, aceitar: str):
        chamadas.append((url, aceitar))
        if erro is not None:
            raise erro
        yield Resposta(dados, {"Content-Length": str(len(dados))})

    abrir.chamadas = chamadas
    return abrir


def release(tag: str = "v0.2.0", assets: list[dict] | None = None) -> dict:
    return {
        "tag_name": tag,
        "html_url": f"https://github.com/x/y/releases/tag/{tag}",
        "body": "Novidades: projetos estruturais.",
        "assets": assets
        if assets is not None
        else [
            {
                "name": "GoianoVidros-Instalador-0.2.0.exe",
                "browser_download_url": "https://github.com/x/y/releases/download/v0.2.0/a.exe",
                "size": 1234,
                "digest": "sha256:" + "ab" * 32,
            },
            {"name": "GoianoVidros-0.2.0-TESTE.apk", "browser_download_url": "u", "size": 1},
            {"name": "GoianoVidros-0.2.0.apk", "browser_download_url": "apk", "size": 2},
        ],
    }


def test_versao_igual_a_do_pyproject():
    with open(RAIZ / "pyproject.toml", "rb") as arquivo:
        assert tomllib.load(arquivo)["project"]["version"] == VERSAO


@pytest.mark.parametrize(
    ("texto", "numero"),
    [
        ("v0.2.0", (0, 2)),
        ("0.2", (0, 2)),
        ("V1.10.3", (1, 10, 3)),
        ("v2.0.0-beta", (2,)),
        ("", None),
        ("versao", None),
    ],
)
def test_numero_da_versao(texto, numero):
    assert numero_da_versao(texto) == numero


def test_ordem_das_versoes():
    assert numero_da_versao("0.10.0") > numero_da_versao("0.9.9")
    assert numero_da_versao("1.0") > numero_da_versao("0.99")
    assert numero_da_versao("0.1.1") > numero_da_versao("0.1")


def test_versao_nova_com_instalador_e_apk_assinado():
    busca = interpretar(release(), "0.1.0")
    assert busca.situacao == NOVA
    assert busca.versao == "0.2.0"
    assert busca.instalador == Arquivo(
        "GoianoVidros-Instalador-0.2.0.exe",
        "https://github.com/x/y/releases/download/v0.2.0/a.exe",
        1234,
        "ab" * 32,
    )
    assert busca.apk.nome == "GoianoVidros-0.2.0.apk"  # o -TESTE não serve
    assert busca.notas.startswith("Novidades")
    assert busca.pagina.endswith("/v0.2.0")


def test_versao_nova_ainda_sem_instalador():
    busca = interpretar(release(assets=[]), "0.1.0")
    assert busca.situacao == NOVA
    assert busca.instalador is None and busca.apk is None


@pytest.mark.parametrize("tag", ["v0.1.0", "v0.0.9", "0.1"])
def test_mesma_versao_ou_mais_velha(tag):
    assert interpretar(release(tag), "0.1.0").situacao == ATUALIZADO


def test_sem_versoes_e_tag_estranha():
    assert interpretar(None).situacao == SEM_VERSOES
    with pytest.raises(ErroAtualizacao):
        interpretar(release("ultima"), "0.1.0")


def test_procurar_pergunta_ao_github():
    abrir = abridor(json.dumps(release()).encode())
    busca = procurar("0.1.0", abrir=abrir)
    assert busca.situacao == NOVA
    assert abrir.chamadas == [(atualizacao.URL_ULTIMA_VERSAO, "application/vnd.github+json")]


def _erro_http(codigo: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(atualizacao.URL_ULTIMA_VERSAO, codigo, "x", {}, None)


def test_procurar_sem_nenhuma_versao_publicada():
    assert procurar("0.1.0", abrir=abridor(erro=_erro_http(404))).situacao == SEM_VERSOES


def test_procurar_com_limite_do_github():
    with pytest.raises(ErroAtualizacao) as erro:
        procurar("0.1.0", abrir=abridor(erro=_erro_http(403)))
    assert erro.value.limite


@pytest.mark.parametrize(
    "falha",
    [
        urllib.error.URLError("sem rede"),
        TimeoutError(),
        http.client.IncompleteRead(b"{"),  # a resposta veio cortada
        _erro_http(500),
    ],
)
def test_procurar_sem_internet(falha):
    with pytest.raises(ErroAtualizacao) as erro:
        procurar("0.1.0", abrir=abridor(erro=falha))
    assert not erro.value.limite


def test_procurar_com_o_certificado_recusado():
    recusado = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate has expired"))
    with pytest.raises(ErroAtualizacao, match="data e a hora"):
        procurar("0.1.0", abrir=abridor(erro=recusado))


def test_procurar_com_resposta_que_nao_e_json():
    with pytest.raises(ErroAtualizacao):
        procurar("0.1.0", abrir=abridor(b"<html>"))


def _arquivo(dados: bytes, **mudancas) -> Arquivo:
    valores = {
        "nome": "GoianoVidros-Instalador-0.2.0.exe",
        "url": "https://exemplo/a.exe",
        "tamanho": len(dados),
        "sha256": hashlib.sha256(dados).hexdigest(),
    }
    valores.update(mudancas)
    return Arquivo(**valores)


def test_baixar_confere_e_mostra_o_progresso(tmp_path):
    dados = bytes(range(256)) * 3000  # 768 kB: vários pedaços
    progresso: list[tuple[int, int]] = []
    caminho = baixar(
        _arquivo(dados),
        tmp_path,
        lambda baixados, total: progresso.append((baixados, total)),
        abrir=abridor(dados),
    )
    assert caminho == tmp_path / "GoianoVidros-Instalador-0.2.0.exe"
    assert caminho.read_bytes() == dados
    assert progresso[-1] == (len(dados), len(dados))
    assert len(progresso) > 1
    assert not list(tmp_path.glob("*.parcial"))


@pytest.mark.parametrize(
    "mudanca",
    [{"tamanho": 999_999}, {"sha256": "00" * 32}],
    ids=["tamanho errado", "sha256 errado"],
)
def test_baixar_recusa_arquivo_diferente(tmp_path, mudanca):
    dados = b"instalador"
    with pytest.raises(ErroAtualizacao):
        baixar(_arquivo(dados, **mudanca), tmp_path, abrir=abridor(dados))
    assert list(tmp_path.iterdir()) == []  # não sobra arquivo pela metade


@pytest.mark.parametrize("falha", [urllib.error.URLError("caiu"), http.client.IncompleteRead(b"x")])
def test_baixar_sem_internet_nao_deixa_lixo(tmp_path, falha):
    with pytest.raises(ErroAtualizacao):
        baixar(_arquivo(b"x"), tmp_path, abrir=abridor(erro=falha))
    assert list(tmp_path.iterdir()) == []


def test_baixar_recusa_nome_com_pasta(tmp_path):
    with pytest.raises(ErroAtualizacao):
        baixar(_arquivo(b"x", nome="../GoianoVidros.exe"), tmp_path, abrir=abridor(b"x"))


def test_comando_e_ambiente_do_instalador():
    assert comando_instalador(Path("C:/Temp/inst.exe"))[1:] == ["/S", "/ATUALIZAR"]
    ambiente = ambiente_limpo(
        {
            "PATH": "c:/windows",
            "LOCALAPPDATA": "c:/users/x/appdata/local",
            "FLET_APP_STORAGE_DATA": "x",
            "PYTHONHOME": "y",
            "GOIANO_TESTE_ATUALIZAR_COM": "z",
            "GOIANO_DADOS": "fica",
        }
    )
    assert ambiente == {
        "PATH": "c:/windows",
        "LOCALAPPDATA": "c:/users/x/appdata/local",
        "GOIANO_DADOS": "fica",
    }


def test_fora_do_windows_nao_instala_sozinho(monkeypatch):
    monkeypatch.setattr(atualizacao.sys, "platform", "linux")
    assert not atualizacao.pode_instalar_sozinho()
    with pytest.raises(ErroAtualizacao):
        atualizacao.abrir_instalador(Path("/tmp/inst.exe"))
