"""DARFs to pay as an iCalendar file (RFC 5545), for the calendar of the phone or computer.

The file has no amounts: calendars are usually synchronized with an online service.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from b3_ir.domain.darfs import DarfState, DarfStatus

ALARM_DAYS = (5, 1)
_FOLD = 73  # octets of a content line, below the limit of 75


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Split a long line without cutting a character in two."""
    parts, current = [], ""
    for char in line:
        if len((current + char).encode()) > _FOLD:
            parts.append(current)
            current = " "
        current += char
    return "\r\n".join([*parts, current])


def darf_calendar(darfs: Iterable[DarfStatus], today: date) -> str:
    """Events of the DARFs still to be paid on time; empty when there is none."""
    due = [item.darf for item in darfs if item.state is DarfState.DUE]
    if not due:
        return ""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//b3-ir//DARF//PT-BR", "CALSCALE:GREGORIAN"]
    for darf in due:
        year, _, month = darf.period.partition("-")
        title = f"Pagar DARF {darf.code} de {month}/{year}"
        note = (
            "Imposto sobre vendas na bolsa. O valor está no b3-ir. Emita a guia no Sicalc, da "
            "Receita Federal, e confira feriados do seu estado e da sua cidade."
        )
        lines += [
            "BEGIN:VEVENT",
            f"UID:darf-{darf.code}-{darf.period}@b3-ir",
            f"DTSTAMP:{today:%Y%m%d}T000000Z",
            f"DTSTART;VALUE=DATE:{darf.due_date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{darf.due_date + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(title)}",
            f"DESCRIPTION:{_escape(note)}",
            "TRANSP:TRANSPARENT",
        ]
        for days in ALARM_DAYS:
            lines += [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{_escape(title)}",
                # All-day events start at midnight: 15 hours less gives 9 a.m. of the day.
                f"TRIGGER:-P{days - 1}DT15H",
                "END:VALARM",
            ]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
