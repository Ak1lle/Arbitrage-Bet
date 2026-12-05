"""Query point-in-time (ADR-007): unico accesso dei motori alle tabelle di fatti.

as_of(T) restituisce, per ogni chiave logica, l'ultima versione con available_at ≤ T
(parità risolta da fact_uid). I filtri ammessi riguardano solo colonne della chiave logica:
filtrare su altri attributi prima della finestra cambierebbe la semantica (si otterrebbe una
versione superata invece di quella corrente).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from football_quant.core.enums import AvailabilityBasis, QualityFlag, TimePrecision
from football_quant.core.time import end_of_utc_day, require_utc
from football_quant.db.models import EventStateFact, FactProvenance, OddsQuoteFact, ResultFact
from football_quant.lineage.facts import FactRef


class InvalidFilterError(ValueError):
    pass


def as_of(session: Session, model: type[FactProvenance], decision_at: datetime,
          key_filters: dict[str, Iterable] | None = None) -> list[FactProvenance]:
    decision_at = require_utc(decision_at)
    key_cols = [getattr(model, c) for c in model.__logical_key__]
    conditions = [model.available_at <= decision_at]
    for col, values in (key_filters or {}).items():
        if col not in model.__logical_key__:
            raise InvalidFilterError(f"{col!r} non fa parte della chiave logica di {model.__tablename__}")
        conditions.append(getattr(model, col).in_(list(values)))
    rn = func.row_number().over(partition_by=key_cols,
                                order_by=(model.available_at.desc(), model.fact_uid.desc())).label("rn")
    sub = select(model.fact_uid.label("uid"), rn).where(*conditions).subquery()
    stmt = select(model).join(sub, sub.c.uid == model.fact_uid).where(sub.c.rn == 1).order_by(model.fact_uid)
    return list(session.scalars(stmt))


class PointInTimeRepository:
    """Facciata usata dai motori: restituisce fatti e riferimenti per la lineage."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def odds(self, decision_at: datetime, event_ids: Sequence[int] | None = None) -> list[OddsQuoteFact]:
        return as_of(self.session, OddsQuoteFact, decision_at, {"event_id": event_ids} if event_ids is not None else None)

    def event_states(self, decision_at: datetime, event_ids: Sequence[int] | None = None) -> list[EventStateFact]:
        return as_of(self.session, EventStateFact, decision_at, {"event_id": event_ids} if event_ids is not None else None)

    def results(self, decision_at: datetime, event_ids: Sequence[int] | None = None) -> list[ResultFact]:
        return as_of(self.session, ResultFact, decision_at, {"event_id": event_ids} if event_ids is not None else None)

    def market_odds(self, decision_at: datetime, market: str, period: str) -> list[OddsQuoteFact]:
        """Quote correnti a decision_at per un mercato e un periodo (filtri sulla chiave logica)."""
        return as_of(self.session, OddsQuoteFact, decision_at, {"market": [market], "period": [period]})

    def odds_row_count(self) -> int:
        return self.session.scalar(select(func.count()).select_from(OddsQuoteFact))

    def recorded_odds(self, fact_uids: Sequence[int]) -> dict[int, OddsQuoteFact]:
        """Versioni esatte registrate nella lineage di una decisione (ricostruzione R1)."""
        if not fact_uids:
            return {}
        stmt = select(OddsQuoteFact).where(OddsQuoteFact.fact_uid.in_(list(fact_uids)))
        return {f.fact_uid: f for f in self.session.scalars(stmt)}

    def recorded_event_state(self, fact_uid: int) -> EventStateFact | None:
        return self.session.get(EventStateFact, fact_uid)

    @staticmethod
    def ref(fact: FactProvenance) -> FactRef:
        return FactRef.of(fact)


@dataclass(frozen=True)
class UsabilityPolicy:
    day_publication_lag_s: float
    allow_assumed_availability: bool = False


def decision_blockers(fact: FactProvenance, decision_at: datetime, policy: UsabilityPolicy) -> list[str]:
    """Motivi per cui un fatto restituito da as_of NON può contribuire a una decisione (ADR-020)."""
    decision_at = require_utc(decision_at)
    reasons: list[str] = []
    if fact.available_at > decision_at:
        reasons.append("NOT_YET_AVAILABLE")
    if QualityFlag.CLOCK_SKEW in (fact.quality_flags or []):
        reasons.append("CLOCK_SKEW")
    if fact.time_precision == TimePrecision.UNKNOWN:
        reasons.append("TIME_PRECISION_UNKNOWN")
    if fact.time_precision == TimePrecision.DAY:
        ref = fact.observed_at or fact.available_at
        usable_from = end_of_utc_day(ref) + timedelta(seconds=policy.day_publication_lag_s)
        if decision_at < usable_from:
            reasons.append("DAY_PRECISION_NOT_YET_USABLE")
    if fact.availability_basis == AvailabilityBasis.ASSUMED and not policy.allow_assumed_availability:
        reasons.append("ASSUMED_AVAILABILITY_NOT_ALLOWED")
    return reasons
