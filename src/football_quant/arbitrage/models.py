"""Strutture dati del motore di arbitraggio, indipendenti dal database."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from football_quant.arbitrage.calculator import ArbitrageCalculation
from football_quant.core.enums import CheckStatus, DataNature, EventPhase, OpportunityStatus, QuoteStatus
from football_quant.markets.covers import CoverSet
from football_quant.markets.spec import MarketSpec


@dataclass(frozen=True)
class BoardQuote:
    """Ultima quota nota per (evento, bookmaker, mercato, esito)."""

    event_id: str
    bookmaker_id: int
    bookmaker_code: str
    bookmaker_name: str
    spec: MarketSpec
    selection: str
    price: float
    status: QuoteStatus
    source_updated_at: datetime | None
    fetched_at: datetime | None
    source: str | None
    data_nature: DataNature
    commission: float = 0.0
    fixed_cost: float = 0.0
    stake_step: float = 0.01
    min_stake: float | None = None
    max_stake: float | None = None
    settlement_profile: str = "STANDARD"
    quote_id: int | None = None
    history_id: int | None = None

    @property
    def board_key(self) -> tuple[str, int, str, str]:
        return (self.event_id, self.bookmaker_id, self.spec.key, self.selection)

    def age_s(self, now: datetime) -> float | None:
        if self.source_updated_at is None:
            return None
        return (now - self.source_updated_at).total_seconds()


@dataclass(frozen=True, eq=False)
class EventContext:
    event_id: str
    phase: EventPhase
    kickoff_utc: datetime
    home_name: str
    away_name: str
    competition_name: str
    source_confidence: dict[str, float]  # confidenza di identificazione dell'evento per fonte
    data_nature: DataNature
    minute: int | None = None
    home_score: int | None = None
    away_score: int | None = None

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(sorted(self.source_confidence))

    def confidence_for(self, sources: set[str | None]) -> float:
        """Confidenza minima tra le fonti usate (0 se una fonte non ha collegato l'evento)."""
        return min((self.source_confidence.get(s or "", 0.0) for s in sources), default=0.0)

    @property
    def label(self) -> str:
        return f"{self.home_name} – {self.away_name}"


@dataclass(frozen=True)
class Check:
    name: str
    status: CheckStatus
    detail: str


@dataclass
class Opportunity:
    event: EventContext
    cover: CoverSet
    legs: list[BoardQuote]
    phase: EventPhase
    detected_at: datetime
    calc: ArbitrageCalculation
    checks: list[Check] = field(default_factory=list)
    quality_score: float = 0.0

    @property
    def status(self) -> OpportunityStatus:
        if self.checks and all(c.status is not CheckStatus.FAIL for c in self.checks):
            return OpportunityStatus.VERIFIED
        return OpportunityStatus.UNVERIFIED

    @property
    def failed_checks(self) -> list[Check]:
        return [c for c in self.checks if c.status is CheckStatus.FAIL]

    @property
    def data_nature(self) -> DataNature:
        natures = {leg.data_nature for leg in self.legs} | {self.event.data_nature}
        if natures == {DataNature.REAL}:
            return DataNature.REAL
        if DataNature.SIMULATED in natures:
            return DataNature.SIMULATED
        return DataNature.ESTIMATED
