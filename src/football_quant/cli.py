"""Riga di comando `fq`: database, dati di riferimento, cicli simulati (F0), arbitraggi simulati (F1), audit."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime

from football_quant.core.env import env_fingerprint, environment_description
from football_quant.core.settings import get_settings
from football_quant.core.time import ManualClock, SystemClock
from football_quant.db.engine import make_engine, make_session_factory
from football_quant.db.migrate import downgrade, upgrade


def _engine():
    return make_engine(get_settings().database_url)


def cmd_db(args) -> int:
    engine = _engine()
    (upgrade if args.action == "upgrade" else downgrade)(engine)
    print(f"migrazione {args.action}: completata")
    return 0


def cmd_seed(_args) -> int:
    from football_quant.ingestion.reference import seed_reference, seed_simulated_sources

    sf = make_session_factory(_engine())
    now = SystemClock().now()
    with sf() as s, s.begin():
        seed_reference(s, now)
        seed_simulated_sources(s, now)
    print("registro di riferimento e fonti simulate caricati (dati SIMULATED)")
    return 0


def cmd_simulate(args) -> int:
    from football_quant.ingestion.pipeline import Ingestor
    from football_quant.ingestion.reference import seed_reference, seed_simulated_sources
    from football_quant.orchestration.cycle import CycleRunner
    from football_quant.orchestration.lease import Lease
    from football_quant.providers.registry import ProviderRegistry
    from football_quant.providers.simulated import SimFixturesProvider, SimOddsProvider, SimWorld

    settings = get_settings()
    engine = _engine()
    sf = make_session_factory(engine)
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    clock = ManualClock(start)
    with sf() as s, s.begin():
        seed_reference(s, clock.now())
        seed_simulated_sources(s, clock.now())
    world = SimWorld.build(settings.sim_seed, start)
    registry = ProviderRegistry()
    for p in (SimFixturesProvider(world), SimOddsProvider(world)):
        registry.register(p)
    lease = Lease(engine, settings.lease_name, ttl_s=settings.lease_ttl_s, commit_margin_s=settings.lease_commit_margin_s)

    def ingestion(ctx):
        out = []
        for code in ("SIM_FIXTURES", "SIM_ODDS"):
            with sf() as s:
                provider, source = registry.startable(s, code)
            rep = Ingestor(ctx.transaction, clock, settings, cycle_id=ctx.cycle_id, fencing_token=ctx.token).ingest(provider, source)
            out.append(rep.__dict__)
        return out

    runner = CycleRunner(engine, sf, lease, clock, heartbeat_s=settings.lease_heartbeat_s)
    for i in range(args.cycles):
        outcome = runner.run({"ingestion": ingestion})
        print(json.dumps({"cycle": i + 1, "status": outcome.status, "ingestion": outcome.results.get("ingestion"),
                          "error": outcome.error}, default=str))
        clock.advance(args.step)
    return 0


def cmd_arb(args) -> int:
    """F1: cicli di ingestione simulata e fase decisionale di arbitraggio. Solo dati SIMULATED, unità teoriche."""
    from sqlalchemy import select

    from football_quant.arbitrage.rebuild import rebuild_evaluation
    from football_quant.arbitrage.text import SIMULATION_NOTICE, UNITS_LABEL
    from football_quant.db.models import ArbEvaluation
    from football_quant.orchestration.f1_simulation import F1Simulation

    settings = get_settings()
    engine = _engine()
    sf = make_session_factory(engine)
    start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    sim = F1Simulation.setup(engine, sf, settings, start, seed=args.seed)
    print(json.dumps({"notice": SIMULATION_NOTICE, "units": UNITS_LABEL}, ensure_ascii=False))
    failed = 0
    for i in range(args.cycles):
        outcome = sim.cycle()
        arb = outcome.results.get("arbitrage") or {}
        failed += outcome.status != "COMPLETED"
        print(json.dumps({"cycle": i + 1, "status": outcome.status, "error": outcome.error,
                          "evaluations": arb.get("evaluations"), "by_class": arb.get("by_class"),
                          "combinations": arb.get("combinations"), "elapsed_s": arb.get("elapsed_with_commit_s")},
                         ensure_ascii=False))
        sim.clock.advance(args.step)
    if args.verify:
        with sf() as s:
            ids = list(s.scalars(select(ArbEvaluation.id).order_by(ArbEvaluation.id)))
            bad = [i for i in ids if not rebuild_evaluation(s, i).identical]
        print(json.dumps({"r1_rebuilt": len(ids), "r1_mismatches": bad}))
        failed += bool(bad)
    return 1 if failed else 0


def cmd_audit(_args) -> int:
    from football_quant.lineage.audit import record_audit, run_audit

    sf = make_session_factory(_engine())
    clock = SystemClock()
    with sf() as s, s.begin():
        started = clock.now()
        rep = run_audit(s)
        record_audit(s, rep, started, clock.now())
    print(json.dumps({"ok": rep.ok, "orphans_concrete": rep.orphans_concrete, "orphans_registry": rep.orphans_registry,
                      "hash_mismatches": rep.hash_mismatches, "future_inputs": rep.future_inputs,
                      "nature_mismatches": rep.nature_mismatches}))
    return 0 if rep.ok else 1


def cmd_env(_args) -> int:
    print(json.dumps({"fingerprint": env_fingerprint(), **environment_description()}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fq", description="FOOTBALL QUANT (solo informativo, nessuna scommessa)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("db", help="migrazioni del database")
    p.add_argument("action", choices=["upgrade", "downgrade"])
    p.set_defaults(fn=cmd_db)
    sub.add_parser("seed", help="carica registro e fonti simulate").set_defaults(fn=cmd_seed)
    p = sub.add_parser("simulate", help="esegue cicli di ingestione su dati simulati")
    p.add_argument("--cycles", type=int, default=3)
    p.add_argument("--step", type=float, default=60.0, help="secondi simulati tra un ciclo e l'altro")
    p.set_defaults(fn=cmd_simulate)
    p = sub.add_parser("arb", help="F1: arbitraggi teorici su dati simulati (nessuna scommessa, nessun segnale)")
    p.add_argument("--cycles", type=int, default=2)
    p.add_argument("--step", type=float, default=60.0, help="secondi simulati tra un ciclo e l'altro")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--verify", action="store_true", help="ricostruzione R1 di ogni valutazione salvata")
    p.set_defaults(fn=cmd_arb)
    sub.add_parser("audit", help="audit di integrità della lineage").set_defaults(fn=cmd_audit)
    sub.add_parser("env", help="impronta dell'ambiente numerico").set_defaults(fn=cmd_env)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
