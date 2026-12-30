"""Os dados iguais em todos os aparelhos da empresa: como juntar sem perder nada.

Cada aparelho continua com os arquivos dele e funciona sem internet. A cópia da empresa fica na
página (``pagina_acompanhamento``), e cada aparelho conversa só com ela:

1. ele manda o que mudou aqui e diz até onde já recebeu (``desde``);
2. a página só aceita de quem está em dia. Se outro aparelho mudou alguma coisa antes, ela
   devolve o que mudou; este junta com o dele e manda de novo.

Quem diz o que mudou de cada lado é a **base**: como cada registro estava na última vez em que
este aparelho e a página ficaram iguais. Com ela:

* campos diferentes do mesmo registro, mudados em dois aparelhos, ficam os dois;
* o mesmo campo mudado nos dois: fica o mais novo, e a pessoa é avisada;
* excluir só vale se ninguém mexeu no registro enquanto isso;
* o registro que sumiu sem ser excluído (arquivo estragado) volta da base.

Este módulo não usa o Flet nem o disco: quem lê e grava é ``aplicativo.armazenamento``, e quem
decide a hora é ``aplicativo.tela_sincronia``.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, TypeVar

from motor import Empresa, ItemOrcamento, Orcamento, Regras, TabelaPrecos
from motor.agenda import Servico
from motor.estrutura import Projeto
from motor.ids import novo_id

if TYPE_CHECKING:
    from aplicativo.armazenamento import Armazenamento

# Mudou o que é gravado em qualquer registro (um campo novo, por exemplo)? Aumente: um aplicativo
# antigo apagaria o campo que não conhece, então a página passa a recusar os que ficaram para trás
# até serem atualizados. Há um teste que confere.
VERSAO_DOS_DADOS = 1

# Nesta ordem na hora de mandar: os números já usados primeiro, e o orçamento antes do serviço e
# do projeto que apontam para ele.
TIPOS = ("contador", "orcamentos", "projetos", "agenda", "links", "precos", "regras", "empresa")
UNICOS = ("contador", "precos", "regras", "empresa")  # um registro só para a empresa toda
UNICO = "empresa"  # o id deles
DE_ESCOLHER = ("precos", "regras", "empresa")  # ao ligar um aparelho que já tem os dele
DA_EMPRESA, DESTE_APARELHO = "empresa", "aparelho"  # as escolhas

LETRAS_POR_ENVIO = 400_000  # o que passar disso vai em mais de uma vez

Dados = dict[str, Any]
Registros = dict[str, Dados]  # id → dados, de um tipo só
Mudanca = tuple[str, str, Dados | None]  # tipo, id e os dados (``None``: foi excluído)
Modelo = TypeVar("Modelo", TabelaPrecos, Regras, Empresa, ItemOrcamento)


# ---- um registro -------------------------------------------------------------------------
def _com_a_hora(ler: Callable[[Dados], Any]) -> Callable[[Dados], Dados]:
    """Preços, regras e empresa: a hora em que foram salvos fica junto, fora do modelo."""
    return lambda dados: {
        **ler(dados).para_dict(),
        "alterado_em": str(dados.get("alterado_em", "")),
    }


_NORMALIZAR: dict[str, Callable[[Dados], Dados]] = {
    "contador": lambda dados: {"ultimo_numero": int(dados.get("ultimo_numero", 0))},
    "orcamentos": lambda dados: Orcamento.de_dict(dados).para_dict(),
    "projetos": lambda dados: Projeto.de_dict(dados).para_dict(),
    "agenda": lambda dados: Servico.de_dict(dados).para_dict(),
    "links": lambda dados: {"codigo": str(dados["codigo"])},
    "precos": _com_a_hora(TabelaPrecos.de_dict),
    "regras": _com_a_hora(Regras.de_dict),
    "empresa": _com_a_hora(Empresa.de_dict),
}
# Campos que só fazem sentido juntos: não se pega um de cada aparelho.
_JUNTOS: dict[str, tuple[tuple[str, ...], ...]] = {
    "agenda": (("fase", "historico"), ("data", "hora")),
    "item": (("modelo", "medidas", "projeto"),),
}


def normalizar(tipo: str, dados: Dados) -> Dados:
    """O registro do jeito que esta versão do aplicativo grava."""
    return _NORMALIZAR[tipo](dados)


def por_id(tipo: str, conteudo: Any) -> Registros:
    """Os registros que estão num arquivo de dados (``None``: ele não existe)."""
    if tipo in UNICOS:
        return {UNICO: conteudo} if conteudo else {}
    itens = [item for item in conteudo or [] if isinstance(item, dict)]
    com_id = [item if item.get("id") else normalizar(tipo, item) for item in itens]
    return {item["id"]: item for item in com_id}


def iguais(tipo: str, um: Dados, outro: Dados) -> bool:
    """O conteúdo é o mesmo, ainda que salvo em horas diferentes (pôs um item e tirou)."""
    if um == outro:
        return True
    um, outro = normalizar(tipo, um), normalizar(tipo, outro)
    return {**um, "alterado_em": ""} == {**outro, "alterado_em": ""}


def nome_do_registro(tipo: str, dados: Dados) -> str:
    """Para os avisos: "o orçamento nº 12 (Maria)"."""
    if tipo == "orcamentos":
        cliente = dados["cliente"]["nome"]
        return f"o orçamento nº {dados['numero']}" + (f" ({cliente})" if cliente else "")
    if tipo == "projetos":
        return f"o projeto “{dados['nome']}”"
    if tipo == "agenda":
        return f"o serviço de {dados['cliente']['nome'] or 'um cliente'} na agenda"
    return {"precos": "a tabela de preços", "regras": "os ajustes"}.get(tipo, "os dados da empresa")


# ---- juntar os dois lados -----------------------------------------------------------------
_FALTA = object()  # deste lado o campo não existe


@dataclass(frozen=True)
class Disputa:
    """O mesmo campo mudado em dois aparelhos: ficou o que foi salvo por último."""

    campo: str  # "observacoes", "itens[ab12].quantidade"
    ficou: Any
    saiu: Any
    registro: str = ""  # "o orçamento nº 12 (Maria)"


def _juntar(
    base: Any, meu: Any, outro: Any, meu_vence: bool, disputas: list[Disputa], onde: str
) -> Any:
    """As mudanças dos dois lados num valor só. Em ``disputas``, os campos em que não deu."""
    if meu == outro or outro == base:
        return meu
    if meu == base:
        return outro
    if isinstance(meu, dict) and isinstance(outro, dict):
        antes = base if isinstance(base, dict) else {}
        junto = {}
        for campo in {**outro, **meu}:
            valor = _juntar(
                antes.get(campo, _FALTA),
                meu.get(campo, _FALTA),
                outro.get(campo, _FALTA),
                meu_vence,
                disputas,
                f"{onde}.{campo}" if onde else campo,
            )
            if valor is not _FALTA:
                junto[campo] = valor
        return junto
    if _tem_ids(meu) and _tem_ids(outro):
        antes = base if _tem_ids(base) else []
        return _juntar_listas(antes, meu, outro, meu_vence, disputas, onde)
    if meu is _FALTA or outro is _FALTA:
        # Um lado tirou e o outro mudou (a ferragem criada tem o nome num lugar e o preço em
        # outro): sai de todos, para não voltar pela metade.
        return _FALTA
    ficou, saiu = (meu, outro) if meu_vence else (outro, meu)
    disputas.append(Disputa(onde, ficou, saiu))
    return ficou


def _tem_ids(lista: Any) -> bool:
    """Lista de itens com id (e nenhum repetido): dá para saber qual é qual nos dois lados."""
    if not isinstance(lista, list):
        return False
    ids = [item.get("id") if isinstance(item, dict) else None for item in lista]
    return all(ids) and len(set(ids)) == len(ids)


def _juntar_listas(
    base: list[Dados],
    meu: list[Dados],
    outro: list[Dados],
    meu_vence: bool,
    disputas: list[Disputa],
    onde: str,
) -> list[Dados]:
    """Itens de um orçamento, estruturas de um projeto: cada um é juntado com o seu par."""
    antes, daqui, de_la = ({item["id"]: item for item in lista} for lista in (base, meu, outro))
    juntos = {}
    for chave in {**de_la, **daqui}:
        era = antes.get(chave)
        if chave in daqui and chave in de_la:
            juntos[chave] = _juntar(
                era, daqui[chave], de_la[chave], meu_vence, disputas, f"{onde}[{chave}]"
            )
        else:
            item = daqui.get(chave) or de_la[chave]
            if era is None or item != era:  # é novo, ou um tirou e o outro mudou: fica
                juntos[chave] = item
    minha_ordem = list(daqui) != list(antes) and (meu_vence or list(de_la) == list(antes))
    ordem = {**daqui, **de_la} if minha_ordem else {**de_la, **daqui}
    return [juntos[chave] for chave in ordem if chave in juntos]


def _agrupar(tipo: str, dados: Dados) -> Dados:
    """Sem a hora em que foi salvo (sempre muda) e com os campos que andam juntos num só."""
    dados = {campo: valor for campo, valor in dados.items() if campo != "alterado_em"}
    for grupo in _JUNTOS.get(tipo, ()):
        dados["+".join(grupo)] = tuple(dados.pop(campo, None) for campo in grupo)
    if tipo == "orcamentos":
        dados["itens"] = [_agrupar("item", item) for item in dados["itens"]]
    return dados


def _desagrupar(tipo: str, dados: Dados) -> Dados:
    dados = dict(dados)
    for grupo in _JUNTOS.get(tipo, ()):
        dados.update(zip(grupo, dados.pop("+".join(grupo)), strict=True))
    if tipo == "orcamentos":
        dados["itens"] = [_desagrupar("item", item) for item in dados["itens"]]
    return dados


def juntar_registros(
    tipo: str, base: Dados | None, meu: Dados, outro: Dados
) -> tuple[Dados, list[Disputa]]:
    """Junta o que dois aparelhos fizeram no mesmo registro.

    Devolve também os campos que os dois mudaram: neles ficou só o mais novo.
    """
    meu, outro = normalizar(tipo, meu), normalizar(tipo, outro)
    if tipo == "contador":
        return max(meu, outro, key=lambda dados: dados["ultimo_numero"]), []
    if tipo == "links":  # o que já está na página é o que os outros aparelhos usam
        return outro, []
    if tipo == "orcamentos":  # quem já está na página não muda mais de número
        meu |= {"numero": outro["numero"], "numero_antigo": outro["numero_antigo"]}
    if base is None and tipo in DE_ESCOLHER:
        base = {}  # nenhum aparelho tinha salvo ainda: os dois saíram dos valores de fábrica
    minha_hora, outra_hora = meu["alterado_em"], outro["alterado_em"]
    disputas: list[Disputa] = []
    junto = _juntar(
        {} if base is None else _agrupar(tipo, normalizar(tipo, base)),
        _agrupar(tipo, meu),
        _agrupar(tipo, outro),
        minha_hora > outra_hora,
        disputas,
        "",
    )
    if junto == _agrupar(tipo, outro):
        return outro, disputas
    dados = {**_desagrupar(tipo, junto), "alterado_em": max(minha_hora, outra_hora)}
    return normalizar(tipo, dados), disputas


def juntar_digitado(antes: Modelo | None, digitado: Modelo, atual: Modelo) -> Modelo:
    """O que a pessoa digitou numa tela que mostrava ``antes``, por cima do que vale agora.

    Os preços, os ajustes e um item do orçamento só são salvos no botão: enquanto isso, podem ter
    chegado outros.
    """
    if antes is None or antes == atual:
        return digitado
    tipo = "item" if isinstance(digitado, ItemOrcamento) else ""
    junto = _juntar(
        *(_agrupar(tipo, modelo.para_dict()) for modelo in (antes, digitado, atual)), True, [], ""
    )
    return type(digitado).de_dict(_desagrupar(tipo, junto))


# ---- os registros de um lado ---------------------------------------------------------------
class Copia:
    """Os registros deste aparelho (ou os da base), lidos só quando alguém precisa deles."""

    def __init__(self, ler: Callable[[str], Registros]) -> None:
        self._ler = ler
        self._lidos: dict[str, Registros] = {}
        self.mudou: set[str] = set()  # os tipos que falta gravar

    def __getitem__(self, tipo: str) -> Registros:
        if tipo not in self._lidos:
            self._lidos[tipo] = self._ler(tipo)
        return self._lidos[tipo]

    def por(self, tipo: str, chave: str, dados: Dados | None) -> None:
        """Põe o registro no lugar do que havia. ``None``: tira."""
        registros = self[tipo]
        if registros.get(chave) == dados:
            return
        self.mudou.add(tipo)
        if dados is None:
            del registros[chave]
        else:
            registros[chave] = dados


@dataclass
class Copias:
    """O que se compara: como está aqui, como estava na base e o que foi excluído aqui."""

    aparelho: Copia
    base: Copia
    excluidos: dict[str, list[str]] = field(default_factory=dict)  # tipo → ids

    def foi_excluido(self, tipo: str, chave: str) -> bool:
        return chave in self.excluidos.get(tipo, ())

    def esquecer_exclusao(self, tipo: str, chave: str) -> None:
        if self.foi_excluido(tipo, chave):
            self.excluidos[tipo].remove(chave)

    def perdidos(self, tipos: Iterable[str]) -> list[Mudanca]:
        """O que está na base, não está aqui e ninguém excluiu: um arquivo se estragou."""
        return [
            (tipo, chave, dados)
            for tipo in tipos
            for chave, dados in self.base[tipo].items()
            if chave not in self.aparelho[tipo] and not self.foi_excluido(tipo, chave)
        ]

    def mudancas(self, tipos: Iterable[str]) -> list[Mudanca]:
        """O que mudou aqui desde a base."""
        lista: list[Mudanca] = []
        for tipo in TIPOS:
            if tipo not in tipos:
                continue
            daqui, base = self.aparelho[tipo], self.base[tipo]
            for chave, dados in daqui.items():
                antes = base.get(chave)
                if dados == antes:
                    continue
                dados = normalizar(tipo, dados)
                if antes is None or dados != normalizar(tipo, antes):
                    lista.append((tipo, chave, dados))
            for chave in list(self.excluidos.get(tipo, ())):
                if chave in daqui:  # o aplicativo fechou antes de tirar: ele continua
                    self.esquecer_exclusao(tipo, chave)
                elif chave in base:
                    lista.append((tipo, chave, None))
        return lista

    def mandou(self, mudancas: Iterable[Dados]) -> None:
        """A página aceitou: agora é assim que os dois lados estão."""
        for mudanca in mudancas:
            self.base.por(mudanca["tipo"], mudanca["id"], mudanca["dados"])
        # Este aparelho está em dia: o excluído que não está na base não existe mais em lugar
        # nenhum (ou nunca saiu daqui).
        for tipo, chaves in self.excluidos.items():
            for chave in list(chaves):
                if chave not in self.base[tipo]:
                    self.esquecer_exclusao(tipo, chave)


def primeiro_lote(lista: list[Mudanca]) -> list[Mudanca]:
    """O começo da lista, até o tamanho de um envio (sempre pelo menos um registro)."""
    tamanho = 0
    for posicao, (_, _, dados) in enumerate(lista):
        tamanho += len(json.dumps(dados, ensure_ascii=False))
        if posicao and tamanho > LETRAS_POR_ENVIO:
            return lista[:posicao]
    return lista


# ---- receber o que os outros aparelhos mudaram ------------------------------------------------
@dataclass
class Chegada:
    """O que mudou neste aparelho depois de juntar, para a tela mostrar e avisar."""

    mudaram: set[tuple[str, str]] = field(default_factory=set)  # (tipo, id)
    renumerados: dict[int, int] = field(default_factory=dict)  # número antigo → novo
    disputas: list[Disputa] = field(default_factory=list)

    def tem(self, *tipos: str) -> bool:
        return any(tipo in tipos for tipo, _ in self.mudaram)


class PrecisaEscolher(Exception):
    """O aparelho que está entrando já tinha preços (ou ajustes) dele, diferentes dos da empresa."""

    def __init__(self, quais: list[str]) -> None:
        super().__init__(", ".join(quais))
        self.quais = quais


def receber(
    copias: Copias, recebidos: Iterable[Mudanca], entrando: bool = False, escolha: str = ""
) -> Chegada:
    """Junta o que veio da página com o que está neste aparelho.

    ``entrando``: é a primeira vez que ele recebe a cópia da empresa. Aí, os preços e os ajustes
    são os de um lado ou os do outro, por inteiro (``escolha``): misturar não teria sentido.
    """
    vieram = {
        (tipo, chave): dados and normalizar(tipo, dados)
        for tipo, chave, dados in recebidos
        if tipo in TIPOS
    }
    aparelho, base = copias.aparelho, copias.base

    if entrando and not escolha:
        quais = [
            tipo
            for tipo in DE_ESCOLHER
            if (dados := vieram.get((tipo, UNICO))) is not None
            and UNICO in aparelho[tipo]
            and not iguais(tipo, aparelho[tipo][UNICO], dados)
        ]
        if quais:
            raise PrecisaEscolher(quais)

    chegada = Chegada()
    _renumerar(copias, vieram, chegada)
    for (tipo, chave), outro in vieram.items():
        meu, antes = aparelho[tipo].get(chave), base[tipo].get(chave)
        mudei = meu is not None and (antes is None or not iguais(tipo, meu, antes))
        if outro is None:
            fica = meu if mudei else None  # quem mexeu depois ganha de quem excluiu
        elif meu is None:
            ninguem_mexeu = antes is None or iguais(tipo, outro, antes)
            fica = None if copias.foi_excluido(tipo, chave) and ninguem_mexeu else outro
        elif not mudei or iguais(tipo, meu, outro):
            fica = outro
        elif entrando and tipo in DE_ESCOLHER:
            fica = outro if escolha == DA_EMPRESA else normalizar(tipo, meu)
        else:
            fica, disputas = juntar_registros(tipo, antes, meu, outro)
            registro = nome_do_registro(tipo, fica)
            chegada.disputas += [replace(disputa, registro=registro) for disputa in disputas]
        if fica is not None or outro is None:
            copias.esquecer_exclusao(tipo, chave)
        if fica != meu:
            chegada.mudaram.add((tipo, chave))
        aparelho.por(tipo, chave, fica)
        if outro is not None or fica is None:
            base.por(tipo, chave, outro)
        # Senão ele volta para a página. A base continua a de antes de excluírem: se outro
        # aparelho também mexeu, é com ela que dá para juntar os dois.
    return chegada


def _renumerar(
    copias: Copias, vieram: dict[tuple[str, str], Dados | None], chegada: Chegada
) -> None:
    """Dois aparelhos sem internet podem criar o mesmo número de orçamento.

    O que chegou primeiro à página fica com ele. O deste aparelho ganha o próximo livre, e o
    serviço e o projeto que apontam para ele vão junto.
    """
    aparelho, base = copias.aparelho, copias.base
    if not any(tipo in ("orcamentos", "contador") for tipo, _ in vieram):
        return
    usados = max(
        [
            *(d["numero"] for (tipo, _), d in vieram.items() if d and tipo == "orcamentos"),
            *(d["ultimo_numero"] for (tipo, _), d in vieram.items() if d and tipo == "contador"),
            *(d["numero"] for d in base["orcamentos"].values()),
            *(d["ultimo_numero"] for d in base["contador"].values()),
        ],
        default=0,
    )
    daqui = aparelho["orcamentos"]
    so_daqui = [
        chave
        for chave in daqui
        if chave not in base["orcamentos"] and ("orcamentos", chave) not in vieram
    ]
    contador = aparelho["contador"].get(UNICO, {"ultimo_numero": 0})["ultimo_numero"]
    ultimo = max(usados, contador, *(d["numero"] for d in daqui.values()))
    for chave in sorted(so_daqui, key=lambda chave: daqui[chave]["numero"]):
        dados = normalizar("orcamentos", daqui[chave])
        numero = dados["numero"]
        if numero > usados:
            continue
        ultimo += 1
        chegada.renumerados[numero] = ultimo
        dados["numero"], dados["numero_antigo"] = ultimo, dados["numero_antigo"] or numero
        aparelho.por("orcamentos", chave, dados)
        chegada.mudaram.add(("orcamentos", chave))
    if not chegada.renumerados:
        return
    aparelho.por("contador", UNICO, {"ultimo_numero": ultimo})
    for tipo in ("agenda", "projetos"):
        for chave, dados in list(aparelho[tipo].items()):
            numero = dados.get("orcamento")
            if numero not in chegada.renumerados:
                continue
            if base[tipo].get(chave, {}).get("orcamento") == numero:
                continue  # a página já conhecia esta ligação: é com o orçamento de lá
            novo = {**normalizar(tipo, dados), "orcamento": chegada.renumerados[numero]}
            aparelho.por(tipo, chave, novo)
            chegada.mudaram.add((tipo, chave))


# ---- a conversa com a página --------------------------------------------------------------
Pedir = Callable[[Dados], Awaitable[Dados]]


class BasePerdida(Exception):
    """Um arquivo da base se estragou: é preciso receber tudo e comparar de novo."""


class RespostaEstranha(Exception):
    """A página respondeu uma coisa que não faz sentido."""


async def sincronizar(
    dados: Armazenamento,
    pedir: Pedir,
    *,
    antes_de_juntar: Callable[[], None] = lambda: None,
    depois_de_juntar: Callable[[Chegada], None] = lambda chegada: None,
    escolha: str = "",
) -> None:
    """Deixa este aparelho e a página iguais.

    ``pedir`` manda um pedido à página e devolve a resposta. Quando chega alguma coisa dos outros
    aparelhos, ``antes_de_juntar`` guarda o que está sendo digitado e ``depois_de_juntar`` mostra
    o resultado. Entre as duas não há nenhuma espera: nada muda no meio.

    Cada envio fica guardado até a resposta chegar. Se ela se perder, o mesmo envio vai de novo: a
    página reconhece o que já aceitou, e este aparelho fica sabendo o que é dele e o que é dos
    outros.
    """

    def juntar(recebidos: list[Mudanca], origem: str, versao: int) -> None:
        antes_de_juntar()
        entrando = origem != dados.origem
        with dados.copias(origem, versao, do_zero=entrando) as copias:
            chegada = receber(copias, recebidos, entrando, escolha)
        if entrando:  # falta mandar o que só este aparelho tem
            dados.mudados = set(TIPOS)
        depois_de_juntar(chegada)

    while True:
        tipos: set[str] = set()
        lista: list[Mudanca] = []
        terminou = False
        try:
            pedido = dados.enviando
            if not pedido:
                tipos = dados.pegar_mudados()
                with dados.copias() as copias:
                    perdidos, lista = copias.perdidos(tipos), copias.mudancas(tipos)
                if perdidos:
                    juntar(perdidos, dados.origem, dados.desde)
                    continue
                pedido = _pedido(dados.origem, dados.desde, primeiro_lote(lista))
                if lista:
                    dados.guardar_envio(pedido)
            resposta = await pedir(pedido)
            if resposta["aceito"]:
                with dados.copias(resposta["origem"], resposta["versao"]) as copias:
                    copias.mandou(pedido["mudancas"])
                terminou = len(pedido["mudancas"]) == len(lista)
            elif (resposta["origem"], resposta["versao"]) == (dados.origem, dados.desde):
                raise RespostaEstranha  # recusou sem nada de novo: insistir não teria fim
            else:
                recebidos, resposta = await _tudo_que_mudou(pedir, resposta)
                juntar(recebidos, resposta["origem"], resposta["versao"])
                terminou = not lista
        except BasePerdida:
            dados.mudados = set(TIPOS)
        finally:
            if not terminou:
                dados.mudados |= tipos
        if terminou and not dados.mudados:
            return


def _pedido(origem: str, desde: int, lote: list[Mudanca]) -> Dados:
    return {
        "formato": VERSAO_DOS_DADOS,
        "envio": novo_id(),
        "origem": origem,
        "desde": desde,
        "mudancas": [
            {"tipo": tipo, "id": chave, "dados": conteudo} for tipo, chave, conteudo in lote
        ],
    }


async def _tudo_que_mudou(pedir: Pedir, resposta: Dados) -> tuple[list[Mudanca], Dados]:
    """Quando é muita coisa, vem em partes. Só se junta com tudo na mão."""
    recebidos: dict[tuple[str, str], Dados | None] = {}
    origem = resposta["origem"]
    while True:
        if resposta["origem"] != origem:  # a cópia da empresa começou de novo no meio
            recebidos, origem = {}, resposta["origem"]
        for registro in resposta["registros"]:
            recebidos[registro["tipo"], registro["id"]] = registro["dados"]
        if not resposta["mais"]:
            break
        resposta = await pedir(_pedido(origem, resposta["versao"], []))
    return [(tipo, chave, conteudo) for (tipo, chave), conteudo in recebidos.items()], resposta
