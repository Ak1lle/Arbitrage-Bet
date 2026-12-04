"""Schema persistente.

Tabelle principali (nomi richiesti): competitions, teams, events, bookmakers, markets, odds
(odds_quotes = storico append-only, odds_current = ultima quota per chiave), arbitrage
opportunities (+ legs), signals, signal_history. Tabelle di supporto: team_aliases,
event_source_refs, ingestion_runs, cycles, quarantine, notifications.

Ogni dato di fonte esterna porta `source`, timestamp e `data_nature`.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from football_quant.db.types import UTCDateTime

SCHEMA_VERSION = 1


class Base(DeclarativeBase):
    pass


class SchemaInfo(Base):
    __tablename__ = "schema_info"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Competition(Base):
    __tablename__ = "competitions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(8))  # ISO o "EU" per coppe europee
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(8))
    normalized: Mapped[str] = mapped_column(String(120), index=True)


class TeamAlias(Base):
    __tablename__ = "team_aliases"
    __table_args__ = (UniqueConstraint("normalized", "source", name="uq_alias_source"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    alias: Mapped[str] = mapped_column(String(120))
    normalized: Mapped[str] = mapped_column(String(120), index=True)
    source: Mapped[str] = mapped_column(String(64), default="*")  # "*" = valido per ogni fonte
    method: Mapped[str] = mapped_column(String(16))  # REFERENCE | EXACT | FUZZY | MANUAL
    confidence: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # ID canonico deterministico
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    kickoff_utc: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    phase: Mapped[str] = mapped_column(String(16), index=True)
    minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    home_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_nature: Mapped[str] = mapped_column(String(16))
    phase_source: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)

    competition: Mapped[Competition] = relationship()
    home_team: Mapped[Team] = relationship(foreign_keys=[home_team_id])
    away_team: Mapped[Team] = relationship(foreign_keys=[away_team_id])


class EventSourceRef(Base):
    __tablename__ = "event_source_refs"
    __table_args__ = (UniqueConstraint("source", "external_id", name="uq_event_ref"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    source: Mapped[str] = mapped_column(String(64))
    external_id: Mapped[str] = mapped_column(String(128))
    raw_home: Mapped[str] = mapped_column(String(120))
    raw_away: Mapped[str] = mapped_column(String(120))
    raw_competition: Mapped[str] = mapped_column(String(120))
    raw_kickoff: Mapped[datetime] = mapped_column(UTCDateTime)
    confidence: Mapped[float] = mapped_column(Float)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Bookmaker(Base):
    __tablename__ = "bookmakers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(16))
    commission_rate: Mapped[float] = mapped_column(Float, default=0.0)
    fixed_cost_per_bet: Mapped[float] = mapped_column(Float, default=0.0)
    stake_step: Mapped[float] = mapped_column(Float, default=0.01)
    settlement_profile: Mapped[str] = mapped_column(String(32), default="STANDARD")
    source: Mapped[str] = mapped_column(String(64))
    data_nature: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Market(Base):
    __tablename__ = "markets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(96), unique=True)
    market_type: Mapped[str] = mapped_column(String(32))
    period: Mapped[str] = mapped_column(String(8))
    line: Mapped[float | None] = mapped_column(Float, nullable=True)
    team: Mapped[str | None] = mapped_column(String(8), nullable=True)
    settlement: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(String(160))


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # EVENTS | ODDS
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    items_in: Mapped[int] = mapped_column(Integer, default=0)
    items_stored: Mapped[int] = mapped_column(Integer, default=0)
    items_rejected: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_nature: Mapped[str] = mapped_column(String(16))


class OddsQuote(Base):
    """Storico append-only: una riga per ogni variazione di quota, stato o limiti."""

    __tablename__ = "odds_quotes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"))
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmakers.id"))
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id"))
    selection: Mapped[str] = mapped_column(String(32))
    price: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    min_stake: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_stake: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_updated_at: Mapped[datetime] = mapped_column(UTCDateTime)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
    source: Mapped[str] = mapped_column(String(64))
    data_nature: Mapped[str] = mapped_column(String(16))
    raw_market: Mapped[str] = mapped_column(String(120))
    raw_selection: Mapped[str] = mapped_column(String(120))
    ingestion_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"), nullable=True)

    __table_args__ = (Index("ix_odds_quotes_lookup", "event_id", "market_id", "selection", "bookmaker_id", "id"),)


class OddsCurrent(Base):
    """Ultima quota nota per chiave (evento, bookmaker, mercato, esito): il 'tabellone'."""

    __tablename__ = "odds_current"
    __table_args__ = (UniqueConstraint("event_id", "bookmaker_id", "market_id", "selection", name="uq_odds_current"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmakers.id"))
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id"))
    selection: Mapped[str] = mapped_column(String(32))
    price: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))
    min_stake: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_stake: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_updated_at: Mapped[datetime] = mapped_column(UTCDateTime)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime)
    source: Mapped[str] = mapped_column(String(64))
    data_nature: Mapped[str] = mapped_column(String(16))
    history_id: Mapped[int] = mapped_column(ForeignKey("odds_quotes.id"))


class Quarantine(Base):
    """Dati non normalizzabili o non identificabili: conservati, mai indovinati."""

    __tablename__ = "quarantine"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # TEAM | COMPETITION | EVENT | MARKET | QUOTE
    reason: Mapped[str] = mapped_column(String(48))
    detail: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)


class Cycle(Base):
    __tablename__ = "cycles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)  # tempo dell'orologio di sistema/simulazione
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    stats: Mapped[dict] = mapped_column(JSON, default=dict)


class ArbitrageOpportunity(Base):
    __tablename__ = "arbitrage_opportunities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id"), nullable=True, index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    cover_key: Mapped[str] = mapped_column(String(512))
    cover_kind: Mapped[str] = mapped_column(String(24))
    market_label: Mapped[str] = mapped_column(String(255))
    phase: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)  # VERIFIED | UNVERIFIED
    implied_sum: Mapped[float] = mapped_column(Float)
    implied_sum_net: Mapped[float] = mapped_column(Float)
    margin: Mapped[float] = mapped_column(Float)
    roi_gross: Mapped[float] = mapped_column(Float)
    roi_net: Mapped[float] = mapped_column(Float)
    min_profit: Mapped[float] = mapped_column(Float)
    min_roi: Mapped[float] = mapped_column(Float)
    total_stake: Mapped[float] = mapped_column(Float)
    quality_score: Mapped[float] = mapped_column(Float)
    checks: Mapped[list] = mapped_column(JSON)
    outcomes: Mapped[list] = mapped_column(JSON)
    data_nature: Mapped[str] = mapped_column(String(16))
    detected_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)

    legs: Mapped[list[ArbitrageLeg]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")


class ArbitrageLeg(Base):
    __tablename__ = "arbitrage_legs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("arbitrage_opportunities.id"), index=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmakers.id"))
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id"))
    odds_quote_id: Mapped[int | None] = mapped_column(ForeignKey("odds_quotes.id"), nullable=True)
    selection: Mapped[str] = mapped_column(String(32))
    price: Mapped[float] = mapped_column(Float)
    effective_price: Mapped[float] = mapped_column(Float)
    stake: Mapped[float] = mapped_column(Float)
    stake_rounded: Mapped[float] = mapped_column(Float)
    quote_age_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    opportunity: Mapped[ArbitrageOpportunity] = relationship(back_populates="legs")


class Signal(Base):
    __tablename__ = "signals"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # SIG-...
    signal_key: Mapped[str] = mapped_column(String(600), index=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("events.id"), index=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("arbitrage_opportunities.id"))
    phase: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    market_label: Mapped[str] = mapped_column(String(255))
    legs: Mapped[list] = mapped_column(JSON)  # istantanea: bookmaker, esito, quota, puntata
    implied_sum: Mapped[float] = mapped_column(Float)
    margin: Mapped[float] = mapped_column(Float)
    roi: Mapped[float] = mapped_column(Float)  # ROI minimo netto garantito
    profit: Mapped[float] = mapped_column(Float)  # profitto minimo teorico
    total_stake: Mapped[float] = mapped_column(Float)
    quality_score: Mapped[float] = mapped_column(Float)
    data_nature: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime)
    valid_until: Mapped[datetime] = mapped_column(UTCDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class SignalHistory(Base):
    """Storico append-only di ogni transizione di stato (incluse revoche e scadenze)."""

    __tablename__ = "signal_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(16))
    status_after: Mapped[str] = mapped_column(String(16))
    version: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    reason: Mapped[str] = mapped_column(Text)
    snapshot: Mapped[dict] = mapped_column(JSON)


class Notification(Base):
    """Outbox delle notifiche: idempotente per (history_id, channel)."""

    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("history_id", "channel", name="uq_notification"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    history_id: Mapped[int] = mapped_column(ForeignKey("signal_history.id"))
    signal_id: Mapped[str] = mapped_column(ForeignKey("signals.id"), index=True)
    channel: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    text: Mapped[str] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
