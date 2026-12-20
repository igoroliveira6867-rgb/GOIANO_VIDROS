"""Orçamento a partir de um projeto: um item para cada estrutura.

Cada item guarda o que a estrutura leva (vidros com a medida de corte, pedaços
de alumínio e ferragens); o preço sai da tabela, como nos outros itens.

O alumínio pode ser cobrado de dois jeitos:

* **kit**: os metros dos pedaços (como nos outros itens do orçamento);
* **barra**: as barras inteiras do plano de corte, com o pedaço que sobra. O
  plano junta os pedaços de todas as estruturas; o valor das barras de cada
  perfil é dividido entre as estruturas pelo tamanho dos pedaços de cada uma.
"""

from __future__ import annotations

from motor.corte import otimizar_corte
from motor.erros import ErroDeCalculo
from motor.estrutura.calculo import ItemLista, ResultadoEstrutura, ResultadoProjeto, chave_de_corte
from motor.estrutura.projeto import Estrutura
from motor.modelos import Peca, TrechoPerfil, UsoFerragem
from motor.orcamento import ALUMINIO_ORCAMENTO, Cliente, ItemOrcamento, MateriaisProjeto, Orcamento


def descrever_estrutura(estrutura: Estrutura) -> str:
    """O que a estrutura leva: "Vidro fixo (×2) + Porta de correr 2 folhas + bandeira"."""
    contagem: dict[str, int] = {}
    for modulo in estrutura.modulos:
        nome = modulo.tipo_modulo.nome
        contagem[nome] = contagem.get(nome, 0) + 1
    partes = [nome if vezes == 1 else f"{nome} (×{vezes})" for nome, vezes in contagem.items()]
    if estrutura.bandeira:
        partes.append("bandeira")
    return " + ".join(partes) if partes else "Estrutura vazia"


def _dividir(total: int, partes: dict[int, int]) -> dict[int, int]:
    """Divide ``total`` proporcionalmente às ``partes``, somando exatamente ``total``."""
    soma = sum(partes.values())
    if soma <= 0:
        return {chave: 0 for chave in partes}
    exatos = {chave: total * valor / soma for chave, valor in partes.items()}
    inteiros = {chave: int(valor) for chave, valor in exatos.items()}
    sobra = total - sum(inteiros.values())
    for chave in sorted(exatos, key=lambda c: exatos[c] - inteiros[c], reverse=True)[:sobra]:
        inteiros[chave] += 1
    return inteiros


def aluminio_cobrado(
    resultados: list[tuple[int, ResultadoEstrutura]],
    aluminio: str,
    barra_mm: int = 6000,
    serra_mm: int = 4,
) -> dict[int, dict[str, int]]:
    """Milímetros de cada perfil cobrados em cada estrutura (já com as vias do Light Holder)."""
    cobrar: dict[int, dict[str, int]] = {indice: {} for indice, _ in resultados}
    if aluminio == "kit":
        for indice, resultado in resultados:
            for item in resultado.perfis:
                if item.perfil:
                    cobrar[indice][item.perfil] = cobrar[indice].get(item.perfil, 0) + item.total_mm
        return cobrar
    grupos: dict[tuple[str, int], list[tuple[int, ItemLista]]] = {}
    for indice, resultado in resultados:
        for item in resultado.perfis:
            if item.perfil:
                grupos.setdefault(chave_de_corte(item), []).append((indice, item))
    for (perfil, vias), itens in grupos.items():
        pedacos = [item.comprimento for _, item in itens for _ in range(item.quantidade)]
        plano = otimizar_corte(perfil, pedacos, barra_mm, serra_mm)
        # Barras inteiras; pedaço maior que a barra (emenda) entra pelo tamanho dele.
        total = (len(plano.barras) * barra_mm + sum(plano.maiores_que_a_barra)) * vias
        partes: dict[int, int] = {}
        for indice, item in itens:
            partes[indice] = partes.get(indice, 0) + item.total_mm
        for indice, mm in _dividir(total, partes).items():
            cobrar[indice][perfil] = cobrar[indice].get(perfil, 0) + mm
    return cobrar


def itens_do_projeto(
    resultado: ResultadoProjeto, aluminio: str = "kit", com_instalacao: bool = True
) -> list[ItemOrcamento]:
    """Um item de orçamento para cada estrutura do projeto que tem vidro."""
    if aluminio not in ALUMINIO_ORCAMENTO:
        raise ErroDeCalculo("Escolha o alumínio: kit ou barra.")
    resultado.conferir()
    projeto = resultado.projeto
    if aluminio == "barra":
        if projeto.barra_mm < 500:
            raise ErroDeCalculo("A barra de alumínio precisa ter pelo menos 500 mm.")
        if not 0 <= projeto.serra_mm <= 20:
            raise ErroDeCalculo("O corte da serra vai de 0 a 20 mm.")
    validos = [(indice, r) for indice, r in resultado.validos if r.paineis]
    if not validos:
        raise ErroDeCalculo(
            "O projeto está vazio: monte pelo menos uma estrutura antes de gerar o orçamento."
        )
    cobrar = aluminio_cobrado(validos, aluminio, projeto.barra_mm, projeto.serra_mm)
    itens = []
    for indice, r in validos:
        estrutura = projeto.estruturas[indice]
        materiais = MateriaisProjeto(
            nome=descrever_estrutura(estrutura),
            pecas=tuple(
                Peca(p.nome, p.largura, p.altura, p.quantidade, p.furacao) for p in r.pecas
            ),
            perfis=tuple(
                TrechoPerfil(i.perfil, i.descricao, i.comprimento, i.quantidade)
                for i in r.perfis
                if i.perfil
            ),
            ferragens=tuple(UsoFerragem(i.ferragem, i.quantidade) for i in r.ferragens),
            aluminio=aluminio,
            aluminio_mm=tuple(cobrar[indice].items()),
            projeto_id=projeto.id,
            estrutura_id=estrutura.id,
        )
        itens.append(
            ItemOrcamento(
                modelo="projeto",
                medidas={"largura": estrutura.largura, "altura": estrutura.altura},
                cor=estrutura.cor_vidro,
                espessura=estrutura.espessura,
                acabamento=estrutura.cor_perfis,
                quantidade=1,
                ambiente=estrutura.nome,
                com_instalacao=com_instalacao,
                projeto=materiais,
            )
        )
    return itens


def orcamento_do_projeto(
    resultado: ResultadoProjeto, aluminio: str = "kit", com_instalacao: bool = True
) -> Orcamento:
    """Orçamento novo (sem número: ganha um ao salvar) com o cliente e as estruturas."""
    projeto = resultado.projeto
    return Orcamento(
        cliente=Cliente(nome=projeto.cliente, endereco=projeto.local),
        itens=itens_do_projeto(resultado, aluminio, com_instalacao),
    )
