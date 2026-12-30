"""Cópias de segurança: como os dados estavam antes, para trazer de volta o que se perdeu.

O aplicativo guarda sozinho, neste aparelho (pasta ``copias``), como estava tudo:

* antes de mudar qualquer coisa, se já faz uma hora da última cópia;
* antes de excluir o que ainda não está em nenhuma das cópias que vão ficar;
* antes de ligar aos outros aparelhos e antes de trazer de volta de outra cópia.

As de hora em hora ficam um dia. A primeira de cada dia e as outras ficam 30 dias, e a primeira de
cada mês, um ano (``as_que_ficam``). A pessoa também pode guardar uma fora do aparelho: é o mesmo
arquivo (``empacotar``).

Uma cópia é um ``.zip`` com os arquivos de dados, sem os links dos clientes nem a chave da página da
empresa. Voltar atrás nunca apaga nada: ``diferencas`` diz o que não está aqui e o que está
diferente, a pessoa escolhe, e ``trazer`` põe só aquilo como estava.

Este módulo não usa o Flet.
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from collections.abc import Callable, Collection, Iterable
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from aplicativo.armazenamento import Armazenamento, gravar_inteiro
from aplicativo.sincronia import (
    TIPOS,
    UNICO,
    VERSAO_DOS_DADOS,
    Chegada,
    Copias,
    Dados,
    Registros,
    iguais,
    normalizar,
    por_id,
)
from aplicativo.versao import VERSAO

# Por que a cópia foi feita (vai no nome do arquivo).
HORA, EXCLUIR, LIGAR, TRAZER, FORA = "hora", "excluir", "ligar", "trazer", "fora"

ENTRE_UMA_E_OUTRA = timedelta(hours=1)
TODAS_POR = timedelta(days=1)
DIAS, MESES = 30, 12  # quantos dias e quantos meses com cópia

DESCRICAO = "copia.json"
QUEM_FEZ = "Goiano Vidros"
TAMANHO_NO_MAXIMO = 500_000_000  # depois de aberta; mais do que isso não é uma cópia
LISTAS = ("orcamentos", "projetos", "agenda")
LEIA_ME = """Cópia de segurança do aplicativo Goiano Vidros.

Para usar: no aplicativo, abra Ajustes > Cópias de segurança > Abrir uma de fora e escolha
este arquivo, sem abrir nem mudar nada nele.

Aqui estão os preços de custo e os dados dos clientes: não mande para ninguém de fora da empresa.
"""

NAO_E_COPIA = "Esse arquivo não é uma cópia de segurança do aplicativo."
COPIA_ESTRAGADA = "Essa cópia está estragada. Tente com outra."
COPIA_DO_FUTURO = (
    "Essa cópia é de uma versão mais nova do aplicativo. Atualize este primeiro: Ajustes > "
    "Procurar atualização."
)


class CopiaInvalida(Exception):
    """O arquivo não serve (mensagem pronta para mostrar)."""


@dataclass(frozen=True, order=True)
class Feita:
    """Uma cópia da pasta: quando e por quê."""

    em: datetime
    motivo: str = HORA

    @property
    def arquivo(self) -> str:
        return f"{self.em:%Y-%m-%d_%H%M%S}_{self.motivo}.zip"

    @classmethod
    def do_arquivo(cls, nome: str) -> Feita | None:
        partes = re.fullmatch(r"(\d{4}-\d\d-\d\d_\d{6})_([a-z]+)\.zip", nome)
        with suppress(ValueError):  # um dia que não existe: não fomos nós
            return partes and cls(datetime.strptime(partes[1], "%Y-%m-%d_%H%M%S"), partes[2])
        return None


@dataclass(frozen=True)
class Foto:
    """Os dados da empresa num instante."""

    feita: Feita
    quantos: dict[str, int]  # orçamentos, projetos e serviços
    arquivos: dict[str, bytes]

    @property
    def vazia(self) -> bool:
        """O aplicativo acabou de ser instalado: no máximo, o contador dos números."""
        return not self.arquivos.keys() - {"contador.json"}


@dataclass(frozen=True)
class CopiaAberta:
    """O que está dentro de uma cópia."""

    em: datetime
    registros: dict[str, Registros]  # por tipo


@dataclass(frozen=True)
class Diferenca:
    """Um registro da cópia que não está aqui, ou que está diferente."""

    tipo: str
    chave: str
    era: Dados  # como estava na cópia, com os números de orçamento de agora
    agora: Dados | None  # ``None``: não está aqui

    @property
    def qual(self) -> tuple[str, str]:
        return self.tipo, self.chave


# ---- a pasta deste aparelho -----------------------------------------------------------------
def _principais(feitas: Collection[Feita]) -> set[Feita]:
    """A primeira de cada dia e as feitas antes de um passo que alguém pode querer desfazer."""
    do_dia: dict[date, Feita] = {}
    for feita in sorted(feitas):
        do_dia.setdefault(feita.em.date(), feita)
    return {*do_dia.values(), *(feita for feita in feitas if feita.motivo != HORA)}


def as_que_ficam(feitas: Collection[Feita], agora: datetime) -> set[Feita]:
    """Com os anos, uma cópia por hora encheria o aparelho."""
    dias = sorted({feita.em.date() for feita in feitas})[-DIAS:]
    do_mes: dict[tuple[int, int], Feita] = {}
    for feita in sorted(feitas):
        do_mes.setdefault((feita.em.year, feita.em.month), feita)
    return {
        *(feita for feita in feitas if agora - feita.em < TODAS_POR),
        *(feita for feita in _principais(feitas) if feita.em.date() in dias),
        *list(do_mes.values())[-MESES:],
    }


class CopiasGuardadas:
    """As cópias que ficam neste aparelho."""

    def __init__(self, dados: Armazenamento) -> None:
        self.dados = dados
        self.pasta = dados.pasta / "copias"
        self.feitas: set[Feita] = set()
        if self.pasta.is_dir():
            for sobra in self.pasta.glob("*.tmp"):  # o aplicativo fechou no meio de uma
                with suppress(OSError):
                    sobra.unlink()
            nomes = os.listdir(self.pasta)
            self.feitas = {feita for nome in nomes if (feita := Feita.do_arquivo(nome))}

    def motivo(self, vao_sair: dict[str, Registros]) -> str:
        """Por que fazer uma cópia agora, antes de mudar os dados. Vazio: não precisa.

        ``vao_sair``: os registros que estão para ser excluídos, por tipo.
        """
        if not self._ja_tem(vao_sair):
            return EXCLUIR
        agora = datetime.now()
        # Se o relógio esteve adiantado, há cópias "do futuro": elas não contam.
        ultima = max((feita.em for feita in self.feitas if feita.em <= agora), default=None)
        return "" if ultima and agora - ultima < ENTRE_UMA_E_OUTRA else HORA

    def _ja_tem(self, vao_sair: dict[str, Registros]) -> bool:
        """Os registros estão, como são agora, na última cópia das que ficam mais tempo?"""
        if not any(vao_sair.values()):
            return True
        ultima = max(_principais(self.feitas), default=None)
        if ultima is None:
            return False
        try:
            guardados = self.abrir(ultima).registros
        except CopiaInvalida:
            return False
        return all(
            guardados[tipo].get(chave) == dados
            for tipo, registros in vao_sair.items()
            for chave, dados in registros.items()
        )

    def fotografar(self, motivo: str) -> Foto:
        """Os dados como estão agora, para ``empacotar``."""
        em = datetime.now().replace(microsecond=0)
        while em in {feita.em for feita in self.feitas}:  # duas no mesmo segundo: em ordem
            em += timedelta(seconds=1)
        quantos = {tipo: len(self.dados.registros(tipo)) for tipo in LISTAS}
        return Foto(Feita(em, motivo), quantos, self.dados.arquivos_da_empresa())

    def fazer(self, motivo: str) -> Callable[[], None]:
        """Fotografa na hora e devolve o que falta: comprimir, gravar e tirar as velhas.

        É a parte demorada, e pode ser em outra linha de execução (``asyncio.to_thread``): os dados
        já podem mudar.
        """
        foto = self.fotografar(motivo)
        if foto.vazia:
            return lambda: None
        antes, self.feitas = self.feitas, as_que_ficam({*self.feitas, foto.feita}, foto.feita.em)
        saem = antes - self.feitas

        def gravar() -> None:
            self.pasta.mkdir(exist_ok=True)
            gravar_inteiro(self.pasta / foto.feita.arquivo, empacotar(foto))
            for velha in saem:
                with suppress(OSError):  # o antivírus está olhando: sai na próxima
                    (self.pasta / velha.arquivo).unlink()

        return gravar

    def listar(self) -> list[tuple[Feita, dict[str, int]]]:
        """Da mais nova para a mais antiga, com quantos registros cada uma tem."""
        lista = []
        for feita in sorted(self.feitas, reverse=True):
            try:
                with zipfile.ZipFile(self.pasta / feita.arquivo) as pacote:
                    lista.append((feita, _ler_descricao(pacote)["quantos"]))
            except (OSError, KeyError, zipfile.BadZipFile, CopiaInvalida):
                continue  # não chegou a ser gravada (o disco encheu), ou se estragou
        return lista

    def abrir(self, feita: Feita) -> CopiaAberta:
        try:
            conteudo = (self.pasta / feita.arquivo).read_bytes()
        except OSError as erro:
            raise CopiaInvalida(COPIA_ESTRAGADA) from erro
        return abrir(conteudo)


# ---- o arquivo ------------------------------------------------------------------------------
def empacotar(foto: Foto) -> bytes:
    descricao = {
        "aplicativo": QUEM_FEZ,
        "versao": VERSAO,
        "formato": VERSAO_DOS_DADOS,
        "feita_em": foto.feita.em.isoformat(),
        "motivo": foto.feita.motivo,
        "quantos": foto.quantos,
    }
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as pacote:
        pacote.writestr("LEIA-ME.txt", LEIA_ME)
        pacote.writestr(DESCRICAO, json.dumps(descricao, ensure_ascii=False, indent=2))
        for nome, conteudo in foto.arquivos.items():
            pacote.writestr(nome, conteudo)
    return saida.getvalue()


def _ler_descricao(pacote: zipfile.ZipFile) -> dict[str, Any]:
    try:
        descricao = json.loads(pacote.read(DESCRICAO))
    except (KeyError, ValueError) as erro:
        raise CopiaInvalida(NAO_E_COPIA) from erro
    if not isinstance(descricao, dict) or descricao.get("aplicativo") != QUEM_FEZ:
        raise CopiaInvalida(NAO_E_COPIA)
    return descricao


def abrir(conteudo: bytes) -> CopiaAberta:
    """Lê uma cópia (da pasta ou de fora). ``CopiaInvalida`` se o arquivo não serve."""
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
            if sum(parte.file_size for parte in pacote.infolist()) > TAMANHO_NO_MAXIMO:
                raise CopiaInvalida(NAO_E_COPIA)
            descricao = _ler_descricao(pacote)
            if descricao["formato"] > VERSAO_DOS_DADOS:
                raise CopiaInvalida(COPIA_DO_FUTURO)
            registros: dict[str, Registros] = {}
            for tipo in TIPOS:
                nome = f"{tipo}.json"
                tem = nome in pacote.namelist()
                registros[tipo] = por_id(tipo, json.loads(pacote.read(nome)) if tem else None)
            return CopiaAberta(datetime.fromisoformat(descricao["feita_em"]), registros)
    except CopiaInvalida:
        raise
    except Exception as erro:  # veio de fora: pode ter qualquer coisa dentro
        e_zip = conteudo.startswith(b"PK")
        raise CopiaInvalida(COPIA_ESTRAGADA if e_zip else NAO_E_COPIA) from erro


# ---- voltar atrás ---------------------------------------------------------------------------
class _Numeros:
    """Os números de orçamento da cópia, como são aqui.

    Eles podem ter mudado ao juntar os aparelhos. E a cópia pode ser de um aparelho que nunca se
    ligou a este: aí, o mesmo número pode ser de outro orçamento.
    """

    def __init__(
        self, copia: CopiaAberta, daqui: Registros, trazidos: Collection[str] = (), ultimo: int = 0
    ) -> None:
        """``trazidos``: os ids dos orçamentos que vão voltar. ``ultimo``: o último número usado."""
        self._daqui = {dados["numero"] for dados in daqui.values()}
        da_copia = copia.registros["orcamentos"]
        ultimo = max(ultimo, *self._daqui, *(da_copia[chave]["numero"] for chave in trazidos), 0)
        self.novos: dict[int, int] = {}  # dos trazidos: o que era → o que ficou
        self._ficou: dict[int, int] = {}
        for chave, dados in sorted(da_copia.items(), key=lambda par: par[1]["numero"]):
            numero = dados["numero"]
            if chave in daqui:
                self._ficou[numero] = daqui[chave]["numero"]
            elif numero not in self._daqui:
                self._ficou[numero] = numero
            elif chave in trazidos:
                ultimo += 1
                self._ficou[numero] = self.novos[numero] = ultimo
        self.ultimo = ultimo

    def aqui(self, numero: int) -> int:
        """0: aquele orçamento não está aqui, e o número é de outro."""
        return self._ficou.get(numero, 0 if numero in self._daqui else numero)

    def acertar(self, tipo: str, era: Dados, agora: Dados | None) -> Dados:
        """O registro da cópia, com os números daqui."""
        era = normalizar(tipo, era)
        if tipo == "orcamentos":
            numero = era["numero"]
            if agora is not None:
                agora = normalizar(tipo, agora)
                era |= {"numero": agora["numero"], "numero_antigo": agora["numero_antigo"]}
            elif numero in self.novos:
                antigo = era["numero_antigo"] or numero
                era |= {"numero": self.novos[numero], "numero_antigo": antigo}
        elif tipo in ("projetos", "agenda"):
            era["orcamento"] = self.aqui(era["orcamento"])
        return era


_ORDEM = ("precos", "regras", "empresa", *LISTAS)


def diferencas(dados: Armazenamento, copia: CopiaAberta) -> list[Diferenca]:
    """O que está na cópia e não está aqui, ou não está igual. Orçamentos: dos novos aos velhos."""
    lista = []
    try:
        numeros = _Numeros(copia, dados.registros("orcamentos"))
        for tipo in _ORDEM:
            daqui = dados.registros(tipo)
            for chave, guardado in copia.registros[tipo].items():
                agora = daqui.get(chave)
                if guardado == agora:
                    continue
                era = numeros.acertar(tipo, guardado, agora)
                if agora is None or not iguais(tipo, agora, era):
                    lista.append(Diferenca(tipo, chave, era, agora))
        lista.sort(key=lambda d: (_ORDEM.index(d.tipo), -d.era.get("numero", 0)))
    except (KeyError, TypeError, ValueError, AttributeError) as erro:
        raise CopiaInvalida(COPIA_ESTRAGADA) from erro
    return lista


def trazer(
    dados: Armazenamento, copia: CopiaAberta, escolhidos: Iterable[tuple[str, str]]
) -> Chegada:
    """Põe os registros escolhidos (tipo e id) como estavam na cópia.

    Para os outros aparelhos, é como se a pessoa tivesse mudado cada um agora.
    """
    chegada = Chegada(mudaram=set(escolhidos))
    with dados.copias() as copias:
        _trazer(copias, copia, chegada)
    dados.mudou(*{tipo for tipo, _ in chegada.mudaram})
    return chegada


def _trazer(copias: Copias, copia: CopiaAberta, chegada: Chegada) -> None:
    aparelho = copias.aparelho
    nenhum = {"ultimo_numero": 0}
    contador = aparelho["contador"].get(UNICO, nenhum)["ultimo_numero"]
    ultimo = max(contador, copia.registros["contador"].get(UNICO, nenhum)["ultimo_numero"])
    trazidos = {chave for tipo, chave in chegada.mudaram if tipo == "orcamentos"}
    numeros = _Numeros(copia, aparelho["orcamentos"], trazidos, ultimo)
    agora = datetime.now().isoformat(timespec="seconds")
    for tipo, chave in chegada.mudaram:
        era = numeros.acertar(tipo, copia.registros[tipo][chave], aparelho[tipo].get(chave))
        aparelho.por(tipo, chave, {**era, "alterado_em": agora})
        copias.esquecer_exclusao(tipo, chave)
    chegada.renumerados = numeros.novos
    if trazidos and numeros.ultimo > contador:
        aparelho.por("contador", UNICO, {"ultimo_numero": numeros.ultimo})
        chegada.mudaram.add(("contador", UNICO))
