"""Prepara as fotos dos serviços para o site.

Rodar na pasta do projeto, uma foto de cada vez:

    python -m site_clientes.fotos "C:\\fotos\\IMG_123.jpg" box-preto
    python -m site_clientes.fotos foto.jpg piscina --recorte 40,300,1090,1230

A foto vai para ``static/fotos`` em dois tamanhos (``box-preto.webp`` e ``box-preto-p.webp``), com
a luz acertada, a marca d'água da empresa no meio e SEM os dados escondidos que o celular grava,
como o lugar onde foi tirada: numa foto de serviço, isso é o endereço do cliente. O recorte
(esquerda, topo, direita, base, em pontos da foto) é para deixar de fora gente, placa de carro e
bagunça de obra.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

PASTA = Path(__file__).resolve().parent
PASTA_FOTOS = PASTA / "static" / "fotos"
MARCA = PASTA / "marca-dagua.png"  # o nome da empresa, branco no preto
GRANDE, PEQUENA = 1600, 880  # maior lado de cada versão

Recorte = tuple[int, int, int, int]


def _acertar_luz(foto: Image.Image) -> Image.Image:
    """Tira a névoa e o cinza de foto de celular, sem trocar as cores."""
    niveis = ImageOps.autocontrast(foto, cutoff=(0.6, 0.4), preserve_tone=True)
    foto = Image.blend(foto, niveis, 0.75)
    foto = foto.filter(ImageFilter.UnsharpMask(radius=45, percent=20, threshold=0))
    return ImageEnhance.Color(foto).enhance(1.1)


def _por_marca(foto: Image.Image) -> Image.Image:
    """O nome da empresa no meio da foto, meio transparente. Num canto, seria só cortar fora."""
    with Image.open(MARCA) as arquivo:
        marca = arquivo.convert("L")
    largura = round(min(foto.width * 0.62, foto.height * 0.72))
    marca = marca.resize((largura, round(marca.height * largura / marca.width)), Image.LANCZOS)
    onde = Image.new("L", foto.size)
    onde.paste(marca, ((foto.width - marca.width) // 2, (foto.height - marca.height) // 2))
    # A sombra faz o branco aparecer também em cima de parede e piso claros.
    sombra = onde.filter(ImageFilter.GaussianBlur(largura / 80))
    for cor, mascara, forca in (("black", sombra, 0.45), ("white", onde, 0.45)):
        lisa = Image.new("RGB", foto.size, cor)
        foto = Image.composite(lisa, foto, mascara.point(lambda ponto, f=forca: round(ponto * f)))
    return foto


def _guardar(foto: Image.Image, maior_lado: int, destino: Path) -> Path:
    foto = foto.copy()
    foto.thumbnail((maior_lado, maior_lado), Image.LANCZOS)
    # Só os pontos da imagem passam para a foto nova; qualquer outro dado fica para trás.
    limpa = Image.new("RGB", foto.size)
    limpa.paste(foto)
    limpa.save(destino, "WEBP", quality=78, method=6)
    return destino


def preparar(
    original: Path, nome: str, recorte: Recorte | None = None, pasta: Path = PASTA_FOTOS
) -> list[Path]:
    """Cria a versão grande e a pequena de uma foto."""
    with Image.open(original) as aberta:
        # Primeiro desvira a foto: o lado de cima também é um dado escondido.
        foto = ImageOps.exif_transpose(aberta).convert("RGB")
    pasta.mkdir(parents=True, exist_ok=True)
    foto = _por_marca(_acertar_luz(foto.crop(recorte) if recorte else foto))
    return [
        _guardar(foto, GRANDE, pasta / f"{nome}.webp"),
        _guardar(foto, PEQUENA, pasta / f"{nome}-p.webp"),
    ]


def _ler_recorte(texto: str) -> Recorte:
    esquerda, topo, direita, base = (int(parte) for parte in texto.split(","))
    return esquerda, topo, direita, base


def main(argumentos: list[str]) -> int:
    leitor = argparse.ArgumentParser(
        prog="python -m site_clientes.fotos",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    leitor.add_argument("original", type=Path)
    leitor.add_argument("nome", help="nome no site, sem espaço nem acento")
    leitor.add_argument("--recorte", type=_ler_recorte, metavar="E,T,D,B")
    pedido = leitor.parse_args(argumentos)
    try:
        for pronta in preparar(pedido.original, pedido.nome, pedido.recorte):
            print(f"Pronta: {pronta} ({pronta.stat().st_size // 1024} KB)")
    except OSError as erro:
        print(f"Não consegui abrir {pedido.original}: {erro}", file=sys.stderr)
        return 1
    print("Agora coloque a foto em site_clientes/empresa.toml (docs/site.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
