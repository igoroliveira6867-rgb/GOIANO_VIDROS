"""O projeto de uma obra: uma ou mais estruturas (vãos) de vidro.

Cada ``Estrutura`` é um vão: a bandeira (opcional) e os módulos lado a lado.
Exemplo: uma fachada de loja de 3,6 m com bandeira::

    Estrutura(
        largura=3600, altura=2800,
        bandeira=Bandeira(altura=500),
        modulos=[Modulo("fixo"), Modulo("pivotante", largura=1000), Modulo("fixo")],
    )

Os módulos sem largura dividem igualmente o espaço que sobra.

O ``Projeto`` junta as estruturas da mesma obra (a porta da sala, a janela da
cozinha...) com o cliente, as observações e como o alumínio é comprado (kit ou
barra: o plano de corte junta os pedaços de todas as estruturas).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from motor.estrutura.tipos import SUBSTRATOS, TIPOS_MODULO

LADOS = ("esquerda", "direita")
ABERTURAS_LIGHT_HOLDER = ("esquerda", "direita", "centro")
# Trilho de cima: preso no teto/verga, no vidro da bandeira, no tubo da bandeira ou só
# nas pontas (vão livre).
APOIOS = ("auto", "teto", "bandeira", "tubo", "pontas")
PESOS = ("auto", "cima", "baixo")  # folhas que correm penduradas em cima ou apoiadas embaixo
ESPESSURAS = (6, 8, 10, 12)
# Alumínio: "medidas" = kit (lista com as medidas); "barras" = barra (plano de corte).
CORTES_ALUMINIO = ("medidas", "barras")
# Perfis: "auto" = o aplicativo põe (mais os arrastados); "manual" = só os arrastados.
MODOS_ALUMINIO = ("auto", "manual")
# Beiradas de uma peça (ou da bandeira) onde se arrasta um perfil.
LADOS_PERFIL = ("cima", "baixo", "esquerda", "direita")
# Como a bandeira encontra as peças de baixo.
JUNCOES_BANDEIRA = ("perfil_u", "ferragens", "tubo")


def _agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _novo_id() -> str:
    return uuid.uuid4().hex[:12]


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


def _escolha(valor: Any, opcoes: tuple[str, ...], padrao: str) -> str:
    return valor if valor in opcoes else padrao


@dataclass
class PerfilManual:
    """Perfil que a pessoa arrastou para uma beirada de uma peça ou da bandeira."""

    perfil: str  # chave do perfil (aba Preços)
    lado: str = "cima"  # "cima", "baixo", "esquerda" ou "direita"
    ajuste_mm: int = 0  # somado ao comprimento da beirada (negativo = desconto)

    def para_dict(self) -> dict[str, Any]:
        return {"perfil": self.perfil, "lado": self.lado, "ajuste_mm": self.ajuste_mm}

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> PerfilManual:
        return cls(
            perfil=str(dados.get("perfil") or ""),
            lado=_escolha(dados.get("lado"), LADOS_PERFIL, "cima"),
            ajuste_mm=_inteiro(dados.get("ajuste_mm"), 0),
        )


def _perfis_manuais(dados: Any) -> list[PerfilManual]:
    if not isinstance(dados, list):
        return []
    perfis = [PerfilManual.de_dict(d) for d in dados if isinstance(d, dict)]
    return [p for p in perfis if p.perfil]


@dataclass
class Modulo:
    tipo: str
    largura: int | None = None  # mm; None = automática (divide o que sobra)
    folhas: int = 0  # Light Holder: folhas; vidro fixo: vidros lado a lado; 0 = padrão
    lado: str = "direita"  # lado da folha móvel (correr 2 folhas) ou do pivô
    abertura: str = "esquerda"  # Light Holder: para onde as folhas juntam
    apoio: str = "auto"  # trilho de cima: "teto", "bandeira", "tubo", "pontas" ou "auto"
    peso: str = "auto"  # folhas que correm: "cima" (penduradas), "baixo" ou "auto"
    transpasse: int | None = None  # mm entre folhas que correm; None = o do modelo
    perfis: list[PerfilManual] = field(default_factory=list)  # arrastados para as beiradas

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
            "perfis": [perfil.para_dict() for perfil in self.perfis],
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Modulo:
        tipo = dados.get("tipo", "fixo")
        return cls(
            tipo=tipo if tipo in TIPOS_MODULO else "fixo",
            largura=_largura(dados.get("largura")),
            folhas=_inteiro(dados.get("folhas"), 0),
            lado=_escolha(dados.get("lado"), LADOS, "direita"),
            abertura=_escolha(dados.get("abertura"), ABERTURAS_LIGHT_HOLDER, "esquerda"),
            apoio=_escolha(dados.get("apoio"), APOIOS, "auto"),
            peso=_escolha(dados.get("peso"), PESOS, "auto"),
            transpasse=_transpasse(dados.get("transpasse")),
            perfis=_perfis_manuais(dados.get("perfis")),
        )


@dataclass
class Bandeira:
    altura: int = 400  # mm, do alto do vão até o trilho/travessa
    divisoes: int = 0  # vidros lado a lado; 0 = um em cima de cada módulo
    # Junção com as peças de baixo: "perfil_u", "ferragens" (conectores entre o vidro
    # fixo e a bandeira) ou "tubo" (tubo 5 × 5 cm em cima das peças de baixo).
    juncao: str = "perfil_u"
    ferragem: str = "conector_bandeira"  # a ferragem da junção "ferragens"
    ferragens_por_vidro: int = 0  # em cada vidro fixo de baixo; 0 = automático
    perfis: list[PerfilManual] = field(default_factory=list)  # arrastados para as beiradas

    def para_dict(self) -> dict[str, Any]:
        return {
            "altura": self.altura,
            "divisoes": self.divisoes,
            "juncao": self.juncao,
            "ferragem": self.ferragem,
            "ferragens_por_vidro": self.ferragens_por_vidro,
            "perfis": [perfil.para_dict() for perfil in self.perfis],
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Bandeira:
        return cls(
            altura=_inteiro(dados.get("altura"), 400),
            divisoes=_inteiro(dados.get("divisoes"), 0),
            juncao=_escolha(dados.get("juncao"), JUNCOES_BANDEIRA, "perfil_u"),
            ferragem=str(dados.get("ferragem") or "conector_bandeira"),
            ferragens_por_vidro=max(0, _inteiro(dados.get("ferragens_por_vidro"), 0)),
            perfis=_perfis_manuais(dados.get("perfis")),
        )


@dataclass
class Estrutura:
    """Um vão: medidas, vidro, paredes, a bandeira e os módulos lado a lado."""

    nome: str = "Estrutura 1"  # ex.: "Porta da sala"
    largura: int = 2000  # vão, mm
    altura: int = 2100
    espessura: int = 8
    cor_vidro: str = "Incolor"
    cor_perfis: str = "Preto"
    fixacao_cima: str = "concreto"  # onde entram os parafusos de cima
    fixacao_lateral: str = "tijolo_macico"  # e os das laterais
    perfil_trilho: str = "kit"  # para o trilho preso só nas pontas
    aluminio: str = "auto"  # perfis: "auto" (o aplicativo põe) ou "manual" (só os arrastados)
    bandeira: Bandeira | None = None
    modulos: list[Modulo] = field(default_factory=list)
    parametros: dict[str, float] = field(default_factory=dict)  # troca os padrões
    id: str = field(default_factory=_novo_id)

    def para_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nome": self.nome,
            "largura": self.largura,
            "altura": self.altura,
            "espessura": self.espessura,
            "cor_vidro": self.cor_vidro,
            "cor_perfis": self.cor_perfis,
            "fixacao_cima": self.fixacao_cima,
            "fixacao_lateral": self.fixacao_lateral,
            "perfil_trilho": self.perfil_trilho,
            "aluminio": self.aluminio,
            "bandeira": self.bandeira.para_dict() if self.bandeira else None,
            "modulos": [modulo.para_dict() for modulo in self.modulos],
            "parametros": dict(self.parametros),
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
            largura=_inteiro(dados.get("largura"), padrao.largura),
            altura=_inteiro(dados.get("altura"), padrao.altura),
            espessura=_inteiro(dados.get("espessura"), padrao.espessura),
            cor_vidro=str(dados.get("cor_vidro") or padrao.cor_vidro),
            cor_perfis=str(dados.get("cor_perfis") or padrao.cor_perfis),
            fixacao_cima=substrato("fixacao_cima", padrao.fixacao_cima),
            fixacao_lateral=substrato("fixacao_lateral", padrao.fixacao_lateral),
            perfil_trilho=str(dados.get("perfil_trilho") or padrao.perfil_trilho),
            aluminio=_escolha(dados.get("aluminio"), MODOS_ALUMINIO, "auto"),
            bandeira=Bandeira.de_dict(bandeira) if isinstance(bandeira, dict) else None,
            modulos=[Modulo.de_dict(m) for m in dados.get("modulos") or [] if isinstance(m, dict)],
            parametros={
                str(chave): float(valor)
                for chave, valor in (dados.get("parametros") or {}).items()
                if isinstance(valor, (int, float))
            },
        )

    def copiar(self) -> Estrutura:
        """Cópia independente (com outro id), para "Duplicar estrutura"."""
        copia = Estrutura.de_dict(self.para_dict())
        copia.id = _novo_id()
        copia.nome = f"{self.nome} (cópia)"
        return copia


@dataclass
class Projeto:
    """A obra: cliente, observações, as estruturas e como o alumínio é comprado."""

    nome: str = "Projeto novo"
    cliente: str = ""
    local: str = ""  # obra, endereço ou cômodo
    observacoes: str = ""
    estruturas: list[Estrutura] = field(default_factory=lambda: [Estrutura()])
    corte_aluminio: str = "medidas"  # "medidas" (kit) ou "barras" (otimizar o corte)
    barra_mm: int = 6000  # comprimento da barra de alumínio
    serra_mm: int = 4  # o que cada corte gasta
    orcamento: int = 0  # número do último orçamento gerado deste projeto
    id: str = field(default_factory=_novo_id)
    criado_em: str = field(default_factory=_agora)
    alterado_em: str = field(default_factory=_agora)

    def para_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nome": self.nome,
            "cliente": self.cliente,
            "local": self.local,
            "observacoes": self.observacoes,
            "estruturas": [estrutura.para_dict() for estrutura in self.estruturas],
            "corte_aluminio": self.corte_aluminio,
            "barra_mm": self.barra_mm,
            "serra_mm": self.serra_mm,
            "orcamento": self.orcamento,
            "criado_em": self.criado_em,
            "alterado_em": self.alterado_em,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Projeto:
        """Lê o projeto salvo.

        Até a versão 0.3 o projeto era uma estrutura só (as medidas junto com o
        cliente): ela vira a "Estrutura 1" do projeto.
        """
        padrao = cls()
        if isinstance(dados.get("estruturas"), list):
            estruturas = [Estrutura.de_dict(d) for d in dados["estruturas"] if isinstance(d, dict)]
        else:
            antiga = Estrutura.de_dict(dados)
            antiga.nome = "Estrutura 1"
            estruturas = [antiga]
        return cls(
            id=str(dados.get("id") or padrao.id),
            nome=str(dados.get("nome") or padrao.nome),
            cliente=str(dados.get("cliente") or ""),
            local=str(dados.get("local") or ""),
            observacoes=str(dados.get("observacoes") or ""),
            estruturas=estruturas or [Estrutura()],
            corte_aluminio=_escolha(dados.get("corte_aluminio"), CORTES_ALUMINIO, "medidas"),
            barra_mm=max(500, _inteiro(dados.get("barra_mm"), padrao.barra_mm)),
            serra_mm=max(0, _inteiro(dados.get("serra_mm"), padrao.serra_mm)),
            orcamento=max(0, _inteiro(dados.get("orcamento"), 0)),
            criado_em=str(dados.get("criado_em") or padrao.criado_em),
            alterado_em=str(dados.get("alterado_em") or padrao.alterado_em),
        )

    def copiar(self) -> Projeto:
        """Cópia independente (com outros ids), para "Duplicar projeto"."""
        copia = Projeto.de_dict(self.para_dict())
        copia.id = _novo_id()
        copia.nome = f"{self.nome} (cópia)"
        copia.orcamento = 0
        for estrutura in copia.estruturas:
            estrutura.id = _novo_id()
        copia.criado_em = copia.alterado_em = _agora()
        return copia

    def nome_nova_estrutura(self) -> str:
        """ "Estrutura 3" (o primeiro número que ainda não tem)."""
        nomes = {estrutura.nome for estrutura in self.estruturas}
        numero = len(self.estruturas) + 1
        while f"Estrutura {numero}" in nomes:
            numero += 1
        return f"Estrutura {numero}"
