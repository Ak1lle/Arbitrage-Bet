import json
from datetime import timedelta

from football_quant.core.enums import SignalEventType
from football_quant.core.settings import Settings
from football_quant.notify.formatter import format_signal_message
from football_quant.notify.telegram import TelegramClient
from tests.conftest import NOW

SNAP = {
    "status": "ACTIVE", "version": 1, "market": "Over/Under 2.5 [90']", "phase": "PRE_MATCH", "data_nature": "SIMULATED",
    "legs": [
        {"selection_label": "Over 2.5", "price": 2.10, "bookmaker": "Alfa Bet (SIM)", "stake_rounded": 49.5, "commission": 0},
        {"selection_label": "Under 2.5", "price": 2.05, "bookmaker": "Hotel Exchange (SIM)", "stake_rounded": 50.5, "commission": 0.05},
    ],
    "roi": 0.0123, "profit": 1.23, "total_stake": 100.0, "implied_sum": 0.9638, "margin": 0.0362,
    "quality_score": 91, "valid_until": (NOW + timedelta(minutes=2)).isoformat(),
}


def msg(kind=SignalEventType.CREATED):
    return format_signal_message(kind, SNAP, "SIG-ABC", "Inter – Milan", "Serie A", NOW + timedelta(hours=2), "motivo <x>", NOW)


def test_message_contains_required_fields():
    text = msg()
    for part in ["Inter – Milan", "Serie A", "Over/Under 2.5", "2.10", "2.05", "Alfa Bet (SIM)", "Hotel Exchange (SIM)",
                 "1.23%", "49.50", "50.50", "Valido fino a", "ACTIVE", "SIG-ABC", "DATI SIMULATI", "nessuna scommessa"]:
        assert part in text, part
    assert "motivo &lt;x&gt;" in text  # HTML sicuro


def test_revocation_message_has_status_and_reason():
    text = msg(SignalEventType.REVOKED)
    assert "REVOCATO" in text and "motivo" in text


def test_client_sends_and_hides_token():
    calls = []

    def transport(url, body, timeout):
        calls.append((url, json.loads(body)))
        return 200, b'{"ok": true, "result": {"message_id": 7}}'

    client = TelegramClient("123:SECRET", "42", transport=transport)
    res = client.send_message("ciao")
    assert res.ok and res.message_id == 7
    assert calls[0][1]["chat_id"] == "42" and calls[0][1]["parse_mode"] == "HTML"
    assert "SECRET" not in repr(client)


def test_client_reports_errors_and_rate_limits():
    client = TelegramClient("t", "c", transport=lambda u, b, t: (429, b'{"ok": false, "description": "Too Many Requests", "parameters": {"retry_after": 3}}'))
    res = client.send_message("x")
    assert not res.ok and res.retry_after_s == 3 and "429" in res.error

    def boom(u, b, t):
        raise OSError("down")

    assert not TelegramClient("t", "c", transport=boom).send_message("x").ok


def test_telegram_not_ready_without_credentials():
    assert not Settings(_env_file=None, telegram_enabled=True).telegram_ready
    assert Settings(_env_file=None, telegram_enabled=True, telegram_bot_token="a", telegram_chat_id="b").telegram_ready
