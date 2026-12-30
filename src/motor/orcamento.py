"""Dados de um orçamento: cliente, itens e condições."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from motor.dinheiro import ZERO, para_decimal
from motor.ids import id_do_conteudo, novo_id
from motor.modelos import Peca, TrechoPerfil, UsoFerragem

SITUACOES = ("Em aberto", "Aprovado", "Recusado", "Concluído")
# Alumínio de um item que veio de projeto: "kit" (os metros dos pedaços) ou "barra"
# (as barras inteiras do plano de corte, divididas entre as estruturas).
ALUMINIO_ORCAMENTO = ("kit", "barra")


def _inteiro(valor: Any, padrao: int = 0) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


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


@dataclass(frozen=True)
class MateriaisProjeto:
    """O que uma estrutura da aba Projetos leva, guardado quando o orçamento foi gerado.

    As medidas ficam como estavam naquela hora (mudar o projeto depois não muda
    o orçamento já mandado); os preços vêm da tabela, como nos outros itens.
    """

    nome: str  # o que é, ex.: "Vidro fixo (×2) + Porta de correr 2 folhas + bandeira"
    pecas: tuple[Peca, ...] = ()  # vidros, com a medida de corte
    perfis: tuple[TrechoPerfil, ...] = ()  # pedaços de alumínio (medida de corte)
    ferragens: tuple[UsoFerragem, ...] = ()
    aluminio: str = "kit"  # "kit" ou "barra"
    aluminio_mm: tuple[tuple[str, int], ...] = ()  # (perfil, mm cobrados), já com as vias
    projeto_id: str = ""
    estrutura_id: str = ""

    def para_dict(self) -> dict[str, Any]:
        return {
            "nome": self.nome,
            "pecas": [
                {
                    "nome": p.nome,
                    "largura_mm": p.largura_mm,
                    "altura_mm": p.altura_mm,
                    "quantidade": p.quantidade,
                    "furacao": p.furacao,
                    "movel": p.movel,
                }
                for p in self.pecas
            ],
            "perfis": [
                {
                    "perfil": t.perfil,
                    "descricao": t.descricao,
                    "comprimento_mm": t.comprimento_mm,
                    "quantidade": t.quantidade,
                }
                for t in self.perfis
            ],
            "ferragens": [
                {"ferragem": u.ferragem, "quantidade": u.quantidade} for u in self.ferragens
            ],
            "aluminio": self.aluminio,
            "aluminio_mm": [[perfil, mm] for perfil, mm in self.aluminio_mm],
            "projeto_id": self.projeto_id,
            "estrutura_id": self.estrutura_id,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> MateriaisProjeto:
        pecas = tuple(
            Peca(
                str(p.get("nome", "Vidro")),
                _inteiro(p.get("largura_mm")),
                _inteiro(p.get("altura_mm")),
                max(1, _inteiro(p.get("quantidade"), 1)),
                str(p.get("furacao", "")),
                bool(p.get("movel", False)),
            )
            for p in dados.get("pecas") or []
            if isinstance(p, dict)
        )
        perfis = tuple(
            TrechoPerfil(
                str(t.get("perfil", "")),
                str(t.get("descricao", "")),
                _inteiro(t.get("comprimento_mm")),
                max(0, _inteiro(t.get("quantidade"), 1)),
            )
            for t in dados.get("perfis") or []
            if isinstance(t, dict)
        )
        ferragens = tuple(
            UsoFerragem(str(u.get("ferragem", "")), max(0, _inteiro(u.get("quantidade"), 1)))
            for u in dados.get("ferragens") or []
            if isinstance(u, dict) and u.get("ferragem")
        )
        aluminio_mm = tuple(
            (str(par[0]), max(0, _inteiro(par[1])))
            for par in dados.get("aluminio_mm") or []
            if isinstance(par, (list, tuple)) and len(par) == 2 and par[0]
        )
        aluminio = dados.get("aluminio")
        return cls(
            nome=str(dados.get("nome") or "Projeto"),
            pecas=pecas,
            perfis=perfis,
            ferragens=ferragens,
            aluminio=aluminio if aluminio in ALUMINIO_ORCAMENTO else "kit",
            aluminio_mm=aluminio_mm,
            projeto_id=str(dados.get("projeto_id", "")),
            estrutura_id=str(dados.get("estrutura_id", "")),
        )


@dataclass
class ItemOrcamento:
    """Um produto do orçamento: modelo, medidas do vão e materiais escolhidos.

    Item que veio de um projeto (aba Projetos) tem ``modelo == "projeto"`` e os
    materiais em ``projeto``.
    """

    modelo: str  # chave em motor.modelos.CATALOGO
    medidas: dict[str, int]  # em mm, ex.: {"largura": 1200, "altura": 1000}
    cor: str = "Incolor"
    espessura: int = 8
    acabamento: str = "Branco"  # cor do alumínio
    quantidade: int = 1
    ambiente: str = ""  # ex.: "Banheiro da suíte"
    com_instalacao: bool = True
    projeto: MateriaisProjeto | None = None  # item gerado a partir de um projeto
    id: str = field(default_factory=novo_id, compare=False)

    def copiar(self) -> ItemOrcamento:
        """Outro item igual a este (com outro id), para "Duplicar"."""
        return replace(self, medidas=dict(self.medidas), id=novo_id())

    def para_dict(self) -> dict[str, Any]:
        dados = {
            "id": self.id,
            "modelo": self.modelo,
            "medidas": dict(self.medidas),
            "cor": self.cor,
            "espessura": self.espessura,
            "acabamento": self.acabamento,
            "quantidade": self.quantidade,
            "ambiente": self.ambiente,
            "com_instalacao": self.com_instalacao,
        }
        if self.projeto is not None:
            dados["projeto"] = self.projeto.para_dict()
        return dados

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> ItemOrcamento:
        projeto = dados.get("projeto")
        return cls(
            modelo=str(dados["modelo"]),
            medidas={chave: int(valor) for chave, valor in dados.get("medidas", {}).items()},
            cor=str(dados.get("cor", "Incolor")),
            espessura=int(dados.get("espessura", 8)),
            acabamento=str(dados.get("acabamento", "Branco")),
            quantidade=int(dados.get("quantidade", 1)),
            ambiente=str(dados.get("ambiente", "")),
            com_instalacao=bool(dados.get("com_instalacao", True)),
            projeto=MateriaisProjeto.de_dict(projeto) if isinstance(projeto, dict) else None,
            id=str(dados.get("id") or novo_id()),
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
    # O número que tinha, se precisou mudar: outro aparelho já tinha usado o mesmo.
    numero_antigo: int = 0
    id: str = field(default_factory=novo_id, compare=False)
    alterado_em: str = ""  # quando foi salvo pela última vez; vazio nos de antes da 0.8

    def valido_ate(self, validade_dias: int) -> date:
        return self.data + timedelta(days=validade_dias)

    def para_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "numero": self.numero,
            "data": self.data.isoformat(),
            "cliente": self.cliente.para_dict(),
            "itens": [item.para_dict() for item in self.itens],
            "desconto_pct": str(self.desconto_pct),
            "deslocamento": str(self.deslocamento),
            "observacoes": self.observacoes,
            "situacao": self.situacao,
            "numero_antigo": self.numero_antigo,
            "alterado_em": self.alterado_em,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Orcamento:
        # Os salvos até a 0.7 não têm id. Ganham um que sai do conteúdo, para ser sempre o
        # mesmo até o arquivo ser gravado de novo.
        id_orcamento = str(dados.get("id") or id_do_conteudo(dados))
        itens = [
            ItemOrcamento.de_dict({"id": id_do_conteudo(id_orcamento, posicao), **item})
            for posicao, item in enumerate(dados.get("itens", []))
        ]
        return cls(
            numero=int(dados.get("numero", 0)),
            data=date.fromisoformat(dados["data"]) if dados.get("data") else date.today(),
            cliente=Cliente.de_dict(dados.get("cliente", {})),
            itens=itens,
            desconto_pct=para_decimal(dados.get("desconto_pct", "0")),
            deslocamento=para_decimal(dados.get("deslocamento", "0")),
            observacoes=str(dados.get("observacoes", "")),
            situacao=str(dados.get("situacao", SITUACOES[0])),
            numero_antigo=_inteiro(dados.get("numero_antigo")),
            id=id_orcamento,
            alterado_em=str(dados.get("alterado_em", "")),
        )
