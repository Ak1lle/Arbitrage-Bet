"""AC-F0-14: nessun segreto, nessuna esecuzione di scommesse, confini tra moduli."""

from __future__ import annotations

import ast
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "football_quant"
PY_FILES = sorted(SRC.rglob("*.py"))

FORBIDDEN_IMPORTS = {"requests", "httpx", "aiohttp", "urllib3", "betfairlightweight", "websocket", "websockets",
                     "selenium", "playwright", "telegram", "telebot"}
FORBIDDEN_DEPS = FORBIDDEN_IMPORTS | {"betfair", "pinnacle", "python-telegram-bot"}
PLACEMENT = re.compile(r"place_?(bet|order)|placeOrders|submit_?bet|bet_?slip|execute_?bet|cash_?out", re.I)
SECRET = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['\"][A-Za-z0-9_\-]{12,}['\"]"
    r"|\b\d{8,10}:[A-Za-z0-9_-]{35}\b"  # formato token bot Telegram
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bsk-[A-Za-z0-9]{20,}\b|\bghp_[A-Za-z0-9]{30,}\b|\bAKIA[0-9A-Z]{16}\b"
)
# Moduli che possono accedere direttamente alle tabelle dei fatti.
FACT_ACCESS_ALLOWED = {"db", "repository", "lineage", "ingestion", "cli.py"}
FACT_MODELS = {"EventStateFact", "OddsQuoteFact", "ResultFact", "FactRegistry"}


def imports(path: Path) -> list[tuple[str, set[str]]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, set()) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.append((node.module, {a.name for a in node.names}))
    return out


def tracked_files() -> list[Path]:
    res = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [ROOT / p for p in res.stdout.splitlines() if (ROOT / p).is_file()]


def test_no_network_or_betting_libraries_imported():
    for f in PY_FILES:
        for mod, _ in imports(f):
            assert mod.split(".")[0] not in FORBIDDEN_IMPORTS, f"{f}: importa {mod}"


def test_no_betting_or_network_dependencies_declared():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    names = list(deps["dependencies"]) + [d for group in deps.get("optional-dependencies", {}).values() for d in group]
    for d in names:
        base = re.split(r"[<>=\[ ;]", d, maxsplit=1)[0].lower()
        assert base not in FORBIDDEN_DEPS, d


def test_no_placement_endpoints_or_functions():
    for f in PY_FILES:
        assert not PLACEMENT.search(f.read_text(encoding="utf-8")), f


def test_no_secrets_in_repository():
    offenders = []
    for f in tracked_files():
        if f.suffix in {".png", ".jpg", ".zip", ".db", ".sqlite"}:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if SECRET.search(text):
            offenders.append(str(f.relative_to(ROOT)))
    assert offenders == []


def test_no_env_file_committed():
    names = {p.name for p in tracked_files()}
    assert ".env" not in names
    assert ".env" in (ROOT / ".gitignore").read_text().split()


def test_settings_have_no_credential_defaults():
    from football_quant.core.settings import Settings

    for name in Settings.model_fields:
        assert not re.search(r"(?i)key|token|secret|password", name), name


def test_only_allowed_modules_touch_fact_tables():
    for f in PY_FILES:
        rel = f.relative_to(SRC)
        top = rel.parts[0]
        if top in FACT_ACCESS_ALLOWED:
            continue
        for mod, names in imports(f):
            if mod.endswith("db.models"):
                assert not (names & FACT_MODELS), f"{rel} importa modelli dei fatti {names & FACT_MODELS}"


def test_sending_logic_absent_in_f0():
    """Il perimetro F0 dell'outbox è solo scrittura: nessun modulo di consegna."""
    assert not (SRC / "notify" / "delivery.py").exists()
    assert not (SRC / "notify" / "telegram.py").exists()
