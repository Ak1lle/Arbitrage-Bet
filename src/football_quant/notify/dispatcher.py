"""Outbox delle notifiche: crea i messaggi dagli eventi dei segnali e li invia.

- Ogni voce di `signal_history` produce al massimo una notifica per canale (vincolo unico).
- Senza Telegram configurato le notifiche sono marcate DRY_RUN (testo conservato nel DB).
- Errori di invio: nuovo tentativo al ciclo successivo, FAILED dopo `MAX_ATTEMPTS`.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.enums import NotificationStatus, SignalEventType
from football_quant.core.settings import Settings
from football_quant.db.models import Event, Notification, Signal, SignalHistory
from football_quant.notify.formatter import format_signal_message
from football_quant.notify.telegram import TelegramClient

CHANNEL = "telegram"
MAX_ATTEMPTS = 5


def enqueue(session: Session, history: list[SignalHistory], now: datetime) -> int:
    n = 0
    for h in history:
        sig = session.get(Signal, h.signal_id)
        ev = session.get(Event, sig.event_id)
        text = format_signal_message(
            SignalEventType(h.event_type), h.snapshot, sig.id, f"{ev.home_team.name} – {ev.away_team.name}",
            ev.competition.name, ev.kickoff_utc, h.reason, h.at,
        )
        session.add(Notification(history_id=h.id, signal_id=sig.id, channel=CHANNEL, status=str(NotificationStatus.PENDING),
                                 text=text, attempts=0, created_at=now))
        n += 1
    session.flush()
    return n


def build_client(settings: Settings) -> TelegramClient | None:
    if not settings.telegram_ready:
        return None
    return TelegramClient(settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id)  # type: ignore[union-attr]


def dispatch(session: Session, settings: Settings, now: datetime, client: TelegramClient | None = None, limit: int = 30) -> dict:
    client = client if client is not None else build_client(settings)
    pending = session.scalars(
        select(Notification).where(Notification.status == str(NotificationStatus.PENDING)).order_by(Notification.id).limit(limit)
    ).all()
    stats = {"sent": 0, "dry_run": 0, "failed": 0, "retry": 0}
    for n in pending:
        if client is None:
            n.status = str(NotificationStatus.DRY_RUN)
            stats["dry_run"] += 1
            continue
        n.attempts += 1
        res = client.send_message(n.text)
        if res.ok:
            n.status, n.sent_at, n.error = str(NotificationStatus.SENT), now, None
            stats["sent"] += 1
        else:
            n.error = res.error
            if n.attempts >= MAX_ATTEMPTS:
                n.status = str(NotificationStatus.FAILED)
                stats["failed"] += 1
            else:
                stats["retry"] += 1
            if res.retry_after_s:
                break  # rate limit: si riprova al ciclo successivo
    session.flush()
    return stats
