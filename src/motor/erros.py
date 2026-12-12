"""Erros do motor, sempre com mensagens prontas para mostrar ao usuário."""


class ErroDeCalculo(ValueError):
    """Algo impede o cálculo: medida inválida, preço não cadastrado etc."""
