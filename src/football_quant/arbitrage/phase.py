"""Fase decisionale F1 sotto lease (F1_PLAN M10, M11, M14, M15; ADR-025, ADR-032).

Tutta la fase gira in **una sola transazione con fencing**:
1. `decision_at` = orologio del ciclo; tutte le letture sono `as_of(decision_at)` (le quote inserite
   durante il calcolo non sono visibili: hanno `available_at > decision_at`);
2. configurazione dei bookmaker valida a `decision_at` e soglie (UNCALIBRATED_HYPOTHESIS) salvate in
   una `config_version` referenziata da ogni decisione;
3. istanze aperte rivalutate esplicitamente con le loro gambe (gamba mancante ⇒ EXPIRED / LEG_UNAVAILABLE);
4. combinazioni nuove dal pool (K_top), escluse quelle con un'istanza già aperta;
5. per ogni valutazione: una `decision` R1 con input LEG_i, EVENT_STATE, CONS_j, JUMP_j; righe
   `arb_evaluation`, `arb_leg`, `arb_scenario_result`; apertura o chiusura dell'istanza. Le righe di un
   mercato sono registrate in blocco dopo le valutazioni (`persist_batch`): stessi valori e stessi id
   della registrazione per valutazione, verificato da tests/integration/test_persist_batch_equivalence.py;
6. metriche in `cycle_phase_metric`.

Budget: controllato prima di ogni combinazione e prima del commit. Superato ⇒ `DecisionBudgetExceeded`,
rollback dell'intera transazione (nessuna valutazione salvata, istanze aperte invariate), ciclo FAILED
con `DECISION_BUDGET_EXCEEDED`. Un errore qualsiasi ha lo stesso effetto: nessuna valutazione parziale.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from football_quant.arbitrage.config import Thresholds, thresholds_block
from football_quant.arbitrage.evaluate import Evaluation, evaluate
from football_quant.arbitrage.inputs import CombinationInput, EventView, QuoteView
from football_quant.arbitrage.opportunities import opportunity_key
from football_quant.arbitrage.pool import combinations, leg_eligible
from football_quant.arbitrage.profile import enabled_markets, load_bookmaker_configs
from football_quant.arbitrage.structures import LegShape, classify_structure
from football_quant.core.canonical import canonical_hash
from football_quant.core.enums import (
    ArbClass,
    DecisionKind,
    EvaluationContext,
    EventPhase,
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
    Bookmaker,
    ConfigVersion,
    CyclePhaseMetric,
    Decision,
    DecisionInput,
)
from football_quant.lineage.decisions import DecisionRecorder
from football_quant.lineage.facts import FactRef
from football_quant.markets.spec import F1_ENABLED_MARKETS
from football_quant.repository.pit import PointInTimeRepository

PHASE_NAME = "arbitrage"
BUDGET_ERROR = "DECISION_BUDGET_EXCEEDED"


class DecisionBudgetExceeded(RuntimeError):
    def __init__(self, elapsed: float, budget: float) -> None:
        super().__init__(f"{BUDGET_ERROR}: {elapsed:.3f} s > {budget} s")
        self.elapsed, self.budget = elapsed, budget


@dataclass
class PhaseReport:
    decision_at: str
    markets: list[list[str]] = field(default_factory=list)
    quotes_read: int = 0
    jump_reference_rows: int = 0  # versioni a decision_at − finestra di salto
    odds_history_rows: int = 0  # righe della tabella delle quote (storico da cui legge as_of)
    combinations: int = 0
    open_reevaluated: int = 0
    evaluations: int = 0
    opened: int = 0
    expired: int = 0
    programs: int = 0
    pivots: int = 0
    candidates: int = 0
    by_class: dict[str, int] = field(default_factory=dict)
    elapsed_s: float = 0.0  # fino a prima del commit (il chiamante misura anche il commit)
    # Scomposizione del tempo (solo osservabilità, ADR-032): letture point-in-time e formazione del lavoro,
    # valutazioni pure, scritture (persist e flush). Nessun effetto su valutazioni, payload o lineage.
    read_s: float = 0.0
    evaluate_s: float = 0.0
    persist_s: float = 0.0

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------------------------
# Configurazione
# --------------------------------------------------------------------------------------------


def config_content(th: Thresholds, market: str, period: str, configs, unit_values: dict[str, str]) -> dict:
    return {"kind": "F1_ARB_CONFIG", "market": market, "period": period, "thresholds": thresholds_block(th),
            "unit_values": dict(sorted(unit_values.items())),
            "bookmakers": {code: configs[code].as_dict() for code in sorted(configs)}}


def ensure_config_version(session: Session, content: dict, created_at: datetime) -> ConfigVersion:
    h = canonical_hash(content)
    cv = session.scalar(select(ConfigVersion).where(ConfigVersion.hash == h))
    if cv is None:
        cv = ConfigVersion(hash=h, content=content, created_at=created_at)
        session.add(cv)
        session.flush()
    return cv


# --------------------------------------------------------------------------------------------
# Input di una combinazione
# --------------------------------------------------------------------------------------------


@dataclass
class WorkItem:
    inp: CombinationInput
    excluded_by_k_top: int
    opportunity: ArbOpportunity | None


def consensus_for(legs: tuple[QuoteView, ...], pool: list[QuoteView]) -> tuple[QuoteView, ...]:
    """Quote correnti di altri bookmaker sulle stesse (selezione, lato) delle gambe, ordinate per fact_uid."""
    leg_bk = {(q.selection, q.side): q.bookmaker for q in legs}
    picked = {c.fact_uid: c for c in pool
              if (c.selection, c.side) in leg_bk and c.bookmaker != leg_bk[(c.selection, c.side)]}
    return tuple(picked[u] for u in sorted(picked))


def jump_refs_for(legs: tuple[QuoteView, ...], refs: dict[tuple, QuoteView]) -> tuple[QuoteView, ...]:
    out = [refs[(q.event_id, *q.slot)] for q in legs if (q.event_id, *q.slot) in refs]
    return tuple(sorted(out, key=lambda r: r.fact_uid))


def _key_of(event_id: int, market: str, period: str, legs: tuple[QuoteView, ...], configs) -> str:
    structure = classify_structure([LegShape(q.selection, q.side, configs[q.bookmaker].kind) for q in legs])
    return opportunity_key(event_id, market, period, structure, [q.slot for q in legs])


# --------------------------------------------------------------------------------------------
# Persistenza
# --------------------------------------------------------------------------------------------


def _dec(text: str | None) -> Decimal | None:
    return None if text is None else Decimal(text)


def _opportunity_values(item: WorkItem, ev: Evaluation) -> dict:
    inp = item.inp
    return {"opportunity_key": ev.opportunity_key, "event_id": inp.event.event_id, "market": inp.market,
            "period": inp.period, "structure": ev.structure, "status": OpportunityStatus.OPEN,
            "context": EvaluationContext.SIMULATION, "legs": [list(q.slot) for q in inp.legs],
            "opened_at": inp.decision_at, "expired_at": None}


def _recorder(item: WorkItem, facts: dict[int, object], config_version_id: int) -> DecisionRecorder:
    inp = item.inp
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
    return rec


def _evaluation_values(item: WorkItem, ev: Evaluation, *, decision_id: int, opportunity_id: int,
                       payload_hash: str, cycle: tuple[int, int] | None, created_at: datetime) -> dict:
    inp = item.inp
    p = ev.payload
    return {
        "decision_id": decision_id, "opportunity_id": opportunity_id, "cycle_id": cycle[0] if cycle else None,
        "decision_at": inp.decision_at, "structure": ev.structure, "context": EvaluationContext.SIMULATION,
        "real_world_eligible": False, "gross_positive": ev.gross_positive,
        "gross_t": (p["gross"] or {}).get("t"), "net_positive": ev.net_positive, "net_t": (p["net"] or {}).get("t"),
        "net_min_profit": _dec(ev.net_min_profit), "capital_units": _dec(ev.capital_units),
        "total_stake_target": Decimal(p["total_stake_target"]), "roi": p["roi"], "arb_class": ev.arb_class,
        "class_reason": ev.class_reason, "checks": p["checks"], "flags": p["flags"], "warnings": p["warnings"],
        "certificate": (p["net"] or {}).get("certificate"), "rounding": p["rounding"],
        "candidates_excluded_by_k_top": item.excluded_by_k_top, "open_instance_before": inp.open_instance,
        "missing_slots": [list(s) for s in inp.missing_slots], "payload_hash": payload_hash,
        "created_at": created_at}


def _leg_values(evaluation_id: int, leg: dict, bookmaker_ids: dict[str, int]) -> dict:
    step = leg["stake_step"] or {}
    mn = leg["min_stake"] or {}
    return {"evaluation_id": evaluation_id, "leg_index": leg["index"], "fact_uid": leg["fact_uid"],
            "bookmaker_id": bookmaker_ids[leg["bookmaker"]], "selection": leg["selection"], "side": leg["side"],
            "odds": Decimal(leg["odds"]), "stake_continuous": leg["stake_continuous"], "stake": _dec(leg["stake"]),
            "liability": _dec(leg["liability"]), "fee_schedule_code": leg["fee_schedule"],
            "ruleset_code": leg["ruleset"], "stake_step_status": step.get("status", KnownStatus.UNKNOWN.value),
            "min_stake_status": mn.get("status", KnownStatus.UNKNOWN.value)}


def _scenario_values(evaluation_id: int, sc: dict) -> dict:
    return {"evaluation_id": evaluation_id, "scenario": sc["scenario"], "kind": sc["kind"],
            "gross": Decimal(sc["gross"]), "fee_op": Decimal(sc["fee_op"]), "fee_mkt": Decimal(sc["fee_mkt"]),
            "net": Decimal(sc["net"])}


#: C2: valori NULL resi esplicitamente, così tutte le righe di una tabella hanno le stesse colonne e
#: viaggiano in un solo INSERT multi-riga (altrimenti l'ORM divide il blocco per insieme di chiavi non nulle).
#: Le tabelle registrate qui non hanno valori di default sulle colonne: NULL esplicito = colonna omessa.
BULK = {"render_nulls": True}


def _insert_returning_ids(session: Session, model, rows: list[dict]) -> list[int]:
    """INSERT multi-riga con RETURNING nell'ordine dei parametri: gli id sono assegnati nello stesso ordine
    in cui la registrazione riga per riga li assegnerebbe (una sequenza per tabella)."""
    if not rows:
        return []
    stmt = insert(model).returning(model.id, sort_by_parameter_order=True)
    return list(session.scalars(stmt, rows, execution_options=BULK))


def persist_batch(session: Session, done: list[tuple[WorkItem, Evaluation]], facts: dict[int, object], *,
                  config_version_id: int, bookmaker_ids: dict[str, int], cycle: tuple[int, int] | None,
                  created_at: datetime) -> None:
    """Registra in blocco le valutazioni di un mercato (C1), nella transazione della fase.

    Righe, valori e id sono gli stessi della registrazione per valutazione (per tabella, nell'ordine delle
    valutazioni); cambia solo il numero di istruzioni: un INSERT multi-riga per tabella, nell'ordine delle
    dipendenze (opportunità, decisioni, input, valutazioni, gambe, scenari), poi le scadenze."""
    if not done:
        return
    env = env_fingerprint()  # identica per tutte le decisioni della fase (stesso processo)
    new_opp_ids = iter(_insert_returning_ids(
        session, ArbOpportunity, [_opportunity_values(item, ev) for item, ev in done if item.opportunity is None]))
    opportunity_ids = [item.opportunity.id if item.opportunity is not None else next(new_opp_ids)
                       for item, _ in done]
    decisions, inputs = [], []
    for item, ev in done:
        d, ins = _recorder(item, facts, config_version_id).values(output=ev.payload, created_at=created_at,
                                                                  cycle=cycle, env=env)
        decisions.append(d)
        inputs.append(ins)
    decision_ids = _insert_returning_ids(session, Decision, decisions)
    input_rows = [{"decision_id": did, **row} for did, ins in zip(decision_ids, inputs, strict=True) for row in ins]
    if input_rows:
        session.execute(insert(DecisionInput), input_rows, execution_options=BULK)
    evaluation_ids = _insert_returning_ids(session, ArbEvaluation, [
        _evaluation_values(item, ev, decision_id=did, opportunity_id=oid, payload_hash=d["output_hash"],
                           cycle=cycle, created_at=created_at)
        for (item, ev), did, oid, d in zip(done, decision_ids, opportunity_ids, decisions, strict=True)])
    legs = [_leg_values(eid, leg, bookmaker_ids) for (_, ev), eid in zip(done, evaluation_ids, strict=True)
            for leg in ev.legs]
    if legs:
        session.execute(insert(ArbLeg), legs, execution_options=BULK)
    scenarios = [_scenario_values(eid, sc) for (_, ev), eid in zip(done, evaluation_ids, strict=True)
                 for sc in ev.scenarios]
    if scenarios:
        session.execute(insert(ArbScenarioResult), scenarios, execution_options=BULK)
    expired = [{"id": oid, "status": OpportunityStatus.EXPIRED, "expired_at": item.inp.decision_at}
               for (item, ev), oid in zip(done, opportunity_ids, strict=True) if ev.arb_class == ArbClass.EXPIRED_ARB]
    if expired:
        session.execute(update(ArbOpportunity), expired)


# --------------------------------------------------------------------------------------------
# Fase
# --------------------------------------------------------------------------------------------


def decide(session: Session, decision_at: datetime, *, thresholds: Thresholds | None = None,
           unit_values: dict[str, str] | None = None, cycle: tuple[int, int] | None = None,
           created_at: datetime | None = None, budget_s: float | None = None,
           timer: Callable[[], float] = time.perf_counter, start: float | None = None) -> PhaseReport:
    """Esegue la fase nella sessione data (il chiamante gestisce transazione e commit)."""
    decision_at = require_utc(decision_at)
    th = thresholds or Thresholds()
    unit_values = dict(unit_values or {})
    budget = th.decision_budget_s if budget_s is None else budget_s
    t0 = timer() if start is None else start
    created_at = created_at or decision_at
    report = PhaseReport(decision_at=decision_at.isoformat())

    def check_budget() -> None:
        elapsed = timer() - t0
        if elapsed > budget:
            raise DecisionBudgetExceeded(elapsed, budget)

    t_read = t0
    bookmakers = {b.id: b.code for b in session.scalars(select(Bookmaker))}
    bookmaker_ids = {code: bid for bid, code in bookmakers.items()}
    repo = PointInTimeRepository(session)
    states = {f.event_id: f for f in repo.event_states(decision_at)}
    for market, period in enabled_markets(session):
        if (market, period) not in F1_ENABLED_MARKETS:
            continue  # mercato abilitato nel catalogo ma fuori dal perimetro del motore F1
        report.markets.append([market, period])
        configs = load_bookmaker_configs(session, decision_at, market, period)
        cv = ensure_config_version(session, config_content(th, market, period, configs, unit_values), created_at)
        current = repo.market_odds(decision_at, market, period)
        earlier = repo.market_odds(decision_at - timedelta(seconds=th.anomaly_jump_window_s), market, period)
        report.quotes_read += len(current)
        report.jump_reference_rows += len(earlier)
        report.odds_history_rows = repo.odds_row_count()
        facts: dict[int, object] = {f.fact_uid: f for f in (*current, *earlier, *states.values())}
        views = [QuoteView.of(f, bookmakers[f.bookmaker_id]) for f in current]
        refs = {(r.event_id, *r.slot): r for r in (QuoteView.of(f, bookmakers[f.bookmaker_id]) for f in earlier)}
        by_event: dict[int, list[QuoteView]] = {}
        for v in views:
            by_event.setdefault(v.event_id, []).append(v)
        opens = list(session.scalars(select(ArbOpportunity).where(
            ArbOpportunity.status == OpportunityStatus.OPEN, ArbOpportunity.market == market,
            ArbOpportunity.period == period).order_by(ArbOpportunity.id)))
        open_by_event: dict[int, list[ArbOpportunity]] = {}
        for o in opens:
            open_by_event.setdefault(o.event_id, []).append(o)

        work: list[WorkItem] = []
        for event_id in sorted(set(by_event) | set(open_by_event)):
            quotes = sorted(by_event.get(event_id, []), key=lambda q: q.fact_uid)
            state = states.get(event_id)
            ev_view = EventView.of(event_id, state)
            pool = [q for q in quotes if leg_eligible(configs.get(q.bookmaker), q)]
            by_slot = {q.slot: q for q in quotes}
            open_keys = set()
            for o in open_by_event.get(event_id, []):
                open_keys.add(o.opportunity_key)
                slots = [tuple(s) for s in o.legs]
                legs = tuple(by_slot[s] for s in slots if s in by_slot)
                missing = tuple(s for s in slots if s not in by_slot)
                work.append(WorkItem(CombinationInput(
                    decision_at, ev_view, market, period, legs, configs, th, unit_values,
                    consensus_for(legs, pool), jump_refs_for(legs, refs), True, missing), 0, o))
                report.open_reevaluated += 1
            if state is None or state.phase != EventPhase.SCHEDULED:
                continue  # nessuna nuova opportunità su eventi non pre-partita o senza stato
            for c in combinations(quotes, configs, th.k_top):
                if _key_of(event_id, market, period, c.legs, configs) in open_keys:
                    continue
                work.append(WorkItem(CombinationInput(
                    decision_at, ev_view, market, period, c.legs, configs, th, unit_values,
                    consensus_for(c.legs, pool), jump_refs_for(c.legs, refs), False, ()), c.excluded_by_k_top, None))
                report.combinations += 1

        t_work = timer()
        report.read_s += t_work - t_read
        done: list[tuple[WorkItem, Evaluation]] = []
        for item in work:
            check_budget()
            t_a = timer()
            ev = evaluate(item.inp)
            t_b = timer()
            report.evaluate_s += t_b - t_a
            if ev is None:
                continue
            report.programs += ev.programs
            report.pivots += ev.pivots
            report.candidates += ev.candidates
            done.append((item, ev))
            report.evaluations += 1
            report.by_class[ev.arb_class] = report.by_class.get(ev.arb_class, 0) + 1
            if item.opportunity is None:
                report.opened += 1
            if ev.arb_class == ArbClass.EXPIRED_ARB:
                report.expired += 1
            report.persist_s += timer() - t_b
        t_p = timer()
        persist_batch(session, done, facts, config_version_id=cv.id, bookmaker_ids=bookmaker_ids, cycle=cycle,
                      created_at=created_at)
        report.persist_s += timer() - t_p
        t_read = timer()
    check_budget()
    report.elapsed_s = round(timer() - t0, 6)
    report.read_s, report.evaluate_s, report.persist_s = (round(report.read_s, 6), round(report.evaluate_s, 6),
                                                          round(report.persist_s, 6))
    if cycle is not None:
        session.add(CyclePhaseMetric(cycle_id=cycle[0], phase=PHASE_NAME, metrics=report.as_dict(),
                                     created_at=created_at))
        session.flush()
    report.by_class = dict(sorted(report.by_class.items()))
    return report


def arb_phase(thresholds: Thresholds | None = None, *, unit_values: dict[str, str] | None = None,
              budget_s: float | None = None, timer: Callable[[], float] = time.perf_counter):
    """Fase per `CycleRunner.run`: una transazione con fencing, rollback completo su qualunque errore."""

    def phase(ctx) -> dict:
        start = timer()
        decision_at = ctx.clock.now()
        with ctx.transaction() as s:
            rep = decide(s, decision_at, thresholds=thresholds, unit_values=unit_values,
                         cycle=(ctx.cycle_id, ctx.token), created_at=ctx.clock.now(), budget_s=budget_s,
                         timer=timer, start=start)
        out = rep.as_dict()
        out["elapsed_with_commit_s"] = round(timer() - start, 6)
        out["commit_s"] = round(out["elapsed_with_commit_s"] - out["elapsed_s"], 6)
        return out

    return phase
