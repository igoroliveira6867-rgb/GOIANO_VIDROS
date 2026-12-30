"""Abre o aplicativo no celular Android simulado e confere, pela tela, se ele fala com a internet.

Uso (no workflow "APK Android", com o APK já instalado):

    python .github/testar_no_android.py br.com.goianovidros.goiano_vidros

No Android, o Python vai dentro do aplicativo e usa os certificados que vieram junto. Se eles
faltarem, nenhum https funciona: nem o link do cliente, nem o botão de atualização. Para saber, o
teste pede ao aplicativo para ligar a página do cliente num endereço que existe, mas é de outro
site. "Não é o da página" quer dizer que ele falou com a internet. O celular simulado às vezes
perde a conexão por um instante, por isso são três tentativas.

Deixa os prints em ``teste-android*.png`` e as mensagens do celular em ``logcat.txt``.
"""

from __future__ import annotations

import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

ESPERA_ABRIR = 180  # segundos: na primeira vez o aplicativo ainda descompacta o Python
ESPERA = 45
TENTATIVAS = 3
ARQUIVO_DA_TELA = "/sdcard/tela.xml"

OUTRO_SITE = "api.github.com"
FALOU = "Esse endereço não é o da página"  # aplicativo.acompanhamento.NAO_E_A_PAGINA
NAO_FALOU = (
    "Não consegui falar com a página",  # aplicativo.acompanhamento.SEM_RESPOSTA
    "A conexão segura com a internet falhou",  # aplicativo.rede.CONEXAO_SEGURA_FALHOU
)


@dataclass(frozen=True)
class Coisa:
    """Algo que aparece na tela."""

    texto: str
    tipo: str
    x: int
    y: int


def adb(*comando: str) -> bytes:
    return subprocess.run(["adb", *comando], capture_output=True, timeout=90).stdout


def ler(xml: bytes) -> list[Coisa]:
    """O que um leitor de tela falaria, com o ponto onde tocar em cada coisa."""
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError:  # a tela ainda estava mexendo e o Android não respondeu
        return []
    coisas = []
    for no in raiz.iter("node"):
        textos = (no.get(nome) for nome in ("content-desc", "text", "hint"))
        esquerda, topo, direita, base = (
            int(numero)
            for numero in no.get("bounds", "[0,0][0,0]")[1:-1].replace("][", ",").split(",")
        )
        coisas.append(
            Coisa(
                texto="\n".join(texto for texto in textos if texto),
                tipo=no.get("class", "").rpartition(".")[2],
                x=(esquerda + direita) // 2,
                y=(topo + base) // 2,
            )
        )
    return coisas


def tela() -> list[Coisa]:
    adb("shell", "rm", "-f", ARQUIVO_DA_TELA)
    adb("shell", "uiautomator", "dump", ARQUIVO_DA_TELA)
    return ler(adb("exec-out", "cat", ARQUIVO_DA_TELA))


def esperar(*textos: str, tipo: str = "", segundos: int = ESPERA) -> Coisa:
    """Espera aparecer algo que começa com um dos textos (e que é deste tipo)."""
    vistas: list[Coisa] = []
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        vistas = tela() or vistas
        achadas = [c for c in vistas if c.texto.startswith(textos) and c.tipo.endswith(tipo)]
        if achadas:  # "Ligar" é o botão "Ligar", e não o "Ligar a página"
            return min(achadas, key=lambda coisa: len(coisa.texto))
        time.sleep(1)
    na_tela = " | ".join(coisa.texto.replace("\n", " ") for coisa in vistas if coisa.texto)
    raise SystemExit(f"::error::Não apareceu {textos}{tipo} em {segundos} s. Na tela: {na_tela}")


def tocar(coisa: Coisa) -> None:
    adb("shell", "input", "tap", str(coisa.x), str(coisa.y))


def escrever(texto: str) -> None:
    """Troca o que está no campo de texto. Só segue se ele ficou exatamente assim.

    O campo já vem com o endereço da página de verdade da empresa, e o teste nunca pode ligar nela.
    """
    tocar(esperar("", tipo="EditText"))
    adb("shell", "input", "keyevent", "KEYCODE_MOVE_END", *["KEYCODE_DEL"] * 60)
    adb("shell", "input", "text", texto)
    time.sleep(2)
    escrito = esperar(texto, tipo="EditText").texto.splitlines()[0]
    if escrito != texto:
        raise SystemExit(f"::error::No campo ficou escrito {escrito!r}, e não {texto!r}.")


def fotografar(nome: str) -> None:
    Path(nome).write_bytes(adb("exec-out", "screencap", "-p"))


def testar(pacote: str) -> None:
    adb("shell", "monkey", "-p", pacote, "-c", "android.intent.category.LAUNCHER", "1")
    esperar("Calcular", segundos=ESPERA_ABRIR)
    fotografar("teste-android.png")
    print("O aplicativo abriu.")

    tocar(esperar("Ajustes"))
    tocar(esperar("Ligar a página"))
    esperar("Ligar a página do cliente")
    escrever(OUTRO_SITE)
    fotografar("teste-android-digitando.png")
    for tentativa in range(1, TENTATIVAS + 1):
        tocar(esperar("Ligar"))
        time.sleep(2)  # o erro da tentativa anterior sai da tela
        resposta = esperar(FALOU, *NAO_FALOU)
        fotografar(f"teste-android-internet-{tentativa}.png")
        if resposta.texto.startswith(FALOU):
            print("O aplicativo falou com a internet (https).")
            return
        print(f"Tentativa {tentativa}: {resposta.texto}")
        time.sleep(10)
    raise SystemExit("::error::No Android, o aplicativo ficou sem internet.")


if __name__ == "__main__":
    pacote = sys.argv[1]
    try:
        testar(pacote)
    finally:
        fotografar("teste-android-fim.png")
        Path("logcat.txt").write_bytes(adb("logcat", "-d", "-t", "3000"))
    if not adb("shell", "pidof", pacote).strip():
        raise SystemExit("::error::O aplicativo fechou sozinho.")
