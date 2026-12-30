"""Monta o site da Goiano Vidros: páginas prontas, que não precisam de programa no servidor.

Rodar na pasta do projeto:

    python -m site_clientes.gerar            # publico/: o que vai para a internet
    python -m site_clientes.gerar --previa   # previa/: para ver antes, com exemplos no que falta

Os dados da empresa ficam em ``empresa.toml`` e os produtos vêm do catálogo do motor.
"""

from __future__ import annotations

import shutil
import sys
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup
from PIL import Image

from motor import CATALOGO, categorias, link_whatsapp, modelos_da_categoria, numero_whatsapp
from site_clientes import desenhos

PASTA = Path(__file__).resolve().parent
PUBLICO = PASTA / "publico"
PREVIA = PASTA / "previa"

OUTRO_PRODUTO = "Outro projeto"
BUSCA_NO_MAPA = "https://www.google.com/maps/search/?api=1&query="


@dataclass(frozen=True)
class Dados:
    """O que muda de uma empresa para outra (``empresa.toml``)."""

    whatsapp: str = ""
    cidade: str = ""
    telefone: str = ""
    endereco: str = ""
    cep: str = ""
    mapa: str = ""
    atende: str = ""
    horario: list[str] = field(default_factory=list)
    instagram: str = ""
    marca_do_vidro: str = ""
    codigo_do_google: str = ""
    capa: dict[str, str] = field(default_factory=dict)
    loja: dict[str, str] = field(default_factory=dict)
    cores_do_vidro: dict[str, str] = field(default_factory=dict)
    cores_do_aluminio: dict[str, str] = field(default_factory=dict)
    vidros_esgotados: list[str] = field(default_factory=list)
    aluminios_esgotados: list[str] = field(default_factory=list)
    fotos: list[dict[str, str]] = field(default_factory=list)
    nome: str = "Goiano Vidros"
    site: str = "https://www.goianovidros.com.br"


# O que a prévia mostra (marcado como exemplo) enquanto a empresa não manda os dados.
EXEMPLO = Dados(
    whatsapp="(65) 90000-0000",
    cidade="Sua cidade - MT",
    horario=["Segunda a sexta: 8h às 18h"],
    instagram="@seuinstagram",
)


class FaltaDado(ValueError):
    """Alguma coisa em ``empresa.toml`` impede de montar o site."""


def ler_dados(caminho: Path = PASTA / "empresa.toml") -> Dados:
    lidos = tomllib.loads(caminho.read_text(encoding="utf-8"))
    estranhos = lidos.keys() - {campo.name for campo in fields(Dados)}
    if estranhos:
        raise FaltaDado(f"empresa.toml tem nomes que o site não conhece: {', '.join(estranhos)}.")
    return Dados(**lidos)


def conferir(dados: Dados) -> None:
    """Para tudo se o site fosse para a internet sem dizer com quem falar ou onde fica."""
    if len(numero_whatsapp(dados.whatsapp)) not in (12, 13):  # 55 + DDD + número
        raise FaltaDado("Falta o WhatsApp com DDD em site_clientes/empresa.toml.")
    if not dados.cidade:
        raise FaltaDado("Falta a cidade em site_clientes/empresa.toml.")


def _com_versoes(foto: dict[str, str]) -> dict:
    """A foto com as suas duas versões em ``static/fotos``, conferidas e com o tamanho delas."""
    nome, ponto, tipo = foto["arquivo"].rpartition(".")
    completa: dict = dict(foto)
    for versao, final in {"grande": "", "pequena": "-p"}.items():
        arquivo = f"{nome}{final}{ponto}{tipo}"
        caminho = PASTA / "static" / "fotos" / arquivo
        if not caminho.is_file():
            raise FaltaDado(f"Não achei a foto {arquivo} em static/fotos.")
        with Image.open(caminho) as imagem:
            if imagem.getexif() or imagem.info.keys() & {"exif", "xmp"}:
                raise FaltaDado(
                    f"A foto {arquivo} ainda tem dados escondidos do celular, como o lugar onde"
                    " foi tirada. Passe pelo site_clientes/fotos.py antes de usar (docs/site.md)."
                )
            completa[versao] = {
                "arquivo": arquivo,
                "largura": imagem.width,
                "altura": imagem.height,
            }
    return completa


def _fotos_dos_servicos(dados: Dados) -> list[dict]:
    opcoes = {modelo.nome for modelo in CATALOGO.values()} | {OUTRO_PRODUTO}
    for foto in dados.fotos:
        if foto["produto"] not in opcoes:
            raise FaltaDado(f"A foto {foto['arquivo']} pede um produto que não existe no site.")
    return [_com_versoes(foto) for foto in dados.fotos]


def _cores(cores: dict[str, str], esgotadas: list[str], preferida: str) -> list[dict]:
    """As cores na ordem do arquivo. Vem marcada a preferida ou, se acabou, a primeira que tem."""
    if estranhas := [nome for nome in esgotadas if nome not in cores]:
        raise FaltaDado(f"{estranhas[0]} está como esgotado, mas não é uma das cores da lista.")
    livres = [nome for nome in cores if nome not in esgotadas]
    if cores and not livres:
        raise FaltaDado(
            f"Todas as cores estão esgotadas ({', '.join(cores)}): deixe pelo menos uma."
        )
    marcada = preferida if preferida in livres else next(iter(livres), "")
    return [
        {"nome": nome, "tom": tom, "esgotada": nome not in livres, "marcada": nome == marcada}
        for nome, tom in cores.items()
    ]


def _para_o_google(dados: Dados) -> dict:
    """Os dados da empresa no formato que os buscadores leem (schema.org)."""
    cidade, _, estado = dados.cidade.partition(" - ")
    endereco = {
        "@type": "PostalAddress",
        "streetAddress": dados.endereco,
        "addressLocality": cidade,
        "addressRegion": estado,
        "postalCode": dados.cep,
        "addressCountry": "BR",
    }
    empresa = {
        "@context": "https://schema.org",
        "@type": "HomeAndConstructionBusiness",
        "name": dados.nome,
        "url": f"{dados.site}/",
        "image": f"{dados.site}/previa.jpg",
        "telephone": f"+{numero_whatsapp(dados.telefone or dados.whatsapp)}",
        "address": {chave: valor for chave, valor in endereco.items() if valor},
        "hasMap": dados.mapa,
        "areaServed": dados.atende,
        "sameAs": _link_do_instagram(dados),
    }
    return {chave: valor for chave, valor in empresa.items() if valor}


def _link_do_instagram(dados: Dados) -> str:
    usuario = dados.instagram.strip().lstrip("@")
    return f"https://www.instagram.com/{usuario}/" if usuario else ""


def _contexto(dados: Dados, previa: bool) -> dict:
    exemplos: dict = {}
    if previa:
        exemplos = {
            campo.name: getattr(EXEMPLO, campo.name)
            for campo in fields(Dados)
            if getattr(EXEMPLO, campo.name) and not getattr(dados, campo.name)
        }
    # Na prévia sem número, o WhatsApp pergunta para quem mandar: dá para testar com qualquer um.
    numero = numero_whatsapp(dados.whatsapp)
    telefone = numero_whatsapp(dados.telefone)
    completos = replace(dados, **exemplos)
    lugar = f"{dados.endereco}, {completos.cidade}"

    def mostrar(texto: str, campo: str) -> str:
        """O texto como está ou, na prévia, marcado como exemplo."""
        if campo not in exemplos:
            return texto
        return Markup('<mark title="Exemplo: falta o dado de verdade">{}</mark>').format(texto)

    return {
        "dados": completos,
        "mostrar": mostrar,
        "previa": previa,
        "tem_exemplo": bool(exemplos),
        "numero": numero,
        "whatsapp": link_whatsapp(numero, "Olá! Vim pelo site."),
        "telefone_link": f"tel:+{telefone}" if telefone else "",
        "mapa": dados.mapa or (dados.endereco and f"{BUSCA_NO_MAPA}{quote(lugar)}"),
        "instagram": _link_do_instagram(completos),
        "para_o_google": None if previa else _para_o_google(dados),
        "capa": dados.capa and _com_versoes(dados.capa),
        "loja": dados.loja and _com_versoes(dados.loja),
        "fotos": _fotos_dos_servicos(dados),
        "vidros": _cores(dados.cores_do_vidro, dados.vidros_esgotados, "Fumê"),
        "aluminios": _cores(dados.cores_do_aluminio, dados.aluminios_esgotados, "Preto"),
        "grupos": [(categoria, modelos_da_categoria(categoria)) for categoria in categorias()],
        "outro_produto": OUTRO_PRODUTO,
        "desenho": lambda chave: Markup(desenhos.desenho_do_produto(chave)),
        "vidro_comum": Markup(desenhos.vidro_comum_quebrado()),
        "vidro_temperado": Markup(desenhos.vidro_temperado_quebrado()),
    }


def gerar(destino: Path, dados: Dados | None = None, previa: bool = False) -> Path:
    """Monta o site inteiro em ``destino``, que começa do zero. Devolve a própria pasta."""
    dados = dados or ler_dados()
    if not previa:
        conferir(dados)

    ambiente = Environment(
        loader=FileSystemLoader(PASTA / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    contexto = _contexto(dados, previa)
    # A página de erro aparece em qualquer endereço: precisa dos caminhos desde a raiz.
    paginas = {"index.html": "", "404.html": "/"}
    prontas = {
        nome: ambiente.get_template(nome).render(contexto, raiz=raiz)
        for nome, raiz in paginas.items()
    }

    shutil.rmtree(destino, ignore_errors=True)
    shutil.copytree(PASTA / "static", destino)
    for nome, pagina in prontas.items():
        (destino / nome).write_text(pagina, encoding="utf-8")
    (destino / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {dados.site}/sitemap.xml\n", encoding="utf-8"
    )
    (destino / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{dados.site}/</loc></url>\n</urlset>\n",
        encoding="utf-8",
    )
    return destino


def main(argumentos: list[str]) -> int:
    previa = argumentos == ["--previa"]
    if argumentos and not previa:
        print(__doc__)
        return 2
    try:
        destino = gerar(PREVIA if previa else PUBLICO, previa=previa)
    except FaltaDado as erro:
        print(f"O site não foi montado. {erro}", file=sys.stderr)
        return 1
    print(f"Pronto: {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
