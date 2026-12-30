"""A página da empresa na internet (``pagina_acompanhamento/src``) de mentira, na memória.

Ela tem que responder igual à de verdade: ``tests/test_pagina_falsa.py`` confere.
"""

import json
from copy import deepcopy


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
