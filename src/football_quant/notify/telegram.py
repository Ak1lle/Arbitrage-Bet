"""Client minimo per la Telegram Bot API (solo invio messaggi).

Token e chat id arrivano solo dalla configurazione (variabili d'ambiente). Il trasporto HTTP è
iniettabile per i test: nessuna chiamata reale nei test automatici.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

Transport = Callable[[str, bytes, float], tuple[int, bytes]]


def urllib_transport(url: str, body: bytes, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL fisso api.telegram.org
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


@dataclass
class SendResult:
    ok: bool
    message_id: int | None = None
    error: str | None = None
    retry_after_s: float | None = None


class TelegramClient:
    API = "https://api.telegram.org"

    def __init__(self, token: str, chat_id: str, transport: Transport = urllib_transport, timeout: float = 10.0) -> None:
        if not token or not chat_id:
            raise ValueError("token e chat_id obbligatori")
        self._token = token
        self.chat_id = chat_id
        self.transport = transport
        self.timeout = timeout

    def __repr__(self) -> str:  # non esporre mai il token
        return f"TelegramClient(chat_id={self.chat_id!r}, token=***)"

    def send_message(self, text: str) -> SendResult:
        url = f"{self.API}/bot{self._token}/sendMessage"
        body = json.dumps({"chat_id": self.chat_id, "text": text[:4096], "parse_mode": "HTML",
                           "disable_web_page_preview": True}).encode()
        try:
            status, raw = self.transport(url, body, self.timeout)
        except OSError as exc:
            return SendResult(False, error=f"rete: {exc.__class__.__name__}")
        try:
            data = json.loads(raw.decode() or "{}")
        except ValueError:
            data = {}
        if status == 200 and data.get("ok"):
            return SendResult(True, message_id=data.get("result", {}).get("message_id"))
        retry = (data.get("parameters") or {}).get("retry_after")
        return SendResult(False, error=f"HTTP {status}: {data.get('description', 'risposta non valida')}", retry_after_s=retry)
