"""O projeto de uma estrutura de vidro: o vão, a bandeira e os módulos lado a lado.

Exemplo: uma fachada de loja de 3,6 m com bandeira::

    Estrutura(
        largura=3600, altura=2800,
        bandeira=Bandeira(altura=500),
        modulos=[Modulo("fixo"), Modulo("pivotante", largura=1000), Modulo("fixo")],
    )

Os módulos sem largura dividem igualmente o espaço que sobra.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from motor.estrutura.tipos import SUBSTRATOS, TIPOS_MODULO

LADOS = ("esquerda", "direita")
ABERTURAS_LIGHT_HOLDER = ("esquerda", "direita", "centro")
# Trilho de cima: preso no teto/verga, no vidro da bandeira ou só nas pontas (vão livre).
APOIOS = ("auto", "teto", "bandeira", "pontas")
PESOS = ("auto", "cima", "baixo")  # folhas que correm penduradas em cima ou apoiadas embaixo
ESPESSURAS = (6, 8, 10, 12)
# Alumínio na prancha: lista com as medidas (kit ou já cortado) ou plano de corte em barras.
CORTES_ALUMINIO = ("medidas", "barras")


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _inteiro(valor: Any, padrao: int) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def _transpasse(valor: Any) -> int | None:
    """Transpasse salvo: número de 0 a 500 mm, ou None (o do modelo)."""
    if valor is None or valor == "":
        return None
    transpasse = _inteiro(valor, -1)
    return transpasse if 0 <= transpasse <= 500 else None


def _largura(valor: Any) -> int | None:
    """Largura salva: número positivo, ou None (automática)."""
    largura = _inteiro(valor, 0)
    return largura if largura > 0 else None


@dataclass
class Modulo:
    tipo: str
    largura: int | None = None  # mm; None = automática (divide o que sobra)
    folhas: int = 0  # Light Holder: folhas; vidro fixo: vidros lado a lado; 0 = padrão
    lado: str = "direita"  # lado da folha móvel (correr 2 folhas) ou do pivô
    abertura: str = "esquerda"  # Light Holder: para onde as folhas juntam
    apoio: str = "auto"  # trilho de cima: "teto", "bandeira", "pontas" ou "auto"
    peso: str = "auto"  # folhas que correm: "cima" (penduradas), "baixo" ou "auto"
    transpasse: int | None = None  # mm entre folhas que correm; None = o do modelo

    @property
    def tipo_modulo(self):
        return TIPOS_MODULO[self.tipo]

    def numero_de_folhas(self) -> int:
        tipo = self.tipo_modulo
        if not self.folhas:
            return tipo.folhas_padrao
        return max(tipo.folhas_min, min(tipo.folhas_max, self.folhas))

    def para_dict(self) -> dict[str, Any]:
        return {
            "tipo": self.tipo,
            "largura": self.largura,
            "folhas": self.folhas,
            "lado": self.lado,
            "abertura": self.abertura,
            "apoio": self.apoio,
            "peso": self.peso,
            "transpasse": self.transpasse,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Modulo:
        tipo = dados.get("tipo", "fixo")
        return cls(
            tipo=tipo if tipo in TIPOS_MODULO else "fixo",
            largura=_largura(dados.get("largura")),
            folhas=_inteiro(dados.get("folhas"), 0),
            lado=dados.get("lado") if dados.get("lado") in LADOS else "direita",
            abertura=dados.get("abertura")
            if dados.get("abertura") in ABERTURAS_LIGHT_HOLDER
            else "esquerda",
            apoio=dados.get("apoio") if dados.get("apoio") in APOIOS else "auto",
            peso=dados.get("peso") if dados.get("peso") in PESOS else "auto",
            transpasse=_transpasse(dados.get("transpasse")),
        )


@dataclass
class Bandeira:
    altura: int = 400  # mm, do alto do vão até o trilho/travessa
    divisoes: int = 0  # vidros lado a lado; 0 = um em cima de cada módulo

    def para_dict(self) -> dict[str, Any]:
        return {"altura": self.altura, "divisoes": self.divisoes}

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Bandeira:
        return cls(
            altura=_inteiro(dados.get("altura"), 400), divisoes=_inteiro(dados.get("divisoes"), 0)
        )


@dataclass
class Estrutura:
    nome: str = "Projeto novo"
    cliente: str = ""
    local: str = ""  # obra, endereço ou cômodo
    observacoes: str = ""
    largura: int = 2000  # vão, mm
    altura: int = 2100
    espessura: int = 8
    cor_vidro: str = "Incolor"
    cor_perfis: str = "Preto"
    fixacao_cima: str = "concreto"  # onde entram os parafusos de cima
    fixacao_lateral: str = "tijolo_macico"  # e os das laterais
    perfil_trilho: str = "kit"  # para o trilho preso só nas pontas
    corte_aluminio: str = "medidas"  # "medidas" ou "barras" (otimizar o corte)
    barra_mm: int = 6000  # comprimento da barra de alumínio
    serra_mm: int = 4  # o que cada corte gasta
    bandeira: Bandeira | None = None
    modulos: list[Modulo] = field(default_factory=list)
    parametros: dict[str, float] = field(default_factory=dict)  # troca os padrões
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    criado_em: str = field(default_factory=_agora)
    alterado_em: str = field(default_factory=_agora)

    def para_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nome": self.nome,
            "cliente": self.cliente,
            "local": self.local,
            "observacoes": self.observacoes,
            "largura": self.largura,
            "altura": self.altura,
            "espessura": self.espessura,
            "cor_vidro": self.cor_vidro,
            "cor_perfis": self.cor_perfis,
            "fixacao_cima": self.fixacao_cima,
            "fixacao_lateral": self.fixacao_lateral,
            "perfil_trilho": self.perfil_trilho,
            "corte_aluminio": self.corte_aluminio,
            "barra_mm": self.barra_mm,
            "serra_mm": self.serra_mm,
            "bandeira": self.bandeira.para_dict() if self.bandeira else None,
            "modulos": [modulo.para_dict() for modulo in self.modulos],
            "parametros": dict(self.parametros),
            "criado_em": self.criado_em,
            "alterado_em": self.alterado_em,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Estrutura:
        padrao = cls()
        bandeira = dados.get("bandeira")

        def substrato(chave: str, valor_padrao: str) -> str:
            valor = dados.get(chave)
            return valor if valor in SUBSTRATOS else valor_padrao

        return cls(
            id=str(dados.get("id") or padrao.id),
            nome=str(dados.get("nome") or padrao.nome),
            cliente=str(dados.get("cliente") or ""),
            local=str(dados.get("local") or ""),
            observacoes=str(dados.get("observacoes") or ""),
            largura=_inteiro(dados.get("largura"), padrao.largura),
            altura=_inteiro(dados.get("altura"), padrao.altura),
            espessura=_inteiro(dados.get("espessura"), padrao.espessura),
            cor_vidro=str(dados.get("cor_vidro") or padrao.cor_vidro),
            cor_perfis=str(dados.get("cor_perfis") or padrao.cor_perfis),
            fixacao_cima=substrato("fixacao_cima", padrao.fixacao_cima),
            fixacao_lateral=substrato("fixacao_lateral", padrao.fixacao_lateral),
            perfil_trilho=str(dados.get("perfil_trilho") or padrao.perfil_trilho),
            corte_aluminio=dados.get("corte_aluminio")
            if dados.get("corte_aluminio") in CORTES_ALUMINIO
            else padrao.corte_aluminio,
            barra_mm=max(500, _inteiro(dados.get("barra_mm"), padrao.barra_mm)),
            serra_mm=max(0, _inteiro(dados.get("serra_mm"), padrao.serra_mm)),
            bandeira=Bandeira.de_dict(bandeira) if isinstance(bandeira, dict) else None,
            modulos=[Modulo.de_dict(m) for m in dados.get("modulos") or [] if isinstance(m, dict)],
            parametros={
                str(chave): float(valor)
                for chave, valor in (dados.get("parametros") or {}).items()
                if isinstance(valor, (int, float))
            },
            criado_em=str(dados.get("criado_em") or padrao.criado_em),
            alterado_em=str(dados.get("alterado_em") or padrao.alterado_em),
        )

    def copiar(self) -> Estrutura:
        """Cópia independente (com outro id), para "Duplicar projeto"."""
        copia = Estrutura.de_dict(self.para_dict())
        copia.id = uuid.uuid4().hex[:12]
        copia.nome = f"{self.nome} (cópia)"
        copia.criado_em = copia.alterado_em = _agora()
        return copia
