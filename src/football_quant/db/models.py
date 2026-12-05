"""Schema F0 (DATA_MODEL v0.2.1) e F1 (F1_PLAN rev. 3 §6, migrazione 0002_f1_arbitrage).

Convenzioni:
- tabelle *_fact: append-only (trigger), chiave primaria = fact_uid del registro dei fatti;
- ogni fatto porta il blocco di provenienza (FactProvenance);
- tempi in UTCDateTime, importi e quote in DecimalType, enumerazioni come testo + CHECK.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from football_quant.core.enums import (
    SIGNAL_NONE,
    AliasMethod,
    ApprovalStatus,
    ArbClass,
    AvailabilityBasis,
    BookmakerKind,
    BookmakerRole,
    CapacityKind,
    ClassReason,
    CompetitionKind,
    CycleStatus,
    DataNature,
    DecisionKind,
    DeliveryAttemptOutcome,
    DeliveryStatus,
    EvaluationContext,
    EventPhase,
    FeeBasis,
    IngestionOutcome,
    KnownStatus,
    LicenseRegime,
    LicenseStatus,
    MarketType,
    OperationalAvailability,
    OpportunityStatus,
    OutboxChannel,
    Period,
    ProviderStatus,
    QuoteAvailability,
    ReconciliationAction,
    Reproducibility,
    ResultStatus,
    RulesetVerification,
    Side,
    SignalKind,
    SignalStatus,
    SourceKind,
    StakeFeeOnVoid,
    Structure,
    TimePrecision,
    ValueStatus,
)
from football_quant.db.base import Base, enum_type
from football_quant.db.types import DecimalType, UTCDateTime, json_type

# --------------------------------------------------------------------------------------------
# Riferimento e configurazione
# --------------------------------------------------------------------------------------------


class Competition(Base):
    __tablename__ = "competition"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    country: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(enum_type(CompetitionKind, "kind"))
    aliases: Mapped[list] = mapped_column(json_type(), default=list)
    active: Mapped[bool] = mapped_column(default=True)


class Team(Base):
    __tablename__ = "team"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    canonical_name: Mapped[str] = mapped_column(String(128))
    country: Mapped[str] = mapped_column(String(8))


class TeamAlias(Base):
    __tablename__ = "team_alias"
    __table_args__ = (UniqueConstraint("team_id", "alias_normalized", "source_code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    alias: Mapped[str] = mapped_column(String(128))
    alias_normalized: Mapped[str] = mapped_column(String(128), index=True)
    source_code: Mapped[str] = mapped_column(String(64))  # "*" = registro di riferimento
    method: Mapped[str] = mapped_column(enum_type(AliasMethod, "method"))
    confidence: Mapped[Decimal] = mapped_column(DecimalType())
    valid_from: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    valid_to: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


#: Natura del bookmaker calcolata dal codice (ADR-013): il prefisso SIM_ identifica i simulati.
BOOKMAKER_NATURE_SQL = "CASE WHEN substr(code, 1, 4) = 'SIM_' THEN 'SIMULATED' ELSE 'REAL' END"


class Bookmaker(Base):
    """Identità e parametri tecnici. Licenza, ruolo e disponibilità sono tabelle separate (ADR-013).

    `stake_step` / `min_stake` (F0) non sono usati dal motore F1: i vincoli di capacità sono in
    `bookmaker_capacity`, con denominazione, stato e fonte (ADR-022)."""

    __tablename__ = "bookmaker"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(enum_type(BookmakerKind, "kind"))
    nature: Mapped[str] = mapped_column(String(16), Computed(BOOKMAKER_NATURE_SQL))
    stake_step: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    stake_step_status: Mapped[str] = mapped_column(enum_type(KnownStatus, "stake_step_status"))
    min_stake: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    min_stake_status: Mapped[str] = mapped_column(enum_type(KnownStatus, "min_stake_status"))


class Source(Base):
    __tablename__ = "source"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(enum_type(SourceKind, "kind"))
    approval_status: Mapped[str] = mapped_column(enum_type(ApprovalStatus, "approval_status"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    terms_url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class ConfigVersion(Base):
    __tablename__ = "config_version"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hash: Mapped[str] = mapped_column(String(64), unique=True)
    content: Mapped[dict] = mapped_column(json_type())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


# --------------------------------------------------------------------------------------------
# Ciclo, lease, ingestione
# --------------------------------------------------------------------------------------------


class CycleLease(Base):
    """Lease del ciclo (ADR-018). fencing_token cresce soltanto."""

    __tablename__ = "cycle_lease"
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fencing_token: Mapped[int] = mapped_column(BigInteger, default=0)
    acquired_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class Cycle(Base):
    __tablename__ = "cycle"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lease_name: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fencing_token: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    status: Mapped[str] = mapped_column(enum_type(CycleStatus, "status"))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class SimulationRun(Base):
    __tablename__ = "simulation_run"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    seed: Mapped[int] = mapped_column(BigInteger)
    base_time: Mapped[datetime] = mapped_column(UTCDateTime())
    generator_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class IngestionRun(Base):
    __tablename__ = "ingestion_run"
    __table_args__ = (
        # Idempotenza: la stessa risposta di una fonte è salvata una sola volta (solo esiti STORED).
        Index(
            "uq_ingestion_run_stored_response",
            "source_id", "request_fingerprint", "response_hash",
            unique=True,
            sqlite_where=text("outcome = 'STORED'"),
            postgresql_where=text("outcome = 'STORED'"),
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycle.id"), nullable=True)
    fencing_token: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    simulation_run_id: Mapped[int | None] = mapped_column(ForeignKey("simulation_run.id"), nullable=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    response_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    provider_status: Mapped[str] = mapped_column(enum_type(ProviderStatus, "provider_status"))
    outcome: Mapped[str] = mapped_column(enum_type(IngestionOutcome, "outcome"))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    records_in: Mapped[int] = mapped_column(Integer, default=0)
    records_stored: Mapped[int] = mapped_column(Integer, default=0)
    records_quarantined: Mapped[int] = mapped_column(Integer, default=0)


class QuarantineItem(Base):
    __tablename__ = "quarantine_item"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ingestion_run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_run.id"))
    reason_code: Mapped[str] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw: Mapped[dict] = mapped_column(json_type())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)


# --------------------------------------------------------------------------------------------
# Registro dei fatti e lineage (ADR-025)
# --------------------------------------------------------------------------------------------


class FactRegistry(Base):
    __tablename__ = "fact_registry"
    __table_args__ = (
        UniqueConstraint("fact_uid", "fact_table", name="uq_fact_registry_uid_table"),
        UniqueConstraint("fact_uid", "available_at", name="uq_fact_registry_uid_available"),
    )
    fact_uid: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    fact_table: Mapped[str] = mapped_column(String(64))
    available_at: Mapped[datetime] = mapped_column(UTCDateTime())
    data_nature: Mapped[str] = mapped_column(enum_type(DataNature, "data_nature"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class Decision(Base):
    __tablename__ = "decision"
    __table_args__ = (UniqueConstraint("id", "decision_at", name="uq_decision_id_decision_at"),)
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycle.id"), nullable=True)
    fencing_token: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    kind: Mapped[str] = mapped_column(enum_type(DecisionKind, "kind"))
    decision_at: Mapped[datetime] = mapped_column(UTCDateTime())
    code_version: Mapped[str] = mapped_column(String(64))
    config_version_id: Mapped[int | None] = mapped_column(ForeignKey("config_version.id"), nullable=True)
    env_fingerprint: Mapped[str] = mapped_column(String(64))
    reproducibility: Mapped[str] = mapped_column(enum_type(Reproducibility, "reproducibility"))
    seed: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    inputs_hash: Mapped[str] = mapped_column(String(64))
    output_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    output_payload: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON canonico
    nature_composition: Mapped[dict] = mapped_column(json_type())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class DecisionInput(Base):
    __tablename__ = "decision_input"
    __table_args__ = (
        PrimaryKeyConstraint("decision_id", "fact_uid", "role"),
        ForeignKeyConstraint(["decision_id", "decision_at"], ["decision.id", "decision.decision_at"],
                             name="fk_decision_input_decision"),
        ForeignKeyConstraint(["fact_uid", "available_at"], ["fact_registry.fact_uid", "fact_registry.available_at"],
                             name="fk_decision_input_fact"),
        CheckConstraint("available_at <= decision_at", name="no_future_input"),
        Index("ix_decision_input_fact_uid", "fact_uid"),
    )
    decision_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"))
    decision_at: Mapped[datetime] = mapped_column(UTCDateTime())
    fact_uid: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"))
    available_at: Mapped[datetime] = mapped_column(UTCDateTime())
    role: Mapped[str] = mapped_column(String(64))
    data_nature: Mapped[str] = mapped_column(enum_type(DataNature, "data_nature"))


class IntegrityAuditRun(Base):
    __tablename__ = "integrity_audit_run"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime] = mapped_column(UTCDateTime())
    orphans_concrete: Mapped[int] = mapped_column(Integer)
    orphans_registry: Mapped[int] = mapped_column(Integer)
    hash_mismatches: Mapped[int] = mapped_column(Integer)
    future_inputs: Mapped[int] = mapped_column(Integer)
    nature_mismatches: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))  # OK / ANOMALIES
    details: Mapped[dict] = mapped_column(json_type())


class FactProvenance:
    """Blocco di provenienza comune a tutte le tabelle di fatti (DATA_MODEL §1)."""

    __fact_table__: str

    @declared_attr
    def fact_uid(cls) -> Mapped[int]:
        return mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=False)

    @declared_attr
    def fact_table(cls) -> Mapped[str]:
        return mapped_column(String(64))

    @declared_attr
    def data_nature(cls) -> Mapped[str]:
        return mapped_column(enum_type(DataNature, "data_nature"))

    @declared_attr
    def source_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("source.id"), nullable=True)

    @declared_attr
    def ingestion_run_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("ingestion_run.id"), nullable=True)

    @declared_attr
    def simulation_run_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("simulation_run.id"), nullable=True)

    @declared_attr
    def estimation_decision_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("decision.id"), nullable=True)

    @declared_attr
    def observed_at(cls) -> Mapped[datetime | None]:
        return mapped_column(UTCDateTime(), nullable=True)

    @declared_attr
    def observed_at_status(cls) -> Mapped[str]:
        return mapped_column(enum_type(ValueStatus, "observed_at_status"))

    @declared_attr
    def time_precision(cls) -> Mapped[str]:
        return mapped_column(enum_type(TimePrecision, "time_precision"))

    @declared_attr
    def fetched_at(cls) -> Mapped[datetime]:
        return mapped_column(UTCDateTime())

    @declared_attr
    def available_at(cls) -> Mapped[datetime]:
        return mapped_column(UTCDateTime())

    @declared_attr
    def availability_basis(cls) -> Mapped[str]:
        return mapped_column(enum_type(AvailabilityBasis, "availability_basis"))

    @declared_attr
    def quality_flags(cls) -> Mapped[list]:
        return mapped_column(json_type(), default=list)

    @classmethod
    def provenance_constraints(cls, table: str) -> tuple:
        return (
            ForeignKeyConstraint(["fact_uid", "fact_table"], ["fact_registry.fact_uid", "fact_registry.fact_table"],
                                 name=f"fk_{table}_registry"),
            ForeignKeyConstraint(["fact_uid", "available_at"],
                                 ["fact_registry.fact_uid", "fact_registry.available_at"],
                                 name=f"fk_{table}_registry_available"),
            CheckConstraint(f"fact_table = '{table}'", name="fact_table_name"),
            CheckConstraint("available_at >= fetched_at", name="available_after_fetched"),
            CheckConstraint(
                "(observed_at IS NULL AND observed_at_status <> 'PRESENT') OR "
                "(observed_at IS NOT NULL AND observed_at_status = 'PRESENT')",
                name="observed_at_status_consistent",
            ),
            CheckConstraint(
                "data_nature <> 'REAL' OR (source_id IS NOT NULL AND ingestion_run_id IS NOT NULL)",
                name="real_has_source",
            ),
            CheckConstraint(
                "data_nature <> 'SIMULATED' OR (simulation_run_id IS NOT NULL AND ingestion_run_id IS NOT NULL)",
                name="simulated_has_run",
            ),
            CheckConstraint("data_nature <> 'ESTIMATED' OR estimation_decision_id IS NOT NULL",
                            name="estimated_has_decision"),
        )


# --------------------------------------------------------------------------------------------
# Eventi e quote
# --------------------------------------------------------------------------------------------


class Event(Base):
    """Identità stabile della partita. Lo stato (orario, fase, punteggio) è nei fatti."""

    __tablename__ = "event"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competition.id"))
    home_team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("team.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    created_by_source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))


class EventExternalRef(Base):
    __tablename__ = "event_external_ref"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    external_id: Mapped[str] = mapped_column(String(128))
    method: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[Decimal] = mapped_column(DecimalType())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class EventStateFact(FactProvenance, Base):
    __tablename__ = "event_state_fact"
    __fact_table__ = "event_state_fact"
    __logical_key__ = ("event_id",)

    @declared_attr.directive
    def __table_args__(cls):
        return cls.provenance_constraints("event_state_fact") + (
            Index("ix_event_state_fact_pit", "event_id", "available_at", "fact_uid"),
        )

    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    kickoff_at: Mapped[datetime] = mapped_column(UTCDateTime())
    phase: Mapped[str] = mapped_column(enum_type(EventPhase, "phase"))
    minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    minute_status: Mapped[str] = mapped_column(enum_type(ValueStatus, "minute_status"))
    score_home: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_away: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_status: Mapped[str] = mapped_column(enum_type(ValueStatus, "score_status"))


class OddsQuoteFact(FactProvenance, Base):
    __tablename__ = "odds_quote_fact"
    __fact_table__ = "odds_quote_fact"
    __logical_key__ = ("event_id", "bookmaker_id", "market", "period", "line_key", "selection", "side")

    @declared_attr.directive
    def __table_args__(cls):
        return cls.provenance_constraints("odds_quote_fact") + (
            Index("ix_odds_quote_fact_pit", "event_id", "bookmaker_id", "market", "period", "line_key",
                  "selection", "side", "available_at", "fact_uid"),
            CheckConstraint("(line IS NULL) = (line_status <> 'PRESENT')", name="line_status_consistent"),
            CheckConstraint("(max_stake IS NULL) = (limit_status = 'UNKNOWN')", name="limit_status_consistent"),
        )

    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    market: Mapped[str] = mapped_column(enum_type(MarketType, "market"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    line: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    line_status: Mapped[str] = mapped_column(enum_type(ValueStatus, "line_status"))
    # Chiave testuale della linea (stringa canonica o "-"): serve alla chiave logica senza NULL.
    line_key: Mapped[str] = mapped_column(String(24))
    selection: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(enum_type(Side, "side"))
    odds: Mapped[Decimal] = mapped_column(DecimalType())
    availability: Mapped[str] = mapped_column(enum_type(QuoteAvailability, "availability"))
    max_stake: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    limit_status: Mapped[str] = mapped_column(enum_type(KnownStatus, "limit_status"))
    liquidity: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    liquidity_status: Mapped[str] = mapped_column(enum_type(ValueStatus, "liquidity_status"))


class ResultFact(FactProvenance, Base):
    __tablename__ = "result_fact"
    __fact_table__ = "result_fact"
    __logical_key__ = ("event_id", "period")

    @declared_attr.directive
    def __table_args__(cls):
        return cls.provenance_constraints("result_fact") + (
            Index("ix_result_fact_pit", "event_id", "period", "available_at", "fact_uid"),
        )

    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    score_home: Mapped[int] = mapped_column(Integer)
    score_away: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(enum_type(ResultStatus, "status"))


FACT_MODELS: dict[str, type[FactProvenance]] = {
    m.__fact_table__: m for m in (EventStateFact, OddsQuoteFact, ResultFact)
}

# --------------------------------------------------------------------------------------------
# Segnali e outbox (F0: solo schema e scrittura transazionale; logica in F2)
# --------------------------------------------------------------------------------------------


class Signal(Base):
    __tablename__ = "signal"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(enum_type(SignalKind, "kind"))
    opportunity_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # FK in F1
    prediction_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # FK in F6
    status: Mapped[str] = mapped_column(enum_type(SignalStatus, "status"))
    version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class SignalVersion(Base):
    __tablename__ = "signal_version"
    __table_args__ = (UniqueConstraint("signal_id", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signal.id"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(enum_type(SignalStatus, "status"))
    decision_id: Mapped[int] = mapped_column(ForeignKey("decision.id"))
    payload: Mapped[dict] = mapped_column(json_type())
    valid_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class AllowedSignalTransition(Base):
    __tablename__ = "allowed_signal_transition"
    __table_args__ = (PrimaryKeyConstraint("from_status", "to_status"),)
    from_status: Mapped[str] = mapped_column(enum_type(SignalStatus, "from_status", extra=(SIGNAL_NONE,)))
    to_status: Mapped[str] = mapped_column(enum_type(SignalStatus, "to_status"))


class SignalTransition(Base):
    __tablename__ = "signal_transition"
    __table_args__ = (
        ForeignKeyConstraint(["from_status", "to_status"],
                             ["allowed_signal_transition.from_status", "allowed_signal_transition.to_status"],
                             name="fk_signal_transition_allowed"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_id: Mapped[int] = mapped_column(ForeignKey("signal.id"))
    from_status: Mapped[str] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32))
    reason_code: Mapped[str] = mapped_column(String(64))
    reason_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decision.id"))
    at: Mapped[datetime] = mapped_column(UTCDateTime())


class OutboxEvent(Base):
    __tablename__ = "outbox_event"
    __table_args__ = (UniqueConstraint("signal_version_id", "event_type", "channel",
                                       name="uq_outbox_event_version_type_channel"),)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID
    signal_id: Mapped[int] = mapped_column(ForeignKey("signal.id"))
    signal_version_id: Mapped[int] = mapped_column(ForeignKey("signal_version.id"))
    event_type: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str] = mapped_column(enum_type(OutboxChannel, "channel"))
    payload: Mapped[str] = mapped_column(Text)  # JSON canonico
    decision_id: Mapped[int | None] = mapped_column(ForeignKey("decision.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class Delivery(Base):
    """Schema pronto per il Notifier (F2). In F0 nessuna riga viene scritta."""

    __tablename__ = "delivery"
    __table_args__ = (UniqueConstraint("event_id", "target_hash"),
                      Index("ix_delivery_status_next", "status", "next_attempt_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("outbox_event.event_id"))
    target_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(enum_type(DeliveryStatus, "status"))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    telegram_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_after_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    reconciliation_action: Mapped[str | None] = mapped_column(
        enum_type(ReconciliationAction, "reconciliation_action"), nullable=True)
    reconciled_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reconciled_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class DeliveryAttempt(Base):
    __tablename__ = "delivery_attempt"
    __table_args__ = (UniqueConstraint("delivery_id", "attempt_no"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    delivery_id: Mapped[int] = mapped_column(ForeignKey("delivery.id"))
    attempt_no: Mapped[int] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    outcome: Mapped[str | None] = mapped_column(enum_type(DeliveryAttemptOutcome, "outcome"), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)


# --------------------------------------------------------------------------------------------
# F1 — configurazione dei bookmaker e dei mercati (ADR-011, ADR-012, ADR-013, ADR-022)
# Tabelle versionate e append-only: una modifica è una nuova riga con valid_from successivo.
# --------------------------------------------------------------------------------------------


class MarketDef(Base):
    """Mercati riconosciuti e abilitazione (M9, AC-F1-13). In F1 è abilitato solo 1X2 FT_REGULAR."""

    __tablename__ = "market_def"
    __table_args__ = (UniqueConstraint("market", "period"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    market: Mapped[str] = mapped_column(enum_type(MarketType, "market"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    enabled: Mapped[bool] = mapped_column(Boolean)


class SettlementRuleset(Base):
    """Ruleset di liquidazione per bookmaker (ADR-011). Campi nulli = ruleset incompleto (⇒ UNKNOWN)."""

    __tablename__ = "settlement_ruleset"
    __table_args__ = (Index("ix_settlement_ruleset_pit", "bookmaker_id", "market", "period", "valid_from", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64))
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    market: Mapped[str] = mapped_column(enum_type(MarketType, "market"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    verification_status: Mapped[str] = mapped_column(enum_type(RulesetVerification, "verification_status"))
    extra_time_included: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    postponement_rule: Mapped[str | None] = mapped_column(String(32), nullable=True)
    postponement_deadline_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    abandonment_rule: Mapped[str | None] = mapped_column(String(32), nullable=True)
    abandonment_threshold_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    push_rule: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source: Mapped[str] = mapped_column(String(256))
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class FeeSchedule(Base):
    """Fee schedule per bookmaker, operazione e periodo (ADR-012). Campi nulli = incompleta (⇒ UNKNOWN)."""

    __tablename__ = "fee_schedule"
    __table_args__ = (
        Index("ix_fee_schedule_pit", "bookmaker_id", "side", "market", "period", "valid_from", "id"),
        CheckConstraint("rate IS NULL OR (CAST(rate AS NUMERIC) >= 0 AND CAST(rate AS NUMERIC) <= 1)",
                        name="rate_range"),
        CheckConstraint("min_fee IS NULL OR CAST(min_fee AS NUMERIC) >= 0", name="min_fee_non_negative"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64))
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    side: Mapped[str] = mapped_column(enum_type(Side, "side"))
    market: Mapped[str] = mapped_column(enum_type(MarketType, "market"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    basis: Mapped[str | None] = mapped_column(enum_type(FeeBasis, "basis"), nullable=True)
    rate: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    stake_fee_on_void: Mapped[str | None] = mapped_column(enum_type(StakeFeeOnVoid, "stake_fee_on_void"),
                                                          nullable=True)
    min_fee: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    verification_status: Mapped[str] = mapped_column(enum_type(RulesetVerification, "verification_status"))
    source: Mapped[str] = mapped_column(String(256))
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class BookmakerCapacity(Base):
    """Vincoli di capacità separati (ADR-022, M7): passo, minimo, massimo. Nessun default: UNKNOWN ⇒ valore NULL."""

    __tablename__ = "bookmaker_capacity"
    __table_args__ = (
        Index("ix_bookmaker_capacity_pit", "bookmaker_id", "kind", "valid_from", "id"),
        CheckConstraint("(value IS NULL) = (status = 'UNKNOWN')", name="value_status_consistent"),
        CheckConstraint("(value IS NULL) = (denomination IS NULL)", name="denomination_with_value"),
        CheckConstraint("value IS NULL OR CAST(value AS NUMERIC) > 0", name="value_positive"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    kind: Mapped[str] = mapped_column(enum_type(CapacityKind, "kind"))
    value: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    denomination: Mapped[str | None] = mapped_column(String(16), nullable=True)  # SIM_UNITS o codice valuta
    status: Mapped[str] = mapped_column(enum_type(KnownStatus, "status"))
    source: Mapped[str] = mapped_column(String(256))
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class BookmakerLicense(Base):
    """Licenza (ADR-013). Regimi ADM e SIMULATION separati e non convertibili (vincoli + trigger)."""

    __tablename__ = "bookmaker_license"
    __table_args__ = (
        Index("ix_bookmaker_license_pit", "bookmaker_id", "valid_from", "id"),
        CheckConstraint(
            "(regime = 'SIMULATION' AND status = 'SIMULATED_ACTIVE') OR "
            "(regime = 'ADM' AND status IN ('VERIFIED_ACTIVE', 'VERIFIED_INACTIVE', 'NOT_LICENSED', 'UNVERIFIED'))",
            name="regime_status"),
        CheckConstraint(
            "status NOT IN ('VERIFIED_ACTIVE', 'VERIFIED_INACTIVE') OR "
            "(verified_at IS NOT NULL AND verified_by IS NOT NULL AND document_ref IS NOT NULL)",
            name="verified_has_evidence"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    regime: Mapped[str] = mapped_column(enum_type(LicenseRegime, "regime"))
    status: Mapped[str] = mapped_column(enum_type(LicenseStatus, "status"))
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    document_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(String(256))
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class BookmakerRoleAssignment(Base):
    """Ruolo nel motore (ADR-013). PLAYABLE richiede una licenza VERIFIED_ACTIVE o SIMULATED_ACTIVE (trigger)."""

    __tablename__ = "bookmaker_role"
    __table_args__ = (Index("ix_bookmaker_role_pit", "bookmaker_id", "valid_from", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    role: Mapped[str] = mapped_column(enum_type(BookmakerRole, "role"))
    reason: Mapped[str] = mapped_column(String(256))
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class BookmakerOperationalNote(Base):
    """Disponibilità operativa dichiarata dall'utente (ADR-013). Nessuna riga ⇒ UNKNOWN."""

    __tablename__ = "bookmaker_operational_note"
    __table_args__ = (Index("ix_bookmaker_operational_note_pit", "bookmaker_id", "valid_from", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    availability: Mapped[str] = mapped_column(enum_type(OperationalAvailability, "availability"))
    declared_by: Mapped[str] = mapped_column(String(128))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_from: Mapped[datetime] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


# --------------------------------------------------------------------------------------------
# F1 — opportunità e valutazioni (F1_PLAN §6, M10, M14)
# --------------------------------------------------------------------------------------------


class ArbOpportunity(Base):
    """Istanza di un'opportunità: aperta finché non diventa EXPIRED. Al più un'istanza aperta per chiave."""

    __tablename__ = "arb_opportunity"
    __table_args__ = (
        Index("uq_arb_opportunity_open_key", "opportunity_key", unique=True,
              sqlite_where=text("status = 'OPEN'"), postgresql_where=text("status = 'OPEN'")),
        Index("ix_arb_opportunity_key", "opportunity_key", "id"),
        CheckConstraint("context = 'SIMULATION'", name="context_simulation"),
        CheckConstraint("(status = 'EXPIRED') = (expired_at IS NOT NULL)", name="expired_consistent"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    opportunity_key: Mapped[str] = mapped_column(String(64))
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"))
    market: Mapped[str] = mapped_column(enum_type(MarketType, "market"))
    period: Mapped[str] = mapped_column(enum_type(Period, "period"))
    structure: Mapped[str] = mapped_column(enum_type(Structure, "structure"))
    status: Mapped[str] = mapped_column(enum_type(OpportunityStatus, "status"))
    context: Mapped[str] = mapped_column(enum_type(EvaluationContext, "context"))
    legs: Mapped[list] = mapped_column(json_type())  # [(bookmaker, selezione, lato)] in ordine canonico
    opened_at: Mapped[datetime] = mapped_column(UTCDateTime())
    expired_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class ArbEvaluation(Base):
    """Valutazione di un'opportunità (append-only). Una decisione R1 per valutazione."""

    __tablename__ = "arb_evaluation"
    __table_args__ = (
        Index("ix_arb_evaluation_opportunity", "opportunity_id", "decision_at", "id"),
        CheckConstraint("context = 'SIMULATION'", name="context_simulation"),
        CheckConstraint("real_world_eligible IS FALSE", name="not_real_world_eligible"),
        CheckConstraint("class NOT IN ('VALIDATED_ARB', 'SUSPICIOUS_ARB') OR "
                        "(gross_positive IS TRUE AND net_positive IS TRUE)", name="class_requires_gross_and_net"),
        CheckConstraint("capital_units IS NULL OR CAST(capital_units AS NUMERIC) <= CAST(total_stake_target AS NUMERIC)",
                        name="capital_within_target"),
        CheckConstraint("CAST(total_stake_target AS NUMERIC) = 100", name="total_stake_target_fixed"),
        CheckConstraint("(net_min_profit IS NULL) = (capital_units IS NULL)", name="profit_with_capital"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    decision_id: Mapped[int] = mapped_column(ForeignKey("decision.id"), unique=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("arb_opportunity.id"))
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycle.id"), nullable=True)
    decision_at: Mapped[datetime] = mapped_column(UTCDateTime())
    structure: Mapped[str] = mapped_column(enum_type(Structure, "structure"))
    context: Mapped[str] = mapped_column(enum_type(EvaluationContext, "context"))
    real_world_eligible: Mapped[bool] = mapped_column(Boolean)
    gross_positive: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    gross_t: Mapped[str | None] = mapped_column(String(128), nullable=True)  # razionale esatto "p/q"
    net_positive: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    net_t: Mapped[str | None] = mapped_column(String(128), nullable=True)  # ottimo continuo "p/q"
    net_min_profit: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)  # su puntate arrotondate
    capital_units: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)  # K̂
    total_stake_target: Mapped[Decimal] = mapped_column(DecimalType())  # T = 100
    roi: Mapped[str | None] = mapped_column(String(128), nullable=True)  # P̂_min / K̂ esatto "p/q"
    arb_class: Mapped[str] = mapped_column("class", enum_type(ArbClass, "class"))
    class_reason: Mapped[str] = mapped_column(enum_type(ClassReason, "class_reason"))
    checks: Mapped[dict] = mapped_column(json_type())
    flags: Mapped[list] = mapped_column(json_type())
    warnings: Mapped[list] = mapped_column(json_type())
    certificate: Mapped[dict | None] = mapped_column(json_type(), nullable=True)
    rounding: Mapped[dict | None] = mapped_column(json_type(), nullable=True)  # candidati, K̂, motivi di esclusione
    candidates_excluded_by_k_top: Mapped[int] = mapped_column(Integer)
    open_instance_before: Mapped[bool] = mapped_column(Boolean)
    missing_slots: Mapped[list] = mapped_column(json_type())
    payload_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class ArbLeg(Base):
    """Gamba di una valutazione: versione esatta della quota (fact_uid), puntata, liability (M14)."""

    __tablename__ = "arb_leg"
    __table_args__ = (UniqueConstraint("evaluation_id", "leg_index"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("arb_evaluation.id"))
    leg_index: Mapped[int] = mapped_column(Integer)
    fact_uid: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), ForeignKey("fact_registry.fact_uid"))
    bookmaker_id: Mapped[int] = mapped_column(ForeignKey("bookmaker.id"))
    selection: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(enum_type(Side, "side"))
    odds: Mapped[Decimal] = mapped_column(DecimalType())
    stake_continuous: Mapped[str | None] = mapped_column(String(128), nullable=True)
    stake: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    liability: Mapped[Decimal | None] = mapped_column(DecimalType(), nullable=True)
    fee_schedule_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ruleset_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stake_step_status: Mapped[str] = mapped_column(enum_type(KnownStatus, "stake_step_status"))
    min_stake_status: Mapped[str] = mapped_column(enum_type(KnownStatus, "min_stake_status"))


class ArbScenarioResult(Base):
    """G, F_op, F_mkt e N per scenario sulle puntate arrotondate (M14, AC-F1-06)."""

    __tablename__ = "arb_scenario_result"
    __table_args__ = (UniqueConstraint("evaluation_id", "scenario"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("arb_evaluation.id"))
    scenario: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))  # MAIN / IRREGULAR
    gross: Mapped[Decimal] = mapped_column(DecimalType())
    fee_op: Mapped[Decimal] = mapped_column(DecimalType())
    fee_mkt: Mapped[Decimal] = mapped_column(DecimalType())
    net: Mapped[Decimal] = mapped_column(DecimalType())


class CyclePhaseMetric(Base):
    """Metriche della fase decisionale (M15): conteggi e tempi, salvati con la fase."""

    __tablename__ = "cycle_phase_metric"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycle.id"))
    phase: Mapped[str] = mapped_column(String(32))
    metrics: Mapped[dict] = mapped_column(json_type())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


#: Tabelle F1 protette da trigger append-only (in aggiunta a quelle di F0).
F1_APPEND_ONLY_TABLES: tuple[str, ...] = (
    "settlement_ruleset", "fee_schedule", "bookmaker_capacity", "bookmaker_license", "bookmaker_role",
    "bookmaker_operational_note", "arb_evaluation", "arb_leg", "arb_scenario_result", "cycle_phase_metric",
)

#: Tabelle protette da trigger contro UPDATE e DELETE (ADR-008, ADR-025).
APPEND_ONLY_TABLES: tuple[str, ...] = (
    "fact_registry", *FACT_MODELS.keys(), "decision", "decision_input", "signal_version", "signal_transition",
    *F1_APPEND_ONLY_TABLES,
)
