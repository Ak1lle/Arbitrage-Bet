"""Scenario ricco e deterministico per i test F1 su database (dati di test SIMULATED).

Solo interi da `random.Random.randrange` (stabile tra versioni di Python): nessun float entra nei dati.
Profili misti, incluse gambe con passo o minimo UNKNOWN (dati di test E7u), exchange con LAY,
quote obsolete e sospese; due cicli decisionali (T0 e T0 + 60 s) con nuove versioni delle quote.
"""

from __future__ import annotations

import random
from datetime import timedelta

from sqlalchemy import select

from football_quant.core.canonical import canonical_hash
from football_quant.core.enums import QuoteAvailability, Side
from football_quant.db.models import ArbEvaluation
from tests.f1_db_helpers import T0, new_event, prof, quote, run, set_ruleset, setup_world

RICH_PROFILES = [
    prof("SIM_A", step="0.01"), prof("SIM_B", step="0.5", min_stake="2"), prof("SIM_C"), prof("SIM_D", step="0.1"),
    prof("SIM_E", step=None), prof("SIM_F", min_stake=None), prof("SIM_X", "EXCHANGE", step="0.01"),
]
FAIR = {"HOME": 230, "DRAW": 340, "AWAY": 360}  # quote "eque" in centesimi
T1 = T0 + timedelta(seconds=60)
POISON_AT = T1 + timedelta(seconds=1)  # dopo entrambe le decisioni


def _odds(r: random.Random, sel: str) -> str:
    cents = FAIR[sel] * (1000 + r.randrange(-60, 50)) // 1000
    return f"{cents // 100}.{cents % 100:02d}"


def _quotes(s, fw, ev, r: random.Random, at, poison_at=None, poison_odds="50.00"):
    for p in RICH_PROFILES:
        for sel in FAIR:
            age = 150 if r.randrange(10) == 0 else 1 + r.randrange(40)
            avail = QuoteAvailability.SUSPENDED if r.randrange(20) == 0 else QuoteAvailability.OPEN
            o = _odds(r, sel)
            quote(s, fw, ev, p.code, sel, o, at=at, age_s=age, availability=avail)
            if p.kind == "EXCHANGE":
                lay_cents = int(o.replace(".", "")) + 2 + r.randrange(5)
                quote(s, fw, ev, p.code, sel, f"{lay_cents // 100}.{lay_cents % 100:02d}", side=Side.LAY, at=at,
                      age_s=age, liquidity=str(20 + r.randrange(400)))
            if poison_at is not None:  # quota futura "avvelenata": mai visibile a decision_at
                quote(s, fw, ev, p.code, sel, poison_odds, available_at=poison_at)


#: Variante a ruleset misti (ADR-033): due ruleset completi diversi e uno incompleto (dati di test).
MIXED_RULESETS = {"SIM_B": {"code": "SIM_RS_ALT", "postponement_deadline_hours": 72},
                  "SIM_D": {"code": "SIM_RS_ALT", "postponement_deadline_hours": 72},
                  "SIM_F": {"abandonment_rule": None}}


def build_rich(db, seed: int = 7, *, events: int = 4, poison: str | None = None, mixed_rulesets: bool = False) -> None:
    """`poison`: quota delle versioni future inserite accanto a ogni quota (None = nessuna).
    `mixed_rulesets`: SIM_B e SIM_D con un ruleset completo diverso, SIM_F con ruleset incompleto."""
    r = random.Random(seed)
    with db.sf() as s, s.begin():
        fw = setup_world(s, RICH_PROFILES)
        if mixed_rulesets:
            for code, overrides in MIXED_RULESETS.items():
                set_ruleset(s, fw, code, **overrides)
        evs = [new_event(s, fw, f"E{i}", home=2 * (i % 2), away=2 * (i % 2) + 1) for i in range(events)]
        for ev in evs:
            _quotes(s, fw, ev, r, T0, POISON_AT if poison else None, poison)
    run(db, T0)
    with db.sf() as s, s.begin():
        for ev in evs[: events // 2 + 1]:
            _quotes(s, fw, ev, r, T1, POISON_AT + timedelta(seconds=1) if poison else None, poison)
    run(db, T1)


def digest(db) -> tuple[str, list[str], dict[str, int]]:
    with db.sf() as s:
        rows = list(s.scalars(select(ArbEvaluation).order_by(ArbEvaluation.id)))
        hashes = [e.payload_hash for e in rows]
        classes: dict[str, int] = {}
        for e in rows:
            classes[f"{e.arb_class}/{e.class_reason}"] = classes.get(f"{e.arb_class}/{e.class_reason}", 0) + 1
    return canonical_hash(hashes), hashes, dict(sorted(classes.items()))
