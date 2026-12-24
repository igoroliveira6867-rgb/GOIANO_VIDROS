import json
from datetime import date, datetime, time

import pytest

from aplicativo.armazenamento import Armazenamento
from motor import (
    Cliente,
    Empresa,
    ErroDeCalculo,
    ItemOrcamento,
    Orcamento,
    agenda,
    datas,
    texto_aviso_servico,
)
from motor.agenda import CRONOGRAMA, FASES, MudancaDeFase, Servico, servico_do_orcamento
from motor.orcamento import MateriaisProjeto

HOJE = date(2026, 12, 24)  # quinta-feira


# ---------------------------------------------------------------------------
# Datas e horas
# ---------------------------------------------------------------------------


def test_semanas_do_mes_comecam_no_domingo_e_completam_com_os_vizinhos():
    semanas = datas.semanas_do_mes(2026, 12)
    assert all(len(semana) == 7 for semana in semanas)
    assert semanas[0][0] == date(2026, 11, 29)  # domingo
    assert semanas[0][2] == date(2026, 12, 1)  # terça
    assert semanas[-1][-1] == date(2027, 1, 2)  # sábado


def test_mudar_mes_vira_o_ano():
    assert datas.mudar_mes(2026, 12, 1) == (2027, 1)
    assert datas.mudar_mes(2026, 1, -1) == (2025, 12)
    assert datas.mudar_mes(2026, 5, 0) == (2026, 5)
    assert datas.mudar_mes(2026, 5, -17) == (2024, 12)


def test_feriados_nacionais_fixos_e_os_que_mudam_com_a_pascoa():
    de_2026 = datas.feriados(2026)
    assert de_2026[date(2026, 12, 25)] == "Natal"
    assert de_2026[date(2026, 11, 20)] == "Consciência Negra"
    assert date(2026, 2, 17) in de_2026  # Carnaval
    assert de_2026[date(2026, 4, 3)] == "Sexta-feira Santa"
    assert date(2026, 6, 4) in de_2026  # Corpus Christi
    # Páscoa: 31/03/2024, 20/04/2025 e 28/03/2027
    assert date(2024, 3, 29) in datas.feriados(2024)
    assert date(2025, 4, 18) in datas.feriados(2025)
    assert date(2027, 3, 26) in datas.feriados(2027)


def test_nomes_em_portugues():
    assert datas.nome_do_mes(2026, 3) == "Março de 2026"
    assert datas.data_por_extenso(HOJE) == "quinta-feira, 24 de dezembro"
    assert datas.data_curta(HOJE) == "qui, 24/12"
    assert datas.data_curta(date(2027, 1, 4), HOJE) == "seg, 04/01/2027"
    assert datas.dia_relativo(HOJE, HOJE) == "hoje"
    assert datas.dia_relativo(date(2026, 12, 25), HOJE) == "amanhã"
    assert datas.dia_relativo(date(2026, 12, 23), HOJE) == "ontem"
    assert datas.dia_relativo(date(2026, 12, 28), HOJE) == ""


@pytest.mark.parametrize(
    "texto, hora",
    [
        ("14:30", time(14, 30)),
        ("14h30", time(14, 30)),
        ("14.30", time(14, 30)),
        ("1430", time(14, 30)),
        ("930", time(9, 30)),
        ("8", time(8)),
        ("8h", time(8)),
        ("8:00h", time(8)),
        (" 08 : 05 ", time(8, 5)),
        ("0:00", time(0)),
        ("", None),
        ("  ", None),
    ],
)
def test_ler_hora_como_a_pessoa_escreve(texto, hora):
    assert datas.ler_hora(texto) == hora


@pytest.mark.parametrize("texto", ["25:00", "14:75", "abc", "14:3", "-1", "12:30:00", "2460"])
def test_ler_hora_invalida(texto):
    with pytest.raises(ErroDeCalculo, match="Hora inválida"):
        datas.ler_hora(texto)


# ---------------------------------------------------------------------------
# Fases
# ---------------------------------------------------------------------------


def test_chaves_das_fases_nao_mudam():
    # Estas chaves ficam gravadas nos celulares e computadores e são as que a integração
    # com a têmpera vai usar. Mudar uma delas estraga as agendas já salvas.
    assert list(FASES) == [
        "agendado",
        "pedir_vidro",
        "na_tempera",
        "pronto_retirar",
        "pronto_instalar",
        "concluido",
        "cancelado",
    ]
    assert "cancelado" not in CRONOGRAMA


def test_instalacao_passa_por_todas_as_fases_e_guarda_o_historico():
    servico = Servico(cliente=Cliente("Maria"), criado_em=datetime(2026, 12, 1, 9, 0))
    caminho = [servico.fase]
    while proxima := servico.proxima_fase:
        assert servico.mudar_fase(proxima)
        caminho.append(proxima)
    assert tuple(caminho) == CRONOGRAMA
    assert [m.fase for m in servico.historico] == list(CRONOGRAMA)
    assert servico.historico[0].quando == datetime(2026, 12, 1, 9, 0)
    assert all(m.origem == "manual" for m in servico.historico)
    assert servico.encerrado and servico.proxima_fase is None


def test_medicao_vai_direto_para_concluido():
    servico = Servico(tipo="medicao")
    assert not servico.usa_vidro
    assert servico.proxima_fase == "concluido"


def test_manutencao_que_precisa_de_vidro_entra_no_cronograma_da_tempera():
    servico = Servico(tipo="manutencao")
    assert servico.proxima_fase == "concluido"
    servico.mudar_fase("pedir_vidro")
    assert servico.usa_vidro
    assert servico.proxima_fase == "na_tempera"


def test_mudar_fase_anota_quem_mudou_e_ignora_a_mesma_fase():
    servico = Servico(fase="na_tempera")
    quando = datetime(2026, 12, 26, 7, 30)
    assert servico.mudar_fase("pronto_retirar", origem="blindex", quando=quando)
    assert servico.entrou_na_fase("pronto_retirar") == MudancaDeFase(
        "pronto_retirar", quando, "blindex"
    )
    assert not servico.mudar_fase("pronto_retirar")
    assert len(servico.historico) == 2
    with pytest.raises(ErroDeCalculo, match="Fase desconhecida"):
        servico.mudar_fase("no_forno")


def test_cancelar_e_reabrir_volta_para_a_fase_de_antes():
    servico = Servico()
    servico.mudar_fase("na_tempera")
    servico.mudar_fase("cancelado")
    assert servico.encerrado
    assert servico.fase_antes_de_cancelar == "na_tempera"


def test_desfazer_a_fase_tira_a_mudanca_do_historico():
    servico = Servico(fase="pedir_vidro")
    assert not servico.desfazer_fase()  # não tem para onde voltar
    servico.mudar_fase("na_tempera")
    servico.mudar_fase("cancelado")
    assert servico.desfazer_fase()
    assert servico.fase == "na_tempera"
    assert [m.fase for m in servico.historico] == ["pedir_vidro", "na_tempera"]


def test_escolher_a_fase_do_servico_novo_nao_deixa_historico():
    servico = Servico()
    servico.comecar_em("na_tempera")
    servico.comecar_em("pronto_retirar")
    assert servico.fase == "pronto_retirar"
    assert [m.fase for m in servico.historico] == ["pronto_retirar"]


# ---------------------------------------------------------------------------
# Prazos e avisos
# ---------------------------------------------------------------------------


def test_avisa_dia_que_passou_so_enquanto_nao_terminou():
    servico = Servico(data=date(2026, 12, 23))
    assert servico.avisos(HOJE) == ["O dia marcado já passou."]
    servico.mudar_fase("concluido")
    assert servico.avisos(HOJE) == []


def test_avisa_quando_a_tempera_atrasa():
    servico = Servico(fase="na_tempera", previsao_tempera=date(2026, 12, 22))
    assert servico.tempera_atrasada(HOJE)
    assert servico.avisos(HOJE) == ["A previsão da têmpera (ter, 22/12) já passou."]
    servico.mudar_fase("pronto_retirar")
    assert servico.avisos(HOJE) == []


def test_avisa_quando_o_vidro_nao_fica_pronto_ate_o_dia():
    servico = Servico(
        fase="na_tempera", data=date(2026, 12, 28), previsao_tempera=date(2026, 12, 30)
    )
    assert servico.avisos(HOJE) == ["O vidro só fica pronto qua, 30/12, depois do dia marcado."]
    servico.previsao_tempera = date(2026, 12, 26)
    assert servico.avisos(HOJE) == []


def test_avisa_na_vespera_se_o_vidro_nao_esta_pronto():
    servico = Servico(fase="pedir_vidro", data=date(2026, 12, 25))
    assert servico.avisos(HOJE) == ["O dia está chegando e o vidro ainda não ficou pronto."]
    # Longe do dia, ou com o vidro na loja, não tem o que avisar.
    assert Servico(fase="pedir_vidro", data=date(2026, 12, 29)).avisos(HOJE) == []
    assert Servico(fase="pronto_instalar", data=date(2026, 12, 25)).avisos(HOJE) == []


# ---------------------------------------------------------------------------
# Listas
# ---------------------------------------------------------------------------


def _servicos():
    return [
        Servico(cliente=Cliente("Tarde"), data=HOJE, hora=time(14, 30)),
        Servico(cliente=Cliente("Sem hora"), data=HOJE),
        Servico(cliente=Cliente("Cedo"), data=HOJE, hora=time(8)),
        Servico(cliente=Cliente("Cancelado"), data=HOJE, hora=time(9), fase="cancelado"),
        Servico(cliente=Cliente("Ontem"), data=date(2026, 12, 23)),
        Servico(cliente=Cliente("Sem dia")),
        Servico(
            cliente=Cliente("Forno atrasado"),
            fase="na_tempera",
            previsao_tempera=date(2026, 12, 20),
        ),
        Servico(cliente=Cliente("Chega hoje"), fase="na_tempera", previsao_tempera=HOJE),
        Servico(cliente=Cliente("Já feito"), fase="concluido"),
    ]


def _nomes(servicos):
    return [s.cliente.nome for s in servicos]


def test_lista_do_dia_por_hora_sem_os_cancelados():
    assert _nomes(agenda.do_dia(_servicos(), HOJE)) == ["Cedo", "Tarde", "Sem hora"]


def test_vidro_previsto_para_o_dia():
    assert _nomes(agenda.previsoes_do_dia(_servicos(), HOJE)) == ["Chega hoje"]


def test_atrasados_e_sem_dia():
    assert set(_nomes(agenda.atrasados(_servicos(), HOJE))) == {"Ontem", "Forno atrasado"}
    assert set(_nomes(agenda.sem_dia(_servicos()))) == {"Sem dia", "Forno atrasado", "Chega hoje"}


# ---------------------------------------------------------------------------
# Do orçamento aprovado para a agenda
# ---------------------------------------------------------------------------


def _orcamento_aprovado():
    return Orcamento(
        numero=7,
        cliente=Cliente("Maria", "62 98888-7777", "Rua 1, Setor Sul"),
        situacao="Aprovado",
        itens=[
            ItemOrcamento(
                "projeto",
                {},
                ambiente="Fachada",
                projeto=MateriaisProjeto("Vidro fixo (×2)", projeto_id="abc123"),
            ),
            ItemOrcamento(
                "janela_2f", {"largura": 1200, "altura": 1000}, ambiente="Cozinha", quantidade=2
            ),
        ],
    )


def test_servico_do_orcamento_ja_vem_preenchido():
    orcamento = _orcamento_aprovado()
    servico = servico_do_orcamento(orcamento)
    assert servico.tipo == "instalacao"
    assert servico.fase == "pedir_vidro"
    assert servico.data is None
    assert servico.orcamento == 7
    assert servico.projeto_id == "abc123"
    assert servico.cliente == orcamento.cliente
    assert servico.cliente is not orcamento.cliente  # mudar na agenda não muda o orçamento
    assert servico.descricao.splitlines() == [
        "Vidro fixo (×2) (Fachada)",
        "2× Janela de correr 2 folhas (Cozinha)",
    ]
    assert servico.descricao_curta == "Vidro fixo (×2) (Fachada) e mais 1"


def test_orcamento_sem_instalacao_vira_entrega():
    orcamento = _orcamento_aprovado()
    for item in orcamento.itens:
        item.com_instalacao = False
    assert servico_do_orcamento(orcamento).tipo == "entrega"


def test_situacao_do_orcamento_acompanha_a_agenda():
    instalacao = Servico(tipo="instalacao", orcamento=7, fase="na_tempera")
    entrega = Servico(tipo="entrega", orcamento=7, fase="concluido")
    situacao = agenda.situacao_do_orcamento
    assert situacao("Aprovado", [instalacao, entrega]) == "Aprovado"
    assert situacao("Em aberto", [instalacao]) == "Aprovado"
    instalacao.mudar_fase("concluido")
    assert situacao("Aprovado", [instalacao, entrega]) == "Concluído"
    # Reabriu o serviço: o orçamento volta a ficar só aprovado.
    instalacao.mudar_fase("pronto_instalar")
    assert situacao("Concluído", [instalacao, entrega]) == "Aprovado"
    # Cancelado não conta; medição e manutenção não concluem o orçamento.
    instalacao.mudar_fase("cancelado")
    assert situacao("Aprovado", [instalacao]) == "Aprovado"
    assert situacao("Aprovado", [Servico(tipo="medicao", fase="concluido")]) == "Aprovado"
    assert situacao("Recusado", [Servico(fase="pedir_vidro")]) == "Recusado"


def test_o_servico_que_conta_no_orcamento_e_a_obra_em_andamento():
    medicao = Servico(tipo="medicao", orcamento=7, data=date(2026, 12, 20))
    instalacao = Servico(tipo="instalacao", orcamento=7, fase="na_tempera")
    antiga = Servico(tipo="instalacao", orcamento=7, fase="cancelado", data=date(2026, 12, 1))
    outro = Servico(tipo="instalacao", orcamento=8)
    servicos = [medicao, antiga, instalacao, outro]
    assert agenda.principal_do_orcamento(servicos, 7) is instalacao
    assert agenda.principal_do_orcamento([medicao, antiga], 7) is medicao
    assert agenda.principal_do_orcamento([antiga], 7) is antiga
    assert agenda.principal_do_orcamento(servicos, 99) is None
    assert agenda.principal_do_orcamento([Servico()], 0) is None  # avulso não é de orçamento


def test_mudar_o_cliente_no_orcamento_leva_para_a_agenda_o_que_nao_foi_mexido():
    antes = Cliente("Maria", "62 1111-1111", "")
    servico = Servico(cliente=Cliente("Maria", "62 2222-2222", ""))  # telefone trocado na agenda
    depois = Cliente("Maria Souza", "62 3333-3333", "Rua 9")
    assert agenda.acompanhar_cliente(servico, antes, depois)
    assert servico.cliente == Cliente("Maria Souza", "62 2222-2222", "Rua 9")
    assert not agenda.acompanhar_cliente(servico, depois, depois)


# ---------------------------------------------------------------------------
# Gravação
# ---------------------------------------------------------------------------


def _servico_completo():
    servico = Servico(
        tipo="entrega",
        descricao="Espelho\nBox",
        cliente=Cliente("Ana", "62 99999-0000", "Rua 2"),
        data=date(2026, 12, 28),
        hora=time(14, 30),
        fase="pedir_vidro",
        orcamento=3,
        projeto_id="abc",
        pedido_tempera="PED-881",
        previsao_tempera=date(2026, 12, 27),
        observacoes="Levar escada",
        criado_em=datetime(2026, 12, 20, 8, 15),
    )
    servico.mudar_fase("na_tempera", quando=datetime(2026, 12, 21, 10, 0))
    servico.mudar_fase("pronto_retirar", origem="blindex", quando=datetime(2026, 12, 26, 7, 0))
    return servico


def test_servico_vai_e_volta_do_json():
    servico = _servico_completo()
    volta = Servico.de_dict(json.loads(json.dumps(servico.para_dict(), ensure_ascii=False)))
    assert volta == servico


def test_servico_incompleto_ou_estragado_nao_derruba():
    vazio = Servico.de_dict({})
    assert (vazio.tipo, vazio.fase, vazio.data, vazio.hora) == ("outro", "agendado", None, None)
    assert [m.fase for m in vazio.historico] == ["agendado"]
    ruim = Servico.de_dict(
        {
            "tipo": "voar",
            "fase": "no_forno",
            "data": "31/12/2026",
            "hora": "tarde",
            "orcamento": "x",
            "cliente": None,
            "historico": [None, {"fase": "no_forno"}, {"fase": "agendado", "quando": "ontem"}],
            "previsao_tempera": None,
            "criado_em": "2026-12-20T08:15:00",
        }
    )
    assert (ruim.tipo, ruim.fase, ruim.data, ruim.hora) == ("outro", "agendado", None, None)
    assert ruim.orcamento == 0 and ruim.previsao_tempera is None
    assert ruim.historico == [MudancaDeFase("agendado", datetime(2026, 12, 20, 8, 15))]


def test_agenda_salva_lista_e_exclui(tmp_path):
    dados = Armazenamento(tmp_path)
    assert dados.listar_servicos() == []
    depois = Servico(cliente=Cliente("Depois"), data=date(2026, 12, 30))
    antes = Servico(cliente=Cliente("Antes"), data=date(2026, 12, 28))
    dados.salvar_servico(depois)
    dados.salvar_servico(antes)
    assert _nomes(Armazenamento(tmp_path).listar_servicos()) == ["Antes", "Depois"]

    antes.data = None  # sem dia marcado vai para o fim
    dados.salvar_servico(antes)
    assert _nomes(dados.listar_servicos()) == ["Depois", "Antes"]
    assert dados.obter_servico(antes.id).data is None

    dados.excluir_servico(depois.id)
    assert _nomes(dados.listar_servicos()) == ["Antes"]
    assert dados.obter_servico(depois.id) is None


def test_concluir_o_servico_conclui_o_orcamento(tmp_path):
    dados = Armazenamento(tmp_path)
    orcamento = dados.salvar_orcamento(Orcamento(cliente=Cliente("Maria"), situacao="Aprovado"))
    servico = servico_do_orcamento(orcamento)
    dados.salvar_servico(servico)
    assert dados.acertar_orcamento(orcamento.numero) == ""

    servico.mudar_fase("concluido")
    dados.salvar_servico(servico)
    assert dados.acertar_orcamento(orcamento.numero) == "Concluído"
    assert dados.obter_orcamento(orcamento.numero).situacao == "Concluído"
    # Serviço avulso, ou orçamento que já foi excluído: não tem o que acertar.
    assert dados.acertar_orcamento(0) == ""
    assert dados.acertar_orcamento(99) == ""


def test_excluir_o_orcamento_nao_apaga_o_servico(tmp_path):
    dados = Armazenamento(tmp_path)
    orcamento = dados.salvar_orcamento(Orcamento(cliente=Cliente("Maria"), situacao="Aprovado"))
    dados.salvar_servico(servico_do_orcamento(orcamento))
    dados.excluir_orcamento(orcamento.numero)
    assert _nomes(dados.listar_servicos()) == ["Maria"]


# ---------------------------------------------------------------------------
# Aviso para o cliente
# ---------------------------------------------------------------------------


def _aviso(**campos):
    campos.setdefault("cliente", Cliente("Maria", endereco="Rua 1"))
    return texto_aviso_servico(Servico(**campos), Empresa(), HOJE)


def test_aviso_com_dia_marcado():
    texto = _aviso(data=date(2026, 12, 28), hora=time(14, 30))
    assert texto.startswith("Olá, Maria! Aqui é da Goiano Vidros.")
    assert "A sua instalação está marcada para *segunda-feira, 28 de dezembro, às 14:30*." in texto
    assert "Endereço: Rua 1" in texto


def test_aviso_sem_dia_conta_como_esta_o_vidro():
    assert "previsão de ficar pronto em 30/12/2026" in _aviso(
        fase="na_tempera", previsao_tempera=date(2026, 12, 30)
    )
    assert "previsão" not in _aviso(fase="na_tempera", previsao_tempera=date(2026, 12, 20))
    assert "O seu vidro ficou pronto!" in _aviso(fase="pronto_retirar")
    assert "Qual é o melhor dia para a medição?" in _aviso(tipo="medicao")
    assert "O seu pedido está confirmado." in _aviso(fase="pedir_vidro")


def test_aviso_dos_outros_casos():
    assert "Precisamos remarcar o seu serviço." in _aviso(tipo="outro", data=date(2026, 12, 1))
    assert "O serviço está concluído." in _aviso(fase="concluido", data=date(2026, 12, 1))
    assert "O seu serviço foi cancelado." in _aviso(tipo="outro", fase="cancelado")
    assert _aviso(cliente=Cliente()).startswith("Olá! Aqui é da Goiano Vidros.")


def test_quando_em_poucas_palavras():
    assert Servico(data=date(2026, 12, 28), hora=time(14, 30)).quando(HOJE) == "seg, 28/12 às 14:30"
    assert Servico(data=date(2027, 1, 4)).quando(HOJE) == "seg, 04/01/2027"
    assert Servico(hora=time(8)).quando(HOJE) == "Sem dia marcado"
