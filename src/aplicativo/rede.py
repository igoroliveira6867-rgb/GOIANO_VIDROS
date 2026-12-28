"""O que a atualização e a página do cliente têm em comum quando a internet falha."""

from __future__ import annotations

import ssl

CONEXAO_SEGURA_FALHOU = (
    "A conexão segura com a internet falhou. Confira se a data e a hora deste aparelho estão "
    "certas. Se estiverem, pode ser o antivírus."
)


def certificado_recusado(erro: Exception) -> bool:
    """A internet funciona, mas o aparelho não confia no certificado do outro lado."""
    return isinstance(getattr(erro, "reason", erro), ssl.SSLCertVerificationError)
