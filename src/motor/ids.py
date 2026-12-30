"""O que identifica cada registro salvo (orçamento, item, projeto, serviço).

Vários aparelhos da empresa criam registros sem falar um com o outro: o id diz que um
orçamento daqui é o mesmo que está no outro aparelho, mesmo que o número ou o nome mude.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any


def novo_id() -> str:
    return uuid.uuid4().hex[:12]


def id_do_conteudo(*conteudo: Any) -> str:
    """O id do que foi salvo antes de existir id: sempre o mesmo para o mesmo conteúdo."""
    texto = json.dumps(conteudo, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode()).hexdigest()[:12]
