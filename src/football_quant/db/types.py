"""Tipi di colonna portabili tra SQLite e PostgreSQL (DATA_MODEL §10)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, DateTime, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator

from football_quant.core.decimal import canonical_decimal, to_decimal
from football_quant.core.time import FIXED_LEN, from_fixed, require_utc, to_fixed


class UTCDateTime(TypeDecorator):
    """Datetime UTC con fuso. Rifiuta i valori naive.

    SQLite: testo ISO-8601 a larghezza fissa (confronto testuale = confronto temporale).
    PostgreSQL: TIMESTAMP WITH TIME ZONE.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(FIXED_LEN))
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "sqlite":
            return to_fixed(value)
        return require_utc(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            return from_fixed(value)
        return require_utc(value)


class DecimalType(TypeDecorator):
    """Decimal esatto. SQLite: stringa canonica. PostgreSQL: NUMERIC(28, 10).

    Su SQLite i confronti numerici in SQL non sono affidabili: i percorsi decisionali confrontano
    i decimali in Python, mai in SQL.
    """

    impl = Numeric(28, 10)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(40))
        return dialect.type_descriptor(Numeric(28, 10, asdecimal=True))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        d = to_decimal(value)
        if dialect.name == "sqlite":
            return canonical_decimal(d)
        return d

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return Decimal(canonical_decimal(Decimal(str(value)) if not isinstance(value, Decimal) else value))


def json_type():
    return JSON().with_variant(JSONB(), "postgresql")


def is_utc_datetime(value) -> bool:
    return isinstance(value, datetime) and value.tzinfo is not None
