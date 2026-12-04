"""Gestione del tempo: solo datetime con fuso, sempre UTC; orologi iniettabili.

Regola: un datetime naive è un errore (non viene "interpretato" come UTC). Il formato testuale a
larghezza fissa serve a SQLite, dove i confronti tra date avvengono come confronti tra stringhe.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol

FIXED_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"  # 27 caratteri: 2026-12-04T10:00:00.000000Z
FIXED_LEN = 27


class NaiveDatetimeError(ValueError):
    """Datetime senza fuso orario: rifiutato in ogni punto del sistema."""


def require_utc(dt: datetime) -> datetime:
    if not isinstance(dt, datetime):
        raise TypeError(f"atteso datetime, ricevuto {type(dt).__name__}")
    if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
        raise NaiveDatetimeError(f"datetime senza fuso orario: {dt!r}")
    return dt.astimezone(UTC)


def to_fixed(dt: datetime) -> str:
    text = require_utc(dt).strftime(FIXED_FORMAT)
    if len(text) != FIXED_LEN:  # anni < 1000 o > 9999
        raise ValueError(f"datetime fuori dall'intervallo supportato: {dt!r}")
    return text


def from_fixed(text: str) -> datetime:
    """Accetta il formato fisso e quello di SQLite strftime('%Y-%m-%dT%H:%M:%fZ') (millisecondi)."""
    if not text.endswith("Z"):
        raise ValueError(f"timestamp senza 'Z': {text!r}")
    body = text[:-1]
    if "." not in body:
        body += ".0"
    head, frac = body.split(".")
    frac = (frac + "000000")[:6]
    return datetime.strptime(f"{head}.{frac}", "%Y-%m-%dT%H:%M:%S.%f").replace(tzinfo=UTC)


def end_of_utc_day(dt: datetime) -> datetime:
    d = require_utc(dt)
    return datetime(d.year, d.month, d.day, tzinfo=UTC) + timedelta(days=1)


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class ManualClock:
    """Orologio controllato dai test e dalla simulazione."""

    def __init__(self, start: datetime) -> None:
        self._now = require_utc(start)

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        self._now = require_utc(value)

    def advance(self, seconds: float) -> datetime:
        self._now = self._now + timedelta(seconds=seconds)
        return self._now
