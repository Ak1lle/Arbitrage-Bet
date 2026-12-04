from __future__ import annotations

from enum import Enum as PyEnum

from sqlalchemy import Enum, MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def enum_type(enum_cls: type[PyEnum], column: str, extra: tuple[str, ...] = ()) -> Enum:
    """VARCHAR + CHECK sui valori ammessi, identico su SQLite e PostgreSQL."""
    values = [m.value for m in enum_cls] + list(extra)
    return Enum(*values, name=column, native_enum=False, create_constraint=True, length=32,
                validate_strings=True)
