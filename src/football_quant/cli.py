"""Riga di comando: fq <comando>.

    fq init-db                         crea lo schema e carica il registro di riferimento
    fq simulate --cycles 20 --step 20  esegue cicli con orologio simulato (dati SIMULATI)
    fq cycle                           esegue un ciclo con l'orologio di sistema
    fq run --interval 30               cicli continui con l'orologio di sistema
    fq status                          riepilogo dell'ultimo ciclo e dei segnali aperti
    fq dashboard                       avvia la dashboard Streamlit

Nessun comando piazza scommesse: il sistema è esclusivamente informativo.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from football_quant.core.clock import ManualClock, SystemClock
from football_quant.core.settings import Settings
from football_quant.db.models import Cycle, Signal
from football_quant.db.session import init_db, make_engine, session_factory
from football_quant.pipeline import CycleReport, Pipeline
from football_quant.providers.registry import build_providers


def _print(report: CycleReport) -> None:
    prov = ", ".join(f"{k}={v}" for k, v in report.providers.items())
    print(
        f"[{report.at:%Y-%m-%d %H:%M:%S}Z] ciclo {report.cycle_id}: eventi={report.events} quote={report.quotes} "
        f"opportunità={report.opportunities} verificate={report.verified} segnali={report.signal_events} "
        f"notifiche={report.notifications} ({report.seconds}s) | {prov}"
    )


def _pipeline(settings: Settings, clock) -> Pipeline:
    engine = make_engine(settings.database_url)
    init_db(engine)
    return Pipeline(settings, session_factory(engine), build_providers(settings), clock)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fq", description="FOOTBALL QUANT — arbitraggio (solo informativo)")
    ap.add_argument("--db", help="URL database (default: FQ_DATABASE_URL)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    sim = sub.add_parser("simulate")
    sim.add_argument("--cycles", type=int, default=20)
    sim.add_argument("--step", type=float, default=20.0, help="secondi simulati tra un ciclo e l'altro")
    sim.add_argument("--start", help="istante iniziale ISO-8601 UTC (default: ora corrente)")
    sim.add_argument("--seed", type=int)
    sub.add_parser("cycle")
    run = sub.add_parser("run")
    run.add_argument("--interval", type=float, default=30.0)
    sub.add_parser("status")
    sub.add_parser("dashboard")
    args = ap.parse_args(argv)

    overrides = {}
    if args.db:
        overrides["database_url"] = args.db
    settings = Settings(**overrides)

    if args.cmd == "init-db":
        engine = make_engine(settings.database_url)
        init_db(engine)
        from football_quant.reference.registry import seed_reference

        with session_factory(engine)() as s:
            c, t = seed_reference(s, datetime.now(UTC))
        print(f"schema pronto ({settings.database_url}); registro: {c} competizioni, {t} squadre nuove")
    elif args.cmd == "simulate":
        start = datetime.fromisoformat(args.start).astimezone(UTC) if args.start else datetime.now(UTC).replace(microsecond=0)
        settings = settings.model_copy(update={"sim_base_time": start, **({"sim_seed": args.seed} if args.seed is not None else {})})
        clock = ManualClock(start)
        pipe = _pipeline(settings, clock)
        print("ATTENZIONE: dati SIMULATI. Nessun provider reale è collegato.")
        for i in range(args.cycles):
            if i:
                clock.advance(args.step)
            _print(pipe.run_cycle())
    elif args.cmd in ("cycle", "run"):
        pipe = _pipeline(settings, SystemClock())
        while True:
            _print(pipe.run_cycle())
            if args.cmd == "cycle":
                break
            time.sleep(args.interval)
    elif args.cmd == "status":
        engine = make_engine(settings.database_url)
        init_db(engine)
        with session_factory(engine)() as s:
            last = s.scalar(select(Cycle).order_by(Cycle.id.desc()).limit(1))
            print("ultimo ciclo:", last.started_at if last else "nessuno", last.stats if last else "")
            for status, n in s.execute(select(Signal.status, func.count()).group_by(Signal.status)):
                print(f"segnali {status}: {n}")
    elif args.cmd == "dashboard":
        app = Path(__file__).parent / "dashboard" / "app.py"
        return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
