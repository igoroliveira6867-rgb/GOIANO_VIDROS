"""A conexão segura (https) que a atualização e a página do cliente usam."""

from __future__ import annotations

import ssl
from functools import cache

import certifi

CONEXAO_SEGURA_FALHOU = (
    "A conexão segura com a internet falhou. Confira se a data e a hora deste aparelho estão "
    "certas. Se estiverem, pode ser o antivírus ou a rede Wi-Fi."
)


@cache
def contexto_seguro() -> ssl.SSLContext:
    """Quais certificados valem: os deste aparelho e os da Mozilla, que vêm no aplicativo.

    Só os do aparelho não bastam: o Windows baixa muitos deles apenas quando um programa dele
    precisa, e o Python não faz esse pedido. Só os da Mozilla também não: há antivírus que abrem
    o https e trocam o certificado do site por um deles, que fica na lista do Windows.

    Esse do antivírus pode ter um formato antigo, que o Python recusa desde o 3.13, então a
    conferência do formato sai. O que protege continua: quem emitiu, o nome do site e a validade.
    """
    contexto = ssl.create_default_context()
    contexto.load_verify_locations(cadata=certifi.contents())
    contexto.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return contexto


def certificado_recusado(erro: Exception) -> bool:
    """A internet funciona, mas o aparelho não confia no certificado do outro lado."""
    return isinstance(getattr(erro, "reason", erro), ssl.SSLCertVerificationError)
