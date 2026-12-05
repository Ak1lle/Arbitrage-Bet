"""Caricamento del registro di riferimento e delle fonti/bookmaker simulati (idempotente)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.enums import (
    AliasMethod,
    ApprovalStatus,
    BookmakerKind,
    CompetitionKind,
    KnownStatus,
    SourceKind,
)
from football_quant.core.text import normalize_name
from football_quant.db.models import Bookmaker, Competition, Source, Team, TeamAlias
from football_quant.providers.simulated import SIM_BOOKMAKERS, SimFixturesProvider, SimOddsProvider
from football_quant.reference.data import load_reference

REFERENCE_SOURCE = "*"


def seed_reference(session: Session, now: datetime) -> None:
    data = load_reference()
    for c in data["competitions"]:
        if session.scalar(select(Competition).where(Competition.code == c["code"])) is None:
            session.add(Competition(code=c["code"], name=c["name"], country=c["country"], aliases=c["aliases"],
                                    kind=CompetitionKind.CUP if c["country"] == "EU" else CompetitionKind.LEAGUE))
    session.flush()
    for t in data["teams"]:
        team = session.scalar(select(Team).where(Team.code == t["code"]))
        if team is None:
            team = Team(code=t["code"], canonical_name=t["name"], country=t["country"])
            session.add(team)
            session.flush()
        for alias in [t["name"], *t["aliases"]]:
            norm = normalize_name(alias)
            exists = session.scalar(select(TeamAlias).where(TeamAlias.team_id == team.id,
                                                            TeamAlias.alias_normalized == norm,
                                                            TeamAlias.source_code == REFERENCE_SOURCE))
            if exists is None:
                session.add(TeamAlias(team_id=team.id, alias=alias, alias_normalized=norm,
                                      source_code=REFERENCE_SOURCE, method=AliasMethod.REFERENCE,
                                      confidence=Decimal(1), created_at=now))
                session.flush()


def seed_simulated_sources(session: Session, now: datetime) -> None:
    """Fonti e bookmaker simulati. Le fonti simulate sono approvate per definizione (nessun dato reale)."""
    for code in (SimFixturesProvider.code, SimOddsProvider.code):
        if session.scalar(select(Source).where(Source.code == code)) is None:
            session.add(Source(code=code, kind=SourceKind.SIMULATED, approval_status=ApprovalStatus.APPROVED,
                               approved_at=now, approved_by="system: fonte simulata, nessun dato reale"))
    for code, name, kind in SIM_BOOKMAKERS:
        if session.scalar(select(Bookmaker).where(Bookmaker.code == code)) is None:
            session.add(Bookmaker(code=code, name=name, kind=BookmakerKind(kind), stake_step=None,
                                  stake_step_status=KnownStatus.UNKNOWN, min_stake=None,
                                  min_stake_status=KnownStatus.UNKNOWN))
    session.flush()


def seed_f1_simulated_sources(session: Session, now: datetime) -> None:
    """Fonti simulate del profilo F1 (approvate per definizione: nessun dato reale)."""
    from football_quant.providers.simulated import SimF1FixturesProvider, SimF1OddsProvider

    for code in (SimF1FixturesProvider.code, SimF1OddsProvider.code):
        if session.scalar(select(Source).where(Source.code == code)) is None:
            session.add(Source(code=code, kind=SourceKind.SIMULATED, approval_status=ApprovalStatus.APPROVED,
                               approved_at=now, approved_by="system: fonte simulata F1, nessun dato reale"))
    session.flush()
