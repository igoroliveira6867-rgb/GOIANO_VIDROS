"""Otimização do corte do alumínio em barras.

Dada a lista de pedaços de um perfil (em mm), diz quantas barras comprar e como
cortar cada uma, desperdiçando o mínimo: os pedaços maiores primeiro, cada um
na barra em que sobra menos espaço depois dele ("melhor encaixe"). Cada corte
gasta a espessura da serra.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BARRA_PADRAO_MM = 6000
SERRA_PADRAO_MM = 4


@dataclass
class Barra:
    comprimento: int
    cortes: list[int] = field(default_factory=list)
    serra: int = SERRA_PADRAO_MM

    @property
    def usado(self) -> int:
        """Pedaços mais um corte de serra para cada um."""
        return sum(self.cortes) + self.serra * len(self.cortes)

    @property
    def sobra(self) -> int:
        return max(self.comprimento - self.usado, 0)

    def cabe(self, pedaco: int) -> bool:
        # O último pedaço pode ir até a ponta da barra, sem o corte de serra.
        return self.usado + pedaco <= self.comprimento


@dataclass(frozen=True)
class PlanoDeCorte:
    nome: str
    comprimento_barra: int
    serra: int
    barras: tuple[Barra, ...]
    maiores_que_a_barra: tuple[int, ...] = ()  # precisam de emenda ou de barra maior

    @property
    def total_pedacos(self) -> int:
        return sum(len(barra.cortes) for barra in self.barras)

    @property
    def total_cortado_mm(self) -> int:
        return sum(sum(barra.cortes) for barra in self.barras)

    @property
    def sobra_mm(self) -> int:
        return sum(barra.sobra for barra in self.barras)

    @property
    def aproveitamento(self) -> float:
        """Parte das barras que vira peça (0 a 1)."""
        total = self.comprimento_barra * len(self.barras)
        return self.total_cortado_mm / total if total else 0.0


def otimizar_corte(
    nome: str,
    pedacos: list[int],
    comprimento_barra: int = BARRA_PADRAO_MM,
    serra: int = SERRA_PADRAO_MM,
) -> PlanoDeCorte:
    """Plano de corte de um perfil: ``pedacos`` são os comprimentos em mm (repetidos)."""
    if comprimento_barra <= 0:
        raise ValueError("O comprimento da barra precisa ser maior que zero.")
    serra = max(serra, 0)
    barras: list[Barra] = []
    grandes: list[int] = []
    for pedaco in sorted((p for p in pedacos if p > 0), reverse=True):
        if pedaco > comprimento_barra:
            grandes.append(pedaco)
            continue
        cabem = [barra for barra in barras if barra.cabe(pedaco)]
        if cabem:
            melhor = min(cabem, key=lambda barra: barra.comprimento - barra.usado - pedaco)
        else:
            melhor = Barra(comprimento_barra, serra=serra)
            barras.append(melhor)
        melhor.cortes.append(pedaco)
    return PlanoDeCorte(nome, comprimento_barra, serra, tuple(barras), tuple(grandes))
