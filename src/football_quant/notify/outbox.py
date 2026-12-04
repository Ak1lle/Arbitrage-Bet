"""Outbox transazionale (ADR-016) — perimetro F0.

F0 fornisce solo la scrittura dell'evento nella STESSA transazione della transizione del segnale,
con event_id UUID univoco e chiave di idempotenza (versione, tipo, canale). Nessuna logica di
invio: consegna, retry, UNCERTAIN e Telegram arrivano in F2.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from football_quant.core.canonical import canonical_json
from football_quant.core.enums import OutboxChannel
from football_quant.core.time import require_utc
from football_quant.db.models import OutboxEvent, SignalVersion


def write_outbox_event(session: Session, *, signal_version: SignalVersion, event_type: str,
                       channel: OutboxChannel, payload: Any, created_at: datetime,
                       decision_id: int | None = None) -> OutboxEvent:
    if not session.in_transaction():
        raise RuntimeError("l'evento di outbox va scritto dentro la transazione della transizione")
    if signal_version.id is None:
        session.flush()
    ev = OutboxEvent(event_id=str(uuid.uuid4()), signal_id=signal_version.signal_id,
                     signal_version_id=signal_version.id, event_type=event_type, channel=OutboxChannel(channel),
                     payload=canonical_json(payload), decision_id=decision_id, created_at=require_utc(created_at))
    session.add(ev)
    session.flush()
    return ev
