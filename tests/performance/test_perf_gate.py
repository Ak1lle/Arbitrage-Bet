"""Il controllo di regressione rende visibile un peggioramento (in particolare su PostgreSQL)."""

import json

from tests.performance.perf_gate import BASELINE, assess, main, markdown

BASE = json.loads(BASELINE.read_text())


def row(backend, python, median, mx):
    return {"backend": backend, "python": python, "median_s": median, "max_s": mx,
            "breakdown_median_s": {"read_s": 1.0, "evaluate_s": 3.0, "persist_s": 2.0, "commit_s": 0.1}}


def test_baseline_values_pass():
    res, notes, failed = assess([row("postgresql", "3.12.8", 7.5, 7.6), row("sqlite", "3.11.9", 4.9, 5.4)], BASE)
    assert not failed and not notes and {r["status"] for r in res} == {"OK"}


def test_postgres_regression_is_flagged():
    res, notes, failed = assess([row("postgresql", "3.12.8", 6.0, 6.0), row("sqlite", "3.11.9", 7.0, 7.0)], BASE)
    by = {r["key"]: r["status"] for r in res}
    assert by["sqlite/3.11"] == "REGRESSION" and not failed  # +30% su 5,39 s
    res, notes, failed = assess([row("postgresql", "3.12.8", 8.2, 8.4)], BASE)
    assert res[0]["status"] == "NEAR_BUDGET" and notes[0][0] == "warning" and not failed


def test_over_budget_and_missing_postgres_fail():
    _, notes, failed = assess([row("postgresql", "3.12.8", 9.5, 10.5)], BASE)
    assert failed and notes[0][0] == "error"
    _, notes, failed = assess([row("sqlite", "3.12.1", 5.0, 5.0)], BASE)
    assert failed and "PostgreSQL" in notes[-1][1]


def test_markdown_and_exit_code(tmp_path, capsys):
    f = tmp_path / "perf.jsonl"
    f.write_text(json.dumps(row("postgresql", "3.12.8", 7.5, 9.2)) + "\n")
    assert main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "NEAR_BUDGET" in out and "::warning title=Prestazioni F1::" in out
    assert "| postgresql/3.12 |" in markdown(assess([row("postgresql", "3.12.8", 7.5, 7.6)], BASE)[0])


def test_mixed_ruleset_rows_checked_against_budget_only():
    mixed = {**row("postgresql", "3.12.8", 8.0, 9.0), "profile": "mixed_rulesets", "k_top": "per_ruleset"}
    res, notes, failed = assess([row("postgresql", "3.12.8", 7.5, 7.6), mixed], BASE)
    by = {r["key"]: r for r in res}
    assert by["postgresql/3.12 [mixed_rulesets, per_ruleset]"]["ref_max_s"] is None
    assert by["postgresql/3.12 [mixed_rulesets, per_ruleset]"]["status"] == "NEAR_BUDGET" and not failed
    _, _, failed = assess([mixed], BASE)
    assert failed  # manca la misura PostgreSQL di riferimento
