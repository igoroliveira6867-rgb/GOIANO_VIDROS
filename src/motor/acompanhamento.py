"""O que o cliente vê na página de acompanhamento do serviço dele.

A página fica na internet (pasta ``pagina_acompanhamento``) e o aplicativo manda para ela uma
*ficha* toda vez que o serviço muda. A ficha já leva os textos prontos: a página só mostra,
então mudar uma frase aqui não exige publicar a página de novo.

Vai só o que o cliente precisa ver: o nome, o que vai ser feito, a fase e o dia. Ficam de fora o
telefone e o endereço dele, valores, observações e o número do pedido na têmpera.
"""

from __future__ import annotations

import secrets
from typing import Any

from motor.agenda import CRONOGRAMA, Servico
from motor.datas import data_por_extenso, formatar_hora
from motor.empresa import Empresa, numero_whatsapp

VERSAO_DA_FICHA = 1

# O fim do link: letras e números que não se confundem (sem i, l, o, 0 e 1). São tantas
# combinações que ninguém acha o link de outra pessoa tentando.
LETRAS_DO_CODIGO = "abcdefghjkmnpqrstuvwxyz23456789"
TAMANHO_DO_CODIGO = 20

# Limites para a ficha caber na página (a página recusa o que passar disto).
MAXIMO_DE_ITENS = 40
MAXIMO_DE_LETRAS = 200

# Chave da fase → nome e explicação para o cliente. As fases são as da agenda.
FASES_DO_CLIENTE: dict[str, tuple[str, str]] = {
    "agendado": ("Agendado", "O serviço está marcado na nossa agenda."),
    "pedir_vidro": (
        "Pedido confirmado",
        "Estamos conferindo as medidas para mandar fazer o seu vidro.",
    ),
    "na_tempera": ("Vidro em produção", "O seu vidro está sendo cortado e temperado sob medida."),
    "pronto_retirar": ("Vidro pronto", "O seu vidro ficou pronto na fábrica. Agora vamos buscar."),
    "pronto_instalar": ("Pronto para instalar", "O seu vidro já está na nossa loja."),
    "concluido": ("Concluído", "O serviço está concluído. Agradecemos a preferência!"),
    "cancelado": ("Cancelado", "Este serviço foi cancelado. Qualquer dúvida, fale com a gente."),
}


def novo_codigo() -> str:
    """O código secreto do link de um serviço."""
    return "".join(secrets.choice(LETRAS_DO_CODIGO) for _ in range(TAMANHO_DO_CODIGO))


def nome_para_o_cliente(servico: Servico, fase: str) -> str:
    """O nome da fase na página do cliente."""
    if fase == "agendado" and servico.data is None:
        return "Pedido recebido"  # "Agendado" sem dia marcado confunde
    if fase == "pronto_instalar" and servico.tipo != "instalacao":
        return "Pronto para entregar" if servico.tipo == "entrega" else "Vidro na nossa loja"
    return FASES_DO_CLIENTE[fase][0]


def _coisa(servico: Servico) -> tuple[str, str]:
    """("a", "instalação") ou ("o", "serviço"), para montar as frases."""
    return ("o", "serviço") if servico.tipo == "outro" else ("a", servico.nome_tipo.lower())


def _situacao(servico: Servico) -> dict[str, str]:
    texto = FASES_DO_CLIENTE[servico.fase][1]
    if servico.data is None:
        if servico.fase == "agendado":
            texto = "Recebemos o seu pedido e vamos combinar com você o melhor dia."
        elif servico.fase == "pronto_instalar":
            texto += " Vamos combinar com você o melhor dia."
    return {
        "nome": nome_para_o_cliente(servico, servico.fase),
        "texto": texto,
        "tom": servico.fase if servico.encerrado else "andamento",
    }


def _dias(servico: Servico) -> list[dict[str, str]]:
    """O dia marcado e a previsão do vidro. Depois de ``ate``, a página deixa de mostrar."""
    if servico.encerrado:
        return []
    artigo, coisa = _coisa(servico)
    marcado = {"rotulo": f"Dia d{artigo} {coisa}", "texto": "A combinar", "ate": ""}
    if servico.data is not None:
        marcado["texto"] = data_por_extenso(servico.data)
        if servico.hora is not None:
            marcado["texto"] += f", às {formatar_hora(servico.hora)}"
        marcado["ate"] = servico.data.isoformat()
    dias = [marcado]
    if servico.fase == "na_tempera" and servico.previsao_tempera is not None:
        dias.append(
            {
                "rotulo": "Previsão do vidro",
                "texto": data_por_extenso(servico.previsao_tempera),
                "ate": servico.previsao_tempera.isoformat(),
            }
        )
    return dias


def _passos(servico: Servico) -> list[dict[str, str]]:
    """As fases, da primeira à última: feita, a de agora ou ainda por vir."""
    if servico.fase == "cancelado":
        return []
    fases = CRONOGRAMA if servico.usa_vidro else (CRONOGRAMA[0], CRONOGRAMA[-1])
    if servico.entrou_na_fase(CRONOGRAMA[0]) is None and servico.fase != CRONOGRAMA[0]:
        fases = fases[1:]  # veio do orçamento: já começou no pedido do vidro
    agora = fases.index(servico.fase)
    passos = []
    for posicao, fase in enumerate(fases):
        if posicao < agora or servico.fase == CRONOGRAMA[-1]:
            estado = "feito"
        else:
            estado = "agora" if posicao == agora else "depois"
        mudanca = servico.entrou_na_fase(fase) if posicao <= agora else None
        passos.append(
            {
                "nome": nome_para_o_cliente(servico, fase),
                "estado": estado,
                "quando": f"{mudanca.quando:%d/%m/%Y}" if mudanca else "",
            }
        )
    return passos


def ficha_do_cliente(servico: Servico, empresa: Empresa) -> dict[str, Any]:
    """Tudo o que a página mostra, pronto para mandar (JSON)."""
    artigo, coisa = _coisa(servico)
    meu, seu = ("meu", "seu") if artigo == "o" else ("minha", "sua")
    linhas = [linha.strip() for linha in servico.descricao.splitlines() if linha.strip()]
    return {
        "versao": VERSAO_DA_FICHA,
        "empresa": {
            "nome": empresa.nome.strip()[:MAXIMO_DE_LETRAS],
            "cidade": empresa.cidade.strip()[:MAXIMO_DE_LETRAS],
            "telefone": empresa.telefone.strip()[:MAXIMO_DE_LETRAS],
            "ligar": numero_whatsapp(empresa.telefone)[:MAXIMO_DE_LETRAS],
            "whatsapp": empresa.numero_whatsapp[:MAXIMO_DE_LETRAS],
        },
        "cliente": servico.cliente.nome.strip()[:MAXIMO_DE_LETRAS],
        "abertura": f"Acompanhe aqui o andamento d{artigo} {seu} {coisa}.",
        "duvida": f"Olá! Estou acompanhando {artigo} {meu} {coisa} pela página e tenho uma dúvida.",
        "servico": coisa.capitalize(),
        "itens": [linha[:MAXIMO_DE_LETRAS] for linha in linhas[:MAXIMO_DE_ITENS]],
        "situacao": _situacao(servico),
        "dias": _dias(servico),
        "passos": _passos(servico),
    }
