"""Dados da empresa (aparecem nos orçamentos e no site) e links de WhatsApp."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any
from urllib.parse import quote


@dataclass
class Empresa:
    nome: str = "Goiano Vidros"
    telefone: str = ""  # ex.: "(62) 99999-0000"
    whatsapp: str = ""  # se vazio, usa o telefone
    endereco: str = ""
    cidade: str = ""
    instagram: str = ""  # ex.: "@goianovidros"

    @property
    def numero_whatsapp(self) -> str:
        return numero_whatsapp(self.whatsapp or self.telefone)

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Empresa:
        conhecidos = {campo.name for campo in fields(cls)}
        return cls(**{chave: str(valor) for chave, valor in dados.items() if chave in conhecidos})


def so_digitos(texto: str) -> str:
    return "".join(caractere for caractere in texto if caractere.isdigit())


def numero_whatsapp(telefone: str) -> str:
    """Converte ``"(62) 99999-0000"`` em ``"5562999990000"`` (formato do wa.me)."""
    digitos = so_digitos(telefone).lstrip("0")
    if len(digitos) in (10, 11):  # DDD + número, sem o código do Brasil
        digitos = "55" + digitos
    return digitos


def link_whatsapp(telefone: str = "", texto: str = "") -> str:
    """Link que abre o WhatsApp com a mensagem pronta.

    Sem telefone, o WhatsApp pergunta para qual contato enviar.
    """
    numero = numero_whatsapp(telefone)
    link = f"https://wa.me/{numero}"
    if texto:
        link += "?text=" + quote(texto, safe="")
    return link
