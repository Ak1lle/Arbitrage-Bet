"""Caricamento del registro di riferimento (competizioni, squadre, alias) nel database.

Il registro è l'autorità: i provider non creano squadre o competizioni nuove. Un nome non
riconducibile al registro va in quarantena.
"""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.text import normalize_name
from football_quant.db.models import Competition, Team, TeamAlias


def load_reference() -> dict:
    return json.loads(resources.files("football_quant.reference").joinpath("teams.json").read_text("utf-8"))


def seed_reference(session: Session, now: datetime) -> tuple[int, int]:
    data = load_reference()
    n_comp = n_team = 0
    for c in data["competitions"]:
        if session.scalar(select(Competition).where(Competition.code == c["code"])) is None:
            session.add(Competition(code=c["code"], name=c["name"], country=c["country"], aliases=c["aliases"]))
            n_comp += 1
    session.flush()
    for t in data["teams"]:
        team = session.scalar(select(Team).where(Team.code == t["code"]))
        if team is None:
            team = Team(code=t["code"], name=t["name"], country=t["country"], normalized=normalize_name(t["name"]))
            session.add(team)
            session.flush()
            n_team += 1
        for alias in [t["name"], *t["aliases"]]:
            norm = normalize_name(alias)
            exists = session.scalar(select(TeamAlias).where(TeamAlias.normalized == norm, TeamAlias.source == "*"))
            if exists is None:
                session.add(
                    TeamAlias(team_id=team.id, alias=alias, normalized=norm, source="*", method="REFERENCE", confidence=1.0, created_at=now)
                )
                session.flush()
    session.commit()
    return n_comp, n_team
