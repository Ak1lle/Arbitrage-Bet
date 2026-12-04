"""Quarantena: dati non identificabili o non normalizzabili. Aggregati per impronta."""

from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.db.models import Quarantine


def quarantine(session: Session, source: str, kind: str, reason: str, detail: str, now: datetime) -> None:
    fp = hashlib.sha1(f"{source}|{kind}|{reason}|{detail}".encode()).hexdigest()
    row = session.scalar(select(Quarantine).where(Quarantine.fingerprint == fp))
    if row is None:
        session.add(
            Quarantine(source=source, kind=kind, reason=reason, detail=detail[:2000], fingerprint=fp,
                       occurrences=1, first_seen_at=now, last_seen_at=now)
        )
    else:
        row.occurrences += 1
        row.last_seen_at = now
