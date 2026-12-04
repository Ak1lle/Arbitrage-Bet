"""Contratto standard dei provider (ARCHITECTURE §5).

Un provider:
- restituisce solo DTO con fonte, natura del dato e i tempi della fonte (observed_at o stato MISSING);
- NON scrive nel database, NON risolve entità interne, NON completa campi mancanti;
- se la fonte non risponde restituisce un batch con stato DOWN / RATE_LIMITED / ERROR e nessun dato;
- dichiara l'impronta della richiesta e l'hash della risposta (idempotenza dell'ingestione).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from football_quant.core.canonical import canonical_hash
from football_quant.core.enums import (
    DataNature,
    EventPhase,
    MarketType,
    Period,
    ProviderStatus,
    QuoteAvailability,
    ResultStatus,
    Side,
    SourceKind,
    TimePrecision,
    ValueStatus,
)
from football_quant.core.time import require_utc


class _DTO(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def _utc(v: datetime | None) -> datetime | None:
    return None if v is None else require_utc(v)


class SourceTime(_DTO):
    observed_at: datetime | None
    observed_at_status: ValueStatus
    time_precision: TimePrecision

    _tz = field_validator("observed_at")(_utc)

    @model_validator(mode="after")
    def _consistent(self):
        if (self.observed_at is None) == (self.observed_at_status == ValueStatus.PRESENT):
            raise ValueError("observed_at presente se e solo se observed_at_status = PRESENT")
        return self


class EventDTO(_DTO):
    external_id: str
    competition: str
    home: str
    away: str
    kickoff_at: datetime
    phase: EventPhase
    minute: int | None = None
    minute_status: ValueStatus
    score_home: int | None = None
    score_away: int | None = None
    score_status: ValueStatus
    time: SourceTime
    data_nature: DataNature

    _tz = field_validator("kickoff_at")(_utc)

    @model_validator(mode="after")
    def _consistent(self):
        if (self.minute is None) == (self.minute_status == ValueStatus.PRESENT):
            raise ValueError("minute incoerente con minute_status")
        if ((self.score_home is None or self.score_away is None) == (self.score_status == ValueStatus.PRESENT)):
            raise ValueError("punteggio incoerente con score_status")
        return self


class QuoteDTO(_DTO):
    event_external_id: str
    competition: str
    home: str
    away: str
    kickoff_at: datetime
    bookmaker_code: str
    market: MarketType
    period: Period
    line: Decimal | None = None
    line_status: ValueStatus
    selection: str
    side: Side
    odds: Decimal
    availability: QuoteAvailability
    max_stake: Decimal | None = None
    liquidity: Decimal | None = None
    liquidity_status: ValueStatus
    time: SourceTime
    data_nature: DataNature

    _tz = field_validator("kickoff_at")(_utc)

    @field_validator("odds")
    @classmethod
    def _odds(cls, v: Decimal) -> Decimal:
        if not v.is_finite() or v <= 1:
            raise ValueError(f"quota decimale non valida: {v}")
        return v

    @model_validator(mode="after")
    def _consistent(self):
        if (self.line is None) == (self.line_status == ValueStatus.PRESENT):
            raise ValueError("line incoerente con line_status")
        if (self.liquidity is None) == (self.liquidity_status == ValueStatus.PRESENT):
            raise ValueError("liquidity incoerente con liquidity_status")
        return self


class ResultDTO(_DTO):
    event_external_id: str
    period: Period
    score_home: int = Field(ge=0)
    score_away: int = Field(ge=0)
    status: ResultStatus
    time: SourceTime
    data_nature: DataNature


class SimulationInfo(_DTO):
    seed: int
    base_time: datetime
    generator_version: str


class ProviderBatch(_DTO):
    status: ProviderStatus
    fetched_at: datetime
    request_fingerprint: str
    events: tuple[EventDTO, ...] = ()
    quotes: tuple[QuoteDTO, ...] = ()
    results: tuple[ResultDTO, ...] = ()
    errors: tuple[str, ...] = ()
    retry_after_s: float | None = None
    simulation: SimulationInfo | None = None

    _tz = field_validator("fetched_at")(_utc)

    @model_validator(mode="after")
    def _no_data_when_unavailable(self):
        if self.status in (ProviderStatus.DOWN, ProviderStatus.RATE_LIMITED, ProviderStatus.ERROR) and (
                self.events or self.quotes or self.results):
            raise ValueError("un provider non disponibile non può restituire dati")
        return self

    @property
    def usable(self) -> bool:
        return self.status in (ProviderStatus.OK, ProviderStatus.DEGRADED)

    @property
    def response_hash(self) -> str:
        """Hash del contenuto (esclusi i tempi di ricezione): stessa risposta ⇒ stesso hash."""
        return canonical_hash({
            "events": [e.model_dump(mode="json") for e in self.events],
            "quotes": [q.model_dump(mode="json") for q in self.quotes],
            "results": [r.model_dump(mode="json") for r in self.results],
        })

    @property
    def records(self) -> int:
        return len(self.events) + len(self.quotes) + len(self.results)


class Provider(ABC):
    """Base di ogni provider. `code` coincide con source.code nel database."""

    code: str
    kind: SourceKind
    data_nature: DataNature
    creates_events: bool = False

    @abstractmethod
    def fetch(self, now: datetime) -> ProviderBatch: ...

    @staticmethod
    def fingerprint(code: str, params: dict) -> str:
        return canonical_hash({"provider": code, "params": params})
