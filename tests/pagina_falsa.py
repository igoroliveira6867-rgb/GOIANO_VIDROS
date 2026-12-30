"""A página da empresa na internet (``pagina_acompanhamento/src``) de mentira, na memória.

Ela tem que responder igual à de verdade: ``tests/test_pagina_falsa.py`` confere.
"""

import json
from copy import deepcopy

from aplicativo.acompanhamento import QUEM_E_A_PAGINA, SEM_RESPOSTA, ErroDaPagina, _traduzir

ENDERECO = "https://goiano-vidros.exemplo.workers.dev"


class ErroDoServidor(Exception):
    """A página recusou o pedido: o código da resposta."""


class DadosDaEmpresa:
    """O que ``POST /api/dados`` faz: a cópia da empresa e a regra de quem pode mudar."""

    def __init__(self, letras_por_resposta: int = 1_000_000) -> None:
        self.letras_por_resposta = letras_por_resposta
        self.copias = 0  # quantas vezes a cópia começou de novo
        self.apagar()

    def apagar(self) -> None:
        self.versao = 0
        self.formato = 0
        self.registros: dict[tuple[str, str], tuple[int, dict | None]] = {}
        self.envios: dict[str, int] = {}  # os que já foram aceitos, e a versão que cada um fez
        self._outra_origem()

    def _outra_origem(self) -> None:
        self.copias += 1
        self.origem = f"copia-{self.copias}"

    def fotografar(self) -> dict:
        guardado = ("versao", "formato", "registros", "envios", "origem")
        return deepcopy({campo: getattr(self, campo) for campo in guardado})

    def voltar(self, foto: dict) -> None:
        """A cópia é trocada pela de um dia antes (o Cloudflare sabe fazer isso)."""
        vars(self).update(deepcopy(foto))

    def atender(self, pedido: dict) -> dict:
        pedido = json.loads(json.dumps(pedido))  # pela internet só passa o que cabe em JSON
        if pedido["formato"] < self.formato:
            raise ErroDoServidor(409)
        if pedido["envio"] in self.envios:  # a resposta tinha se perdido
            return self._resposta(True, self.envios[pedido["envio"]], [], False)
        mesma, desde = pedido["origem"] == self.origem, pedido["desde"]
        if mesma and desde > self.versao:  # a cópia voltou no tempo: para todos, é outra
            self._outra_origem()
            mesma = False
        if desde == self.versao if mesma else not (pedido["origem"] or self.versao):
            if pedido["mudancas"]:
                self.versao += 1
                self.envios[pedido["envio"]] = self.versao
                self.formato = pedido["formato"]
                for m in pedido["mudancas"]:
                    self.registros[m["tipo"], m["id"]] = (self.versao, m["dados"])
            return self._resposta(True, self.versao, [], False)

        desde = desde if mesma else 0
        em_ordem = sorted(self.registros.items(), key=lambda registro: registro[1][0])
        registros, letras, ate = [], 0, desde
        for (tipo, chave), (versao, dados) in em_ordem:
            if versao <= desde:
                continue
            if versao != ate and letras > self.letras_por_resposta:
                return self._resposta(False, ate, registros, True)
            registros.append({"tipo": tipo, "id": chave, "dados": dados})
            letras += len(json.dumps(dados))
            ate = versao
        return self._resposta(False, self.versao, registros, False)

    def _resposta(self, aceito: bool, versao: int, registros: list[dict], mais: bool) -> dict:
        return json.loads(
            json.dumps(
                {
                    "aceito": aceito,
                    "origem": self.origem,
                    "versao": versao,
                    "registros": registros,
                    "mais": mais,
                }
            )
        )


class PaginaFalsa:
    """A página toda, no lugar de ``aplicativo.acompanhamento.pedir``."""

    def __init__(self) -> None:
        self.chave = ""
        self.fichas: dict[str, dict] = {}
        self.dados = DadosDaEmpresa()
        self.guarda_dados = True  # a que foi publicada antes da versão 0.8 não guarda
        self.convites: dict[str, str] = {}  # código curto → chave
        self.pedidos: list[str] = []
        self.quedas = 0  # quantos pedidos ainda vão ficar sem resposta...
        self.chegam = False  # ...e se eles chegam à página mesmo assim

    def pedir(
        self, metodo: str, url: str, chave: str = "", corpo: dict | None = None, tempo: float = 0
    ) -> dict:
        caminho = url.removeprefix(ENDERECO)
        self.pedidos.append(f"{metodo} {caminho.partition('?')[0]}")
        try:
            if self.quedas:
                self.quedas -= 1
                if self.chegam:
                    self._atender(metodo, caminho, chave, json.loads(json.dumps(corpo)))
                raise ErroDaPagina(SEM_RESPOSTA, temporario=True)
            return self._atender(metodo, caminho, chave, json.loads(json.dumps(corpo)))
        except ErroDoServidor as erro:
            raise _traduzir(erro.args[0]) from erro

    def _atender(self, metodo: str, caminho: str, chave: str, corpo: dict | None) -> dict:
        caminho, _, copia = caminho.partition("?copia=")
        rota = f"{metodo} {caminho}"
        if rota == "GET /api":
            quem_sou = {"pagina": QUEM_E_A_PAGINA, "versao": 1, "ligada": bool(self.chave)}
            return {**quem_sou, "dados": 1} if self.guarda_dados else quem_sou
        if rota == "POST /api/entrar" and self.guarda_dados:
            if corpo["codigo"] not in self.convites:
                raise ErroDoServidor(403)
            return {"chave": self.convites.pop(corpo["codigo"])}
        if rota == "POST /api/ligar":
            self.chave = self.chave or chave
        if not chave or chave != self.chave:
            raise ErroDoServidor(401)
        if rota == "DELETE /api":
            self.chave, self.fichas, self.convites = "", {}, {}
            self.dados.apagar()
        elif rota == "POST /api/dados" and self.guarda_dados:
            return self._trocar_dados(corpo)
        elif rota == "POST /api/convite" and self.guarda_dados:
            codigo = f"{len(self.pedidos):08}"
            self.convites = {codigo: chave}
            return {"codigo": codigo, "segundos": 600}
        elif rota == "POST /api/chave" and self.guarda_dados:
            self.chave, self.convites = corpo["nova"], {}
        elif metodo == "PUT" and caminho.startswith("/api/a/"):
            if copia and copia != f"{self.dados.origem}:{self.dados.versao}":
                raise ErroDoServidor(412)
            self.fichas[caminho.removeprefix("/api/a/")] = corpo
        elif metodo == "DELETE" and caminho.startswith("/api/a/"):
            self.fichas.pop(caminho.removeprefix("/api/a/"), None)
        elif rota != "POST /api/ligar":
            raise ErroDoServidor(404)
        return {"ok": True}

    def _trocar_dados(self, pedido: dict) -> dict:
        """Pela internet, os dados de cada registro são um texto que a página não abre."""
        mudancas = [
            {**mudanca, "dados": None if texto is None else json.loads(texto)}
            for mudanca in pedido["mudancas"]
            for texto in [mudanca["dados"]]
        ]
        resposta = self.dados.atender({**pedido, "mudancas": mudancas})
        registros = [
            {**registro, "dados": None if dados is None else json.dumps(dados)}
            for registro in resposta["registros"]
            for dados in [registro["dados"]]
        ]
        return {**resposta, "registros": registros}

    @property
    def situacoes(self) -> list[str]:
        """O que cada cliente com link está vendo."""
        return [ficha["situacao"]["nome"] for ficha in self.fichas.values()]
