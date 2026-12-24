"""Cálculo do orçamento: vidro, alumínio, ferragens, instalação e totais.

Como o preço de um item é formado:

1. Cada peça de vidro tem a largura e a altura arredondadas para cima no
   múltiplo da temperadora (ex.: 5 cm). Se a área ficar abaixo da área
   mínima, cobra-se a mínima. Essa é a **área cobrada**.
2. Vidro = área cobrada × R$/m² da cor e espessura.
3. Alumínio = metros de cada perfil × R$/m do acabamento.
4. Ferragens = quantidade × R$/unidade.
5. Margem = (vidro + alumínio + ferragens) × margem %.
6. Instalação = área cobrada × R$/m², com valor mínimo por unidade instalada.
7. Preço do item = materiais + margem + instalação.

Item que veio de um projeto (aba Projetos) já traz os vidros, os pedaços de
alumínio e as ferragens (``ItemOrcamento.projeto``); o alumínio cobrado é o que
foi guardado: os metros dos pedaços (kit) ou a parte das barras inteiras (barra).

No orçamento: total = soma dos itens − desconto + deslocamento.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from motor.dinheiro import CEM, ZERO, dinheiro, porcentagem
from motor.erros import ErroDeCalculo
from motor.medidas import area_m2, arredondar_para_cima, metros
from motor.modelos import Composicao, Modelo, Peca, TrechoPerfil, obter_modelo
from motor.orcamento import ItemOrcamento, Orcamento
from motor.precos import Regras, TabelaPrecos


@dataclass(frozen=True)
class PecaCalculada:
    nome: str
    quantidade: int  # já multiplicada pela quantidade do item
    largura_mm: int  # medida de corte
    altura_mm: int
    largura_cobrada_mm: int  # medida arredondada para cobrança
    altura_cobrada_mm: int
    area_real_m2: Decimal  # de uma peça
    area_cobrada_m2: Decimal  # de uma peça, com arredondamento e área mínima
    furacao: str = ""

    @property
    def area_cobrada_total_m2(self) -> Decimal:
        return self.area_cobrada_m2 * self.quantidade


@dataclass(frozen=True)
class LinhaCusto:
    grupo: str  # "Vidro", "Alumínio" ou "Ferragens"
    descricao: str
    quantidade: Decimal
    unidade: str  # "m²", "m" ou "un"
    preco_unitario: Decimal
    total: Decimal


@dataclass(frozen=True)
class ResultadoItem:
    item: ItemOrcamento
    modelo: Modelo | None  # None: item que veio de um projeto
    pecas: tuple[PecaCalculada, ...]
    perfis: tuple[TrechoPerfil, ...]  # quantidades já multiplicadas pela do item
    linhas: tuple[LinhaCusto, ...]
    area_real_m2: Decimal
    area_cobrada_m2: Decimal
    custo_vidro: Decimal
    custo_aluminio: Decimal
    custo_ferragens: Decimal
    margem: Decimal
    mao_de_obra: Decimal

    @property
    def custo_materiais(self) -> Decimal:
        return self.custo_vidro + self.custo_aluminio + self.custo_ferragens

    @property
    def preco_materiais(self) -> Decimal:
        return self.custo_materiais + self.margem

    @property
    def total(self) -> Decimal:
        return self.preco_materiais + self.mao_de_obra

    @property
    def preco_unitario(self) -> Decimal:
        return dinheiro(self.total / self.item.quantidade)

    @property
    def nome(self) -> str:
        """O que é: o nome do modelo, ou o que a estrutura do projeto leva."""
        if self.item.projeto is not None:
            return self.item.projeto.nome
        return self.modelo.nome if self.modelo else self.item.modelo

    @property
    def descricao_medidas(self) -> str:
        """Ex.: ``"Largura 1200 × Altura 1000 mm"`` ou ``"Vão 3000 × 2600 mm"``."""
        if self.modelo is not None:
            return self.modelo.descrever_medidas(self.item.medidas)
        largura, altura = self.item.medidas.get("largura"), self.item.medidas.get("altura")
        return f"Vão {largura} × {altura} mm" if largura and altura else "Projeto"


@dataclass(frozen=True)
class ResultadoOrcamento:
    itens: tuple[ResultadoItem, ...]
    subtotal: Decimal
    desconto: Decimal
    deslocamento: Decimal
    total: Decimal
    desconto_avista_pct: Decimal
    total_avista: Decimal
    parcelas: int
    valor_parcela: Decimal
    custo_materiais: Decimal
    margem: Decimal
    mao_de_obra: Decimal
    area_cobrada_m2: Decimal

    @property
    def lucro_bruto(self) -> Decimal:
        """Total − custo dos materiais − deslocamento (a instalação fica no lucro)."""
        return self.total - self.custo_materiais - self.deslocamento

    @property
    def lucro_bruto_pct(self) -> Decimal:
        if self.total <= 0:
            return ZERO
        return (self.lucro_bruto * CEM / self.total).quantize(Decimal("0.1"))


def _calcular_peca(peca: Peca, quantidade_item: int, regras: Regras) -> PecaCalculada:
    largura_cobrada = arredondar_para_cima(peca.largura_mm, regras.arredondamento_mm)
    altura_cobrada = arredondar_para_cima(peca.altura_mm, regras.arredondamento_mm)
    area_cobrada = max(area_m2(largura_cobrada, altura_cobrada), regras.area_minima_m2)
    return PecaCalculada(
        nome=peca.nome,
        quantidade=peca.quantidade * quantidade_item,
        largura_mm=peca.largura_mm,
        altura_mm=peca.altura_mm,
        largura_cobrada_mm=largura_cobrada,
        altura_cobrada_mm=altura_cobrada,
        area_real_m2=area_m2(peca.largura_mm, peca.altura_mm),
        area_cobrada_m2=area_cobrada,
        furacao=peca.furacao,
    )


def calcular_item(item: ItemOrcamento, tabela: TabelaPrecos, regras: Regras) -> ResultadoItem:
    """Calcula peças, custos e preço de venda de um item."""
    materiais = item.projeto
    modelo = None if materiais is not None else obter_modelo(item.modelo)
    if item.quantidade < 1:
        raise ErroDeCalculo("A quantidade precisa ser pelo menos 1.")
    if materiais is not None:
        composicao = Composicao(materiais.pecas, materiais.perfis, materiais.ferragens)
        aluminio_mm = dict(materiais.aluminio_mm)
        sufixo = " (barras inteiras)" if materiais.aluminio == "barra" else ""
    else:
        composicao = modelo.compor(
            item.medidas,
            regras.ajustes_do_modelo(modelo.chave),
            regras.composicao_do_modelo(modelo.chave),
            item.espessura,
        )
        aluminio_mm = {}
        for trecho in composicao.perfis:
            aluminio_mm[trecho.perfil] = (
                aluminio_mm.get(trecho.perfil, 0) + trecho.comprimento_mm * trecho.quantidade
            )
        sufixo = ""
    quantidade = item.quantidade

    pecas = tuple(_calcular_peca(peca, quantidade, regras) for peca in composicao.pecas)
    area_real = sum((p.area_real_m2 * p.quantidade for p in pecas), ZERO)
    area_cobrada = sum((p.area_cobrada_total_m2 for p in pecas), ZERO)
    linhas: list[LinhaCusto] = []

    # 1) Vidro
    preco_m2 = tabela.preco_vidro(item.cor, item.espessura)
    custo_vidro = dinheiro(area_cobrada * preco_m2)
    linhas.append(
        LinhaCusto(
            "Vidro",
            f"Vidro temperado {item.cor.lower()} {item.espessura} mm",
            area_cobrada,
            "m²",
            preco_m2,
            custo_vidro,
        )
    )

    # 2) Alumínio: os milímetros de cada perfil (de um item) vezes a quantidade
    perfis = tuple(
        TrechoPerfil(t.perfil, t.descricao, t.comprimento_mm, t.quantidade * quantidade)
        for t in composicao.perfis
    )
    custo_aluminio = ZERO
    for perfil, total_mm in aluminio_mm.items():
        if total_mm <= 0:
            continue
        preco_metro = tabela.preco_aluminio(perfil, item.acabamento)
        comprimento = metros(total_mm * quantidade)
        custo = dinheiro(comprimento * preco_metro)
        custo_aluminio += custo
        linhas.append(
            LinhaCusto(
                "Alumínio",
                f"{tabela.nome_perfil(perfil)} {item.acabamento.lower()}{sufixo}",
                comprimento,
                "m",
                preco_metro,
                custo,
            )
        )

    # 3) Ferragens
    unidades_por_ferragem: dict[str, int] = {}
    for uso in composicao.ferragens:
        unidades_por_ferragem[uso.ferragem] = (
            unidades_por_ferragem.get(uso.ferragem, 0) + uso.quantidade * quantidade
        )
    custo_ferragens = ZERO
    for chave, unidades in unidades_por_ferragem.items():
        preco_unidade = tabela.preco_ferragem(chave)
        custo = dinheiro(preco_unidade * unidades)
        custo_ferragens += custo
        linhas.append(
            LinhaCusto(
                "Ferragens",
                tabela.nome_ferragem(chave),
                Decimal(unidades),
                "un",
                preco_unidade,
                custo,
            )
        )

    # 4) Margem e instalação
    margem = porcentagem(custo_vidro + custo_aluminio + custo_ferragens, tabela.margem_pct)
    mao_de_obra = dinheiro(ZERO)
    if item.com_instalacao:
        por_unidade = max(
            dinheiro(area_cobrada / quantidade * tabela.mao_de_obra_m2),
            dinheiro(tabela.mao_de_obra_minima),
        )
        mao_de_obra = por_unidade * quantidade

    return ResultadoItem(
        item=item,
        modelo=modelo,
        pecas=pecas,
        perfis=perfis,
        linhas=tuple(linhas),
        area_real_m2=area_real,
        area_cobrada_m2=area_cobrada,
        custo_vidro=custo_vidro,
        custo_aluminio=custo_aluminio,
        custo_ferragens=custo_ferragens,
        margem=margem,
        mao_de_obra=mao_de_obra,
    )


def calcular_orcamento(
    orcamento: Orcamento, tabela: TabelaPrecos, regras: Regras
) -> ResultadoOrcamento:
    """Calcula todos os itens e os totais do orçamento."""
    if not ZERO <= orcamento.desconto_pct <= CEM:
        raise ErroDeCalculo("O desconto precisa estar entre 0% e 100%.")
    if orcamento.deslocamento < 0:
        raise ErroDeCalculo("O deslocamento não pode ser negativo.")

    resultados: list[ResultadoItem] = []
    for numero, item in enumerate(orcamento.itens, start=1):
        try:
            resultados.append(calcular_item(item, tabela, regras))
        except ErroDeCalculo as erro:
            raise ErroDeCalculo(f"Item {numero}: {erro}") from erro

    subtotal = sum((r.total for r in resultados), ZERO)
    desconto = porcentagem(subtotal, orcamento.desconto_pct)
    deslocamento = dinheiro(orcamento.deslocamento)
    total = subtotal - desconto + deslocamento
    parcelas = max(1, regras.parcelas_sem_juros)
    return ResultadoOrcamento(
        itens=tuple(resultados),
        subtotal=subtotal,
        desconto=desconto,
        deslocamento=deslocamento,
        total=total,
        desconto_avista_pct=regras.desconto_avista_pct,
        total_avista=total - porcentagem(total, regras.desconto_avista_pct),
        parcelas=parcelas,
        valor_parcela=dinheiro(total / parcelas),
        custo_materiais=sum((r.custo_materiais for r in resultados), ZERO),
        margem=sum((r.margem for r in resultados), ZERO),
        mao_de_obra=sum((r.mao_de_obra for r in resultados), ZERO),
        area_cobrada_m2=sum((r.area_cobrada_m2 for r in resultados), ZERO),
    )
