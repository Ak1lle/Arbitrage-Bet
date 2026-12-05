"""Simulazione F1 end-to-end: ingestione del profilo SIMULATION (generatore "f1-1") e fase decisionale
di arbitraggio sotto lease. Usata dalla CLI `fq arb` e dal test di prestazioni (M15). Solo dati SIMULATED:
nessun provider reale, nessuna credenziale, nessun segnale o notifica."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from football_quant.arbitrage.config import Thresholds
from football_quant.arbitrage.phase import arb_phase
from football_quant.arbitrage.profile import seed_f1_sim_profile
from football_quant.core.settings import Settings
from football_quant.core.time import ManualClock
from football_quant.ingestion.pipeline import Ingestor
from football_quant.ingestion.reference import seed_f1_simulated_sources, seed_reference
from football_quant.orchestration.cycle import CycleOutcome, CycleRunner
from football_quant.orchestration.lease import Lease
from football_quant.providers.registry import ProviderRegistry
from football_quant.providers.simulated import (
    F1Disturbances,
    SimF1FixturesProvider,
    SimF1OddsProvider,
    SimWorld,
    build_f1_world,
)


@dataclass
class F1Simulation:
    engine: Engine
    sf: sessionmaker[Session]
    clock: ManualClock
    settings: Settings
    world: SimWorld
    registry: ProviderRegistry
    runner: CycleRunner
    outcomes: list[CycleOutcome] = field(default_factory=list)

    @classmethod
    def setup(cls, engine: Engine, sf: sessionmaker[Session], settings: Settings, start: datetime, *,
              seed: int | None = None, events: int = 30, disturb: F1Disturbances | None = None) -> F1Simulation:
        clock = ManualClock(start)
        with sf() as s, s.begin():
            seed_reference(s, clock.now())
            seed_f1_simulated_sources(s, clock.now())
            seed_f1_sim_profile(s, clock.now())
        world = build_f1_world(settings.sim_seed if seed is None else seed, start, events)
        registry = ProviderRegistry()
        for p in (SimF1FixturesProvider(world, disturb), SimF1OddsProvider(world, disturb)):
            registry.register(p)
        lease = Lease(engine, settings.lease_name, ttl_s=settings.lease_ttl_s,
                      commit_margin_s=settings.lease_commit_margin_s)
        return cls(engine, sf, clock, settings, world, registry, CycleRunner(engine, sf, lease, clock))

    def ingestion(self, ctx) -> list[dict]:
        out = []
        for code in (SimF1FixturesProvider.code, SimF1OddsProvider.code):
            with self.sf() as s:
                provider, source = self.registry.startable(s, code)
            rep = Ingestor(ctx.transaction, self.clock, self.settings, cycle_id=ctx.cycle_id,
                           fencing_token=ctx.token).ingest(provider, source)
            out.append(rep.__dict__)
        return out

    def cycle(self, *, ingest: bool = True, decide: bool = True, thresholds: Thresholds | None = None,
              budget_s: float | None = None) -> CycleOutcome:
        phases = {}
        if ingest:
            phases["ingestion"] = self.ingestion
        if decide:
            phases["arbitrage"] = arb_phase(thresholds, budget_s=budget_s)
        outcome = self.runner.run(phases)
        self.outcomes.append(outcome)
        return outcome
