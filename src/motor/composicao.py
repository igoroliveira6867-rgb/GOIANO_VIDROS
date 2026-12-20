"""Composição de um modelo: que perfis de alumínio e que ferragens ele leva.

Cada modelo (janela de correr 2 folhas, porta de correr...) vem com uma
composição padrão (``Modelo.composicao`` em ``motor.modelos``). A empresa pode
trocar em Ajustes > Modelos: a composição dela fica em ``Regras.composicoes``.

Uma linha de perfil diz o comprimento a partir de uma medida de referência do
modelo (largura do vão, altura da folha móvel...) mais um ajuste em mm, e
quantas vezes entra (no total, por folha, por folha móvel ou por folha fixa).
Uma linha de ferragem diz a quantidade do mesmo jeito.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Medidas de onde sai o comprimento de cada perfil.
MEDIDAS: dict[str, str] = {
    "largura": "Largura do vão",
    "altura": "Altura do vão",
    "profundidade": "Lado 2 do vão",
    "largura_folha": "Largura da folha",
    "largura_folha_2": "Largura da folha do lado 2",
    "altura_folha_fixa": "Altura da folha fixa",
    "altura_folha_movel": "Altura da folha móvel",
    "fixa": "Medida fixa (só o valor em mm)",
}

# Como a quantidade se multiplica.
POR: dict[str, str] = {
    "un": "no total",
    "folha": "por folha",
    "folha_movel": "por folha móvel",
    "folha_fixa": "por folha fixa",
}


def _inteiro(valor: Any, padrao: int) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


@dataclass(frozen=True)
class LinhaPerfil:
    perfil: str  # chave do perfil (motor.precos.PERFIS ou criado na aba Preços)
    descricao: str = ""  # onde vai (ex.: "Perfil U nas laterais"); vazio = nome do perfil
    medida: str = "largura"  # chave de MEDIDAS
    ajuste_mm: int = 0  # somado à medida (negativo = desconto)
    quantidade: int = 1
    por: str = "un"  # chave de POR

    def comprimento(self, referencias: Mapping[str, int]) -> int:
        base = 0 if self.medida == "fixa" else referencias.get(self.medida, 0)
        return base + self.ajuste_mm

    def para_dict(self) -> dict[str, Any]:
        return {
            "perfil": self.perfil,
            "descricao": self.descricao,
            "medida": self.medida,
            "ajuste_mm": self.ajuste_mm,
            "quantidade": self.quantidade,
            "por": self.por,
        }

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> LinhaPerfil:
        medida = str(dados.get("medida", "largura"))
        por = str(dados.get("por", "un"))
        return cls(
            perfil=str(dados.get("perfil", "")),
            descricao=str(dados.get("descricao", "")),
            medida=medida if medida in MEDIDAS else "largura",
            ajuste_mm=_inteiro(dados.get("ajuste_mm"), 0),
            quantidade=max(0, _inteiro(dados.get("quantidade"), 1)),
            por=por if por in POR else "un",
        )


@dataclass(frozen=True)
class LinhaFerragem:
    ferragem: str  # chave da ferragem (motor.precos.FERRAGENS ou criada na aba Preços)
    quantidade: int = 1
    por: str = "un"

    def para_dict(self) -> dict[str, Any]:
        return {"ferragem": self.ferragem, "quantidade": self.quantidade, "por": self.por}

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> LinhaFerragem:
        por = str(dados.get("por", "un"))
        return cls(
            ferragem=str(dados.get("ferragem", "")),
            quantidade=max(0, _inteiro(dados.get("quantidade"), 1)),
            por=por if por in POR else "un",
        )


@dataclass(frozen=True)
class ComposicaoModelo:
    perfis: tuple[LinhaPerfil, ...] = ()
    ferragens: tuple[LinhaFerragem, ...] = ()

    def para_dict(self) -> dict[str, Any]:
        return {
            "perfis": [linha.para_dict() for linha in self.perfis],
            "ferragens": [linha.para_dict() for linha in self.ferragens],
        }

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> ComposicaoModelo:
        perfis = tuple(LinhaPerfil.de_dict(d) for d in dados.get("perfis", []) or [])
        ferragens = tuple(LinhaFerragem.de_dict(d) for d in dados.get("ferragens", []) or [])
        return cls(
            perfis=tuple(linha for linha in perfis if linha.perfil),
            ferragens=tuple(linha for linha in ferragens if linha.ferragem),
        )


def perfil(
    chave: str,
    descricao: str,
    medida: str = "largura",
    quantidade: int = 1,
    por: str = "un",
    ajuste_mm: int = 0,
) -> LinhaPerfil:
    """Atalho para escrever as composições padrão."""
    return LinhaPerfil(chave, descricao, medida, ajuste_mm, quantidade, por)


def ferragem(chave: str, quantidade: int = 1, por: str = "un") -> LinhaFerragem:
    return LinhaFerragem(chave, quantidade, por)
