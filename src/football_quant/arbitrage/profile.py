"""Configurazione dei bookmaker valida a `decision_at` e profilo SIMULATION di riferimento F1.

Lettura point-in-time: per ogni (bookmaker, chiave) vale l'ultima riga con `valid_from ≤ decision_at`
e `created_at ≤ decision_at`; a parità l'id maggiore. Nessuna riga ⇒ valore assente (UNKNOWN), mai un
default: il motore riceve `None` e produce il controllo UNKNOWN corrispondente (ADR-022, ADR-013).

Il profilo SIMULATION F1 (12 bookmaker `SIM_F1_*`, 10 BOOKMAKER e 2 EXCHANGE) dichiara **dati di
configurazione**, non costanti del motore: ruleset identico in regime SIMULATION, fee, passo e minimo
KNOWN in `SIM_UNITS`, licenza `SIMULATED_ACTIVE`, ruolo PLAYABLE, disponibilità AVAILABLE.
Sono valori simulati: non descrivono alcun bookmaker reale.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.arbitrage.capacity import SIM_UNITS
from football_quant.arbitrage.inputs import BookmakerConfig
from football_quant.core.decimal import canonical_decimal
from football_quant.core.enums import (
    BookmakerKind,
    BookmakerRole,
    CapacityKind,
    FeeBasis,
    KnownStatus,
    LicenseRegime,
    LicenseStatus,
    MarketType,
    OperationalAvailability,
    Period,
    RulesetVerification,
    Side,
)
from football_quant.core.time import require_utc
from football_quant.db.models import (
    Bookmaker,
    BookmakerCapacity,
    BookmakerLicense,
    BookmakerOperationalNote,
    BookmakerRoleAssignment,
    FeeSchedule,
    MarketDef,
    SettlementRuleset,
)
from football_quant.providers.simulated import SIM_F1_BOOKMAKERS

PROFILE_SOURCE = "profilo SIMULATION F1 (dati simulati, nessun bookmaker reale)"


def _dec(v: Decimal | None) -> str | None:
    return None if v is None else canonical_decimal(v)


def _latest(rows, key):
    """Ultima riga per chiave secondo (valid_from, id)."""
    out = {}
    for r in rows:
        k = key(r)
        cur = out.get(k)
        if cur is None or (r.valid_from, r.id) > (cur.valid_from, cur.id):
            out[k] = r
    return out


def _pit(session: Session, model, decision_at: datetime):
    return session.scalars(select(model).where(model.valid_from <= decision_at, model.created_at <= decision_at))


def ruleset_dict(r: SettlementRuleset) -> dict:
    return {"code": r.code, "verification_status": r.verification_status, "period": r.period,
            "extra_time_included": r.extra_time_included, "postponement_rule": r.postponement_rule,
            "postponement_deadline_hours": r.postponement_deadline_hours, "abandonment_rule": r.abandonment_rule,
            "abandonment_threshold_minutes": r.abandonment_threshold_minutes, "push_rule": r.push_rule}


def fee_dict(f: FeeSchedule) -> dict:
    return {"code": f.code, "basis": f.basis, "rate": _dec(f.rate), "stake_fee_on_void": f.stake_fee_on_void,
            "min_fee": _dec(f.min_fee)}


def capacity_dict(c: BookmakerCapacity) -> dict:
    return {"value": _dec(c.value), "denomination": c.denomination, "status": c.status, "source": c.source}


def load_bookmaker_configs(session: Session, decision_at: datetime, market: str, period: str) -> dict[str, BookmakerConfig]:
    decision_at = require_utc(decision_at)
    bks = {b.id: b for b in session.scalars(select(Bookmaker).order_by(Bookmaker.id))}
    rules = _latest((r for r in _pit(session, SettlementRuleset, decision_at) if r.market == market and r.period == period),
                    lambda r: r.bookmaker_id)
    fees = _latest((f for f in _pit(session, FeeSchedule, decision_at) if f.market == market and f.period == period),
                   lambda f: (f.bookmaker_id, f.side))
    caps = _latest(_pit(session, BookmakerCapacity, decision_at), lambda c: (c.bookmaker_id, c.kind))
    lic = _latest(_pit(session, BookmakerLicense, decision_at), lambda x: x.bookmaker_id)
    roles = _latest(_pit(session, BookmakerRoleAssignment, decision_at), lambda x: x.bookmaker_id)
    ops = _latest(_pit(session, BookmakerOperationalNote, decision_at), lambda x: x.bookmaker_id)
    out: dict[str, BookmakerConfig] = {}
    for bid, b in bks.items():
        lic_row = lic.get(bid)
        out[b.code] = BookmakerConfig(
            code=b.code, kind=b.kind, nature=b.nature,
            role=roles[bid].role if bid in roles else None,
            license_regime=lic_row.regime if lic_row else None,
            license_status=lic_row.status if lic_row else None,
            operational=ops[bid].availability if bid in ops else OperationalAvailability.UNKNOWN.value,
            ruleset=ruleset_dict(rules[bid]) if bid in rules else None,
            fees={s.value: fee_dict(fees[(bid, s.value)]) if (bid, s.value) in fees else None for s in Side},
            capacity={k.value: capacity_dict(caps[(bid, k.value)]) if (bid, k.value) in caps else None
                      for k in CapacityKind},
        )
    return out


def enabled_markets(session: Session) -> list[tuple[str, str]]:
    return [(m.market, m.period) for m in session.scalars(
        select(MarketDef).where(MarketDef.enabled.is_(True)).order_by(MarketDef.market, MarketDef.period))]


# --------------------------------------------------------------------------------------------
# Profilo SIMULATION di riferimento F1
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SimBookmakerProfile:
    code: str
    name: str
    kind: str
    stake_step: str | None  # None solo nei dati di test dedicati (E7u): riga UNKNOWN dichiarata
    min_stake: str | None
    max_stake: str | None
    fee_back: tuple[str, str]  # (base, aliquota)
    fee_lay: tuple[str, str] | None


def _sim_profile(i: int, code: str, name: str, kind: str) -> SimBookmakerProfile:
    if kind == BookmakerKind.EXCHANGE.value:
        rate = ("0.05", "0.02")[i % 2]
        return SimBookmakerProfile(code, name, kind, "0.01", "2", None, (FeeBasis.NET_MARKET_WINNINGS.value, rate),
                                   (FeeBasis.NET_MARKET_WINNINGS.value, rate))
    return SimBookmakerProfile(code, name, kind, "0.01" if i % 2 == 0 else "0.5", "1" if (i + 1) % 3 else "2", None,
                               (FeeBasis.NONE.value, "0"), None)


SIM_F1_PROFILE: tuple[SimBookmakerProfile, ...] = tuple(
    _sim_profile(i, code, name, kind) for i, (code, name, kind) in enumerate(SIM_F1_BOOKMAKERS))
SIM_F1_RULESET = {"code": "SIM_F1_RS_1X2_FT", "verification_status": RulesetVerification.SIMULATION.value,
                  "extra_time_included": False, "postponement_rule": "VOID", "postponement_deadline_hours": 48,
                  "abandonment_rule": "VOID", "abandonment_threshold_minutes": 90, "push_rule": "NOT_APPLICABLE"}


def seed_f1_sim_profile(session: Session, valid_from: datetime, profile=SIM_F1_PROFILE) -> list[int]:
    """Inserisce bookmaker e configurazione simulata (idempotente sui bookmaker; righe versionate)."""
    valid_from = require_utc(valid_from)
    ids = []
    for p in profile:
        b = session.scalar(select(Bookmaker).where(Bookmaker.code == p.code))
        if b is None:
            b = Bookmaker(code=p.code, name=p.name, kind=p.kind,
                          stake_step=None if p.stake_step is None else Decimal(p.stake_step),
                          stake_step_status=KnownStatus.UNKNOWN if p.stake_step is None else KnownStatus.KNOWN,
                          min_stake=None if p.min_stake is None else Decimal(p.min_stake),
                          min_stake_status=KnownStatus.UNKNOWN if p.min_stake is None else KnownStatus.KNOWN)
            session.add(b)
            session.flush()
        elif session.scalar(select(BookmakerLicense.id).where(BookmakerLicense.bookmaker_id == b.id)) is not None:
            ids.append(b.id)
            continue  # profilo già presente
        ids.append(b.id)
        common = dict(bookmaker_id=b.id, valid_from=valid_from, created_at=valid_from)
        session.add(SettlementRuleset(market=MarketType.MATCH_1X2, period=Period.FT_REGULAR, source=PROFILE_SOURCE,
                                      **SIM_F1_RULESET, **common))
        sides = [(Side.BACK, p.fee_back)] + ([(Side.LAY, p.fee_lay)] if p.fee_lay else [])
        for side, (basis, rate) in sides:
            session.add(FeeSchedule(code=f"SIM_FEE_{basis}_{rate}", side=side, market=MarketType.MATCH_1X2,
                                    period=Period.FT_REGULAR, basis=basis, rate=Decimal(rate), stake_fee_on_void=None,
                                    min_fee=Decimal(0), verification_status=RulesetVerification.SIMULATION,
                                    source=PROFILE_SOURCE, **common))
        for kind, value in ((CapacityKind.STAKE_STEP, p.stake_step), (CapacityKind.MIN_STAKE, p.min_stake)):
            known = value is not None
            session.add(BookmakerCapacity(kind=kind, value=Decimal(value) if known else None,
                                          denomination=SIM_UNITS if known else None,
                                          status=KnownStatus.KNOWN if known else KnownStatus.UNKNOWN,
                                          source=PROFILE_SOURCE, **common))
        if p.max_stake is not None:
            session.add(BookmakerCapacity(kind=CapacityKind.MAX_STAKE, value=Decimal(p.max_stake),
                                          denomination=SIM_UNITS, status=KnownStatus.KNOWN, source=PROFILE_SOURCE,
                                          **common))
        session.add(BookmakerLicense(regime=LicenseRegime.SIMULATION, status=LicenseStatus.SIMULATED_ACTIVE,
                                     source=PROFILE_SOURCE, **common))
        session.flush()  # il trigger del ruolo legge la licenza
        session.add(BookmakerRoleAssignment(role=BookmakerRole.PLAYABLE, reason="profilo simulato F1", **common))
        session.add(BookmakerOperationalNote(availability=OperationalAvailability.AVAILABLE,
                                             declared_by="profilo simulato F1", note=None, **common))
    session.flush()
    return ids
