"""Audit di integrità della lineage (ADR-025).

Verifica ciò che i vincoli dovrebbero già garantire, per rilevare corruzioni avvenute aggirandoli
(es. chiavi esterne disattivate su SQLite, trigger disabilitati su PostgreSQL):
- fatti concreti senza registro e registri senza fatto concreto;
- inputs_hash ricalcolato diverso da quello salvato;
- input con available_at > decision_at, o tempi non coerenti con registro e decisione;
- natura incoerente tra registro, fatto concreto, input e composizione della decisione.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from football_quant.core.time import require_utc
from football_quant.db.models import FACT_MODELS, Decision, DecisionInput, FactRegistry, IntegrityAuditRun
from football_quant.lineage.decisions import inputs_hash


@dataclass
class AuditReport:
    orphans_concrete: int = 0
    orphans_registry: int = 0
    hash_mismatches: int = 0
    future_inputs: int = 0
    nature_mismatches: int = 0
    details: dict[str, list] = field(default_factory=lambda: defaultdict(list))

    @property
    def ok(self) -> bool:
        return not (self.orphans_concrete or self.orphans_registry or self.hash_mismatches
                    or self.future_inputs or self.nature_mismatches)


def run_audit(session: Session) -> AuditReport:
    rep = AuditReport()
    known = set(FACT_MODELS)
    for table in known:
        concrete_orphans = session.execute(text(
            f"SELECT f.fact_uid FROM {table} f WHERE NOT EXISTS (SELECT 1 FROM fact_registry r "
            f"WHERE r.fact_uid = f.fact_uid AND r.fact_table = '{table}')")).scalars().all()
        registry_orphans = session.execute(text(
            f"SELECT r.fact_uid FROM fact_registry r WHERE r.fact_table = '{table}' AND NOT EXISTS "
            f"(SELECT 1 FROM {table} f WHERE f.fact_uid = r.fact_uid)")).scalars().all()
        nature_bad = session.execute(text(
            f"SELECT f.fact_uid FROM {table} f JOIN fact_registry r ON r.fact_uid = f.fact_uid "
            f"WHERE r.data_nature <> f.data_nature")).scalars().all()
        rep.orphans_concrete += len(concrete_orphans)
        rep.orphans_registry += len(registry_orphans)
        rep.nature_mismatches += len(nature_bad)
        rep.details["orphans_concrete"] += [(table, u) for u in concrete_orphans]
        rep.details["orphans_registry"] += [(table, u) for u in registry_orphans]
        rep.details["nature_mismatches"] += [(table, u) for u in nature_bad]
    unknown = session.execute(select(FactRegistry.fact_uid).where(FactRegistry.fact_table.not_in(known))).scalars().all()
    rep.orphans_registry += len(unknown)
    rep.details["orphans_registry"] += [("?", u) for u in unknown]

    registry = {r.fact_uid: r for r in session.scalars(select(FactRegistry))}
    by_decision: dict[int, list[DecisionInput]] = defaultdict(list)
    for di in session.scalars(select(DecisionInput)):
        by_decision[di.decision_id].append(di)
    decisions = {d.id: d for d in session.scalars(select(Decision))}
    for did, rows in by_decision.items():
        d = decisions.get(did)
        for di in rows:
            reg = registry.get(di.fact_uid)
            if reg is None:
                rep.orphans_registry += 1
                rep.details["missing_input_fact"].append((did, di.fact_uid))
                continue
            if (di.available_at > di.decision_at or (d is not None and di.decision_at != d.decision_at)
                    or di.available_at != reg.available_at or reg.available_at > di.decision_at):
                rep.future_inputs += 1
                rep.details["future_inputs"].append((did, di.fact_uid))
            if di.data_nature != reg.data_nature:
                rep.nature_mismatches += 1
                rep.details["nature_mismatches"].append(("decision_input", did, di.fact_uid))
        if d is None:
            rep.orphans_registry += 1
            rep.details["missing_decision"].append(did)
            continue
        if inputs_hash([(di.fact_uid, di.role) for di in rows]) != d.inputs_hash:
            rep.hash_mismatches += 1
            rep.details["hash_mismatches"].append(did)
        if dict(Counter(di.data_nature for di in rows)) != {k: v for k, v in (d.nature_composition or {}).items() if v}:
            rep.nature_mismatches += 1
            rep.details["nature_mismatches"].append(("decision", did))
    for did, d in decisions.items():
        if did not in by_decision and d.inputs_hash != inputs_hash([]):
            rep.hash_mismatches += 1
            rep.details["hash_mismatches"].append(did)
    return rep


def record_audit(session: Session, report: AuditReport, started_at: datetime, finished_at: datetime) -> IntegrityAuditRun:
    run = IntegrityAuditRun(
        started_at=require_utc(started_at), finished_at=require_utc(finished_at),
        orphans_concrete=report.orphans_concrete, orphans_registry=report.orphans_registry,
        hash_mismatches=report.hash_mismatches, future_inputs=report.future_inputs,
        nature_mismatches=report.nature_mismatches, status="OK" if report.ok else "ANOMALIES",
        details={k: [list(map(str, v)) if isinstance(v, tuple) else str(v) for v in vals]
                 for k, vals in report.details.items()},
    )
    session.add(run)
    session.flush()
    return run
