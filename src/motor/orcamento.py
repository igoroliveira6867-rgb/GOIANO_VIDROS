"""Dados de um orçamento: cliente, itens e condições."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from motor.dinheiro import ZERO, para_decimal

SITUACOES = ("Em aberto", "Aprovado", "Recusado", "Concluído")


@dataclass
class Cliente:
    nome: str = ""
    telefone: str = ""
    endereco: str = ""

    def para_dict(self) -> dict[str, Any]:
        return {"nome": self.nome, "telefone": self.telefone, "endereco": self.endereco}

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Cliente:
        return cls(
            nome=str(dados.get("nome", "")),
            telefone=str(dados.get("telefone", "")),
            endereco=str(dados.get("endereco", "")),
        )


@dataclass
class ItemOrcamento:
    """Um produto do orçamento: modelo, medidas do vão e materiais escolhidos."""

    modelo: str  # chave em motor.modelos.CATALOGO
    medidas: dict[str, int]  # em mm, ex.: {"largura": 1200, "altura": 1000}
    cor: str = "Incolor"
    espessura: int = 8
    acabamento: str = "Branco"  # cor do alumínio
    quantidade: int = 1
    ambiente: str = ""  # ex.: "Banheiro da suíte"
    com_instalacao: bool = True

    def para_dict(self) -> dict[str, Any]:
        return {
            "modelo": self.modelo,
            "medidas": dict(self.medidas),
            "cor": self.cor,
            "espessura": self.espessura,
            "acabamento": self.acabamento,
            "quantidade": self.quantidade,
            "ambiente": self.ambiente,
            "com_instalacao": self.com_instalacao,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> ItemOrcamento:
        return cls(
            modelo=str(dados["modelo"]),
            medidas={chave: int(valor) for chave, valor in dados.get("medidas", {}).items()},
            cor=str(dados.get("cor", "Incolor")),
            espessura=int(dados.get("espessura", 8)),
            acabamento=str(dados.get("acabamento", "Branco")),
            quantidade=int(dados.get("quantidade", 1)),
            ambiente=str(dados.get("ambiente", "")),
            com_instalacao=bool(dados.get("com_instalacao", True)),
        )


@dataclass
class Orcamento:
    numero: int = 0
    data: date = field(default_factory=date.today)
    cliente: Cliente = field(default_factory=Cliente)
    itens: list[ItemOrcamento] = field(default_factory=list)
    desconto_pct: Decimal = ZERO
    deslocamento: Decimal = ZERO  # frete/deslocamento cobrado à parte
    observacoes: str = ""
    situacao: str = SITUACOES[0]

    def valido_ate(self, validade_dias: int) -> date:
        return self.data + timedelta(days=validade_dias)

    def para_dict(self) -> dict[str, Any]:
        return {
            "numero": self.numero,
            "data": self.data.isoformat(),
            "cliente": self.cliente.para_dict(),
            "itens": [item.para_dict() for item in self.itens],
            "desconto_pct": str(self.desconto_pct),
            "deslocamento": str(self.deslocamento),
            "observacoes": self.observacoes,
            "situacao": self.situacao,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Orcamento:
        return cls(
            numero=int(dados.get("numero", 0)),
            data=date.fromisoformat(dados["data"]) if dados.get("data") else date.today(),
            cliente=Cliente.de_dict(dados.get("cliente", {})),
            itens=[ItemOrcamento.de_dict(item) for item in dados.get("itens", [])],
            desconto_pct=para_decimal(dados.get("desconto_pct", "0")),
            deslocamento=para_decimal(dados.get("deslocamento", "0")),
            observacoes=str(dados.get("observacoes", "")),
            situacao=str(dados.get("situacao", SITUACOES[0])),
        )
