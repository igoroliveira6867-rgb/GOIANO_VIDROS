"""Abre o aplicativo no celular Android simulado e confere, pela tela, o que só o Android mostra.

Uso (no workflow "APK Android", com o APK já instalado):

    python .github/testar_no_android.py br.com.goianovidros.goiano_vidros

1. A internet. No Android, o Python vai dentro do aplicativo e usa os certificados que vieram
   junto. Se eles faltarem, nenhum https funciona: nem os dados iguais nos aparelhos, nem o link do
   cliente, nem o botão de atualização. Para saber, o teste pede ao aplicativo para ligar a página
   do cliente num endereço que existe, mas é de outro site. "Não é o da página" quer dizer que ele
   falou com a internet. O celular simulado às vezes perde a conexão por um instante, por isso são
   três tentativas.
2. A cópia de segurança fora do aplicativo: as telas de salvar e de escolher um arquivo são do
   Android. O teste guarda uma cópia em Downloads e abre a mesma.
3. A mensagem da manutenção, que abre outro programa (aqui não tem o WhatsApp: é o navegador). O
   teste anota uma instalação antiga, manda a mensagem e volta: o cliente tem que estar entre os
   avisados, mesmo que o Android tenha fechado o aplicativo enquanto isso.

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
ROLAGENS = 12
DA_PARA_TOCAR = 12  # pontos: menos que isso é só a beirada do botão
ESPERAR_AVISO = 7  # segundos: o aviso de baixo tampa os botões até sumir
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
    altura: int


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
                altura=base - topo,
            )
        )
    return coisas


def tela() -> list[Coisa]:
    adb("shell", "rm", "-f", ARQUIVO_DA_TELA)
    adb("shell", "uiautomator", "dump", ARQUIVO_DA_TELA)
    return ler(adb("exec-out", "cat", ARQUIVO_DA_TELA))


def achar(vistas: list[Coisa], *textos: str, tipo: str = "") -> Coisa | None:
    """O que começa com um dos textos (e é deste tipo)."""
    achadas = [c for c in vistas if c.texto.startswith(textos) and c.tipo.endswith(tipo)]
    # O de texto mais curto: "Ligar" é o botão "Ligar", e não o "Ligar a página".
    return min(achadas, key=lambda coisa: len(coisa.texto), default=None)


def resumir(vistas: list[Coisa]) -> str:
    return " | ".join(coisa.texto.replace("\n", " ") for coisa in vistas if coisa.texto)


def esperar(*textos: str, tipo: str = "", segundos: int = ESPERA) -> Coisa:
    """Espera aparecer algo que começa com um dos textos (e que é deste tipo)."""
    vistas: list[Coisa] = []
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        vistas = tela() or vistas
        achada = achar(vistas, *textos, tipo=tipo)
        if achada:
            return achada
        time.sleep(1)
    na_tela = resumir(vistas)
    raise SystemExit(f"::error::Não apareceu {textos}{tipo} em {segundos} s. Na tela: {na_tela}")


def rolar_ate(texto: str) -> Coisa:
    """Rola a tela para baixo até aparecer o botão."""
    tamanho = adb("shell", "wm", "size").decode()  # "Physical size: 320x640"
    largura, altura = map(int, tamanho.split()[-1].split("x"))
    meio, de, para = largura // 2, altura * 6 // 10, altura * 4 // 10
    vistas: list[Coisa] = []
    for _ in range(ROLAGENS):
        vistas = tela() or vistas
        achada = achar(vistas, texto)
        if achada and achada.altura >= DA_PARA_TOCAR:
            return achada
        adb("shell", "input", "swipe", *map(str, (meio, de, meio, para, 600)))
        time.sleep(1)
    raise SystemExit(f"::error::Rolei e não achei {texto!r}. Na tela: {resumir(vistas)}")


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


def abrir(pacote: str) -> None:
    """Abre o aplicativo ou, se ele já estava aberto, traz de volta para a frente."""
    adb("shell", "monkey", "-p", pacote, "-c", "android.intent.category.LAUNCHER", "1")


def fechar_teclado() -> None:
    """O voltar do Android só fecha o teclado. Sem teclado aberto, ele sairia da tela."""
    if b"mInputShown=true" in adb("shell", "dumpsys", "input_method"):
        adb("shell", "input", "keyevent", "KEYCODE_BACK")
        time.sleep(2)


def testar(pacote: str) -> None:
    abrir(pacote)
    esperar("Calcular", segundos=ESPERA_ABRIR)
    fotografar("teste-android.png")
    print("O aplicativo abriu.")

    testar_manutencao(pacote)
    tocar(esperar("Ajustes"))
    testar_copia()
    testar_internet()


def testar_manutencao(pacote: str) -> None:
    """Anota uma instalação antiga e manda a mensagem da manutenção, que abre em outro programa."""
    tocar(esperar("Agenda"))
    tocar(esperar("Manutenção"))
    tocar(esperar("Anotar instalação antiga"))
    tocar(esperar("Janeiro"))  # do ano passado: no dia 1, já passou do prazo em qualquer época
    fotografar("teste-android-manutencao-1.png")
    tocar(esperar("1"))
    um_campo = esperar("", tipo="EditText")
    time.sleep(2)  # a tela ainda está entrando
    campos = [coisa for coisa in tela() if coisa.tipo == "EditText"] or [um_campo]
    tocar(min(campos, key=lambda campo: campo.y))  # o primeiro: "O que foi instalado"
    time.sleep(1)
    adb("shell", "input", "text", "Box")
    time.sleep(1)
    fechar_teclado()
    fotografar("teste-android-manutencao-2.png")
    tocar(rolar_ate("Guardar"))
    time.sleep(ESPERAR_AVISO)
    mandar = esperar("Mandar mensagem", tipo="Button")
    fotografar("teste-android-manutencao-3.png")
    tocar(mandar)
    time.sleep(ESPERAR_AVISO)
    fotografar("teste-android-manutencao-4.png")  # o navegador
    abrir(pacote)
    tocar(esperar("Agenda", segundos=ESPERA_ABRIR))
    tocar(esperar("Manutenção"))
    esperar("Marcar visita", tipo="Button")
    fotografar("teste-android-manutencao-5.png")
    print("Mandou a mensagem da manutenção, e o cliente passou para os avisados.")


def testar_copia() -> None:
    """Guarda uma cópia de segurança em Downloads e abre a mesma, pelas telas do Android."""
    tocar(esperar("Salvar ajustes"))  # num aparelho novo, sem isto não há nada para guardar
    time.sleep(ESPERAR_AVISO)
    tocar(rolar_ate("Guardar fora daqui"))
    salvar = esperar("SAVE", "Save", "SALVAR", "Salvar", tipo="Button")
    fotografar("teste-android-copia-1.png")
    tocar(salvar)
    esperar("Cópia guardada")
    fotografar("teste-android-copia-2.png")
    time.sleep(ESPERAR_AVISO)
    tocar(rolar_ate("Abrir uma de fora"))
    arquivo = esperar("Goiano Vidros 20")
    fotografar("teste-android-copia-3.png")
    tocar(arquivo)
    esperar("Está tudo igual a agora")
    fotografar("teste-android-copia-4.png")
    print("Guardou uma cópia de segurança fora do aplicativo e abriu a mesma.")
    tocar(esperar("Voltar"))


def testar_internet() -> None:
    tocar(rolar_ate("Ligar a página"))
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
