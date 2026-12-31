"""Lembrete de manutenção: tantos meses depois da instalação, avisar o cliente.

O prazo é ``Regras.meses_manutencao``. A conta é por **lugar**, que é um cliente num endereço: quem
tem mais de uma instalação na mesma casa recebe uma mensagem só.

Ela começa na instalação concluída e recomeça a cada manutenção feita e a cada aviso: quem não
respondeu só é lembrado de novo no ano seguinte.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta

from motor.agenda import Servico, resumir
from motor.datas import somar_meses
from motor.empresa import so_digitos
from motor.ids import simplificar
from motor.orcamento import Cliente

# Depois de avisar, quanto tempo o cliente fica entre os que podem responder.
ESPERAR_RESPOSTA = timedelta(days=30)
MESES_NO_MAXIMO = 120


@dataclass(frozen=True)
class Lembrete:
    """A manutenção do que a empresa instalou para um cliente, num endereço."""

    instalacoes: tuple[Servico, ...]  # da mais nova à mais antiga
    desde: date  # a última manutenção ou, se ainda não teve, a instalação que vence primeiro
    ja_teve: bool  # ``desde`` é de uma manutenção
    avisado_em: date | None  # a última vez que avisaram, depois de ``desde``
    marcada: Servico | None  # a manutenção que já está na agenda
    meses: int  # o prazo

    @property
    def dia(self) -> date:
        """Quando avisar o cliente."""
        return somar_meses(self.avisado_em or self.desde, self.meses)

    @property
    def cliente(self) -> Cliente:
        """O cadastro mais novo dele."""
        return self.instalacoes[0].cliente

    @property
    def titulo(self) -> str:
        return self.instalacoes[0].titulo

    @property
    def descricao(self) -> str:
        """Tudo o que foi instalado, um item por linha."""
        return "\n".join(filter(None, (s.descricao.strip() for s in self.instalacoes)))

    @property
    def descricao_curta(self) -> str:
        return resumir(self.descricao)

    def vencendo(self, hoje: date) -> list[Servico]:
        """As instalações para a mensagem: as que já têm o prazo, ou quase (faltam 2 meses)."""
        vence = somar_meses(self.desde, self.meses)
        ate = somar_meses(max(vence, hoje), 2 - self.meses)
        return [servico for servico in self.instalacoes if servico.feito_em <= ate]

    def manutencao(self) -> Servico:
        """O serviço para marcar na agenda, só faltando escolher o dia."""
        instalacao = self.instalacoes[0]
        return Servico(
            tipo="manutencao",
            descricao=self.descricao,
            cliente=replace(self.cliente),
            orcamento=instalacao.orcamento,
            projeto_id=instalacao.projeto_id,
            manutencao_de=instalacao.id,
        )


def tem_lembrete(servico: Servico) -> bool:
    return servico.tipo == "instalacao" and servico.fase == "concluido"


def lembretes(servicos: Iterable[Servico], meses: int) -> list[Lembrete]:
    """Um para cada cliente e endereço com instalação concluída, do que vence primeiro ao último."""
    if meses < 1:
        return []
    lugares: dict[tuple[str, str], list[Servico]] = {}
    visitas: dict[str | int, list[Servico]] = {}  # pela instalação, pelo orçamento e pelo cliente
    for servico in servicos:
        if tem_lembrete(servico) and servico.lembrar_manutencao:
            lugares.setdefault(_lugar(servico), []).append(servico)
        elif servico.tipo == "manutencao" and servico.fase != "cancelado":
            for chave in filter(None, {servico.manutencao_de, servico.orcamento, _quem(servico)}):
                visitas.setdefault(chave, []).append(servico)
    lista = [
        _lembrete(instalacoes, visitas, min(meses, MESES_NO_MAXIMO))
        for instalacoes in lugares.values()
    ]
    return sorted(lista, key=lambda lembrete: (lembrete.dia, lembrete.cliente.nome.lower()))


def para_avisar(lista: Iterable[Lembrete], hoje: date) -> list[Lembrete]:
    """Chegou a hora, e a manutenção ainda não está na agenda."""
    return [lembrete for lembrete in lista if lembrete.marcada is None and lembrete.dia <= hoje]


def avisados(lista: Iterable[Lembrete], hoje: date) -> list[Lembrete]:
    """Os avisados há pouco, que ainda podem responder. Os últimos primeiro."""
    esperando = [
        lembrete
        for lembrete in lista
        if lembrete.marcada is None
        and lembrete.avisado_em is not None
        and hoje - lembrete.avisado_em <= ESPERAR_RESPOSTA
        and lembrete.dia > hoje
    ]
    return sorted(esperando, key=lambda lembrete: lembrete.avisado_em, reverse=True)


def proximos(lista: Iterable[Lembrete], hoje: date) -> list[Lembrete]:
    """Todos os outros."""
    lista = list(lista)
    agora = {id(lembrete) for lembrete in (*para_avisar(lista, hoje), *avisados(lista, hoje))}
    return [lembrete for lembrete in lista if id(lembrete) not in agora]


def _quem(servico: Servico) -> str:
    """O cliente: pelo fim do telefone (o DDD e o 9 cada um escreve de um jeito) ou pelo nome."""
    telefone = so_digitos(servico.cliente.telefone)[-8:]
    return telefone if len(telefone) == 8 else simplificar(servico.cliente.nome)


def _lugar(servico: Servico) -> tuple[str, str]:
    # Sem nome nem telefone, não dá para saber de quem é: cada serviço é um lugar.
    return _quem(servico) or servico.id, simplificar(servico.cliente.endereco)


def _lembrete(
    instalacoes: list[Servico], visitas: dict[str | int, list[Servico]], meses: int
) -> Lembrete:
    quem, endereco = _lugar(instalacoes[0])
    dele = [
        visita
        for servico in instalacoes
        for chave in filter(None, (servico.id, servico.orcamento))
        for visita in visitas.get(chave, ())
    ]
    # Marcada sem passar pelo lembrete: vale a do mesmo cliente, se o endereço não for outro.
    dele += [
        visita
        for visita in visitas.get(quem, ())
        if not endereco or simplificar(visita.cliente.endereco) in ("", endereco)
    ]
    instalacoes = sorted(instalacoes, key=lambda servico: servico.feito_em, reverse=True)
    primeira = instalacoes[-1].feito_em
    feitas = [visita.feito_em for visita in dele if visita.fase == "concluido"]
    ultima = max(feitas, default=date.min)
    desde = ultima if ultima >= primeira else primeira
    avisos = [servico.aviso_manutencao for servico in instalacoes if servico.aviso_manutencao]
    avisado_em = max(avisos, default=date.min)
    return Lembrete(
        instalacoes=tuple(instalacoes),
        desde=desde,
        ja_teve=ultima >= primeira,
        avisado_em=avisado_em if avisado_em >= desde else None,
        marcada=next((visita for visita in dele if visita.fase != "concluido"), None),
        meses=meses,
    )
