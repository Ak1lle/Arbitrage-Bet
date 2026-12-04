"""AC-F0-10 (lease, heartbeat, cicli concorrenti) e AC-F0-17 (fencing, crash recovery)."""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import threading
import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from football_quant.core.enums import CycleStatus, DecisionKind, Reproducibility
from football_quant.core.time import ManualClock
from football_quant.db.models import Cycle, Decision, FactRegistry
from football_quant.lineage.decisions import DecisionRecorder
from football_quant.orchestration.cycle import CycleRunner
from football_quant.orchestration.lease import HeartbeatThread, Lease, LeaseLostError
from football_quant.orchestration.timesource import DatabaseTimeSource, ManualTimeSource
from tests.conftest import T0

TTL = 60


def lease(db, clock, owner, **kw):
    return Lease(db.engine, "main-cycle", ttl_s=kw.pop("ttl_s", TTL), owner_id=owner,
                 time_source=ManualTimeSource(clock), **kw)


def count(db, model):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(model))


# ---------------------------------------------------------------- AC-F0-10


def test_ac_f0_10_single_owner_and_expiry(db, clock):
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    assert a.acquire() == 1
    assert b.acquire() is None
    clock.advance(TTL - 1)
    assert b.acquire() is None
    clock.advance(2)  # scaduta
    assert b.acquire() == 2
    assert b.state().owner_id == "B"
    assert a.heartbeat() is False and not a.held


def test_ac_f0_10_heartbeat_extends_lease(db, clock):
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    a.acquire()
    for _ in range(5):
        clock.advance(TTL / 3)
        assert a.heartbeat()
    assert b.acquire() is None
    assert a.state().lease_until == clock.now() + timedelta(seconds=TTL)


def test_ac_f0_10_release_allows_immediate_takeover(db, clock):
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    a.acquire()
    assert a.release()
    assert b.acquire() == 2


def test_ac_f0_10_concurrent_acquire_exactly_one_winner(db):
    """N processi (thread con connessioni proprie) competono con l'orologio del database."""
    leases = [Lease(db.engine, "main-cycle", ttl_s=TTL, owner_id=f"P{i}") for i in range(8)]
    barrier = threading.Barrier(len(leases))
    results: dict[str, int | None] = {}

    def run(le):
        barrier.wait()
        results[le.owner_id] = le.acquire()

    threads = [threading.Thread(target=run, args=(le,)) for le in leases]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    winners = [o for o, tok in results.items() if tok is not None]
    assert len(results) == len(leases) and len(winners) == 1
    assert results[winners[0]] == 1


def test_ac_f0_10_concurrent_cycles_second_is_skipped(db, clock):
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    runner_b = CycleRunner(db.engine, db.sf, b, clock)
    seen = {}

    def phase(ctx):
        seen["b"] = runner_b.run({"noop": lambda c: None})
        return "ok"

    out = CycleRunner(db.engine, db.sf, a, clock).run({"inner": phase})
    assert out.status == CycleStatus.COMPLETED
    assert seen["b"].status == CycleStatus.SKIPPED
    with db.session() as s:
        statuses = sorted(s.scalars(select(Cycle.status)))
    assert statuses == [CycleStatus.COMPLETED, CycleStatus.SKIPPED]


def test_ac_f0_10_heartbeat_thread_with_database_clock(db):
    a = Lease(db.engine, "main-cycle", ttl_s=1.0, owner_id="A", time_source=DatabaseTimeSource())
    b = Lease(db.engine, "main-cycle", ttl_s=1.0, owner_id="B", time_source=DatabaseTimeSource())
    assert a.acquire() == 1
    hb = HeartbeatThread(a, interval_s=0.2)
    hb.start()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:  # oltre il TTL: la lease resta di A grazie all'heartbeat
        assert b.acquire() is None
        time.sleep(0.1)
    assert a.held
    hb.stop()
    time.sleep(1.3)  # heartbeat fermo (processo "bloccato"): la lease scade
    assert b.acquire() == 2
    assert a.heartbeat() is False and not a.held


def test_ac_f0_10_failed_heartbeat_stops_cycle_without_writes(db, clock):
    a, b = lease(db, clock, "A"), lease(db, clock, "B")

    def phase(ctx):
        clock.advance(TTL + 1)
        assert b.acquire() == 2
        assert ctx.lease.heartbeat() is False  # come farebbe il thread di heartbeat
        with ctx.transaction() as s:  # rifiutata prima di qualunque scrittura
            s.add(FactRegistry(fact_table="odds_quote_fact", available_at=clock.now(), data_nature="SIMULATED",
                               created_at=clock.now()))

    out = CycleRunner(db.engine, db.sf, a, clock).run({"decision": phase})
    assert out.status == CycleStatus.FAILED and "lease persa" in out.error
    assert count(db, FactRegistry) == 0


# ---------------------------------------------------------------- AC-F0-17


def _write_decision(s, ctx_cycle, token, at):
    return DecisionRecorder(kind=DecisionKind.TEST, decision_at=at, reproducibility=Reproducibility.R1).record(
        s, output={"ok": True}, created_at=at, cycle=(ctx_cycle, token))


def test_ac_f0_17_zombie_writer_is_fenced_out(db, clock):
    """A si blocca oltre il TTL, B prende la lease: ogni scrittura successiva di A è rifiutata."""
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    ctx = {}

    def pause(c):
        ctx["cycle"], ctx["token"] = c.cycle_id, c.token
        clock.advance(TTL + 1)  # pausa lunga (GC, rete); nessun heartbeat
        assert b.acquire() == 2
        with pytest.raises(LeaseLostError), c.transaction() as s:
            _write_decision(s, c.cycle_id, c.token, clock.now())
        return "zombie"

    out = CycleRunner(db.engine, db.sf, a, clock).run({"pause": pause})
    assert out.status == CycleStatus.FAILED and "lease persa" in out.error
    assert count(db, Decision) == 0
    # anche aggirando l'applicazione, il trigger rifiuta il token superato
    with db.session() as s:
        with pytest.raises(DBAPIError, match="fencing token non corrente"), s.begin():
            _write_decision(s, ctx["cycle"], ctx["token"], clock.now())
    assert count(db, Decision) == 0


def test_ac_f0_17_lease_expiring_during_transaction_fails_at_commit(db, clock):
    a = lease(db, clock, "A", commit_margin_s=5)
    a.acquire()
    with pytest.raises(LeaseLostError), a.fenced_session(db.sf) as s:
        s.add(FactRegistry(fact_table="odds_quote_fact", available_at=clock.now(), data_nature="SIMULATED",
                           created_at=clock.now()))
        s.flush()
        clock.advance(TTL - 2)  # al commit mancano 2 s alla scadenza: sotto il margine di 5 s
    assert count(db, FactRegistry) == 0
    assert not a.held


def test_ac_f0_17_takeover_blocked_while_fenced_transaction_open(db, clock):
    """La lease scade mentre A è dentro una transazione con fencing: B attende la fine della
    transazione di A; A al commit rileva la scadenza e annulla; solo dopo B ottiene il token 2."""
    a, b = lease(db, clock, "A"), lease(db, clock, "B")
    a.acquire()
    got: dict[str, object] = {}
    started = threading.Event()

    def take():
        started.set()
        got["token"] = b.acquire()
        got["at"] = time.monotonic()

    with pytest.raises(LeaseLostError):
        with a.fenced_session(db.sf) as s:
            s.add(FactRegistry(fact_table="odds_quote_fact", available_at=clock.now(), data_nature="SIMULATED",
                               created_at=clock.now()))
            s.flush()
            clock.advance(TTL + 1)  # pausa lunga dentro la transazione
            t = threading.Thread(target=take)
            t.start()
            started.wait()
            time.sleep(0.5)
            assert "token" not in got  # B è bloccato dal lock tenuto da A
            released_at = time.monotonic()
    t.join(timeout=60)
    assert got["token"] == 2 and got["at"] >= released_at
    assert count(db, FactRegistry) == 0  # le scritture di A non sono state confermate
    assert not a.held


CRASH_SCRIPT = textwrap.dedent("""
    import os, sys
    from football_quant.core.enums import DecisionKind, Reproducibility, CycleStatus
    from football_quant.core.time import SystemClock
    from football_quant.db.engine import make_engine, make_session_factory
    from football_quant.db.models import FactRegistry
    from football_quant.lineage.decisions import DecisionRecorder
    from football_quant.orchestration.cycle import CycleRunner
    from football_quant.orchestration.lease import Lease

    engine = make_engine(sys.argv[1])
    sf = make_session_factory(engine)
    lease = Lease(engine, "main-cycle", ttl_s=float(sys.argv[2]), owner_id="CRASHER")
    clock = SystemClock()

    def crash(ctx):
        with ctx.transaction() as s:
            now = clock.now()
            for _ in range(5):
                s.add(FactRegistry(fact_table="odds_quote_fact", available_at=now, data_nature="SIMULATED",
                                   created_at=now))
            DecisionRecorder(kind=DecisionKind.TEST, decision_at=now,
                             reproducibility=Reproducibility.R1).record(
                s, output={"partial": True}, created_at=now, cycle=(ctx.cycle_id, ctx.token))
            s.flush()
            print("WRITTEN", ctx.cycle_id, ctx.token, flush=True)
            os._exit(17)  # crash del processo a metà transazione

    CycleRunner(engine, sf, lease, clock).run({"crash": crash})
""")


@pytest.mark.slow
def test_ac_f0_17_crash_mid_decision_leaves_no_partial_rows_and_cycle_recovers(db):
    ttl = 1.0
    env = dict(os.environ)
    proc = subprocess.run([sys.executable, "-c", CRASH_SCRIPT, db.url, str(ttl)], capture_output=True, text=True,
                          timeout=120, env=env)
    assert proc.returncode == 17, proc.stderr
    assert proc.stdout.startswith("WRITTEN")
    assert count(db, FactRegistry) == 0 and count(db, Decision) == 0  # nessuna riga parziale
    with db.session() as s:
        assert s.scalar(select(Cycle.status)) == CycleStatus.RUNNING  # il crash non ha chiuso il ciclo
    survivor = Lease(db.engine, "main-cycle", ttl_s=30, owner_id="SURVIVOR")
    assert survivor.acquire() is None  # lease ancora valida fino alla scadenza
    time.sleep(ttl + 0.3)
    out = CycleRunner(db.engine, db.sf, survivor, ManualClock(T0)).run({"noop": lambda c: None})
    assert out.status == CycleStatus.COMPLETED and out.token == 2
    with db.session() as s:
        rows = {c.fencing_token: c.status for c in s.scalars(select(Cycle))}
    assert rows == {1: CycleStatus.ABANDONED, 2: CycleStatus.COMPLETED}


def test_database_time_source_is_utc(db):
    with db.engine.connect() as c:
        now = DatabaseTimeSource().now(c)
        assert now.utcoffset() == timedelta(0)
        if db.backend == "postgresql":
            assert c.execute(text("SELECT 1")).scalar_one() == 1
