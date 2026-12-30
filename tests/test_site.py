"""O site dos clientes: páginas prontas, montadas por site_clientes/gerar.py."""

import json
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from motor import CATALOGO
from site_clientes import desenhos, fotos, gerar
from site_clientes.gerar import Dados, FaltaDado, ler_dados

COMPLETO = Dados(
    whatsapp="(65) 99999-0000",
    telefone="(65) 3333-4444",
    cidade="Cuiabá - MT",
    endereco="Rua 10, 200",
    cep="78000-000",
    atende="Cuiabá e Várzea Grande",
    horario=["Segunda a sexta: 8h às 18h"],
    instagram="@goianovidros",
    marca_do_vidro="Blindex",
    cores_do_vidro={"Verde": "#2f8f6466"},
    cores_do_aluminio={"Branco": "#f4f5f5", "Preto": "#1d2124"},
)


@pytest.fixture
def site(tmp_path) -> Path:
    return gerar.gerar(tmp_path / "publico", COMPLETO)


@pytest.fixture
def pasta_das_fotos(tmp_path, monkeypatch) -> Path:
    """Um site igual ao de verdade, mas com a pasta de fotos vazia."""
    pasta = tmp_path / "site_clientes"
    shutil.copytree(
        gerar.PASTA / "static", pasta / "static", ignore=shutil.ignore_patterns("fotos")
    )
    shutil.copytree(gerar.PASTA / "templates", pasta / "templates")
    monkeypatch.setattr(gerar, "PASTA", pasta)
    (pasta / "static" / "fotos").mkdir()
    return pasta / "static" / "fotos"


def ler(pasta: Path, nome: str = "index.html") -> str:
    return (pasta / nome).read_text(encoding="utf-8")


def test_mostra_todos_os_produtos_do_catalogo(site):
    html = ler(site)
    for modelo in CATALOGO.values():
        assert f'data-produto="{modelo.nome}"' in html  # o desenho que leva ao formulário
        assert f"<option>{modelo.nome}</option>" in html
        assert modelo.descricao in html


def test_mostra_os_contatos_da_empresa(site):
    html = ler(site)
    assert "https://wa.me/5565999990000?text=" in html
    assert 'data-numero="5565999990000"' in html
    assert 'href="tel:+556533334444"' in html
    assert "https://www.instagram.com/goianovidros/" in html
    assert "query=Rua%2010%2C%20200%2C%20Cuiab%C3%A1%20-%20MT" in html
    textos = ["Rua 10, 200", "78000-000", "Cuiabá e Várzea Grande", "Segunda a sexta: 8h às 18h"]
    for texto in [*textos, "Vidro Blindex"]:
        assert texto in html


def test_link_do_mapa_da_empresa_vale_mais_que_a_busca(tmp_path):
    do_google = replace(COMPLETO, mapa="https://maps.google.com/?cid=123")
    html = ler(gerar.gerar(tmp_path / "publico", do_google))
    assert 'href="https://maps.google.com/?cid=123"' in html and "/maps/search/" not in html


def test_escolha_de_cores_comeca_marcada(site):
    html = ler(site)
    assert re.findall(r'value="(\w+)" data-tom="[^"]+" checked', html) == ["Verde", "Preto"]


def cores(html: str, campo: str) -> dict[str, tuple[str, str]]:
    """Cada cor de uma lista: como está o botão dela e o que se lê embaixo do desenho."""
    achadas = re.findall(
        rf'<input type="radio" name="{campo}" value="([^"]+)" data-tom="[^"]+"([^>]*)>'
        r"\s*<svg.*?</svg>(.*?)</label>",
        html,
        re.S,
    )
    return {
        nome: (estado.strip(), " ".join(re.sub("<[^>]+>", " ", texto).split()))
        for nome, estado, texto in achadas
    }


def test_cor_esgotada_aparece_mas_nao_da_para_escolher(tmp_path):
    acabou = replace(
        COMPLETO,
        cores_do_vidro={"Incolor": "#dff3ee2e", "Verde": "#2f8f6466", "Fumê": "#15191c99"},
        vidros_esgotados=["Verde"],
        aluminios_esgotados=["Preto"],  # a que costuma vir marcada
    )
    html = ler(gerar.gerar(tmp_path / "publico", acabou))
    assert cores(html, "vidro") == {
        "Incolor": ("", "Incolor"),
        "Verde": ("disabled", "Verde Esgotado"),
        "Fumê": ("checked", "Fumê"),
    }
    assert cores(html, "aluminio") == {
        "Branco": ("checked", "Branco"),
        "Preto": ("disabled", "Preto Esgotado"),
    }


@pytest.mark.parametrize(
    ("campo", "nomes", "aviso"),
    [
        ("vidros_esgotados", ["verde"], "verde"),  # tem que ser igual ao da lista
        ("aluminios_esgotados", ["Bronze"], "Bronze"),
        ("aluminios_esgotados", ["Branco", "Preto"], "pelo menos uma"),
    ],
)
def test_cor_esgotada_errada_nao_passa(tmp_path, campo, nomes, aviso):
    with pytest.raises(FaltaDado, match=aviso):
        gerar.gerar(tmp_path / "publico", replace(COMPLETO, **{campo: nomes}))


def test_sem_endereco_o_site_so_diz_a_cidade(tmp_path):
    """É como a empresa quer: a localização fica só no Google."""
    sem_endereco = replace(COMPLETO, endereco="", cep="")
    for nome, previa in {"publico": False, "previa": True}.items():
        html = ler(gerar.gerar(tmp_path / nome, sem_endereco, previa=previa))
        assert "<dt>Cidade</dt><dd>Cuiabá - MT</dd>" in html
        assert "Endereço" not in html and "google.com/maps" not in html
        assert "<mark title" not in html  # não falta nada: nem na prévia aparece um exemplo
    empresa = dados_para_o_google(ler(tmp_path / "publico"))
    assert "hasMap" not in empresa
    assert empresa["address"].keys() == {
        "@type",
        "addressLocality",
        "addressRegion",
        "addressCountry",
    }


def test_o_que_esta_vazio_nao_aparece(tmp_path):
    so_o_minimo = Dados(whatsapp="65999990000", cidade="Cuiabá - MT")
    html = ler(gerar.gerar(tmp_path / "publico", so_o_minimo))
    contatos = ["Telefone", "Horário", "Instagram", "Endereço", "Atendemos"]
    partes = ["Serviços feitos", "Veja como fica", "É a marca com que", "<img"]
    for texto in contatos + partes:
        assert texto not in html
    for parte in ("#servicos", "#cores"):  # nem no menu
        assert parte not in html


@pytest.mark.parametrize("campo", ["whatsapp", "cidade"])
def test_nao_monta_para_a_internet_sem_o_essencial(tmp_path, campo):
    with pytest.raises(FaltaDado, match="WhatsApp" if campo == "whatsapp" else "cidade"):
        gerar.gerar(tmp_path / "publico", replace(COMPLETO, **{campo: ""}))
    assert not (tmp_path / "publico").exists()


def test_whatsapp_sem_ddd_nao_passa(tmp_path):
    with pytest.raises(FaltaDado, match="DDD"):
        gerar.gerar(tmp_path / "publico", replace(COMPLETO, whatsapp="99999-0000"))


def test_previa_marca_os_exemplos_e_fica_fora_do_google(tmp_path):
    html = ler(gerar.gerar(tmp_path / "previa", Dados(cidade="Cuiabá - MT"), previa=True))
    assert "Prévia do site" in html and 'content="noindex, nofollow"' in html
    assert re.search(r"<mark[^>]*>\(65\) 90000-0000</mark>", html)
    assert "<mark title" not in html[html.index("rodape") :]  # a cidade é de verdade
    # Sem número, o WhatsApp pergunta para quem mandar: ninguém recebe mensagem de teste.
    assert 'data-numero=""' in html and "wa.me/55" not in html


def test_site_de_verdade_nao_tem_sobra_da_previa(site):
    for pagina in ("index.html", "404.html"):
        html = ler(site, pagina)
        assert "<mark" not in html and "Prévia" not in html and "xemplo: falta" not in html
    assert "noindex" not in ler(site)


def dados_para_o_google(html: str) -> dict:
    return json.loads(
        re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1]
    )


def test_dados_para_o_google(site):
    empresa = dados_para_o_google(ler(site))
    assert empresa["name"] == "Goiano Vidros"
    assert empresa["telephone"] == "+556533334444"
    assert empresa["address"] == {
        "@type": "PostalAddress",
        "streetAddress": "Rua 10, 200",
        "addressLocality": "Cuiabá",
        "addressRegion": "MT",
        "postalCode": "78000-000",
        "addressCountry": "BR",
    }


def test_codigo_do_google_vai_no_comeco_da_pagina(tmp_path, site):
    """É o que o Search Console procura, na página inicial, para saber que o site é da empresa."""
    com_codigo = replace(COMPLETO, codigo_do_google="abc-DEF_123")
    pasta = gerar.gerar(tmp_path / "com_codigo", com_codigo)
    comeco, _ = ler(pasta).split("</head>")
    assert '<meta name="google-site-verification" content="abc-DEF_123">' in comeco
    assert "google-site-verification" not in ler(site)  # sem código, nada
    previa = gerar.gerar(tmp_path / "previa", com_codigo, previa=True)
    assert "google-site-verification" not in ler(previa)


def test_todo_arquivo_que_as_paginas_pedem_existe(site):
    for pagina in ("index.html", "404.html"):
        html = ler(site, pagina)
        pedidos = re.findall(r'(?:href|src)="(?!https?:|tel:|#)([^"]+)"', html)
        assert pedidos
        for caminho in pedidos:
            assert (site / caminho.lstrip("/")).exists(), f"{pagina} pede {caminho}"
            # A página de erro aparece em qualquer endereço: só serve o caminho desde a raiz.
            assert pagina == "index.html" or caminho.startswith("/")
        for arquivo in re.findall(re.escape(COMPLETO.site) + r"/([\w.-]+)", html):
            assert (site / arquivo).exists()
    for caminho in re.findall(r"url\(([^)]+)\)", ler(site, "estilo.css")):
        assert (site / caminho).exists()


def test_paginas_obedecem_as_travas_de_seguranca(site):
    """O _headers só libera arquivos do próprio site: nada de estilo ou programa no meio."""
    for pagina in ("index.html", "404.html"):
        html = ler(site, pagina)
        assert "<style" not in html and not re.search(r'\s(style|on\w+)="', html)
        for atributos in re.findall(r"<script([^>]*)>", html):
            assert "src=" in atributos or "application/ld+json" in atributos
    travas = ler(site, "_headers")
    assert "default-src 'none'" in travas and "unsafe" not in travas


def test_dado_da_empresa_nunca_vira_codigo(tmp_path):
    maldoso = replace(COMPLETO, endereco='</script><b title="x">Rua</b>')
    html = ler(gerar.gerar(tmp_path / "publico", maldoso))
    assert "<b title" not in html
    assert html.count("</script>") == 2  # o dos dados para o Google e o do formulário


def test_cada_produto_tem_o_seu_desenho():
    assert desenhos.PRODUTOS.keys() == CATALOGO.keys()
    assert len({desenhos.desenho_do_produto(chave) for chave in CATALOGO}) == len(CATALOGO)
    assert desenhos.vidro_temperado_quebrado() == desenhos.vidro_temperado_quebrado()


def test_dados_de_verdade_montam_o_site(tmp_path):
    html = ler(gerar.gerar(tmp_path / "publico"))  # com o empresa.toml e as fotos do projeto
    assert "Veja como fica" in html

    errado = tmp_path / "empresa.toml"
    errado.write_text('zap = "(65) 99999-0000"', encoding="utf-8")
    with pytest.raises(FaltaDado, match="zap"):
        ler_dados(errado)


def foto_de_celular(caminho: Path) -> Path:
    """Tirada com o celular em pé: a imagem está deitada, com o lugar gravado dentro."""
    dados = Image.Exif()
    dados[0x0112] = 6
    dados.get_ifd(0x8825)[1] = "S"  # GPS
    Image.new("RGB", (3000, 2000), "teal").save(caminho, exif=dados)
    return caminho


def test_foto_vai_em_pe_menor_e_sem_o_lugar_onde_foi_tirada(tmp_path):
    original = foto_de_celular(tmp_path / "IMG_1.jpg")
    assert b"Exif" in original.read_bytes()
    prontas = fotos.preparar(original, "box-preto", pasta=tmp_path / "fotos")
    assert [pronta.name for pronta in prontas] == ["box-preto.webp", "box-preto-p.webp"]
    for pronta, altura in zip(prontas, (1600, 880), strict=True):
        with Image.open(pronta) as foto:
            assert foto.height == altura and foto.width < foto.height
            assert not foto.getexif()
        assert b"Exif" not in pronta.read_bytes()


def test_foto_leva_o_recorte_e_a_marca_da_empresa(tmp_path):
    original = tmp_path / "foto.png"
    imagem = Image.new("RGB", (1000, 800), "red")
    imagem.paste("teal", (200, 100, 800, 600))
    imagem.save(original)
    grande, _ = fotos.preparar(original, "x", (200, 100, 800, 600), pasta=tmp_path / "fotos")
    with Image.open(grande) as foto:
        assert foto.size == (600, 500)
        vermelho, _, _ = foto.crop((0, 0, 600, 150)).getextrema()
        assert vermelho[1] < 40  # o que estava em volta ficou de fora
        claro = foto.convert("L").crop((150, 200, 450, 300)).getextrema()
        assert claro[1] - claro[0] > 60  # o nome, bem no meio


def test_fotos_entram_no_site(tmp_path, pasta_das_fotos):
    for nome in ("box", "frente"):
        fotos.preparar(foto_de_celular(tmp_path / "a.jpg"), nome, pasta=pasta_das_fotos)
    box = {"arquivo": "box.webp", "legenda": "Box preto"}
    com_fotos = replace(
        COMPLETO,
        capa=box,
        loja={"arquivo": "frente.webp", "legenda": "A loja"},
        fotos=[{**box, "produto": "Box frontal de correr"}],
    )
    site = gerar.gerar(tmp_path / "publico", com_fotos)
    html = ler(site)
    assert "Serviços feitos" in html and 'href="#servicos"' in html
    imagens = re.findall(r'<img[^>]*src="([^"]+)" width="(\d+)" height="(\d+)" alt="([^"]*)"', html)
    assert ("fotos/box-p.webp", "587", "880", "Box preto") in imagens  # a da fila
    assert ("fotos/box.webp", "1067", "1600", "Box preto") in imagens  # a do álbum
    assert ("fotos/frente.webp", "1067", "1600", "A loja") in imagens
    for arquivo, *_ in imagens:
        assert (site / arquivo).exists()
    pedido = re.search(r'data-produto="([^"]+)" data-recado="([^"]+)"', html)
    assert pedido[1] == "Box frontal de correr" and "Box preto" in pedido[2]


def test_foto_errada_nao_entra_no_site(tmp_path, pasta_das_fotos):
    foto = {"arquivo": "box.webp", "legenda": "Box preto", "produto": "Box frontal de correr"}
    com_foto = replace(COMPLETO, fotos=[foto])
    with pytest.raises(FaltaDado, match="Não achei a foto box.webp"):
        gerar.gerar(tmp_path / "publico", com_foto)

    dados = Image.Exif()
    dados[0x010F] = "Celular"
    Image.new("RGB", (40, 30)).save(pasta_das_fotos / "box.webp", exif=dados)
    with pytest.raises(FaltaDado, match="lugar"):
        gerar.gerar(tmp_path / "publico", com_foto)

    Image.new("RGB", (40, 30)).save(pasta_das_fotos / "box.webp")
    with pytest.raises(FaltaDado, match="Não achei a foto box-p.webp"):
        gerar.gerar(tmp_path / "publico", com_foto)

    outro = replace(COMPLETO, fotos=[{**foto, "produto": "Telhado"}])
    with pytest.raises(FaltaDado, match="produto que não existe"):
        gerar.gerar(tmp_path / "publico", outro)
