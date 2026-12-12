"""Site da Goiano Vidros para os clientes (FastAPI).

Rodar no computador (na pasta do projeto):

    uvicorn site_clientes.main:app --reload

Os dados da empresa vêm de variáveis de ambiente (veja ``empresa_do_ambiente``),
para não precisar mexer no código ao publicar o site.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from motor import Empresa, categorias, link_whatsapp, modelos_da_categoria, numero_whatsapp

PASTA = Path(__file__).resolve().parent

OUTRO_PRODUTO = "Outro / não sei"

VANTAGENS = [
    ("Mais resistente", "O vidro temperado é de 4 a 5 vezes mais resistente que o vidro comum."),
    (
        "Mais seguro",
        "Se quebrar, vira pedacinhos sem pontas cortantes, diminuindo o risco de acidentes.",
    ),
    ("Sob medida", "Cada peça é feita na medida exata do seu vão, sem improviso."),
    (
        "Acabamento caprichado",
        "Alumínio branco, preto, fosco ou bronze, combinando com o seu ambiente.",
    ),
]

PASSOS = [
    ("Pedido", "Você pede o orçamento pelo site ou pelo WhatsApp."),
    ("Medição", "Vamos até o local conferir as medidas e tirar as dúvidas."),
    ("Fabricação", "O vidro é temperado sob medida, com os furos das ferragens."),
    ("Instalação", "Nossa equipe instala tudo com acabamento e limpeza."),
]


def empresa_do_ambiente() -> Empresa:
    """Dados da empresa a partir das variáveis GOIANO_* do servidor."""
    return Empresa(
        nome=os.getenv("GOIANO_NOME", "Goiano Vidros"),
        telefone=os.getenv("GOIANO_TELEFONE", ""),
        whatsapp=os.getenv("GOIANO_WHATSAPP", ""),
        endereco=os.getenv("GOIANO_ENDERECO", ""),
        cidade=os.getenv("GOIANO_CIDADE", ""),
        instagram=os.getenv("GOIANO_INSTAGRAM", ""),
    )


def mensagem_de_orcamento(
    nome: str, telefone: str, local: str, produto: str, medidas: str, mensagem: str
) -> str:
    """Mensagem que o cliente manda para a empresa pelo WhatsApp."""
    linhas = [
        "Olá! Vim pelo site e gostaria de um orçamento.",
        "",
        f"*Nome:* {nome}",
        f"*Telefone:* {telefone}",
    ]
    if local:
        linhas.append(f"*Bairro/cidade:* {local}")
    linhas.append(f"*Produto:* {produto}")
    if medidas:
        linhas.append(f"*Medidas aproximadas:* {medidas}")
    if mensagem:
        linhas.append(f"*Mensagem:* {mensagem}")
    return "\n".join(linhas)


def criar_app(empresa: Empresa | None = None) -> FastAPI:
    empresa = empresa or empresa_do_ambiente()
    app = FastAPI(title=f"Site {empresa.nome}", docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=PASTA / "static"), name="static")
    templates = Jinja2Templates(directory=PASTA / "templates")

    servicos = [
        {"categoria": categoria, "modelos": modelos_da_categoria(categoria)}
        for categoria in categorias()
    ]
    produtos = [m.nome for grupo in servicos for m in grupo["modelos"]] + [OUTRO_PRODUTO]
    instagram = empresa.instagram.strip().lstrip("@")

    def pagina(
        request: Request, erros: dict | None = None, valores: dict | None = None, status: int = 200
    ):
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "empresa": empresa,
                "whatsapp": link_whatsapp(empresa.numero_whatsapp, "Olá! Vim pelo site.")
                if empresa.numero_whatsapp
                else "",
                "instagram": f"https://instagram.com/{instagram}" if instagram else "",
                "telefone_link": f"tel:+{numero_whatsapp(empresa.telefone)}"
                if empresa.telefone
                else "",
                "servicos": servicos,
                "produtos": produtos,
                "vantagens": VANTAGENS,
                "passos": PASSOS,
                "erros": erros or {},
                "valores": valores or {},
                "ano": date.today().year,
            },
            status_code=status,
        )

    @app.get("/", response_class=HTMLResponse)
    def inicio(request: Request):
        return pagina(request)

    @app.post("/orcamento")
    def pedir_orcamento(
        request: Request,
        nome: Annotated[str, Form(max_length=100)] = "",
        telefone: Annotated[str, Form(max_length=30)] = "",
        local: Annotated[str, Form(max_length=100)] = "",
        produto: Annotated[str, Form(max_length=100)] = "",
        medidas: Annotated[str, Form(max_length=200)] = "",
        mensagem: Annotated[str, Form(max_length=1000)] = "",
    ):
        valores = {
            "nome": nome.strip(),
            "telefone": telefone.strip(),
            "local": local.strip(),
            "produto": produto.strip(),
            "medidas": medidas.strip(),
            "mensagem": mensagem.strip(),
        }
        erros = {}
        if len(valores["nome"]) < 2:
            erros["nome"] = "Conte pra gente o seu nome."
        if sum(c.isdigit() for c in valores["telefone"]) < 10:
            erros["telefone"] = "Informe o telefone com DDD."
        if valores["produto"] not in produtos:
            erros["produto"] = "Escolha o que você precisa."
        if erros:
            return pagina(request, erros, valores, status=422)

        texto = mensagem_de_orcamento(**valores)
        return RedirectResponse(link_whatsapp(empresa.numero_whatsapp, texto), status_code=303)

    @app.get("/saude")
    def saude():
        return {"ok": True}

    return app


app = criar_app()
