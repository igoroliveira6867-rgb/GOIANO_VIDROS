"""Datas e horas em português, para a agenda: calendário do mês, feriados e nomes."""

from __future__ import annotations

import calendar
import re
from datetime import date, time, timedelta

from motor.erros import ErroDeCalculo

MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
# Na ordem de date.weekday(): segunda é 0.
DIAS_DA_SEMANA = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
DIAS_CURTOS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


# ---- calendário ---------------------------------------------------------------
def nome_do_mes(ano: int, mes: int) -> str:
    """``(2026, 12)`` → "Dezembro de 2026"."""
    return f"{MESES[mes - 1].capitalize()} de {ano}"


def semanas_do_mes(ano: int, mes: int) -> list[list[date]]:
    """As semanas do mês, de domingo a sábado, com os dias dos meses vizinhos nas pontas."""
    return calendar.Calendar(firstweekday=calendar.SUNDAY).monthdatescalendar(ano, mes)


def mudar_mes(ano: int, mes: int, passos: int) -> tuple[int, int]:
    """Anda ``passos`` meses: ``(2026, 12, 1)`` → ``(2027, 1)``."""
    total = ano * 12 + (mes - 1) + passos
    return total // 12, total % 12 + 1


def somar_meses(dia: date, meses: int) -> date:
    """O mesmo dia, tantos meses depois. Se aquele mês é mais curto, o último dia dele."""
    ano, mes = mudar_mes(dia.year, dia.month, meses)
    return date(ano, mes, min(dia.day, calendar.monthrange(ano, mes)[1]))


def _pascoa(ano: int) -> date:
    """Domingo de Páscoa (conta de Meeus para o calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return date(ano, mes, dia + 1)


def feriados(ano: int) -> dict[date, str]:
    """Feriados nacionais do ano, mais o Carnaval e o Corpus Christi (pontos facultativos)."""
    pascoa = _pascoa(ano)
    return {
        date(ano, 1, 1): "Ano Novo",
        pascoa - timedelta(days=47): "Carnaval (ponto facultativo)",
        pascoa - timedelta(days=2): "Sexta-feira Santa",
        date(ano, 4, 21): "Tiradentes",
        date(ano, 5, 1): "Dia do Trabalho",
        pascoa + timedelta(days=60): "Corpus Christi (ponto facultativo)",
        date(ano, 9, 7): "Independência",
        date(ano, 10, 12): "Nossa Senhora Aparecida",
        date(ano, 11, 2): "Finados",
        date(ano, 11, 15): "Proclamação da República",
        date(ano, 11, 20): "Consciência Negra",
        date(ano, 12, 25): "Natal",
    }


# ---- nomes --------------------------------------------------------------------
def data_por_extenso(dia: date) -> str:
    """ "segunda-feira, 28 de dezembro"."""
    return f"{DIAS_DA_SEMANA[dia.weekday()]}, {dia.day} de {MESES[dia.month - 1]}"


def data_curta(dia: date, hoje: date | None = None) -> str:
    """ "seg, 28/12" (com o ano, se não for o ano de ``hoje``)."""
    texto = f"{DIAS_CURTOS[dia.weekday()]}, {dia:%d/%m}"
    if hoje is not None and dia.year != hoje.year:
        texto += f"/{dia.year}"
    return texto


def dia_relativo(dia: date, hoje: date) -> str:
    """ "hoje", "amanhã" ou "ontem"; vazio para os outros dias."""
    return {0: "hoje", 1: "amanhã", -1: "ontem"}.get((dia - hoje).days, "")


def tempo_desde(dia: date, hoje: date) -> str:
    """Há quanto tempo foi: "6 meses", "1 ano", "mais de 2 anos". Vazio: ainda não faz um mês."""
    meses = (hoje.year - dia.year) * 12 + hoje.month - dia.month
    if somar_meses(dia, meses) > hoje:
        meses -= 1
    if meses < 12:
        return "" if meses < 1 else "1 mês" if meses == 1 else f"{meses} meses"
    anos, sobra = divmod(meses, 12)
    texto = "1 ano" if anos == 1 else f"{anos} anos"
    return f"mais de {texto}" if sobra else texto


# ---- horas --------------------------------------------------------------------
def formatar_hora(hora: time) -> str:
    return f"{hora:%H:%M}"


def ler_hora(texto: str) -> time | None:
    """Lê a hora do jeito que a pessoa escreve: "14:30", "14h30", "1430", "14h" ou "14".

    Vazio devolve ``None`` (serviço sem hora marcada).
    """
    limpo = re.sub(r"\s+", "", texto.lower())
    if not limpo:
        return None
    partes = re.fullmatch(r"(\d{1,2})(?:[:h.](\d{2})?)?(?:h|min)?", limpo) or re.fullmatch(
        r"(\d{1,2})(\d{2})", limpo
    )
    if partes:
        hora, minuto = int(partes[1]), int(partes[2] or 0)
        if hora < 24 and minuto < 60:
            return time(hora, minuto)
    raise ErroDeCalculo("Hora inválida. Escreva como 14:30.")
