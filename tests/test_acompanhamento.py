"""O que o cliente vê na página de acompanhamento, e a ficha que o aplicativo manda para ela."""

import json
import re
from datetime import date, datetime, time
from pathlib import Path

import pytest

from motor import Cliente, Empresa, texto_aviso_servico, texto_link_do_cliente
from motor.acompanhamento import (
    FASES_DO_CLIENTE,
    MAXIMO_DE_ITENS,
    MAXIMO_DE_LETRAS,
    ficha_do_cliente,
    nome_para_o_cliente,
    novo_codigo,
)
from motor.agenda import FASES, TIPOS_SERVICO, Servico

# A mesma ficha serve de exemplo para os testes da página (Node). Mudou de propósito?
# Grave de novo com: python -m tests.test_acompanhamento
EXEMPLO = Path(__file__).parent.parent / "pagina_acompanhamento" / "testes" / "ficha_exemplo.json"
EMPRESA = Empresa(
    telefone="(62) 3333-4444", whatsapp="(62) 99999-0000", cidade="Goiânia - GO", endereco="Rua 9"
)


def servico_de_exemplo() -> Servico:
    servico = Servico(
        descricao="Box de canto (Banheiro)\n\n 2× Janela de correr 2 folhas (Quarto) ",
        cliente=Cliente("Dona Ana", "(62) 98888-7777", "Rua das Flores, 10"),
        fase="pedir_vidro",
        data=date(2027, 1, 7),
        hora=time(14, 30),
        orcamento=8123,
        pedido_tempera="PED-4410",
        previsao_tempera=date(2027, 1, 5),
        observacoes="Cobrar a segunda parcela",
        criado_em=datetime(2026, 12, 20, 9, 0),
    )
    servico.mudar_fase("na_tempera", quando=datetime(2026, 12, 22, 15, 0))
    return servico


def _ficha(**campos) -> dict:
    return ficha_do_cliente(Servico(**campos), EMPRESA)


def _passos(ficha: dict) -> list[tuple[str, str]]:
    return [(passo["nome"], passo["estado"]) for passo in ficha["passos"]]


def test_a_ficha_de_exemplo_da_pagina_esta_em_dia():
    ficha = ficha_do_cliente(servico_de_exemplo(), EMPRESA)
    assert json.loads(EXEMPLO.read_text(encoding="utf-8")) == ficha


def test_ficha_tem_so_o_que_o_cliente_pode_ver():
    ficha = ficha_do_cliente(servico_de_exemplo(), EMPRESA)
    texto = json.dumps(ficha, ensure_ascii=False)
    for segredo in ("98888", "Flores", "PED-4410", "parcela", "Rua 9", "8123"):
        assert segredo not in texto
    assert ficha["cliente"] == "Dona Ana"
    assert ficha["itens"] == ["Box de canto (Banheiro)", "2× Janela de correr 2 folhas (Quarto)"]
    assert ficha["empresa"]["whatsapp"] == "5562999990000"
    assert ficha["empresa"]["ligar"] == "556233334444"


def test_passos_do_servico_que_veio_do_orcamento():
    ficha = ficha_do_cliente(servico_de_exemplo(), EMPRESA)
    assert ficha["situacao"]["nome"] == "Vidro em produção"
    # Começou no pedido do vidro: "Agendado" não entra, porque ninguém marcou dia nenhum.
    assert _passos(ficha) == [
        ("Pedido confirmado", "feito"),
        ("Vidro em produção", "agora"),
        ("Vidro pronto", "depois"),
        ("Pronto para instalar", "depois"),
        ("Concluído", "depois"),
    ]
    assert [passo["quando"] for passo in ficha["passos"]][:3] == ["20/12/2026", "22/12/2026", ""]


def test_passos_do_servico_avulso():
    # Sem dia marcado, "Agendado" confundiria o cliente.
    ficha = _ficha(tipo="medicao")
    assert _passos(ficha) == [("Pedido recebido", "agora"), ("Concluído", "depois")]
    assert "vamos combinar com você" in ficha["situacao"]["texto"]
    assert ficha["dias"] == [{"rotulo": "Dia da medição", "texto": "A combinar", "ate": ""}]

    com_dia = _ficha(tipo="medicao", data=date(2026, 12, 28))
    assert _passos(com_dia)[0] == ("Agendado", "agora")
    assert com_dia["dias"] == [
        {
            "rotulo": "Dia da medição",
            "texto": "segunda-feira, 28 de dezembro",
            "ate": "2026-12-28",
        }
    ]


def test_dia_e_previsao_tem_prazo_para_sair_da_pagina():
    dias = ficha_do_cliente(servico_de_exemplo(), EMPRESA)["dias"]
    assert dias[0]["texto"] == "quinta-feira, 7 de janeiro, às 14:30"
    assert dias[1] == {
        "rotulo": "Previsão do vidro",
        "texto": "terça-feira, 5 de janeiro",
        "ate": "2027-01-05",
    }
    # A previsão só interessa enquanto o vidro está na têmpera.
    pronto = servico_de_exemplo()
    pronto.mudar_fase("pronto_retirar")
    assert len(ficha_do_cliente(pronto, EMPRESA)["dias"]) == 1


def test_servico_encerrado():
    servico = servico_de_exemplo()
    servico.mudar_fase("concluido")
    ficha = ficha_do_cliente(servico, EMPRESA)
    assert ficha["situacao"]["tom"] == "concluido"
    assert {passo["estado"] for passo in ficha["passos"]} == {"feito"}
    assert ficha["dias"] == []

    servico.mudar_fase("cancelado")
    ficha = ficha_do_cliente(servico, EMPRESA)
    assert ficha["situacao"]["nome"] == "Cancelado"
    assert ficha["passos"] == ficha["dias"] == []


def test_voltar_uma_fase_volta_a_pagina():
    servico = servico_de_exemplo()
    antes = ficha_do_cliente(servico, EMPRESA)
    servico.mudar_fase("pronto_retirar")
    assert ficha_do_cliente(servico, EMPRESA) != antes
    servico.desfazer_fase()
    assert ficha_do_cliente(servico, EMPRESA) == antes


@pytest.mark.parametrize("tipo", TIPOS_SERVICO)
@pytest.mark.parametrize("fase", FASES)
def test_todo_tipo_e_toda_fase_tem_texto(tipo, fase):
    assert FASES_DO_CLIENTE.keys() == FASES.keys()
    for data in (None, date(2026, 12, 28)):
        ficha = _ficha(tipo=tipo, fase=fase, data=data)
        assert ficha["situacao"]["nome"] == nome_para_o_cliente(
            Servico(tipo=tipo, fase=fase, data=data), fase
        )
        assert ficha["situacao"]["texto"].endswith((".", "!"))
        # A página não pode mostrar as palavras de dentro da empresa.
        assert "têmpera" not in json.dumps(ficha, ensure_ascii=False)
        if fase != "cancelado":
            assert sum(passo["estado"] != "depois" for passo in ficha["passos"]) >= 1


def test_nomes_que_mudam_com_o_tipo():
    def pronto(tipo: str) -> str:
        return nome_para_o_cliente(Servico(tipo=tipo), "pronto_instalar")

    assert pronto("instalacao") == "Pronto para instalar"
    assert pronto("entrega") == "Pronto para entregar"
    assert pronto("manutencao") == "Vidro na nossa loja"
    assert _ficha(tipo="outro")["abertura"] == "Acompanhe aqui o andamento do seu serviço."
    assert "o meu serviço" in _ficha(tipo="outro")["duvida"]
    assert "a minha entrega" in _ficha(tipo="entrega")["duvida"]


def test_descricao_enorme_cabe_na_pagina():
    ficha = _ficha(descricao="\n".join("x" * 5000 for _ in range(500)))
    assert len(ficha["itens"]) == MAXIMO_DE_ITENS
    assert {len(item) for item in ficha["itens"]} == {MAXIMO_DE_LETRAS}


def test_codigo_do_link_e_longo_e_nao_se_repete():
    codigos = {novo_codigo() for _ in range(1000)}
    assert len(codigos) == 1000
    assert all(re.fullmatch(r"[a-z0-9]{20}", codigo) for codigo in codigos)


def test_mensagens_com_o_link():
    servico = servico_de_exemplo()
    link = "https://exemplo.workers.dev/a/abc"
    texto = texto_link_do_cliente(servico, EMPRESA, link)
    assert texto.startswith("Olá, Dona Ana! Aqui é da Goiano Vidros.")
    assert "o andamento da sua instalação:\n" + link + "\n" in texto
    assert "do seu serviço" in texto_link_do_cliente(Servico(tipo="outro"), EMPRESA, link)

    hoje = date(2026, 12, 28)
    assert link in texto_aviso_servico(servico, EMPRESA, hoje, link)
    assert "Acompanhe" not in texto_aviso_servico(servico, EMPRESA, hoje)
    servico.mudar_fase("concluido")
    assert link not in texto_aviso_servico(servico, EMPRESA, hoje, link)


if __name__ == "__main__":
    ficha = ficha_do_cliente(servico_de_exemplo(), EMPRESA)
    EXEMPLO.write_text(
        json.dumps(ficha, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
