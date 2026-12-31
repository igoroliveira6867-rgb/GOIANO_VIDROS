"""O lembrete de manutenção: quando avisar cada cliente e o que a mensagem diz."""

from datetime import date, datetime

import pytest

from motor import Cliente, Empresa, Regras, texto_manutencao
from motor.agenda import MudancaDeFase, Servico
from motor.datas import somar_meses, tempo_desde
from motor.manutencao import avisados, lembretes, para_avisar, proximos

MARIA = Cliente("Maria", "(65) 99999-1111", "Rua 1, 23")
INSTALOU = date(2026, 12, 31)
UM_ANO_DEPOIS = date(2027, 12, 31)


def instalacao(cliente: Cliente = MARIA, dia: date | None = INSTALOU, **campos) -> Servico:
    return feito("instalacao", cliente, dia, **campos)


def feito(tipo: str, cliente: Cliente, dia: date | None, **campos) -> Servico:
    """Um serviço concluído no dia (ou, sem dia marcado, em 31/12/2026)."""
    quando = datetime.combine(dia or INSTALOU, datetime.min.time())
    campos.setdefault("descricao", "Box de canto (Suíte)")
    return Servico(
        tipo=tipo,
        cliente=cliente,
        data=dia,
        fase="concluido",
        historico=[MudancaDeFase("concluido", quando)],
        **campos,
    )


def dias(*servicos: Servico, meses: int = 12) -> list[date]:
    return [lembrete.dia for lembrete in lembretes(servicos, meses)]


# ---------------------------------------------------------------------------
# Contas com datas
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "dia, meses, depois",
    [
        (date(2026, 12, 31), 12, date(2027, 12, 31)),
        (date(2026, 12, 31), 2, date(2027, 2, 28)),  # fevereiro não tem dia 31
        (date(2028, 2, 29), 12, date(2029, 2, 28)),
        (date(2026, 12, 31), -12, date(2025, 12, 31)),
        (date(2026, 5, 10), 0, date(2026, 5, 10)),
    ],
)
def test_somar_meses(dia, meses, depois):
    assert somar_meses(dia, meses) == depois


@pytest.mark.parametrize(
    "hoje, texto",
    [
        (date(2027, 1, 30), ""),
        (date(2027, 1, 31), "1 mês"),
        (date(2027, 2, 28), "2 meses"),  # fevereiro não tem dia 31
        (date(2027, 12, 30), "11 meses"),
        (date(2027, 12, 31), "1 ano"),
        (date(2028, 3, 1), "mais de 1 ano"),
        (date(2028, 12, 31), "2 anos"),
        (date(2030, 6, 1), "mais de 3 anos"),
    ],
)
def test_ha_quanto_tempo_foi(hoje, texto):
    assert tempo_desde(INSTALOU, hoje) == texto


# ---------------------------------------------------------------------------
# Quando lembrar
# ---------------------------------------------------------------------------


def test_lembra_doze_meses_depois_da_instalacao():
    servicos = [instalacao()]
    (lembrete,) = lembretes(servicos, Regras().meses_manutencao)
    assert (lembrete.dia, lembrete.desde, lembrete.ja_teve) == (UM_ANO_DEPOIS, INSTALOU, False)
    vespera = date(2027, 12, 30)
    assert para_avisar([lembrete], vespera) == []
    assert proximos([lembrete], vespera) == [lembrete]
    assert para_avisar([lembrete], UM_ANO_DEPOIS) == [lembrete]
    assert proximos([lembrete], UM_ANO_DEPOIS) == []
    assert para_avisar([lembrete], date(2029, 1, 1)) == [lembrete]  # continua até alguém resolver


def test_o_prazo_muda_nos_ajustes_e_zero_desliga():
    assert dias(instalacao(), meses=6) == [date(2027, 6, 30)]
    assert dias(instalacao(), meses=0) == []


def test_so_instalacao_concluida_tem_lembrete():
    andando = Servico(cliente=MARIA, data=INSTALOU, fase="pronto_instalar")
    cancelada = Servico(cliente=MARIA, data=INSTALOU, fase="cancelado")
    outros = [feito(tipo, MARIA, INSTALOU) for tipo in ("medicao", "entrega", "manutencao")]
    assert dias(andando, cancelada, *outros) == []


def test_conta_do_dia_em_que_foi_feito():
    def concluida_em(dia: date, **campos) -> Servico:
        historico = [MudancaDeFase("concluido", datetime(dia.year, dia.month, dia.day, 18))]
        return Servico(cliente=MARIA, fase="concluido", historico=historico, **campos)

    # Concluíram no aplicativo só uma semana depois: vale o dia marcado.
    assert dias(concluida_em(date(2027, 1, 7), data=INSTALOU)) == [UM_ANO_DEPOIS]
    # Fizeram antes do dia marcado.
    assert dias(concluida_em(INSTALOU, data=date(2027, 1, 20))) == [UM_ANO_DEPOIS]
    # Nunca teve dia marcado.
    assert dias(concluida_em(INSTALOU)) == [UM_ANO_DEPOIS]


def test_instalacao_antiga_ja_entra_na_lista():
    """A empresa tem clientes de antes do aplicativo: anota a instalação com o dia em que foi."""
    antiga = Servico(cliente=MARIA, data=date(2024, 3, 10))
    antiga.comecar_em("concluido")  # anotada hoje
    assert dias(antiga) == [date(2025, 3, 10)]


def test_avisado_so_lembra_de_novo_no_ano_seguinte():
    servico = instalacao(aviso_manutencao=date(2028, 1, 5))
    (lembrete,) = lembretes([servico], 12)
    assert (lembrete.avisado_em, lembrete.dia) == (date(2028, 1, 5), date(2029, 1, 5))
    hoje = date(2028, 1, 20)
    assert (para_avisar([lembrete], hoje), avisados([lembrete], hoje)) == ([], [lembrete])
    assert proximos([lembrete], hoje) == []
    # Um mês sem resposta: sai da frente e volta um ano depois do aviso.
    hoje = date(2028, 2, 10)
    assert (avisados([lembrete], hoje), proximos([lembrete], hoje)) == ([], [lembrete])
    assert para_avisar([lembrete], date(2029, 1, 5)) == [lembrete]


def test_manutencao_marcada_tira_da_lista_e_feita_conta_de_novo():
    servico = instalacao(aviso_manutencao=date(2028, 1, 5))
    marcada = Servico("manutencao", data=date(2028, 1, 12), manutencao_de=servico.id)
    hoje = date(2028, 1, 6)
    (lembrete,) = lembretes([servico, marcada], 12)
    assert lembrete.marcada is marcada
    assert (para_avisar([lembrete], hoje), avisados([lembrete], hoje)) == ([], [])
    assert proximos([lembrete], hoje) == [lembrete]

    marcada.mudar_fase("concluido", quando=datetime(2028, 1, 12, 16))
    (lembrete,) = lembretes([servico, marcada], 12)
    assert (lembrete.marcada, lembrete.avisado_em, lembrete.ja_teve) == (None, None, True)
    assert (lembrete.desde, lembrete.dia) == (date(2028, 1, 12), date(2029, 1, 12))


def test_manutencao_cancelada_nao_conta():
    servico = instalacao()
    marcada = Servico(tipo="manutencao", fase="cancelado", manutencao_de=servico.id)
    assert para_avisar(lembretes([servico, marcada], 12), UM_ANO_DEPOIS)


def test_nao_lembrar_mais():
    assert dias(instalacao(lembrar_manutencao=False)) == []


# ---------------------------------------------------------------------------
# De quem é
# ---------------------------------------------------------------------------


def test_duas_instalacoes_do_cliente_no_mesmo_endereco_sao_um_lembrete_so():
    box = instalacao()
    janela = instalacao(
        Cliente("Maria da Silva", "+55 65 9 9999 1111", "rua 1 - 23"),
        date(2027, 1, 4),
        descricao="Janela 2 folhas (Cozinha)\nEspelho",
    )
    (lembrete,) = lembretes([box, janela], 12)
    assert lembrete.dia == UM_ANO_DEPOIS  # a que vence primeiro
    assert lembrete.instalacoes == (janela, box)
    assert lembrete.cliente == janela.cliente  # o cadastro mais novo
    assert lembrete.descricao == "Janela 2 folhas (Cozinha)\nEspelho\nBox de canto (Suíte)"


@pytest.mark.parametrize(
    "outro",
    [
        Cliente("Maria", "(65) 99999-1111", "Rua 9, 9"),  # a construtora com várias obras
        Cliente("Maria", "(65) 98888-2222", "Rua 1, 23"),  # outra pessoa na mesma casa
        Cliente("Maria", "(65) 99999-1111", "Rua 12, 3"),  # os mesmos algarismos
        Cliente("Maria", "", "Rua 1, 23"),  # sem telefone, não dá para ter certeza
    ],
)
def test_outro_endereco_ou_outro_telefone_e_outro_lembrete(outro):
    assert len(lembretes([instalacao(), instalacao(outro)], 12)) == 2


def test_sem_nome_nem_telefone_cada_servico_e_um():
    assert len(lembretes([instalacao(Cliente()), instalacao(Cliente())], 12)) == 2


@pytest.mark.parametrize(
    "cliente, orcamento",
    [
        (Cliente("Maria", "65999991111", "Rua 1, 23"), 0),
        (Cliente("Maria", "65999991111"), 0),  # sem o endereço
        (Cliente("Dona Maria"), 7),  # pelo mesmo orçamento
    ],
)
def test_manutencao_marcada_a_mao_tambem_conta(cliente, orcamento):
    """O cliente ligou, e a manutenção foi marcada sem passar pelo lembrete."""
    visita = feito("manutencao", cliente, date(2027, 6, 1), orcamento=orcamento)
    assert dias(instalacao(orcamento=7), visita) == [date(2028, 6, 1)]


@pytest.mark.parametrize(
    "cliente",
    [Cliente("Maria", "65999991111", "Rua 9, 9"), Cliente("Ana", "65988882222", "Rua 1, 23")],
)
def test_manutencao_de_outro_lugar_nao_conta(cliente):
    visita = feito("manutencao", cliente, date(2027, 6, 1))
    assert dias(instalacao(), visita) == [UM_ANO_DEPOIS]


def test_instalacao_nova_depois_da_manutencao():
    velha = instalacao()
    visita = feito("manutencao", MARIA, date(2027, 12, 31))
    nova = instalacao(dia=date(2028, 6, 1))
    assert dias(velha, visita, nova) == [date(2028, 12, 31)]
    # Só existe a nova: a visita de antes foi em outra coisa.
    assert dias(visita, nova) == [date(2029, 6, 1)]


def test_o_que_vence_primeiro_vem_primeiro():
    ana = instalacao(Cliente("Ana", "1111-2222"), date(2026, 5, 1))
    assert dias(instalacao(), ana) == [date(2027, 5, 1), UM_ANO_DEPOIS]


# ---------------------------------------------------------------------------
# Marcar e avisar
# ---------------------------------------------------------------------------


def test_marcar_a_manutencao_ja_vem_preenchida():
    servico = instalacao(orcamento=7, projeto_id="p1", observacoes="Cachorro bravo")
    (lembrete,) = lembretes([servico], 12)
    nova = lembrete.manutencao()
    assert (nova.tipo, nova.fase, nova.data) == ("manutencao", "agendado", None)
    assert (nova.cliente, nova.descricao) == (MARIA, "Box de canto (Suíte)")
    assert (nova.orcamento, nova.projeto_id, nova.manutencao_de) == (7, "p1", servico.id)
    nova.cliente.telefone = "outro"
    assert servico.cliente.telefone == MARIA.telefone  # cada serviço com o cadastro dele


def _mensagem(*servicos: Servico, hoje: date = UM_ANO_DEPOIS) -> str:
    (lembrete,) = lembretes(servicos, 12)
    return texto_manutencao(lembrete, Empresa(), hoje)


def test_mensagem_da_manutencao():
    assert _mensagem(instalacao(descricao="Box de canto (Suíte)\n2× Janela 2 folhas")) == (
        "Olá, Maria! Aqui é da Goiano Vidros.\n"
        "\n"
        "Já faz 1 ano da sua instalação (dezembro de 2026):\n"
        "• Box de canto (Suíte)\n"
        "• 2× Janela 2 folhas\n"
        "Endereço: Rua 1, 23\n"
        "\n"
        "Está na hora da manutenção. Mesmo que esteja tudo funcionando bem, ela é importante para "
        "evitar problemas e manter a segurança.\n"
        "\n"
        "Qual é o melhor dia para a nossa visita?"
    )


def test_mensagem_sem_descricao_e_sem_endereco():
    texto = _mensagem(instalacao(Cliente(), descricao=""))
    assert texto.startswith("Olá! Aqui é da Goiano Vidros.\n\nJá faz 1 ano da sua instalação")
    assert "(dezembro de 2026).\n\nEstá na hora" in texto
    assert "•" not in texto and "Endereço" not in texto


def test_mensagem_depois_de_uma_manutencao():
    visita = feito("manutencao", MARIA, date(2028, 1, 12))
    texto = _mensagem(instalacao(), visita, hoje=date(2029, 3, 1))
    assert "Já faz mais de 1 ano da última manutenção (janeiro de 2028):\n• Box" in texto


def test_mensagem_logo_depois_da_instalacao():
    texto = _mensagem(instalacao(), hoje=date(2027, 1, 5))
    assert "Fizemos a sua instalação em dezembro de 2026:\n• Box" in texto


@pytest.mark.parametrize("avisado_em", [None, date(2028, 1, 5)])  # a primeira, e mandar de novo
def test_mensagem_nao_diz_que_faz_um_ano_do_que_acabou_de_instalar(avisado_em):
    nova = instalacao(dia=date(2027, 11, 1), descricao="Espelho")
    texto = _mensagem(instalacao(aviso_manutencao=avisado_em), nova, hoje=date(2028, 1, 20))
    assert "Box de canto" in texto and "Espelho" not in texto


def test_mensagem_nao_conta_as_observacoes_da_empresa():
    assert "Cachorro" not in _mensagem(instalacao(observacoes="Cachorro bravo"))


def test_lista_comprida_na_mensagem_e_cortada():
    texto = _mensagem(instalacao(descricao="\n".join(f"Janela {n}" for n in range(1, 13))))
    assert "• Janela 8\n• e mais 4\n" in texto
