"""Ricostruzione R1 di una valutazione dalla lineage (ADR-025, AC-F1-06, AC-F1-20).

Usa solo ciò che la decisione ha registrato: input (fact_uid e ruolo), `config_version` (soglie,
configurazione dei bookmaker, unit_value), `decision_at`, e i due dati di stato salvati con la
valutazione (istanza aperta prima, gambe mancanti). Riesegue `evaluate` e confronta byte per byte il
JSON canonico con l'output salvato.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.arbitrage.config import Thresholds
from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.inputs import BookmakerConfig, CombinationInput, EventView, QuoteView
from football_quant.core.canonical import canonical_json
from football_quant.db.models import (
    ArbEvaluation,
    ArbOpportunity,
    Bookmaker,
    ConfigVersion,
    Decision,
    DecisionInput,
    EventStateFact,
    OddsQuoteFact,
)


@dataclass(frozen=True)
class RebuildResult:
    evaluation_id: int
    identical: bool
    stored: str
    rebuilt: str


def _indexed(inputs, prefix: str) -> list[int]:
    items = [(int(i.role[len(prefix):]), i.fact_uid) for i in inputs if i.role.startswith(prefix)]
    return [uid for _, uid in sorted(items)]


def rebuild_input(session: Session, evaluation_id: int) -> tuple[CombinationInput, Decision]:
    row = session.get(ArbEvaluation, evaluation_id)
    decision = session.get(Decision, row.decision_id)
    opp = session.get(ArbOpportunity, row.opportunity_id)
    content = session.get(ConfigVersion, decision.config_version_id).content
    inputs = list(session.scalars(select(DecisionInput).where(DecisionInput.decision_id == decision.id)))
    codes = {b.id: b.code for b in session.scalars(select(Bookmaker))}

    def quotes(uids: list[int]) -> tuple[QuoteView, ...]:
        facts = {f.fact_uid: f for f in session.scalars(select(OddsQuoteFact).where(OddsQuoteFact.fact_uid.in_(uids)))}
        return tuple(QuoteView.of(facts[u], codes[facts[u].bookmaker_id]) for u in uids)

    state_uid = [i.fact_uid for i in inputs if i.role == "EVENT_STATE"]
    state = session.get(EventStateFact, state_uid[0]) if state_uid else None
    configs = {code: BookmakerConfig.from_dict(d) for code, d in content["bookmakers"].items()}
    inp = CombinationInput(
        decision_at=decision.decision_at, event=EventView.of(opp.event_id, state), market=opp.market,
        period=opp.period, legs=quotes(_indexed(inputs, "LEG_")), bookmakers=configs,
        thresholds=Thresholds.from_config(content["thresholds"]["f1_hypothesis"]),
        unit_values=dict(content["unit_values"]), consensus=quotes(_indexed(inputs, "CONS_")),
        jump_refs=quotes(_indexed(inputs, "JUMP_")), open_instance=row.open_instance_before,
        missing_slots=tuple(tuple(s) for s in row.missing_slots))
    return inp, decision


def rebuild_evaluation(session: Session, evaluation_id: int) -> RebuildResult:
    inp, decision = rebuild_input(session, evaluation_id)
    ev = evaluate(inp)
    rebuilt = "" if ev is None else canonical_json(ev.payload)
    return RebuildResult(evaluation_id, rebuilt == decision.output_payload, decision.output_payload, rebuilt)
