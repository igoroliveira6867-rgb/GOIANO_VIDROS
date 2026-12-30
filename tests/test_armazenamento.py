import json
from decimal import Decimal

from aplicativo import armazenamento
from aplicativo.armazenamento import Armazenamento
from motor import Cliente, Empresa, ItemOrcamento, Orcamento, Regras, tabela_exemplo


def test_comeca_com_precos_de_exemplo(tmp_path):
    dados = Armazenamento(tmp_path)
    assert dados.precos_sao_de_exemplo()
    assert dados.carregar_tabela() == tabela_exemplo()
    assert dados.carregar_regras() == Regras()
    assert dados.carregar_empresa() == Empresa()
    assert dados.listar_orcamentos() == []


def test_salva_e_le_tabela_regras_e_empresa(tmp_path):
    dados = Armazenamento(tmp_path)
    tabela = tabela_exemplo()
    tabela.vidros["Incolor"][8] = Decimal("150.50")
    dados.salvar_tabela(tabela)
    dados.salvar_regras(Regras(arredondamento_mm=100))
    dados.salvar_empresa(Empresa(telefone="(62) 3333-4444"))

    novo = Armazenamento(tmp_path)
    assert not novo.precos_sao_de_exemplo()
    assert novo.carregar_tabela().vidros["Incolor"][8] == Decimal("150.50")
    assert novo.carregar_regras().arredondamento_mm == 100
    assert novo.carregar_empresa().telefone == "(62) 3333-4444"


def test_numera_orcamentos_e_atualiza(tmp_path):
    dados = Armazenamento(tmp_path)
    primeiro = dados.salvar_orcamento(Orcamento(cliente=Cliente("Ana")))
    segundo = dados.salvar_orcamento(Orcamento(cliente=Cliente("Bruno")))
    assert (primeiro.numero, segundo.numero) == (1, 2)

    primeiro.itens.append(ItemOrcamento("janela_2f", {"largura": 1200, "altura": 1000}))
    dados.salvar_orcamento(primeiro)
    lista = dados.listar_orcamentos()
    assert [o.numero for o in lista] == [2, 1]  # mais novo primeiro
    assert len(lista[1].itens) == 1

    dados.excluir_orcamento(2)
    assert [o.numero for o in dados.listar_orcamentos()] == [1]
    # Depois de excluir, o número não se repete.
    assert dados.salvar_orcamento(Orcamento()).numero == 3


def test_arquivo_estragado_nao_derruba_o_app(tmp_path):
    (tmp_path / "orcamentos.json").write_text("{ isso não é json", encoding="utf-8")
    dados = Armazenamento(tmp_path)
    assert dados.listar_orcamentos() == []
    # O arquivo estragado é guardado com outro nome, para não perder nada.
    assert list(tmp_path.glob("orcamentos.corrompido-*.json"))


def test_procura_pelo_cliente_ou_pelo_numero(tmp_path):
    dados = Armazenamento(tmp_path)
    for cliente in ("Ana Lúcia", "Bruno", "Mariana"):
        dados.salvar_orcamento(Orcamento(cliente=Cliente(cliente)))

    def nomes(termo: str) -> list[str]:
        return [o.cliente.nome for o in dados.procurar_orcamentos(termo)]

    assert nomes("") == ["Mariana", "Bruno", "Ana Lúcia"]  # mais novo primeiro
    assert nomes(" ANA ") == ["Mariana", "Ana Lúcia"]
    assert nomes("2") == ["Bruno"]
    assert dados.obter_orcamento(3).cliente.nome == "Mariana" and dados.obter_orcamento(4) is None


def test_le_de_novo_so_quando_o_arquivo_muda(tmp_path, monkeypatch):
    """Com anos de orçamentos, ler tudo a cada toque travaria o celular."""
    dados, outra_janela = Armazenamento(tmp_path), Armazenamento(tmp_path)
    dados.salvar_orcamento(Orcamento(cliente=Cliente("Ana")))
    with monkeypatch.context() as sem_ler:
        sem_ler.setattr(armazenamento, "json", None)
        assert dados.obter_orcamento(1).cliente.nome == "Ana"
    outra_janela.salvar_orcamento(Orcamento(cliente=Cliente("Bruno")))
    assert [o.cliente.nome for o in dados.listar_orcamentos()] == ["Bruno", "Ana"]


def test_arquivo_tem_um_registro_por_linha(tmp_path):
    """Muda uma linha, e o resto já está pronto: gravar fica rápido."""
    dados = Armazenamento(tmp_path)
    ana = dados.salvar_orcamento(Orcamento(cliente=Cliente("Ana")))
    dados.salvar_orcamento(Orcamento(cliente=Cliente("Bruno")))
    ana.observacoes = "Ligar antes"
    dados.salvar_orcamento(ana)
    linhas = (tmp_path / "orcamentos.json").read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 4 and "Ligar antes" in linhas[1] and "Bruno" in linhas[2]
    assert Armazenamento(tmp_path).obter_orcamento(1).observacoes == "Ligar antes"


def test_salva_lista_e_exclui_projetos(tmp_path):
    from motor.estrutura import Bandeira, Estrutura, Modulo, Projeto

    dados = Armazenamento(tmp_path)
    assert dados.listar_projetos() == []
    porta = Projeto(
        nome="Porta", estruturas=[Estrutura(modulos=[Modulo("correr_2f", largura=1500)])]
    )
    loja = Projeto(
        nome="Loja",
        cliente="Maria",
        estruturas=[
            Estrutura(nome="Fachada", bandeira=Bandeira(400), modulos=[Modulo("fixo")]),
            Estrutura(nome="Box", modulos=[Modulo("correr_2f")]),
        ],
    )
    dados.salvar_projeto(porta)
    dados.salvar_projeto(loja)
    assert {p.nome for p in dados.listar_projetos()} == {"Porta", "Loja"}

    porta.nome = "Porta da sala"
    dados.salvar_projeto(porta)
    projetos = dados.listar_projetos()
    assert len(projetos) == 2
    assert projetos[0].nome == "Porta da sala"  # o último salvo vem primeiro
    assert projetos[0].estruturas[0].modulos[0].largura == 1500

    dados.excluir_projeto(porta.id)
    lidos = Armazenamento(tmp_path).listar_projetos()
    assert [p.nome for p in lidos] == ["Loja"]
    assert [e.nome for e in lidos[0].estruturas] == ["Fachada", "Box"]
    assert lidos[0].estruturas[0].bandeira.altura == 400 and lidos[0].cliente == "Maria"


def test_projeto_antigo_de_uma_estrutura_abre(tmp_path):
    """Os projetos salvos antes (uma estrutura só, sem "estruturas") continuam abrindo."""
    antigo = {
        "id": "abc",
        "nome": "Loja Centro",
        "cliente": "Maria",
        "local": "Centro",
        "observacoes": "Entregar sexta",
        "largura": 4400,
        "altura": 2700,
        "bandeira": {"altura": 500, "divisoes": 0},
        "modulos": [{"tipo": "fixo"}, {"tipo": "correr_4f"}, {"tipo": "fixo"}],
        "corte_aluminio": "barras",
        "barra_mm": 5000,
        "alterado_em": "2026-12-01T10:00:00",
    }
    (tmp_path / "projetos.json").write_text(json.dumps([antigo]), encoding="utf-8")
    [projeto] = Armazenamento(tmp_path).listar_projetos()
    assert (projeto.id, projeto.nome, projeto.cliente, projeto.local) == (
        "abc",
        "Loja Centro",
        "Maria",
        "Centro",
    )
    assert projeto.observacoes == "Entregar sexta"
    assert projeto.corte_aluminio == "barras" and projeto.barra_mm == 5000
    [estrutura] = projeto.estruturas
    assert estrutura.nome == "Estrutura 1" and estrutura.largura == 4400
    assert [m.tipo for m in estrutura.modulos] == ["fixo", "correr_4f", "fixo"]
    assert estrutura.bandeira.altura == 500 and estrutura.bandeira.juncao == "perfil_u"


def test_pasta_das_pranchas(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: casa)
    dados = Armazenamento(tmp_path / "dados")
    assert dados.pasta_pranchas() == tmp_path / "dados" / "pranchas"  # sem Documentos
    (casa / "Documents").mkdir()
    pasta = dados.pasta_pranchas()
    assert pasta == casa / "Documents" / "Goiano Vidros" / "Pranchas" and pasta.is_dir()
