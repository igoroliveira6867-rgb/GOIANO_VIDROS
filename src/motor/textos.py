"""Textos prontos para enviar pelo WhatsApp.

* ``texto_orcamento_cliente``: o orçamento para o cliente (sem custos).
* ``texto_pedido_temperadora``: a lista de peças para pedir o vidro.
* ``texto_balanco``: custos, margem e lucro (uso interno da empresa);
* ``texto_aviso_servico``: avisa o cliente do dia marcado ou de como está o vidro;
* ``texto_link_do_cliente``: manda o link da página onde o cliente acompanha o serviço;
* ``texto_manutencao``: chama o cliente para a manutenção do que foi instalado.

Os asteriscos (*assim*) deixam o texto em negrito no WhatsApp.
"""

from __future__ import annotations

from datetime import date

from motor.agenda import Servico
from motor.calculo import ResultadoItem, ResultadoOrcamento
from motor.datas import data_por_extenso, formatar_hora, nome_do_mes, tempo_desde
from motor.dinheiro import ZERO, formatar_percentual, formatar_reais
from motor.empresa import Empresa
from motor.manutencao import Lembrete
from motor.medidas import formatar_area
from motor.orcamento import Cliente, Orcamento
from motor.precos import Regras, TabelaPrecos

ITENS_NA_MENSAGEM = 8  # da manutenção; os outros viram "e mais 3"


def _data(data) -> str:
    return data.strftime("%d/%m/%Y")


def _cabecalho_cliente(orcamento: Orcamento) -> str:
    titulo = f"Orçamento nº {orcamento.numero}" if orcamento.numero else "Orçamento"
    return f"{titulo} – {_data(orcamento.data)}"


def descrever_item(resultado: ResultadoItem) -> list[str]:
    """Linhas que descrevem um item para o cliente."""
    item = resultado.item
    materiais = f"Vidro temperado {item.cor.lower()} {item.espessura} mm"
    if resultado.perfis:
        materiais += f" · alumínio {item.acabamento.lower()}"
    if not item.com_instalacao:
        materiais += " · sem instalação"
    if item.quantidade > 1:
        preco = (
            f"{item.quantidade} un. × {formatar_reais(resultado.preco_unitario)} = "
            f"{formatar_reais(resultado.total)}"
        )
    else:
        preco = f"1 un. · {formatar_reais(resultado.total)}"
    return [resultado.descricao_medidas, materiais, preco]


def texto_item_rapido(resultado: ResultadoItem, empresa: Empresa) -> str:
    """Texto curto de um único item (cálculo rápido) para mandar ao cliente."""
    titulo = f"*{resultado.nome}*"
    if resultado.item.ambiente:
        titulo += f" – {resultado.item.ambiente}"
    linhas = [f"*{empresa.nome.upper()}*", "", titulo, *descrever_item(resultado)]
    linhas += ["", "Valor sujeito à conferência das medidas no local."]
    return "\n".join(linhas)


def texto_orcamento_cliente(
    orcamento: Orcamento,
    resultado: ResultadoOrcamento,
    empresa: Empresa,
    regras: Regras,
) -> str:
    linhas = [f"*{empresa.nome.upper()}*", _cabecalho_cliente(orcamento)]
    if orcamento.cliente.nome:
        linhas.append(f"Cliente: {orcamento.cliente.nome}")

    for numero, item in enumerate(resultado.itens, start=1):
        titulo = f"*{numero}) {item.nome}*"
        if item.item.ambiente:
            titulo += f" – {item.item.ambiente}"
        linhas += ["", titulo, *descrever_item(item)]

    linhas.append("")
    if resultado.desconto or resultado.deslocamento:
        linhas.append(f"Subtotal: {formatar_reais(resultado.subtotal)}")
    if resultado.desconto:
        linhas.append(
            f"Desconto ({formatar_percentual(orcamento.desconto_pct)}): "
            f"-{formatar_reais(resultado.desconto)}"
        )
    if resultado.deslocamento:
        linhas.append(f"Deslocamento: {formatar_reais(resultado.deslocamento)}")
    linhas.append(f"*Total: {formatar_reais(resultado.total)}*")

    if resultado.desconto_avista_pct > ZERO:
        linhas += [
            "",
            f"À vista (Pix ou dinheiro): *{formatar_reais(resultado.total_avista)}* "
            f"({formatar_percentual(resultado.desconto_avista_pct)} de desconto)",
        ]
    if resultado.parcelas > 1:
        linhas.append(
            f"Ou em até {resultado.parcelas}x de {formatar_reais(resultado.valor_parcela)} "
            "sem juros no cartão"
        )

    linhas += ["", f"Orçamento válido até {_data(orcamento.valido_ate(regras.validade_dias))}."]
    if orcamento.observacoes.strip():
        linhas.append(f"Obs.: {orcamento.observacoes.strip()}")

    contato = [empresa.nome]
    if empresa.telefone:
        contato.append(empresa.telefone)
    if empresa.instagram:
        contato.append(empresa.instagram)
    linhas += ["", " · ".join(contato)]
    return "\n".join(linhas)


def texto_pedido_temperadora(
    orcamento: Orcamento, resultado: ResultadoOrcamento, empresa: Empresa
) -> str:
    """Lista de peças agrupadas por cor e espessura, com as medidas de corte."""
    referencia = f"{empresa.nome}"
    if orcamento.numero:
        referencia += f" – ref. orçamento nº {orcamento.numero}"
    if orcamento.cliente.nome:
        referencia += f" ({orcamento.cliente.nome})"
    linhas = ["*PEDIDO DE VIDRO TEMPERADO*", referencia]

    grupos: dict[tuple[str, int], list[str]] = {}
    total_pecas = 0
    for item in resultado.itens:
        chave = (item.item.cor, item.item.espessura)
        for peca in item.pecas:
            if item.item.projeto is not None:  # do projeto: o nome da estrutura e a peça
                descricao = f"{item.item.ambiente or item.nome}, {peca.nome.lower()}"
            else:
                descricao = item.nome
                if len(item.pecas) > 1:
                    descricao += f", {peca.nome.lower()}"
                if item.item.ambiente:
                    descricao += f" ({item.item.ambiente})"
            linha = f"• {peca.quantidade} pç {peca.largura_mm} × {peca.altura_mm} mm – {descricao}"
            if peca.furacao:
                linha += f" – {peca.furacao}"
            grupos.setdefault(chave, []).append(linha)
            total_pecas += peca.quantidade

    for (cor, espessura), pecas in grupos.items():
        linhas += ["", f"*{cor} {espessura} mm*", *pecas]

    linhas += [
        "",
        f"Total: {total_pecas} peça{'s' if total_pecas != 1 else ''} · "
        f"{formatar_area(resultado.area_cobrada_m2)} (área cobrada estimada)",
        "Medidas em milímetros: largura × altura.",
    ]
    return "\n".join(linhas)


def texto_balanco(orcamento: Orcamento, resultado: ResultadoOrcamento, tabela: TabelaPrecos) -> str:
    """Resumo interno: quanto custa, quanto entra e quanto sobra."""
    custo_vidro = sum((i.custo_vidro for i in resultado.itens), ZERO)
    custo_aluminio = sum((i.custo_aluminio for i in resultado.itens), ZERO)
    custo_ferragens = sum((i.custo_ferragens for i in resultado.itens), ZERO)
    titulo = "*Balanço*"
    if orcamento.numero:
        titulo = f"*Balanço – orçamento nº {orcamento.numero}*"
    linhas = [
        titulo,
        f"Vidro: {formatar_reais(custo_vidro)}",
        f"Alumínio: {formatar_reais(custo_aluminio)}",
        f"Ferragens: {formatar_reais(custo_ferragens)}",
        f"Custo dos materiais: {formatar_reais(resultado.custo_materiais)}",
        f"Margem ({formatar_percentual(tabela.margem_pct)}): {formatar_reais(resultado.margem)}",
        f"Instalação: {formatar_reais(resultado.mao_de_obra)}",
        f"Subtotal: {formatar_reais(resultado.subtotal)}",
    ]
    if resultado.desconto:
        linhas.append(f"Desconto: -{formatar_reais(resultado.desconto)}")
    if resultado.deslocamento:
        linhas.append(f"Deslocamento: {formatar_reais(resultado.deslocamento)}")
    linhas += [
        f"*Total: {formatar_reais(resultado.total)}*",
        f"Lucro bruto estimado: {formatar_reais(resultado.lucro_bruto)} "
        f"({formatar_percentual(resultado.lucro_bruto_pct)} do total)",
        "(inclui a instalação; antes de impostos, comissões e despesas fixas)",
    ]
    return "\n".join(linhas)


def _ola(cliente: Cliente, empresa: Empresa) -> str:
    nome = cliente.nome.strip()
    return f"Olá{', ' + nome if nome else ''}! Aqui é da {empresa.nome}."


def texto_link_do_cliente(servico: Servico, empresa: Empresa, link: str) -> str:
    """Mensagem com o link da página de acompanhamento."""
    do_que = "do seu serviço" if servico.tipo == "outro" else f"da sua {servico.nome_tipo.lower()}"
    return "\n".join(
        [
            _ola(servico.cliente, empresa),
            "",
            f"Por este link você acompanha o andamento {do_que}:",
            link,
            "",
            "A página se atualiza sozinha a cada etapa. Guarde o link para ver quando quiser.",
        ]
    )


def texto_aviso_servico(servico: Servico, empresa: Empresa, hoje: date, link: str = "") -> str:
    """Mensagem para o cliente: o dia marcado ou, sem dia, como está o vidro.

    Com ``link``, conta também onde ele acompanha o andamento.
    """
    linhas = [_ola(servico.cliente, empresa), ""]

    if servico.tipo == "outro":
        artigo, coisa, marcado, meu = "o", "serviço", "marcado", "seu"
    else:
        artigo, coisa, marcado, meu = "a", servico.nome_tipo.lower(), "marcada", "sua"

    if servico.fase == "concluido":
        linhas.append("O serviço está concluído. Agradecemos a preferência!")
    elif servico.fase == "cancelado":
        linhas.append(f"{artigo.upper()} {meu} {coisa} foi cancelad{artigo}.")
    elif servico.dia_passou(hoje):
        linhas.append(f"Precisamos remarcar {artigo} {meu} {coisa}. Qual é o melhor dia para você?")
    elif servico.data is not None:
        quando = data_por_extenso(servico.data)
        if servico.hora is not None:
            quando += f", às {formatar_hora(servico.hora)}"
        linhas.append(f"{artigo.upper()} {meu} {coisa} está {marcado} para *{quando}*.")
        if servico.cliente.endereco.strip():
            linhas.append(f"Endereço: {servico.cliente.endereco.strip()}")
        linhas += ["", "Se precisar mudar o dia, é só avisar."]
    elif servico.fase == "pedir_vidro":
        linhas.append(
            "O seu pedido está confirmado. Assim que o vidro ficar pronto, combinamos o dia "
            f"d{artigo} {coisa}."
        )
    elif servico.fase == "na_tempera":
        previsao = servico.previsao_tempera
        prazo = (
            f", com previsão de ficar pronto em {_data(previsao)}"
            if previsao is not None and previsao >= hoje
            else ""
        )
        linhas.append(
            f"O seu vidro está na têmpera{prazo}. Assim que ele chegar, combinamos o dia "
            f"d{artigo} {coisa}."
        )
    elif servico.fase in ("pronto_retirar", "pronto_instalar"):
        linhas.append(f"O seu vidro ficou pronto! Qual é o melhor dia para {artigo} {coisa}?")
    else:
        linhas.append(f"Qual é o melhor dia para {artigo} {coisa}?")
    if link and not servico.encerrado:
        linhas += ["", f"Acompanhe o andamento por aqui: {link}"]
    return "\n".join(linhas)


def texto_manutencao(lembrete: Lembrete, empresa: Empresa, hoje: date) -> str:
    """Mensagem que chama o cliente para a manutenção, com o que foi instalado e quando."""
    o_que = "última manutenção" if lembrete.ja_teve else "sua instalação"
    mes = nome_do_mes(lembrete.desde.year, lembrete.desde.month).lower()
    tempo = tempo_desde(lembrete.desde, hoje)
    frase = f"Já faz {tempo} da {o_que} ({mes})" if tempo else f"Fizemos a {o_que} em {mes}"
    itens = [
        linha.strip()
        for servico in lembrete.vencendo(hoje)
        for linha in servico.descricao.splitlines()
        if linha.strip()
    ]
    if len(itens) > ITENS_NA_MENSAGEM:
        itens[ITENS_NA_MENSAGEM:] = [f"e mais {len(itens) - ITENS_NA_MENSAGEM}"]
    linhas = [
        _ola(lembrete.cliente, empresa),
        "",
        frase + (":" if itens else "."),
        *(f"• {item}" for item in itens),
    ]
    if lembrete.cliente.endereco.strip():
        linhas.append(f"Endereço: {lembrete.cliente.endereco.strip()}")
    return "\n".join(
        [
            *linhas,
            "",
            "Está na hora da manutenção. Mesmo que esteja tudo funcionando bem, ela é importante "
            "para evitar problemas e manter a segurança.",
            "",
            "Qual é o melhor dia para a nossa visita?",
        ]
    )
