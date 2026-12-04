"""Registrazione dei fatti: ogni fatto ha prima una riga in fact_registry (ADR-025).

`available_at` è timbrato dal chiamante una sola volta per transazione, immediatamente prima del
commit (ARCHITECTURE §2.4): tutti i fatti di una stessa ingestione condividono lo stesso istante.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from football_quant.core.enums import DataNature
from football_quant.core.time import require_utc
from football_quant.db.models import FACT_MODELS, FactProvenance, FactRegistry


@dataclass(frozen=True)
class FactRef:
    """Riferimento a una versione esatta di un fatto, come serve alla lineage."""

    fact_uid: int
    fact_table: str
    available_at: datetime
    data_nature: str

    @classmethod
    def of(cls, fact: FactProvenance) -> FactRef:
        return cls(fact.fact_uid, fact.fact_table, fact.available_at, fact.data_nature)


def add_fact(session: Session, fact: FactProvenance, *, created_at: datetime) -> FactProvenance:
    """Inserisce registro + fatto concreto nella transazione corrente. Restituisce il fatto."""
    table = type(fact).__fact_table__
    if table not in FACT_MODELS:
        raise ValueError(f"tabella di fatti sconosciuta: {table}")
    if fact.available_at is None or fact.fetched_at is None:
        raise ValueError("available_at e fetched_at sono obbligatori")
    require_utc(fact.available_at)
    DataNature(fact.data_nature)
    reg = FactRegistry(fact_table=table, available_at=fact.available_at, data_nature=fact.data_nature,
                       created_at=require_utc(created_at))
    session.add(reg)
    session.flush()
    fact.fact_uid = reg.fact_uid
    fact.fact_table = table
    session.add(fact)
    session.flush()
    return fact
