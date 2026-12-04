"""Sorgenti di tempo per la lease (ADR-018): orologio del database in esercizio, manuale nei test."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from sqlalchemy import Connection, text

from football_quant.core.time import ManualClock, from_fixed, require_utc


class TimeSource(Protocol):
    def now(self, conn: Connection) -> datetime: ...


class DatabaseTimeSource:
    """Orologio del database: tutti i processi confrontano le scadenze con lo stesso riferimento."""

    def now(self, conn: Connection) -> datetime:
        if conn.dialect.name == "sqlite":
            return from_fixed(conn.execute(text("SELECT strftime('%Y-%m-%dT%H:%M:%fZ', 'now')")).scalar_one())
        return require_utc(conn.execute(text("SELECT clock_timestamp()")).scalar_one())


class ManualTimeSource:
    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock

    def now(self, conn: Connection) -> datetime:
        return self.clock.now()
