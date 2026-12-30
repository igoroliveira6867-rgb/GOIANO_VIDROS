"""A página de mentira (``pagina_falsa``) e a de verdade respondem igual.

Aqui, vários aparelhos sorteados conversam com a de mentira, e a conversa fica guardada num
arquivo. O teste da de verdade (``npm test``) faz os mesmos pedidos e confere as respostas. Mudou a
regra nas duas, de propósito? Grave de novo com: python -m tests.test_pagina_falsa
"""

import json
import random
from pathlib import Path

from tests.pagina_falsa import DadosDaEmpresa, ErroDoServidor

TESTES_DA_PAGINA = Path(__file__).parent.parent / "pagina_acompanhamento" / "testes"
EXEMPLO = TESTES_DA_PAGINA / "conversa_exemplo.json"


def conversar(passos: int = 150) -> list[dict]:
    sorte = random.Random(3)
    pagina = DadosDaEmpresa()
    aparelhos = [{"origem": "", "desde": 0} for _ in range(4)]
    pedidos: list[dict] = []
    foto = None
    conversa: list[dict] = []
    for passo in range(passos):
        acao = sorte.random()
        if acao < 0.05 and conversa and "resposta" in conversa[-1]:
            foto = pagina.fotografar()
            conversa.append({"acao": "fotografar"})
        elif acao < 0.08 and foto:
            pagina.voltar(foto)
            conversa.append({"acao": "voltar"})
        elif acao < 0.09 or (conversa and "recusa" in conversa[-1]):
            pagina.apagar()
            conversa.append({"acao": "apagar"})
        else:
            aparelho = sorte.choice(aparelhos)
            if pedidos and sorte.random() < 0.1:  # a resposta tinha se perdido
                pedido = sorte.choice(pedidos[-5:])
            else:
                pedido = {
                    "formato": sorte.choices([1, 2], [30, 1])[0],
                    "envio": f"envio-{passo}",
                    **aparelho,
                    "mudancas": [
                        {
                            "tipo": sorte.choice(["orcamentos", "agenda"]),
                            "id": sorte.choice("abcdef"),
                            "dados": sorte.choice([None, {"passo": passo}, {"cliente": "Zé"}]),
                        }
                        for _ in range(sorte.choice([0, 0, 1, 1, 2, 4]))
                    ],
                }
                pedidos.append(pedido)
            try:
                resposta = pagina.atender(pedido)
            except ErroDoServidor as erro:
                conversa.append({"pedido": pedido, "recusa": erro.args[0]})
                continue
            conversa.append({"pedido": pedido, "resposta": resposta})
            if sorte.random() < 0.9:
                aparelho |= {"origem": resposta["origem"], "desde": resposta["versao"]}
    return conversa


def em_texto(conversa: list[dict]) -> str:
    linhas = ",\n".join(json.dumps(passo, ensure_ascii=False) for passo in conversa)
    return f"[\n{linhas}\n]\n"


def test_a_conversa_de_exemplo_esta_em_dia():
    assert EXEMPLO.read_text(encoding="utf-8") == em_texto(conversar())


def test_a_conversa_passa_por_todas_as_regras():
    conversa = conversar()
    respostas = [passo["resposta"] for passo in conversa if "resposta" in passo]
    assert {passo.get("acao") for passo in conversa} == {None, "fotografar", "voltar", "apagar"}
    assert any("recusa" in passo for passo in conversa)
    assert any(r["aceito"] for r in respostas) and any(not r["aceito"] for r in respostas)
    assert any(m["dados"] is None for r in respostas for m in r["registros"])
    # A cópia voltou no tempo e alguém percebeu: a origem mudou sem ninguém apagar nada.
    anterior = None
    percebeu = False
    for passo in conversa:
        if passo.get("acao") == "apagar":
            anterior = None
        elif "resposta" in passo:
            origem = passo["resposta"]["origem"]
            percebeu |= anterior not in (None, origem)
            anterior = origem
    assert percebeu


if __name__ == "__main__":
    EXEMPLO.write_text(em_texto(conversar()), encoding="utf-8")
    print(EXEMPLO)
