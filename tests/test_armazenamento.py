from decimal import Decimal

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


def test_salva_lista_e_exclui_projetos(tmp_path):
    from motor.estrutura import Bandeira, Estrutura, Modulo

    dados = Armazenamento(tmp_path)
    assert dados.listar_projetos() == []
    porta = Estrutura(nome="Porta", modulos=[Modulo("correr_2f", largura=1500)])
    loja = Estrutura(nome="Loja", bandeira=Bandeira(400), modulos=[Modulo("fixo")])
    dados.salvar_projeto(porta)
    dados.salvar_projeto(loja)
    assert {p.nome for p in dados.listar_projetos()} == {"Porta", "Loja"}

    porta.nome = "Porta da sala"
    dados.salvar_projeto(porta)
    projetos = dados.listar_projetos()
    assert len(projetos) == 2
    assert projetos[0].nome == "Porta da sala"  # o último salvo vem primeiro
    assert projetos[0].modulos[0].largura == 1500

    dados.excluir_projeto(porta.id)
    assert [p.nome for p in dados.listar_projetos()] == ["Loja"]
    assert Armazenamento(tmp_path).listar_projetos()[0].bandeira.altura == 400


def test_pasta_das_pranchas(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    casa.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: casa)
    dados = Armazenamento(tmp_path / "dados")
    assert dados.pasta_pranchas() == tmp_path / "dados" / "pranchas"  # sem Documentos
    (casa / "Documents").mkdir()
    pasta = dados.pasta_pranchas()
    assert pasta == casa / "Documents" / "Goiano Vidros" / "Pranchas" and pasta.is_dir()
