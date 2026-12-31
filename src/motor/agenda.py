"""Agenda da empresa: os serviços marcados e a fase em que cada um está.

Um ``Servico`` pode ser avulso (marcado direto na agenda) ou vir de um orçamento
aprovado (``servico_do_orcamento``). Ele tem o dia, a hora e anda pelo cronograma::

    agendado > pedir_vidro > na_tempera > pronto_retirar > pronto_instalar > concluido

As **chaves** das fases ficam gravadas no arquivo da agenda e são as que a integração
com o site da têmpera vai usar: os nomes e as explicações podem mudar, as chaves não.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time
from typing import Any

from motor.datas import data_curta, formatar_hora
from motor.erros import ErroDeCalculo
from motor.ids import novo_id
from motor.modelos import obter_modelo
from motor.orcamento import Cliente, ItemOrcamento, Orcamento


@dataclass(frozen=True)
class Fase:
    chave: str
    nome: str
    explicacao: str


FASES: dict[str, Fase] = {
    fase.chave: fase
    for fase in (
        Fase("agendado", "Agendado", "Marcado na agenda."),
        Fase("pedir_vidro", "Pedir o vidro", "Conferir as medidas e mandar o pedido."),
        Fase("na_tempera", "Na têmpera", "Pedido feito, vidro em produção."),
        Fase("pronto_retirar", "Pronto para retirar", "Buscar o vidro na têmpera."),
        Fase("pronto_instalar", "Pronto para instalar", "O vidro já está na loja."),
        Fase("concluido", "Concluído", "Serviço feito."),
        Fase("cancelado", "Cancelado", "Não vai mais ser feito."),
    )
}
# O caminho normal de um serviço ("cancelado" fica fora: pode vir de qualquer fase).
CRONOGRAMA = tuple(chave for chave in FASES if chave != "cancelado")
FASES_ENCERRADAS = ("concluido", "cancelado")
# Fases em que o vidro ainda não ficou pronto.
FASES_SEM_VIDRO = ("pedir_vidro", "na_tempera")

TIPOS_SERVICO: dict[str, str] = {
    "instalacao": "Instalação",
    "medicao": "Medição",
    "manutencao": "Manutenção",
    "entrega": "Entrega",
    "outro": "Outro serviço",
}
# Serviços que terminam a obra: passam pela têmpera e concluem o orçamento.
TIPOS_COM_VIDRO = ("instalacao", "entrega")

# Quem mudou a fase. "manual" é uma pessoa no aplicativo; a integração com a têmpera
# usa outro nome (ex.: "blindex"), e o histórico mostra a diferença.
ORIGEM_MANUAL = "manual"


def _agora() -> datetime:
    return datetime.now().replace(microsecond=0)


def _ler_data(valor: Any) -> date | None:
    try:
        return date.fromisoformat(str(valor)) if valor else None
    except ValueError:
        return None


def _ler_hora(valor: Any) -> time | None:
    try:
        return time.fromisoformat(str(valor)) if valor else None
    except ValueError:
        return None


def _ler_momento(valor: Any, padrao: datetime) -> datetime:
    try:
        return datetime.fromisoformat(str(valor)) if valor else padrao
    except ValueError:
        return padrao


def resumir(descricao: str) -> str:
    """A primeira linha da descrição: "Box de canto (Suíte) e mais 2"."""
    linhas = [linha.strip() for linha in descricao.splitlines() if linha.strip()]
    if not linhas:
        return ""
    return linhas[0] + (f" e mais {len(linhas) - 1}" if len(linhas) > 1 else "")


@dataclass(frozen=True)
class MudancaDeFase:
    """Uma linha do histórico: entrou nesta fase, quando e quem mudou."""

    fase: str
    quando: datetime
    origem: str = ORIGEM_MANUAL


@dataclass
class Servico:
    """Um serviço da agenda: o que fazer, para quem, quando e em que fase está."""

    tipo: str = "instalacao"  # chave de TIPOS_SERVICO
    descricao: str = ""  # o que fazer, ex.: "Box de canto (Banheiro)"
    cliente: Cliente = field(default_factory=Cliente)
    data: date | None = None  # dia do serviço; None = ainda sem dia marcado
    hora: time | None = None
    fase: str = CRONOGRAMA[0]  # chave de FASES
    historico: list[MudancaDeFase] = field(default_factory=list)
    orcamento: int = 0  # número do orçamento aprovado; 0 = avulso
    projeto_id: str = ""  # projeto de onde veio o orçamento, se veio de um
    pedido_tempera: str = ""  # número do pedido no site da têmpera
    previsao_tempera: date | None = None  # quando a têmpera disse que fica pronto
    observacoes: str = ""
    # O lembrete de manutenção (motor.manutencao). Numa instalação: a última vez que avisaram o
    # cliente, e se é para lembrar. Numa manutenção: o id da instalação de onde ela veio.
    aviso_manutencao: date | None = None
    lembrar_manutencao: bool = True
    manutencao_de: str = ""
    id: str = field(default_factory=novo_id)
    criado_em: datetime = field(default_factory=_agora)
    alterado_em: datetime = field(default_factory=_agora)

    def __post_init__(self) -> None:
        if not self.historico:
            self.historico = [MudancaDeFase(self.fase, self.criado_em)]

    # ---- textos curtos ------------------------------------------------------
    @property
    def nome_tipo(self) -> str:
        return TIPOS_SERVICO.get(self.tipo, TIPOS_SERVICO["outro"])

    @property
    def titulo(self) -> str:
        """Nome do cliente; sem ele, o começo da descrição ou o tipo."""
        return self.cliente.nome or self.descricao_curta or self.nome_tipo

    @property
    def descricao_curta(self) -> str:
        return resumir(self.descricao)

    @property
    def texto_de_busca(self) -> str:
        """Tudo por onde alguém procura o serviço, em minúsculas."""
        partes = (
            self.cliente.nome,
            self.cliente.telefone,
            self.cliente.endereco,
            self.descricao,
            self.pedido_tempera,
            f"nº {self.orcamento}" if self.orcamento else "",
        )
        return "\n".join(partes).lower()

    def quando(self, hoje: date) -> str:
        """ "seg, 28/12 às 14:30", "seg, 28/12" ou "Sem dia marcado"."""
        if self.data is None:
            return "Sem dia marcado"
        dia = data_curta(self.data, hoje)
        return f"{dia} às {formatar_hora(self.hora)}" if self.hora else dia

    # ---- fases --------------------------------------------------------------
    @property
    def encerrado(self) -> bool:
        return self.fase in FASES_ENCERRADAS

    @property
    def usa_vidro(self) -> bool:
        """Mostra os dados da têmpera: serviço com vidro, ou que já passou por ela."""
        return (
            self.tipo in TIPOS_COM_VIDRO
            or self.fase in CRONOGRAMA[1:-1]
            or bool(self.pedido_tempera or self.previsao_tempera)
        )

    @property
    def proxima_fase(self) -> str | None:
        """A fase seguinte. Medição e manutenção vão direto para "concluido"."""
        if self.encerrado:
            return None
        if self.fase == CRONOGRAMA[0] and not self.usa_vidro:
            return CRONOGRAMA[-1]
        return CRONOGRAMA[CRONOGRAMA.index(self.fase) + 1]

    def mudar_fase(
        self, fase: str, origem: str = ORIGEM_MANUAL, quando: datetime | None = None
    ) -> bool:
        """Muda a fase e anota no histórico. Devolve se mudou mesmo."""
        if fase not in FASES:
            raise ErroDeCalculo(f"Fase desconhecida: {fase}.")
        if fase == self.fase:
            return False
        self.fase = fase
        self.historico.append(MudancaDeFase(fase, quando or _agora(), origem))
        return True

    def desfazer_fase(self) -> bool:
        """Volta à fase de antes da última mudança (toque errado) e tira ela do histórico."""
        if len(self.historico) < 2:
            return False
        self.historico.pop()
        self.fase = self.historico[-1].fase
        return True

    def comecar_em(self, fase: str) -> None:
        """Escolhe a fase de um serviço que ainda não foi marcado (sem deixar histórico)."""
        self.fase = fase
        self.historico = [MudancaDeFase(fase, _agora())]

    @property
    def fase_antes_de_cancelar(self) -> str:
        """Para onde volta o serviço cancelado por engano."""
        for mudanca in reversed(self.historico):
            if mudanca.fase != "cancelado":
                return mudanca.fase
        return CRONOGRAMA[0]

    def entrou_na_fase(self, fase: str) -> MudancaDeFase | None:
        """A última vez que o serviço entrou nessa fase."""
        return next((m for m in reversed(self.historico) if m.fase == fase), None)

    @property
    def feito_em(self) -> date:
        """O dia em que o serviço concluído foi feito.

        É o dia marcado, mesmo que só tenham tocado em "Concluído" depois. Quando concluíram antes
        do dia marcado (ou não havia dia), é o da conclusão.
        """
        mudanca = self.entrou_na_fase("concluido")
        concluiram = (mudanca.quando if mudanca else self.alterado_em).date()
        return min(self.data or concluiram, concluiram)

    # ---- prazos ---------------------------------------------------------------
    def dia_passou(self, hoje: date) -> bool:
        return self.data is not None and self.data < hoje and not self.encerrado

    def tempera_atrasada(self, hoje: date) -> bool:
        """A têmpera já devia ter entregado e o serviço continua "na_tempera"."""
        return (
            self.fase == "na_tempera"
            and self.previsao_tempera is not None
            and self.previsao_tempera < hoje
        )

    def avisos(self, hoje: date) -> list[str]:
        """O que precisa de atenção neste serviço."""
        avisos = []
        if self.dia_passou(hoje):
            avisos.append("O dia marcado já passou.")
        if self.tempera_atrasada(hoje):
            avisos.append(
                f"A previsão da têmpera ({data_curta(self.previsao_tempera, hoje)}) já passou."
            )
        elif self.fase in FASES_SEM_VIDRO and self.data is not None and self.data >= hoje:
            if self.previsao_tempera is not None and self.previsao_tempera > self.data:
                avisos.append(
                    f"O vidro só fica pronto {data_curta(self.previsao_tempera, hoje)}, "
                    "depois do dia marcado."
                )
            elif (self.data - hoje).days <= 1:
                avisos.append("O dia está chegando e o vidro ainda não ficou pronto.")
        return avisos

    # ---- gravação ---------------------------------------------------------------
    def para_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tipo": self.tipo,
            "descricao": self.descricao,
            "cliente": self.cliente.para_dict(),
            "data": self.data.isoformat() if self.data else "",
            "hora": formatar_hora(self.hora) if self.hora else "",
            "fase": self.fase,
            "historico": [
                {
                    "fase": mudanca.fase,
                    "quando": mudanca.quando.isoformat(timespec="seconds"),
                    "origem": mudanca.origem,
                }
                for mudanca in self.historico
            ],
            "orcamento": self.orcamento,
            "projeto_id": self.projeto_id,
            "pedido_tempera": self.pedido_tempera,
            "previsao_tempera": self.previsao_tempera.isoformat() if self.previsao_tempera else "",
            "observacoes": self.observacoes,
            "aviso_manutencao": self.aviso_manutencao.isoformat() if self.aviso_manutencao else "",
            "lembrar_manutencao": self.lembrar_manutencao,
            "manutencao_de": self.manutencao_de,
            "criado_em": self.criado_em.isoformat(timespec="seconds"),
            "alterado_em": self.alterado_em.isoformat(timespec="seconds"),
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Servico:
        criado = _ler_momento(dados.get("criado_em"), _agora())
        fase = str(dados.get("fase", ""))
        tipo = str(dados.get("tipo", ""))
        try:
            orcamento = int(dados.get("orcamento") or 0)
        except (TypeError, ValueError):
            orcamento = 0
        cliente = dados.get("cliente")
        return cls(
            tipo=tipo if tipo in TIPOS_SERVICO else "outro",
            descricao=str(dados.get("descricao", "")),
            cliente=Cliente.de_dict(cliente if isinstance(cliente, dict) else {}),
            data=_ler_data(dados.get("data")),
            hora=_ler_hora(dados.get("hora")),
            fase=fase if fase in FASES else CRONOGRAMA[0],
            historico=[
                MudancaDeFase(
                    str(m["fase"]),
                    _ler_momento(m.get("quando"), criado),
                    str(m.get("origem") or ORIGEM_MANUAL),
                )
                for m in dados.get("historico") or []
                if isinstance(m, dict) and m.get("fase") in FASES
            ],
            orcamento=orcamento,
            projeto_id=str(dados.get("projeto_id", "")),
            pedido_tempera=str(dados.get("pedido_tempera", "")),
            previsao_tempera=_ler_data(dados.get("previsao_tempera")),
            observacoes=str(dados.get("observacoes", "")),
            aviso_manutencao=_ler_data(dados.get("aviso_manutencao")),
            lembrar_manutencao=bool(dados.get("lembrar_manutencao", True)),
            manutencao_de=str(dados.get("manutencao_de", "")),
            id=str(dados.get("id") or novo_id()),
            criado_em=criado,
            alterado_em=_ler_momento(dados.get("alterado_em"), criado),
        )


# ---------------------------------------------------------------------------
# Listas da agenda
# ---------------------------------------------------------------------------


def ordem(servico: Servico) -> tuple:
    """Por dia e hora; quem não tem hora vem no fim do dia, e quem não tem dia, no fim."""
    return (
        servico.data or date.max,
        servico.hora is None,
        servico.hora or time.min,
        servico.titulo.lower(),
    )


def do_dia(servicos: Iterable[Servico], dia: date) -> list[Servico]:
    """Os serviços marcados para o dia (os cancelados não ocupam o dia)."""
    return sorted((s for s in servicos if s.data == dia and s.fase != "cancelado"), key=ordem)


def previsoes_do_dia(servicos: Iterable[Servico], dia: date) -> list[Servico]:
    """Os serviços com vidro na têmpera previsto para ficar pronto no dia."""
    return sorted(
        (s for s in servicos if s.fase == "na_tempera" and s.previsao_tempera == dia), key=ordem
    )


def atrasados(servicos: Iterable[Servico], hoje: date) -> list[Servico]:
    """O dia (ou a previsão da têmpera) passou e o serviço não andou."""
    return sorted(
        (s for s in servicos if s.dia_passou(hoje) or s.tempera_atrasada(hoje)), key=ordem
    )


def sem_dia(servicos: Iterable[Servico]) -> list[Servico]:
    """Os serviços em andamento que ainda não têm dia marcado, do mais antigo ao mais novo."""
    return sorted(
        (s for s in servicos if s.data is None and not s.encerrado), key=lambda s: s.criado_em
    )


def do_orcamento(servicos: Iterable[Servico], numero: int) -> list[Servico]:
    """Os serviços marcados a partir de um orçamento."""
    return sorted((s for s in servicos if numero and s.orcamento == numero), key=ordem)


def principal_do_orcamento(servicos: Iterable[Servico], numero: int) -> Servico | None:
    """O serviço que mostra como está o orçamento: a obra em andamento, se houver."""
    return min(
        do_orcamento(servicos, numero),
        key=lambda s: (s.encerrado, s.tipo not in TIPOS_COM_VIDRO),
        default=None,
    )


# ---------------------------------------------------------------------------
# Ligação com o orçamento: projeto > orçamento > aprovou? > agenda
# ---------------------------------------------------------------------------


def _nome_do_item(item: ItemOrcamento) -> str:
    if item.projeto is not None:
        nome = item.projeto.nome
    else:
        try:
            nome = obter_modelo(item.modelo).nome
        except ErroDeCalculo:
            nome = item.modelo
    if item.quantidade > 1:
        nome = f"{item.quantidade}× {nome}"
    return f"{nome} ({item.ambiente})" if item.ambiente else nome


def servico_do_orcamento(orcamento: Orcamento) -> Servico:
    """O serviço de um orçamento que o cliente aprovou, já com o cliente e os itens.

    Começa em "pedir_vidro" e sem dia marcado: o dia pode ser combinado depois.
    """
    itens = orcamento.itens
    com_instalacao = not itens or any(item.com_instalacao for item in itens)
    projetos = (item.projeto.projeto_id for item in itens if item.projeto is not None)
    return Servico(
        tipo="instalacao" if com_instalacao else "entrega",
        descricao="\n".join(_nome_do_item(item) for item in itens),
        cliente=replace(orcamento.cliente),
        fase="pedir_vidro",
        orcamento=orcamento.numero,
        projeto_id=next((chave for chave in projetos if chave), ""),
    )


def situacao_do_orcamento(situacao: str, servicos: Iterable[Servico]) -> str:
    """A situação que o orçamento deve ter, conforme os serviços dele na agenda.

    Instalou (ou entregou) tudo: "Concluído". Se um serviço volta a ficar em andamento,
    o orçamento volta para "Aprovado". Medição e manutenção não mudam o orçamento.
    """
    obra = [s for s in servicos if s.tipo in TIPOS_COM_VIDRO and s.fase != "cancelado"]
    if not obra:
        return situacao
    if all(s.fase == "concluido" for s in obra):
        return "Concluído"
    return "Aprovado" if situacao in ("Em aberto", "Concluído") else situacao


def acompanhar_cliente(servico: Servico, antes: Cliente, depois: Cliente) -> bool:
    """Leva para o serviço o que mudou no cliente do orçamento (ex.: o endereço).

    Só mexe no que ainda estava igual ao orçamento (ou vazio): o que foi escrito direto
    na agenda fica como está. Devolve se mudou alguma coisa.
    """
    mudou = False
    for campo in ("nome", "telefone", "endereco"):
        atual, novo = getattr(servico.cliente, campo), getattr(depois, campo)
        if atual in ("", getattr(antes, campo)) and atual != novo:
            setattr(servico.cliente, campo, novo)
            mudou = True
    return mudou
