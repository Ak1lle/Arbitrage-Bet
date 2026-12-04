"""Lease del ciclo con owner univoco, heartbeat, scadenza e fencing token (ADR-018).

Garanzie:
- acquisizione: UPDATE condizionato (lease libera o scaduta) che incrementa il token;
- heartbeat: UPDATE condizionato a owner + token; se non aggiorna righe la lease è persa;
- fencing: ogni transazione di scrittura del ciclo blocca la riga della lease (FOR UPDATE su
  PostgreSQL, BEGIN IMMEDIATE su SQLite), verifica owner/token/scadenza all'inizio e di nuovo prima
  del commit. Finché la transazione è aperta nessun altro può acquisire la lease;
- i tempi vengono dalla TimeSource (orologio del database in esercizio).
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Connection, Engine, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from football_quant.db.models import CycleLease
from football_quant.orchestration.timesource import DatabaseTimeSource, TimeSource

lease_t = CycleLease.__table__


class LeaseLostError(RuntimeError):
    """La lease non appartiene più a questo processo: nessuna scrittura è consentita."""


def new_owner_id() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class LeaseState:
    name: str
    owner_id: str | None
    fencing_token: int
    lease_until: datetime | None


class Lease:
    def __init__(self, engine: Engine, name: str, *, ttl_s: float, commit_margin_s: float = 0.0,
                 owner_id: str | None = None, time_source: TimeSource | None = None) -> None:
        self.engine = engine
        self.name = name
        self.ttl = timedelta(seconds=ttl_s)
        self.commit_margin = timedelta(seconds=commit_margin_s)
        self.owner_id = owner_id or new_owner_id()
        self.time = time_source or DatabaseTimeSource()
        self.token: int | None = None
        self._lost = threading.Event()

    # ---------------------------------------------------------------- stato
    @property
    def held(self) -> bool:
        return self.token is not None and not self._lost.is_set()

    def mark_lost(self) -> None:
        self._lost.set()

    def state(self) -> LeaseState | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(lease_t).where(lease_t.c.name == self.name)).first()
        if row is None:
            return None
        return LeaseState(row.name, row.owner_id, row.fencing_token, row.lease_until)

    def _ensure_row(self, conn: Connection) -> None:
        if conn.execute(select(lease_t.c.name).where(lease_t.c.name == self.name)).first() is None:
            try:
                with conn.begin_nested():
                    conn.execute(insert(lease_t).values(name=self.name, fencing_token=0))
            except IntegrityError:
                pass  # creata da un altro processo nel frattempo

    # ---------------------------------------------------------------- operazioni
    def acquire(self) -> int | None:
        """Restituisce il nuovo fencing token, oppure None se la lease è di qualcun altro."""
        with self.engine.begin() as conn:
            self._ensure_row(conn)
            now = self.time.now(conn)
            res = conn.execute(
                update(lease_t)
                .where(lease_t.c.name == self.name,
                       or_(lease_t.c.owner_id.is_(None), lease_t.c.lease_until.is_(None), lease_t.c.lease_until < now))
                .values(owner_id=self.owner_id, fencing_token=lease_t.c.fencing_token + 1,
                        acquired_at=now, heartbeat_at=now, lease_until=now + self.ttl)
            )
            if res.rowcount != 1:
                return None
            token = conn.execute(select(lease_t.c.fencing_token).where(lease_t.c.name == self.name)).scalar_one()
        self.token = int(token)
        self._lost.clear()
        return self.token

    def heartbeat(self) -> bool:
        if self.token is None or self._lost.is_set():
            return False
        with self.engine.begin() as conn:
            now = self.time.now(conn)
            res = conn.execute(
                update(lease_t)
                .where(lease_t.c.name == self.name, lease_t.c.owner_id == self.owner_id,
                       lease_t.c.fencing_token == self.token, lease_t.c.lease_until >= now)
                .values(heartbeat_at=now, lease_until=now + self.ttl)
            )
            ok = res.rowcount == 1
        if not ok:
            self._lost.set()
        return ok

    def release(self) -> bool:
        if self.token is None:
            return False
        with self.engine.begin() as conn:
            now = self.time.now(conn)
            res = conn.execute(
                update(lease_t)
                .where(lease_t.c.name == self.name, lease_t.c.owner_id == self.owner_id,
                       lease_t.c.fencing_token == self.token)
                .values(owner_id=None, lease_until=now)
            )
        self.token = None
        return res.rowcount == 1

    # ---------------------------------------------------------------- fencing
    def _verify(self, conn: Connection, *, at_commit: bool) -> None:
        if self.token is None or self._lost.is_set():
            raise LeaseLostError("lease non posseduta o persa (heartbeat fallito)")
        stmt = select(lease_t).where(lease_t.c.name == self.name)
        if conn.dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        row = conn.execute(stmt).first()
        now = self.time.now(conn)
        margin = self.commit_margin if at_commit else timedelta(0)
        if (row is None or row.owner_id != self.owner_id or row.fencing_token != self.token
                or row.lease_until is None or row.lease_until < now + margin):
            self._lost.set()
            raise LeaseLostError(
                f"fencing fallito: token locale {self.token}, token corrente {getattr(row, 'fencing_token', None)}"
            )

    @contextmanager
    def fenced_session(self, session_factory) -> Iterator[Session]:
        """Sessione la cui transazione scrive solo se la lease è ancora di questo processo."""
        session: Session = session_factory()
        try:
            with session.begin():
                self._verify(session.connection(), at_commit=False)
                yield session
                session.flush()
                self._verify(session.connection(), at_commit=True)
        finally:
            session.close()


class HeartbeatThread(threading.Thread):
    """Rinnova la lease ogni `interval_s`; al primo fallimento la marca persa e si ferma."""

    def __init__(self, lease: Lease, interval_s: float) -> None:
        super().__init__(daemon=True, name=f"heartbeat-{lease.name}")
        self.lease = lease
        self.interval_s = interval_s
        self._stop_event = threading.Event()

    def run(self) -> None:
        while not self._stop_event.wait(self.interval_s):
            try:
                if not self.lease.heartbeat():
                    return
            except Exception:  # errore di database: la lease non è più garantita
                self.lease.mark_lost()
                return

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=self.interval_s + 5)
