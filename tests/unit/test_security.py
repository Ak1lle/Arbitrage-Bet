"""Regole di progetto verificate automaticamente."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"


def _files():
    return [p for p in SRC.rglob("*.py")]


def test_no_hardcoded_telegram_tokens_or_keys():
    token = re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b")
    key = re.compile(r"(api[_-]?key|secret|password)\s*=\s*['\"][^'\"]{8,}['\"]", re.I)
    for f in _files():
        text = f.read_text()
        assert not token.search(text), f
        assert not key.search(text), f


def test_no_bet_placement_code():
    forbidden = re.compile(r"(place_?bet|placeorder|place_order|submit_bet|bet_slip|betslip|/bets/place)", re.I)
    for f in _files():
        assert not forbidden.search(f.read_text()), f


def test_env_example_has_no_values_for_secrets():
    env = (SRC.parent / ".env.example").read_text()
    for line in env.splitlines():
        if line.startswith(("FQ_TELEGRAM_BOT_TOKEN", "FQ_TELEGRAM_CHAT_ID")):
            assert line.split("=", 1)[1].strip() == ""
