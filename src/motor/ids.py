"""O que identifica cada registro salvo (orçamento, item, projeto, serviço).

Vários aparelhos da empresa criam registros sem falar um com o outro: o id diz que um
orçamento daqui é o mesmo que está no outro aparelho, mesmo que o número ou o nome mude.

``simplificar`` é para o que não tem id: saber que duas pessoas escreveram a mesma coisa.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from typing import Any


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def id_do_conteudo(*conteudo: Any) -> str:
    """O id do que foi salvo antes de existir id: sempre o mesmo para o mesmo conteúdo."""
    texto = json.dumps(conteudo, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode()).hexdigest()[:12]


def simplificar(texto: str, entre: str = " ") -> str:
    """Só as letras e os números, sem acento: "Rua Três, 5" → "rua tres 5"."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", entre, sem_acento.lower()).strip(entre)
