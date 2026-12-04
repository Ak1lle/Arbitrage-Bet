"""Esecuzione di un ciclo sotto lease (ARCHITECTURE §2.3, FLOWS §1).

1. acquisizione della lease (se occupata: ciclo SKIPPED);
2. in una transazione con fencing: i cicli RUNNING della stessa lease con token inferiore diventano
   ABANDONED (recupero dopo crash) e si crea il ciclo corrente;
3. heartbeat in un thread separato;
4. fasi (ingestione, decisione) fornite dal chiamante: ognuna apre le proprie transazioni con fencing;
5. chiusura del ciclo (COMPLETED / FAILED) e rilascio della lease.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import Engine, update
from sqlalchemy.orm import Session, sessionmaker

from football_quant.core.enums import CycleStatus
from football_quant.core.time import Clock
from football_quant.db.models import Cycle
from football_quant.orchestration.lease import HeartbeatThread, Lease, LeaseLostError


@dataclass
class CycleContext:
    cycle_id: int
    token: int
    lease: Lease
    session_factory: sessionmaker[Session]
    clock: Clock

    def transaction(self):
        """Transazione di scrittura con fencing."""
        return self.lease.fenced_session(self.session_factory)


Phase = Callable[[CycleContext], object]


@dataclass
class CycleOutcome:
    status: CycleStatus
    cycle_id: int | None
    token: int | None
    results: dict[str, object] = field(default_factory=dict)
    error: str | None = None


class CycleRunner:
    def __init__(self, engine: Engine, session_factory: sessionmaker[Session], lease: Lease, clock: Clock,
                 heartbeat_s: float | None = None) -> None:
        self.engine = engine
        self.session_factory = session_factory
        self.lease = lease
        self.clock = clock
        self.heartbeat_s = heartbeat_s

    def _record_skipped(self) -> int:
        with self.session_factory() as s, s.begin():
            c = Cycle(lease_name=self.lease.name, owner_id=self.lease.owner_id, fencing_token=None,
                      started_at=self.clock.now(), finished_at=self.clock.now(), status=CycleStatus.SKIPPED,
                      error="lease occupata da un altro processo")
            s.add(c)
            s.flush()
            return c.id

    def run(self, phases: dict[str, Phase]) -> CycleOutcome:
        token = self.lease.acquire()
        if token is None:
            return CycleOutcome(CycleStatus.SKIPPED, self._record_skipped(), None)
        with self.lease.fenced_session(self.session_factory) as s:
            s.execute(update(Cycle).where(Cycle.lease_name == self.lease.name, Cycle.status == CycleStatus.RUNNING,
                                          Cycle.fencing_token < token)
                      .values(status=CycleStatus.ABANDONED, finished_at=self.clock.now(),
                              error="ciclo interrotto: lease scaduta e ripresa da un altro processo"))
            cycle = Cycle(lease_name=self.lease.name, owner_id=self.lease.owner_id, fencing_token=token,
                          started_at=self.clock.now(), status=CycleStatus.RUNNING)
            s.add(cycle)
            s.flush()
            cycle_id = cycle.id
        ctx = CycleContext(cycle_id, token, self.lease, self.session_factory, self.clock)
        hb = HeartbeatThread(self.lease, self.heartbeat_s) if self.heartbeat_s else None
        if hb:
            hb.start()
        outcome = CycleOutcome(CycleStatus.COMPLETED, cycle_id, token)
        try:
            for name, phase in phases.items():
                outcome.results[name] = phase(ctx)
        except LeaseLostError as exc:
            outcome.status, outcome.error = CycleStatus.FAILED, f"lease persa: {exc}"
        except Exception as exc:  # noqa: BLE001 - il ciclo registra il fallimento e prosegue
            outcome.status, outcome.error = CycleStatus.FAILED, f"{type(exc).__name__}: {exc}"
        finally:
            if hb:
                hb.stop()
        if not self.lease.held:
            # Lease persa durante il ciclo: il processo non può più scrivere nemmeno lo stato del ciclo,
            # che resta RUNNING finché il prossimo detentore non lo marca ABANDONED.
            outcome.status = CycleStatus.FAILED
            outcome.error = outcome.error or "lease persa durante il ciclo"
        else:
            try:
                with self.lease.fenced_session(self.session_factory) as s:
                    s.execute(update(Cycle).where(Cycle.id == cycle_id)
                              .values(status=outcome.status, finished_at=self.clock.now(), error=outcome.error))
            except LeaseLostError as exc:
                outcome.status, outcome.error = CycleStatus.FAILED, f"lease persa: {exc}"
            self.lease.release()
        return outcome
