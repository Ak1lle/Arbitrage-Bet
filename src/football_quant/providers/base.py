"""Contratto standard dei provider.

Un provider:
- restituisce solo DTO standard con fonte, timestamp tz-aware e natura del dato;
- NON scrive nel database, NON risolve entità interne, NON completa campi mancanti;
- in caso di errore restituisce un `ProviderResult` con stato UNAVAILABLE/RATE_LIMITED/...,
  mai quote inventate o di ripiego.

Per aggiungere un provider: implementare `EventProvider` e/o `OddsProvider` e registrarlo in
`providers/registry.py`. Il motore centrale non cambia.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from football_quant.core.enums import BookmakerKind, DataNature, EventPhase, ProviderStatus, QuoteStatus

T = TypeVar("T")


def _require_tz(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("timestamp senza fuso orario")
    return v


class _DTO(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ProviderEvent(_DTO):
    source: str
    external_id: str
    competition: str
    country: str | None = None
    home: str
    away: str
    kickoff_utc: datetime
    phase: EventPhase
    minute: int | None = None
    home_score: int | None = None
    away_score: int | None = None
    fetched_at: datetime
    data_nature: DataNature

    _tz = field_validator("kickoff_utc", "fetched_at")(_require_tz)


class ProviderBookmaker(_DTO):
    source: str
    code: str
    name: str
    kind: BookmakerKind = BookmakerKind.BOOKMAKER
    commission_rate: float = Field(default=0.0, ge=0.0, lt=1.0)
    fixed_cost_per_bet: float = Field(default=0.0, ge=0.0)
    stake_step: float = Field(default=0.01, gt=0.0)
    settlement_profile: str = "STANDARD"
    data_nature: DataNature


class ProviderQuote(_DTO):
    """Quota nel vocabolario del provider (normalizzata poi dal Market Normalizer)."""

    source: str
    event_external_id: str
    bookmaker_code: str
    market: str
    selection: str
    line: float | None = None
    line_team: str | None = None
    period: str | None = None
    includes_extra_time: bool = False
    price: float
    status: QuoteStatus = QuoteStatus.AVAILABLE
    min_stake: float | None = Field(default=None, ge=0.0)
    max_stake: float | None = Field(default=None, ge=0.0)
    updated_at: datetime  # ultimo aggiornamento dichiarato dal bookmaker/provider
    fetched_at: datetime
    data_nature: DataNature

    _tz = field_validator("updated_at", "fetched_at")(_require_tz)

    @field_validator("price")
    @classmethod
    def _price(cls, v: float) -> float:
        if not math.isfinite(v) or v <= 1.0:
            raise ValueError(f"quota decimale non valida: {v}")
        return v


class ProviderResult(BaseModel, Generic[T]):
    status: ProviderStatus
    items: list[T] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    retry_after_s: float | None = None

    @property
    def usable(self) -> bool:
        return self.status in (ProviderStatus.OK, ProviderStatus.PARTIAL)


class Provider(ABC):
    name: str
    display_name: str
    data_nature: DataNature
    creates_events: bool = False  # se True, può creare eventi canonici nuovi

    def describe(self) -> dict:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "data_nature": str(self.data_nature),
            "creates_events": self.creates_events,
            "kind": [k for k, c in (("events", EventProvider), ("odds", OddsProvider)) if isinstance(self, c)],
        }


class EventProvider(Provider):
    @abstractmethod
    def fetch_events(self, now: datetime) -> ProviderResult[ProviderEvent]: ...


class OddsProvider(Provider):
    @abstractmethod
    def fetch_bookmakers(self, now: datetime) -> ProviderResult[ProviderBookmaker]: ...

    @abstractmethod
    def fetch_odds(self, now: datetime) -> ProviderResult[ProviderQuote]: ...
