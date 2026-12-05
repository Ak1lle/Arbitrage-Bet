"""Viste immutabili degli input di una valutazione (fatti e configurazione), indipendenti dal database.

La fase decisionale le costruisce dai fatti restituiti da `as_of` e dall'istantanea di configurazione;
la ricostruzione R1 le ricostruisce dagli input registrati nella lineage. Stesse viste ⇒ stesso output.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from football_quant.arbitrage.config import Thresholds


@dataclass(frozen=True)
class QuoteView:
    fact_uid: int
    event_id: int
    bookmaker: str
    market: str
    period: str
    selection: str
    side: str
    odds: Decimal
    availability: str
    observed_at: datetime | None
    observed_at_status: str
    fetched_at: datetime
    available_at: datetime
    quality_flags: tuple[str, ...]
    data_nature: str
    max_stake: Decimal | None
    limit_status: str
    liquidity: Decimal | None
    liquidity_status: str

    @classmethod
    def of(cls, f, bookmaker_code: str) -> QuoteView:
        return cls(f.fact_uid, f.event_id, bookmaker_code, f.market, f.period, f.selection, f.side, f.odds,
                   f.availability, f.observed_at, f.observed_at_status, f.fetched_at, f.available_at,
                   tuple(f.quality_flags or ()), f.data_nature, f.max_stake, f.limit_status, f.liquidity,
                   f.liquidity_status)

    @property
    def slot(self) -> tuple[str, str, str]:
        return (self.bookmaker, self.selection, self.side)


@dataclass(frozen=True)
class EventView:
    event_id: int
    fact_uid: int | None
    kickoff_at: datetime | None
    phase: str | None
    data_nature: str | None
    available_at: datetime | None

    @classmethod
    def of(cls, event_id: int, f) -> EventView:
        if f is None:
            return cls(event_id, None, None, None, None, None)
        return cls(event_id, f.fact_uid, f.kickoff_at, f.phase, f.data_nature, f.available_at)


@dataclass(frozen=True)
class BookmakerConfig:
    """Istantanea della configurazione di un bookmaker valida a decision_at (dal config_version)."""

    code: str
    kind: str
    nature: str
    role: str | None
    license_regime: str | None
    license_status: str | None
    operational: str  # UNKNOWN se nessuna dichiarazione dell'utente
    ruleset: dict | None
    fees: dict  # {"BACK": dict|None, "LAY": dict|None}
    capacity: dict  # {"STAKE_STEP": dict|None, "MIN_STAKE": dict|None, "MAX_STAKE": dict|None}

    def as_dict(self) -> dict:
        return {"code": self.code, "kind": self.kind, "nature": self.nature, "role": self.role,
                "license_regime": self.license_regime, "license_status": self.license_status,
                "operational": self.operational, "ruleset": self.ruleset, "fees": self.fees,
                "capacity": self.capacity}

    @classmethod
    def from_dict(cls, d: dict) -> BookmakerConfig:
        return cls(**d)


@dataclass(frozen=True)
class CombinationInput:
    decision_at: datetime
    event: EventView
    market: str
    period: str
    legs: tuple[QuoteView, ...]  # gambe presenti, in ordine canonico
    bookmakers: dict[str, BookmakerConfig]
    thresholds: Thresholds
    unit_values: dict[str, str] = field(default_factory=dict)
    consensus: tuple[QuoteView, ...] = ()  # quote correnti di altri bookmaker sulle stesse selezioni
    jump_refs: tuple[QuoteView, ...] = ()  # versioni precedenti delle gambe nella finestra di salto
    open_instance: bool = False
    missing_slots: tuple[tuple[str, str, str], ...] = ()  # gambe di un'istanza aperta senza quota
