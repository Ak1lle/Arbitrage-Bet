"""Registrazione F1 riga per riga, com'era prima di C1 (commit 716804e): conservata SOLO nei test.

`legacy_persist` e `legacy_record` sono copie testuali di `arbitrage/phase.py::persist` e di
`lineage/decisions.py::DecisionRecorder.record` al commit 716804e (adattamenti: `rec.record(...)` diventa
`legacy_record(rec, ...)`; nomi delle funzioni e indentazione delle firme). `legacy_persist_batch` ha la
firma di `phase.persist_batch` e registra le valutazioni una alla volta, nello stesso ordine: serve a
verificare che la registrazione in blocco produca esattamente le stesse righe (tests/integration/test_persist_batch_equivalence.py).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from football_quant.arbitrage.evaluate import Evaluation
from football_quant.arbitrage.phase import WorkItem, _dec
from football_quant.core.canonical import canonical_hash, canonical_json
from football_quant.core.enums import (
    ArbClass,
    DecisionKind,
    EvaluationContext,
    KnownStatus,
    OpportunityStatus,
    Reproducibility,
)
from football_quant.core.env import env_fingerprint
from football_quant.core.time import require_utc
from football_quant.db.models import (
    ArbEvaluation,
    ArbLeg,
    ArbOpportunity,
    ArbScenarioResult,
    Decision,
    DecisionInput,
)
from football_quant.lineage.composition import InputDescriptor, enforce_policies
from football_quant.lineage.decisions import DecisionRecorder, inputs_hash
from football_quant.lineage.facts import FactRef


def legacy_record(self: DecisionRecorder, session: Session, *, output: Any, created_at: datetime,
           cycle: tuple[int, int] | None = None) -> Decision:
    comp = enforce_policies([InputDescriptor(role, r.data_nature) for r, role in self.inputs], self.purpose)
    payload = canonical_json(output)
    decision = Decision(
        cycle_id=cycle[0] if cycle else None,
        fencing_token=cycle[1] if cycle else None,
        kind=self.kind,
        decision_at=self.decision_at,
        code_version=self.code_version,
        config_version_id=self.config_version_id,
        env_fingerprint=env_fingerprint(),
        reproducibility=self.reproducibility,
        seed=self.seed,
        inputs_hash=inputs_hash([(r.fact_uid, role) for r, role in self.inputs]),
        output_hash=canonical_hash(output),
        output_payload=payload,
        nature_composition=comp.as_dict(),
        created_at=require_utc(created_at),
    )
    session.add(decision)
    session.flush()
    for ref, role in self.inputs:
        session.add(DecisionInput(
            decision_id=decision.id, decision_at=self.decision_at, fact_uid=ref.fact_uid,
            available_at=ref.available_at, role=role, data_nature=ref.data_nature,
        ))
    session.flush()
    return decision


def legacy_persist(session: Session, item: WorkItem, ev: Evaluation, facts: dict[int, object], *, config_version_id: int,
                   bookmaker_ids: dict[str, int], cycle: tuple[int, int] | None, created_at: datetime) -> ArbEvaluation:
    inp = item.inp
    opp = item.opportunity
    if opp is None:
        opp = ArbOpportunity(opportunity_key=ev.opportunity_key, event_id=inp.event.event_id, market=inp.market,
                             period=inp.period, structure=ev.structure, status=OpportunityStatus.OPEN,
                             context=EvaluationContext.SIMULATION,
                             legs=[list(q.slot) for q in inp.legs], opened_at=inp.decision_at, expired_at=None)
        session.add(opp)
        session.flush()
    rec = DecisionRecorder(kind=DecisionKind.ARB_EVALUATION, decision_at=inp.decision_at,
                           reproducibility=Reproducibility.R1, config_version_id=config_version_id)
    for i, q in enumerate(inp.legs):
        rec.add_input(FactRef.of(facts[q.fact_uid]), f"LEG_{i}")
    if inp.event.fact_uid is not None:
        rec.add_input(FactRef.of(facts[inp.event.fact_uid]), "EVENT_STATE")
    for j, c in enumerate(inp.consensus):
        rec.add_input(FactRef.of(facts[c.fact_uid]), f"CONS_{j}")
    for j, r in enumerate(inp.jump_refs):
        rec.add_input(FactRef.of(facts[r.fact_uid]), f"JUMP_{j}")
    decision = legacy_record(rec, session, output=ev.payload, created_at=created_at, cycle=cycle)
    p = ev.payload
    row = ArbEvaluation(
        decision_id=decision.id, opportunity_id=opp.id, cycle_id=cycle[0] if cycle else None,
        decision_at=inp.decision_at, structure=ev.structure, context=EvaluationContext.SIMULATION,
        real_world_eligible=False, gross_positive=ev.gross_positive,
        gross_t=(p["gross"] or {}).get("t"), net_positive=ev.net_positive, net_t=(p["net"] or {}).get("t"),
        net_min_profit=_dec(ev.net_min_profit), capital_units=_dec(ev.capital_units),
        total_stake_target=Decimal(p["total_stake_target"]), roi=p["roi"], arb_class=ev.arb_class,
        class_reason=ev.class_reason, checks=p["checks"], flags=p["flags"], warnings=p["warnings"],
        certificate=(p["net"] or {}).get("certificate"), rounding=p["rounding"],
        candidates_excluded_by_k_top=item.excluded_by_k_top, open_instance_before=inp.open_instance,
        missing_slots=[list(s) for s in inp.missing_slots], payload_hash=decision.output_hash, created_at=created_at)
    session.add(row)
    session.flush()
    for leg in ev.legs:
        step = leg["stake_step"] or {}
        mn = leg["min_stake"] or {}
        session.add(ArbLeg(
            evaluation_id=row.id, leg_index=leg["index"], fact_uid=leg["fact_uid"],
            bookmaker_id=bookmaker_ids[leg["bookmaker"]], selection=leg["selection"], side=leg["side"],
            odds=Decimal(leg["odds"]), stake_continuous=leg["stake_continuous"], stake=_dec(leg["stake"]),
            liability=_dec(leg["liability"]), fee_schedule_code=leg["fee_schedule"], ruleset_code=leg["ruleset"],
            stake_step_status=step.get("status", KnownStatus.UNKNOWN.value),
            min_stake_status=mn.get("status", KnownStatus.UNKNOWN.value)))
    for sc in ev.scenarios:
        session.add(ArbScenarioResult(evaluation_id=row.id, scenario=sc["scenario"], kind=sc["kind"],
                                      gross=Decimal(sc["gross"]), fee_op=Decimal(sc["fee_op"]),
                                      fee_mkt=Decimal(sc["fee_mkt"]), net=Decimal(sc["net"])))
    if ev.arb_class == ArbClass.EXPIRED_ARB:
        opp.status, opp.expired_at = OpportunityStatus.EXPIRED, inp.decision_at
    session.flush()
    return row



def legacy_persist_batch(session: Session, done: list[tuple[WorkItem, Evaluation]], facts: dict[int, object], *,
                         config_version_id: int, bookmaker_ids: dict[str, int], cycle: tuple[int, int] | None,
                         created_at: datetime) -> None:
    for item, ev in done:
        legacy_persist(session, item, ev, facts, config_version_id=config_version_id, bookmaker_ids=bookmaker_ids,
                       cycle=cycle, created_at=created_at)
