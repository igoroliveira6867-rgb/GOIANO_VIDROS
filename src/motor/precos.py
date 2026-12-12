"""Tabela de preços e regras de cálculo da vidraçaria.

* ``TabelaPrecos``: quanto a empresa PAGA (custo) no vidro, alumínio e
  ferragens, mais o valor da instalação e a margem de lucro.
* ``Regras``: como medir e cobrar (arredondamento, área mínima), condições de
  pagamento e os ajustes de medidas de cada modelo.

Os valores de ``tabela_exemplo()`` são apenas EXEMPLOS para testar o
aplicativo. Troque pelos preços reais antes de usar com clientes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from motor.dinheiro import ZERO, para_decimal
from motor.erros import ErroDeCalculo

# Perfis de alumínio usados pelos modelos (chave -> nome).
PERFIS: dict[str, str] = {
    "trilho": "Trilho de correr",
    "perfil_u": "Perfil U",
    "corrimao": "Corrimão",
}

# Ferragens e acessórios usados pelos modelos (chave -> nome).
FERRAGENS: dict[str, str] = {
    "roldana": "Roldana",
    "trinco": "Fecho / trinco de janela",
    "puxador": "Puxador",
    "fechadura_correr": "Fechadura de porta de correr",
    "guia_piso": "Guia de piso",
    "kit_pivo": "Kit pivô (superior e inferior)",
    "fechadura_vidro": "Fechadura para porta de vidro",
    "dobradica": "Dobradiça para vidro",
}


def nome_perfil(chave: str) -> str:
    return PERFIS.get(chave, chave)


def nome_ferragem(chave: str) -> str:
    return FERRAGENS.get(chave, chave)


@dataclass
class TabelaPrecos:
    """Preços de custo e de serviço usados no orçamento."""

    # Cor do vidro -> {espessura em mm: R$ por m²}
    vidros: dict[str, dict[int, Decimal]]
    # Perfil -> {acabamento (cor do alumínio): R$ por metro}
    aluminio: dict[str, dict[str, Decimal]]
    # Ferragem -> R$ por unidade
    ferragens: dict[str, Decimal]
    # Instalação cobrada do cliente: R$ por m² de vidro, com valor mínimo por peça instalada
    mao_de_obra_m2: Decimal = ZERO
    mao_de_obra_minima: Decimal = ZERO
    # Margem (%) somada ao custo dos materiais para chegar no preço de venda
    margem_pct: Decimal = ZERO

    # ---- consultas -------------------------------------------------------
    def cores(self) -> list[str]:
        return list(self.vidros)

    def espessuras(self, cor: str | None = None) -> list[int]:
        if cor is not None:
            return sorted(self.vidros.get(cor, {}))
        return sorted({esp for precos in self.vidros.values() for esp in precos})

    def acabamentos(self) -> list[str]:
        vistos: dict[str, None] = {}
        for precos in self.aluminio.values():
            for acabamento in precos:
                vistos.setdefault(acabamento, None)
        return list(vistos)

    def preco_vidro(self, cor: str, espessura: int) -> Decimal:
        preco = self.vidros.get(cor, {}).get(espessura)
        if preco is None:
            raise ErroDeCalculo(
                f"Sem preço para vidro {cor} {espessura} mm. Cadastre na tela de Preços."
            )
        return preco

    def preco_aluminio(self, perfil: str, acabamento: str) -> Decimal:
        preco = self.aluminio.get(perfil, {}).get(acabamento)
        if preco is None:
            raise ErroDeCalculo(
                f"Sem preço para {nome_perfil(perfil).lower()} {acabamento.lower()}. "
                "Cadastre na tela de Preços."
            )
        return preco

    def preco_ferragem(self, chave: str) -> Decimal:
        preco = self.ferragens.get(chave)
        if preco is None:
            raise ErroDeCalculo(
                f"Sem preço para {nome_ferragem(chave).lower()}. Cadastre na tela de Preços."
            )
        return preco

    # ---- gravação em JSON -----------------------------------------------
    def para_dict(self) -> dict[str, Any]:
        return {
            "vidros": {
                cor: {str(esp): str(preco) for esp, preco in precos.items()}
                for cor, precos in self.vidros.items()
            },
            "aluminio": {
                perfil: {acab: str(preco) for acab, preco in precos.items()}
                for perfil, precos in self.aluminio.items()
            },
            "ferragens": {chave: str(preco) for chave, preco in self.ferragens.items()},
            "mao_de_obra_m2": str(self.mao_de_obra_m2),
            "mao_de_obra_minima": str(self.mao_de_obra_minima),
            "margem_pct": str(self.margem_pct),
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> TabelaPrecos:
        """Lê a tabela gravada; o que faltar vem da tabela de exemplo."""
        base = tabela_exemplo()
        vidros = {
            cor: {int(esp): para_decimal(preco) for esp, preco in precos.items()}
            for cor, precos in dados.get("vidros", {}).items()
        }
        aluminio = {
            perfil: {acab: para_decimal(preco) for acab, preco in precos.items()}
            for perfil, precos in dados.get("aluminio", {}).items()
        }
        ferragens = {
            chave: para_decimal(preco) for chave, preco in dados.get("ferragens", {}).items()
        }
        # Perfis e ferragens novos (de versões futuras do app) entram com o preço de exemplo.
        for perfil, precos in base.aluminio.items():
            aluminio.setdefault(perfil, dict(precos))
        for chave, preco in base.ferragens.items():
            ferragens.setdefault(chave, preco)
        return cls(
            vidros=vidros or base.vidros,
            aluminio=aluminio,
            ferragens=ferragens,
            mao_de_obra_m2=para_decimal(dados.get("mao_de_obra_m2", base.mao_de_obra_m2)),
            mao_de_obra_minima=para_decimal(
                dados.get("mao_de_obra_minima", base.mao_de_obra_minima)
            ),
            margem_pct=para_decimal(dados.get("margem_pct", base.margem_pct)),
        )


def _d(valor: str | int) -> Decimal:
    return Decimal(str(valor))


def tabela_exemplo() -> TabelaPrecos:
    """Preços de EXEMPLO (custo), só para testar. Troque pelos reais."""
    return TabelaPrecos(
        vidros={
            "Incolor": {6: _d(120), 8: _d(140), 10: _d(180)},
            "Verde": {6: _d(135), 8: _d(160), 10: _d(205)},
            "Fumê": {6: _d(140), 8: _d(165), 10: _d(210)},
            "Bronze": {6: _d(145), 8: _d(175), 10: _d(220)},
            "Refletivo": {6: _d(190), 8: _d(230), 10: _d(280)},
        },
        aluminio={
            "trilho": {"Branco": _d(38), "Preto": _d(46), "Fosco": _d(42), "Bronze": _d(44)},
            "perfil_u": {"Branco": _d(14), "Preto": _d(17), "Fosco": _d(16), "Bronze": _d(16)},
            "corrimao": {"Branco": _d(70), "Preto": _d(82), "Fosco": _d(76), "Bronze": _d(78)},
        },
        ferragens={
            "roldana": _d(18),
            "trinco": _d(25),
            "puxador": _d(45),
            "fechadura_correr": _d(60),
            "guia_piso": _d(15),
            "kit_pivo": _d(120),
            "fechadura_vidro": _d(90),
            "dobradica": _d(55),
        },
        mao_de_obra_m2=_d(60),
        mao_de_obra_minima=_d(80),
        margem_pct=_d(60),
    )


@dataclass
class Regras:
    """Regras de medida, cobrança e pagamento."""

    # A temperadora cobra cada lado arredondado para cima neste múltiplo (50 mm = 5 cm).
    arredondamento_mm: int = 50
    # Área mínima cobrada por peça de vidro.
    area_minima_m2: Decimal = Decimal("0.25")
    # Desconto para pagamento à vista (Pix/dinheiro).
    desconto_avista_pct: Decimal = Decimal("5")
    # Número máximo de parcelas sem juros no cartão.
    parcelas_sem_juros: int = 10
    # Validade do orçamento em dias.
    validade_dias: int = 15
    # Ajustes de medida por modelo: {"janela_2f": {"transpasse": 60}, ...}
    ajustes_modelos: dict[str, dict[str, int]] = field(default_factory=dict)

    def ajustes_do_modelo(self, chave_modelo: str) -> dict[str, int]:
        return self.ajustes_modelos.get(chave_modelo, {})

    def para_dict(self) -> dict[str, Any]:
        return {
            "arredondamento_mm": self.arredondamento_mm,
            "area_minima_m2": str(self.area_minima_m2),
            "desconto_avista_pct": str(self.desconto_avista_pct),
            "parcelas_sem_juros": self.parcelas_sem_juros,
            "validade_dias": self.validade_dias,
            "ajustes_modelos": {
                modelo: dict(ajustes) for modelo, ajustes in self.ajustes_modelos.items()
            },
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Regras:
        padrao = cls()
        return cls(
            arredondamento_mm=int(dados.get("arredondamento_mm", padrao.arredondamento_mm)),
            area_minima_m2=para_decimal(dados.get("area_minima_m2", padrao.area_minima_m2)),
            desconto_avista_pct=para_decimal(
                dados.get("desconto_avista_pct", padrao.desconto_avista_pct)
            ),
            parcelas_sem_juros=int(dados.get("parcelas_sem_juros", padrao.parcelas_sem_juros)),
            validade_dias=int(dados.get("validade_dias", padrao.validade_dias)),
            ajustes_modelos={
                modelo: {chave: int(valor) for chave, valor in ajustes.items()}
                for modelo, ajustes in dados.get("ajustes_modelos", {}).items()
            },
        )
