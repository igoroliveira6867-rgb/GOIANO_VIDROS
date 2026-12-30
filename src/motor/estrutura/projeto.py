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

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from motor.estrutura.tipos import SUBSTRATOS, TIPOS_MODULO, parametro_no_limite
from motor.ids import id_do_conteudo, novo_id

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
# Ferragens: o mesmo.
MODOS_FERRAGENS = ("auto", "manual")
# Beiradas de uma peça (ou da bandeira) onde se arrasta um perfil. "entre" = no encontro
# de dois vidros da peça (a mão amiga do Light Holder).
LADOS_PERFIL = ("cima", "baixo", "esquerda", "direita", "entre")
# De que beirada do vidro se mede a altura de uma ferragem.
BASES_FERRAGEM = ("baixo", "cima")
# Como o trilho (ou perfil) de baixo e os das laterais são presos: parafuso, só silicone
# ou nada.
FIXAR = ("parafuso", "pu", "nada")
# Como a bandeira encontra as peças de baixo.
JUNCOES_BANDEIRA = ("perfil_u", "ferragens", "tubo")
PERFIL_TUBO = "tubo_50x50"  # o tubo 5 × 5 da junção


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


def _escolha(valor: Any, opcoes: tuple[str, ...], padrao: str) -> str:
    return valor if valor in opcoes else padrao


@dataclass
class PerfilManual:
    """Perfil que a pessoa arrastou para uma beirada de uma peça ou da bandeira."""

    perfil: str  # chave do perfil (aba Preços)
    lado: str = "cima"  # "cima", "baixo", "esquerda", "direita" ou "entre" (dois vidros)
    ajuste_mm: int = 0  # somado ao comprimento da beirada (negativo = desconto)
    encontro: int = 0  # "entre": 1 = entre o 1º e o 2º vidro, 2 = entre o 2º e o 3º...

    def para_dict(self) -> dict[str, Any]:
        return {
            "perfil": self.perfil,
            "lado": self.lado,
            "ajuste_mm": self.ajuste_mm,
            "encontro": self.encontro,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> PerfilManual:
        lado = _escolha(dados.get("lado"), LADOS_PERFIL, "cima")
        return cls(
            perfil=str(dados.get("perfil") or ""),
            lado=lado,
            ajuste_mm=_inteiro(dados.get("ajuste_mm"), 0),
            encontro=max(1, _inteiro(dados.get("encontro"), 1)) if lado == "entre" else 0,
        )


def _perfis_manuais(dados: Any) -> list[PerfilManual]:
    if not isinstance(dados, list):
        return []
    perfis = [PerfilManual.de_dict(d) for d in dados if isinstance(d, dict)]
    return [p for p in perfis if p.perfil]


@dataclass
class FerragemManual:
    """Ferragem que a pessoa colocou num vidro (puxador, fechadura, conector...).

    O lugar é medido nas beiradas do vidro, para ela ir junto quando a medida do vão
    muda: um puxador a 60 mm da beirada direita continua a 60 mm dela.
    """

    ferragem: str  # chave da ferragem (aba Preços)
    vidro: int = 1  # qual vidro da peça (ou da bandeira), da esquerda para a direita
    lado: str = "esquerda"  # a beirada do vidro de onde sai a distância
    distancia_mm: int = 60  # dessa beirada até o meio da ferragem
    base: str = "baixo"  # a altura sai da beirada de baixo ou da de cima do vidro
    altura_mm: int = 1000  # dessa beirada até o meio da ferragem

    @property
    def lugar(self) -> str:
        """ "60 mm da direita e 1000 mm de baixo"; 0 mm = "na beirada de cima"."""
        de_lado = (self.distancia_mm, f"da {self.lado}", f"na beirada {self.lado}")
        de_base = (self.altura_mm, f"de {self.base}", f"na beirada de {self.base}")
        medidas = [f"{mm} mm {de}" for mm, de, _ in (de_lado, de_base) if mm]
        encostada = [beirada for mm, _, beirada in (de_lado, de_base) if not mm]
        return ", ".join(filter(None, [" e ".join(medidas), *encostada]))

    def para_dict(self) -> dict[str, Any]:
        return {
            "ferragem": self.ferragem,
            "vidro": self.vidro,
            "lado": self.lado,
            "distancia_mm": self.distancia_mm,
            "base": self.base,
            "altura_mm": self.altura_mm,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> FerragemManual:
        return cls(
            ferragem=str(dados.get("ferragem") or ""),
            vidro=max(1, _inteiro(dados.get("vidro"), 1)),
            lado=_escolha(dados.get("lado"), LADOS, "esquerda"),
            distancia_mm=max(0, _inteiro(dados.get("distancia_mm"), 60)),
            base=_escolha(dados.get("base"), BASES_FERRAGEM, "baixo"),
            altura_mm=max(0, _inteiro(dados.get("altura_mm"), 1000)),
        )


def _ferragens_manuais(dados: Any) -> list[FerragemManual]:
    if not isinstance(dados, list):
        return []
    ferragens = [FerragemManual.de_dict(d) for d in dados if isinstance(d, dict)]
    return [f for f in ferragens if f.ferragem]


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
    ferragens: list[FerragemManual] = field(default_factory=list)  # arrastadas para os vidros
    sem_ferragens: list[str] = field(default_factory=list)  # automáticas que a pessoa tirou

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
            "ferragens": [ferragem.para_dict() for ferragem in self.ferragens],
            "sem_ferragens": list(self.sem_ferragens),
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
            ferragens=_ferragens_manuais(dados.get("ferragens")),
            sem_ferragens=[str(chave) for chave in dados.get("sem_ferragens") or [] if chave],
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
    ferragens: list[FerragemManual] = field(default_factory=list)  # arrastadas para os vidros

    @property
    def tubo_arrastado(self) -> bool:
        """A pessoa pôs o tubo 5 × 5 embaixo da bandeira: ele é a junção."""
        return any(p.perfil == PERFIL_TUBO and p.lado == "baixo" for p in self.perfis)

    @property
    def juncao_usada(self) -> str:
        """A junção que vale na conta: o tubo arrastado manda mais que a escolhida."""
        return "tubo" if self.tubo_arrastado else self.juncao

    def trocar_juncao(self, juncao: str) -> None:
        """Escolhe outra junção; o tubo arrastado sai, se não for a do tubo."""
        self.juncao = juncao
        if juncao != "tubo":
            self.perfis = [p for p in self.perfis if (p.perfil, p.lado) != (PERFIL_TUBO, "baixo")]

    def para_dict(self) -> dict[str, Any]:
        return {
            "altura": self.altura,
            "divisoes": self.divisoes,
            "juncao": self.juncao,
            "ferragem": self.ferragem,
            "ferragens_por_vidro": self.ferragens_por_vidro,
            "perfis": [perfil.para_dict() for perfil in self.perfis],
            "ferragens": [ferragem.para_dict() for ferragem in self.ferragens],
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
            ferragens=_ferragens_manuais(dados.get("ferragens")),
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
    fixar_baixo: str = "pu"  # embaixo: "parafuso", "pu" (só silicone) ou "nada"
    fixar_laterais: str = "parafuso"  # nas laterais: o mesmo
    perfil_trilho: str = "kit"  # para o trilho preso só nas pontas
    aluminio: str = "auto"  # perfis: "auto" (o aplicativo põe) ou "manual" (só os arrastados)
    modo_ferragens: str = "auto"  # ferragens: "auto" ou "manual" (só as arrastadas)
    bandeira: Bandeira | None = None
    modulos: list[Modulo] = field(default_factory=list)
    parametros: dict[str, float] = field(default_factory=dict)  # troca os padrões
    id: str = field(default_factory=novo_id)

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
            "fixar_baixo": self.fixar_baixo,
            "fixar_laterais": self.fixar_laterais,
            "perfil_trilho": self.perfil_trilho,
            "aluminio": self.aluminio,
            "modo_ferragens": self.modo_ferragens,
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
            # Projetos salvos até a 0.5 não têm estas chaves: embaixo a empresa só usa cola.
            fixar_baixo=_escolha(dados.get("fixar_baixo"), FIXAR, padrao.fixar_baixo),
            fixar_laterais=_escolha(dados.get("fixar_laterais"), FIXAR, padrao.fixar_laterais),
            perfil_trilho=str(dados.get("perfil_trilho") or padrao.perfil_trilho),
            aluminio=_escolha(dados.get("aluminio"), MODOS_ALUMINIO, "auto"),
            modo_ferragens=_escolha(dados.get("modo_ferragens"), MODOS_FERRAGENS, "auto"),
            bandeira=Bandeira.de_dict(bandeira) if isinstance(bandeira, dict) else None,
            modulos=[Modulo.de_dict(m) for m in dados.get("modulos") or [] if isinstance(m, dict)],
            parametros={
                str(chave): parametro_no_limite(str(chave), float(valor))
                for chave, valor in (dados.get("parametros") or {}).items()
                if isinstance(valor, (int, float)) and math.isfinite(valor)
            },
        )

    def copiar(self) -> Estrutura:
        """Cópia independente (com outro id), para "Duplicar estrutura"."""
        copia = Estrutura.de_dict(self.para_dict())
        copia.id = novo_id()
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
    id: str = field(default_factory=novo_id)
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
        id_projeto = str(dados.get("id") or padrao.id)
        if isinstance(dados.get("estruturas"), list):
            estruturas = [
                Estrutura.de_dict({"id": id_do_conteudo(id_projeto, posicao), **estrutura})
                for posicao, estrutura in enumerate(dados["estruturas"])
                if isinstance(estrutura, dict)
            ]
        else:
            antiga = Estrutura.de_dict(dados)
            antiga.nome = "Estrutura 1"
            estruturas = [antiga]
        return cls(
            id=id_projeto,
            nome=str(dados.get("nome") or padrao.nome),
            cliente=str(dados.get("cliente") or ""),
            local=str(dados.get("local") or ""),
            observacoes=str(dados.get("observacoes") or ""),
            estruturas=estruturas or [Estrutura()],
            corte_aluminio=_escolha(dados.get("corte_aluminio"), CORTES_ALUMINIO, "medidas"),
            barra_mm=max(500, _inteiro(dados.get("barra_mm"), padrao.barra_mm)),
            serra_mm=max(0, _inteiro(dados.get("serra_mm"), padrao.serra_mm)),
            orcamento=max(0, _inteiro(dados.get("orcamento"), 0)),
            criado_em=str(dados.get("criado_em") or dados.get("alterado_em") or padrao.criado_em),
            alterado_em=str(dados.get("alterado_em") or padrao.alterado_em),
        )

    def copiar(self) -> Projeto:
        """Cópia independente (com outros ids), para "Duplicar projeto"."""
        copia = Projeto.de_dict(self.para_dict())
        copia.id = novo_id()
        copia.nome = f"{self.nome} (cópia)"
        copia.orcamento = 0
        for estrutura in copia.estruturas:
            estrutura.id = novo_id()
        copia.criado_em = copia.alterado_em = _agora()
        return copia

    def nome_nova_estrutura(self) -> str:
        """ "Estrutura 3" (o primeiro número que ainda não tem)."""
        nomes = {estrutura.nome for estrutura in self.estruturas}
        numero = len(self.estruturas) + 1
        while f"Estrutura {numero}" in nomes:
            numero += 1
        return f"Estrutura {numero}"
