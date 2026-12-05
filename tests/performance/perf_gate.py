"""Controllo di regressione delle prestazioni della fase decisionale F1 (ADR-032, M15). Nessuna ottimizzazione.

Legge i file `perf.jsonl` prodotti da `test_decision_phase_performance` (variabile FQ_PERF_OUT) e li confronta
con `perf_baseline.json`. Per ogni (backend, Python):
- OVER_BUDGET  se il massimo supera il budget (10 s) ⇒ errore (il test di prestazioni fallisce già);
- NEAR_BUDGET  se il massimo supera `near_budget_ratio` × budget (8 s) ⇒ avviso;
- REGRESSION   se il massimo supera `regression_ratio` × massimo di riferimento (+20%) ⇒ avviso;
- OK altrimenti.
Una misura PostgreSQL assente è un errore: la regressione su PostgreSQL deve essere sempre visibile.
Le varianti con `profile` diverso da "reference" (ruleset misti, ADR-033) sono mostrate con il proprio nome e
controllate solo rispetto al budget.

Uscita: tabella Markdown (stdout e, in CI, `$GITHUB_STEP_SUMMARY`) e annotazioni `::warning::` / `::error::`.
Codice di uscita 1 solo per OVER_BUDGET o misura PostgreSQL assente.

Uso: python tests/performance/perf_gate.py <cartella o file perf.jsonl>...
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BASELINE = Path(__file__).with_name("perf_baseline.json")


def load_rows(paths: list[str]) -> list[dict]:
    files: list[Path] = []
    for p in map(Path, paths):
        files.extend(sorted(p.rglob("perf.jsonl")) if p.is_dir() else [p] if p.exists() else [])
    return [json.loads(line) for f in files for line in f.read_text().splitlines() if line.strip()]


def assess(rows: list[dict], baseline: dict) -> tuple[list[dict], list[tuple[str, str]], bool]:
    budget = baseline["budget_s"]
    near = baseline["near_budget_ratio"] * budget
    out, notes, failed = [], [], False
    for r in sorted(rows, key=lambda r: (r["backend"], r["python"])):
        key = f'{r["backend"]}/{".".join(r["python"].split(".")[:2])}'
        profile = r.get("profile", "reference")
        if profile != "reference":  # varianti di confronto (ADR-033): solo il budget, nessun riferimento storico
            key += f' [{profile}, {r.get("k_top", "?")}]'
        ref = baseline["entries"].get(key)
        mx = r["max_s"]
        delta = None if ref is None else (mx / ref["max_s"] - 1)
        if mx > budget:
            status = "OVER_BUDGET"
            failed = True
            notes.append(("error", f"{key}: massimo {mx:.2f} s oltre il budget di {budget:.0f} s"))
        elif mx > near:
            status = "NEAR_BUDGET"
            notes.append(("warning", f"{key}: massimo {mx:.2f} s oltre l'{baseline['near_budget_ratio']:.0%} "
                                     f"del budget ({near:.1f} s)"))
        elif ref is not None and mx > baseline["regression_ratio"] * ref["max_s"]:
            status = "REGRESSION"
            notes.append(("warning", f"{key}: massimo {mx:.2f} s, +{delta:.0%} rispetto al riferimento "
                                     f"{ref['max_s']:.2f} s"))
        else:
            status = "OK"
        out.append({"key": key, "median_s": r["median_s"], "max_s": mx,
                    "ref_max_s": None if ref is None else ref["max_s"], "delta": delta,
                    "budget_used": mx / budget, "breakdown": r.get("breakdown_median_s"), "status": status})
    if not any(o["key"].startswith("postgresql/") and "[" not in o["key"] for o in out):
        failed = True
        notes.append(("error", "nessuna misura PostgreSQL: il controllo di regressione non è verificabile"))
    return out, notes, failed


def markdown(results: list[dict]) -> str:
    lines = ["### Prestazioni della fase decisionale F1 (budget 10 s)", "",
             "| Backend/Python | Mediana | Massimo | Riferimento | Δ massimo | Budget usato | "
             "Letture | Valutazioni | Scritture | Commit | Esito |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for o in results:
        b = o["breakdown"] or {}
        def s(k, b=b):
            return f"{b[k]:.2f} s" if k in b else "—"
        ref = "—" if o["ref_max_s"] is None else f'{o["ref_max_s"]:.2f} s'
        delta = "—" if o["delta"] is None else f'{o["delta"]:+.0%}'
        lines.append(f'| {o["key"]} | {o["median_s"]:.2f} s | {o["max_s"]:.2f} s | {ref} | {delta} | '
                     f'{o["budget_used"]:.0%} | {s("read_s")} | {s("evaluate_s")} | {s("persist_s")} | '
                     f'{s("commit_s")} | {o["status"]} |')
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    baseline = json.loads(BASELINE.read_text())
    results, notes, failed = assess(load_rows(argv or ["."]), baseline)
    table = markdown(results)
    print(table)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(table)
    for level, msg in notes:
        print(f"::{level} title=Prestazioni F1::{msg}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
