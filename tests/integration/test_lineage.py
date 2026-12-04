"""AC-F0-07 (ricostruzione R1/R2) e AC-F0-16 (integrità referenziale e audit)."""

from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from football_quant.core.enums import DataNature, DecisionKind, Reproducibility
from football_quant.db.models import DecisionInput, FactRegistry, OddsQuoteFact
from football_quant.lineage.audit import record_audit, run_audit
from football_quant.lineage.decisions import DecisionRecorder
from football_quant.lineage.facts import FactRef
from football_quant.lineage.rebuild import ReproductionStatus, reproduce
from football_quant.repository.pit import PointInTimeRepository
from tests.conftest import T0
from tests.helpers import add_quote, make_event, make_world, provenance

T = T0 + timedelta(minutes=5)


def r1_engine(inputs, decision):
    """Calcolo Decimal: margine 1X2 (Σ 1/o)."""
    odds = [f.odds for _, f in inputs]
    return {"sum_inv": sum((Decimal(1) / o for o in odds), Decimal(0)).quantize(Decimal("1e-12")),
            "n": len(odds)}


def r2_engine(inputs, decision):
    """Calcolo float con seme (simula un modello statistico)."""
    import random

    rnd = random.Random(decision.seed)
    xs = [float(f.odds) for _, f in inputs]
    return {"logsum": math.fsum(math.log(x) for x in xs), "noise": rnd.random()}


def setup_decision(db, engine, repro, seed=None):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
        for i, sel in enumerate(["HOME", "DRAW", "AWAY"]):
            add_quote(s, w, ev, odds=f"{2 + i}.15", available_at=T0 + timedelta(seconds=i), selection=sel)
        # versione successiva, futura rispetto a T: non deve entrare
        add_quote(s, w, ev, odds="9.00", available_at=T + timedelta(seconds=1), selection="HOME")
    with db.session() as s, s.begin():
        facts = PointInTimeRepository(s).odds(T, [ev])
        rec = DecisionRecorder(kind=DecisionKind.TEST, decision_at=T, reproducibility=repro, seed=seed)
        legs = [(f"LEG_{i}", f) for i, f in enumerate(sorted(facts, key=lambda f: f.selection))]
        for role, f in legs:
            rec.add_input(FactRef.of(f), role)
        output = engine(legs, type("D", (), {"seed": seed}))
        d = rec.record(s, output=output, created_at=T)
        return w, ev, d.id


def test_ac_f0_07_r1_decimal_rebuild_is_identical(db):
    _, _, did = setup_decision(db, r1_engine, Reproducibility.R1)
    with db.session() as s:
        assert reproduce(s, did, r1_engine).status == ReproductionStatus.IDENTICAL
        # anche con impronta diversa: R1 non ammette tolleranza
        assert reproduce(s, did, r1_engine, current_fingerprint="altro").status == ReproductionStatus.IDENTICAL


def test_ac_f0_07_r1_detects_different_output(db):
    _, _, did = setup_decision(db, r1_engine, Reproducibility.R1)

    def wrong(inputs, d):
        out = r1_engine(inputs, d)
        out["sum_inv"] += Decimal("1e-12")
        return out

    with db.session() as s:
        assert reproduce(s, did, wrong).status == ReproductionStatus.DIFFERENT


def test_ac_f0_07_r2_same_fingerprint_identical_other_fingerprint_tolerance(db):
    _, _, did = setup_decision(db, r2_engine, Reproducibility.R2, seed=1234)
    with db.session() as s:
        assert reproduce(s, did, r2_engine).status == ReproductionStatus.IDENTICAL

        def perturbed(inputs, d):
            out = r2_engine(inputs, d)
            out["logsum"] *= 1 + 1e-12  # differenza numerica di un altro ambiente
            return out

        r = reproduce(s, did, perturbed, current_fingerprint="altro-ambiente")
        assert r.status == ReproductionStatus.WITHIN_TOLERANCE and r.mode == "tolerance"
        assert reproduce(s, did, perturbed).status == ReproductionStatus.DIFFERENT  # stessa impronta: esatto

        def far(inputs, d):
            out = r2_engine(inputs, d)
            out["logsum"] *= 1.001
            return out

        assert reproduce(s, did, far, current_fingerprint="altro").status == ReproductionStatus.DIFFERENT


def test_ac_f0_07_rebuild_uses_exact_versions_not_latest(db):
    _, _, did = setup_decision(db, r1_engine, Reproducibility.R1)
    with db.session() as s:
        rows = s.query(DecisionInput).filter_by(decision_id=did).all()
        assert len(rows) == 3 and all(r.available_at <= r.decision_at for r in rows)
        odds = {s.get(OddsQuoteFact, r.fact_uid).odds for r in rows}
        assert Decimal("9.00") not in odds


# ---------------------------------------------------------------- AC-F0-16 integrità


def test_ac_f0_16_input_must_reference_existing_fact(db):
    _, _, did = setup_decision(db, r1_engine, Reproducibility.R1)
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            s.add(DecisionInput(decision_id=did, decision_at=T, fact_uid=999_999, available_at=T0,
                                role="X", data_nature=DataNature.SIMULATED))


def test_ac_f0_16_concrete_fact_must_match_registry_table(db):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
        reg = FactRegistry(fact_table="event_state_fact", available_at=T0, data_nature=DataNature.SIMULATED,
                           created_at=T0)
        s.add(reg)
        s.flush()
        uid = reg.fact_uid
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            fact = OddsQuoteFact(event_id=ev, bookmaker_id=w.bookmaker_ids[0], market="MATCH_1X2",
                                 period="FT_REGULAR", line=None, line_status="NOT_APPLICABLE", line_key="-",
                                 selection="HOME", side="BACK", odds=Decimal("2"), availability="OPEN",
                                 max_stake=None, limit_status="UNKNOWN", liquidity=None,
                                 liquidity_status="UNAVAILABLE", **provenance(w, available_at=T0))
            fact.fact_uid = uid
            fact.fact_table = "odds_quote_fact"
            s.add(fact)
            s.flush()


@pytest.mark.parametrize("table", ["fact_registry", "odds_quote_fact", "decision", "decision_input"])
@pytest.mark.parametrize("op", ["UPDATE", "DELETE"])
def test_ac_f0_16_append_only_tables_reject_update_and_delete(db, table, op):
    setup_decision(db, r1_engine, Reproducibility.R1)
    col = {"fact_registry": "created_at", "odds_quote_fact": "fetched_at", "decision": "created_at",
           "decision_input": "role"}[table]
    stmt = f"DELETE FROM {table}" if op == "DELETE" else f"UPDATE {table} SET {col} = {col}"
    with db.engine.connect() as c:
        with pytest.raises(DBAPIError, match="append-only"):
            with c.begin():
                c.execute(text(stmt))


def test_ac_f0_16_audit_clean_dataset_is_ok_and_recorded(db):
    setup_decision(db, r1_engine, Reproducibility.R1)
    with db.session() as s, s.begin():
        rep = run_audit(s)
        assert rep.ok, dict(rep.details)
        run = record_audit(s, rep, T, T)
        assert run.status == "OK"


def test_ac_f0_16_audit_detects_corruption_made_by_bypassing_constraints(db):
    """Un dataset corrotto aggirando i vincoli (FK off / trigger off) viene segnalato dall'audit."""
    _, _, did = setup_decision(db, r1_engine, Reproducibility.R1)
    raw = db.engine.raw_connection()
    try:
        cur = raw.cursor()
        if db.backend == "sqlite":
            cur.execute("PRAGMA foreign_keys = OFF")
            cur.execute("PRAGMA ignore_check_constraints = ON")
            cur.execute("BEGIN")
        else:
            cur.execute("SET session_replication_role = replica")
        # 1) input orfano (fatto inesistente) 2) input futuro 3) registro senza fatto concreto
        cur.execute("INSERT INTO decision_input (decision_id, decision_at, fact_uid, available_at, role, data_nature) "
                    f"SELECT id, decision_at, 888888, decision_at, 'ORPHAN', 'SIMULATED' FROM decision WHERE id = {did}")
        cur.execute("INSERT INTO fact_registry (fact_table, available_at, data_nature, created_at) "
                    "SELECT fact_table, available_at, data_nature, created_at FROM fact_registry "
                    "ORDER BY fact_uid DESC LIMIT 1")
        raw.commit()
    finally:
        raw.close()
    with db.session() as s:
        rep = run_audit(s)
    assert not rep.ok
    assert rep.orphans_registry >= 2   # input senza fatto + registro senza fatto concreto
    assert rep.hash_mismatches >= 1    # inputs_hash non corrisponde più
    assert rep.nature_mismatches >= 1  # composizione della decisione cambiata
