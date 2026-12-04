"""Identificazione di squadre e competizioni.

Ordine: alias esatto (normalizzato) → somiglianza testuale con soglia e distacco minimo dal
secondo candidato → altrimenti non risolto (quarantena). La ricerca è limitata alle squadre del
paese della competizione (tutte per le coppe europee). Le corrispondenze per somiglianza sono
salvate come alias specifici della fonte, con la loro confidenza.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.core.text import normalize_name
from football_quant.db.models import Competition, Team, TeamAlias

FUZZY_MIN = 0.88
FUZZY_GAP = 0.05


@dataclass(frozen=True)
class Resolution:
    entity_id: int | None
    confidence: float
    method: str
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.entity_id is not None


class TeamResolver:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.teams = {t.id: t for t in session.scalars(select(Team))}
        self.aliases: list[TeamAlias] = list(session.scalars(select(TeamAlias)))

    def _scope(self, country: str | None) -> set[int]:
        return {tid for tid, t in self.teams.items() if country in (None, "EU") or t.country == country}

    def resolve(self, raw: str, source: str, country: str | None, now: datetime) -> Resolution:
        norm = normalize_name(raw)
        scope = self._scope(country)
        exact = {a.team_id: a for a in self.aliases if a.normalized == norm and a.source in ("*", source) and a.team_id in scope}
        if len(exact) == 1:
            a = next(iter(exact.values()))
            return Resolution(a.team_id, a.confidence, "ALIAS" if a.method != "FUZZY" else "FUZZY")
        if len(exact) > 1:
            return Resolution(None, 0.0, "AMBIGUOUS", f"alias {raw!r} associato a più squadre")
        best: dict[int, float] = {}
        for a in self.aliases:
            if a.team_id in scope and a.source in ("*", source):
                r = SequenceMatcher(None, norm, a.normalized).ratio()
                best[a.team_id] = max(best.get(a.team_id, 0.0), r)
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        if ranked:
            top_id, top = ranked[0]
            second = ranked[1][1] if len(ranked) > 1 else 0.0
            if top >= FUZZY_MIN and top - second >= FUZZY_GAP:
                alias = TeamAlias(team_id=top_id, alias=raw, normalized=norm, source=source, method="FUZZY",
                                  confidence=round(top, 3), created_at=now)
                self.session.add(alias)
                self.aliases.append(alias)
                return Resolution(top_id, round(top, 3), "FUZZY")
            return Resolution(None, top, "UNRESOLVED", f"{raw!r}: miglior candidato {self.teams[top_id].name!r} ({top:.2f}), sotto soglia o ambiguo")
        return Resolution(None, 0.0, "UNRESOLVED", f"{raw!r}: nessun candidato")


class CompetitionResolver:
    def __init__(self, session: Session) -> None:
        self.index: dict[str, int] = {}
        self.by_id: dict[int, Competition] = {}
        for c in session.scalars(select(Competition)):
            self.by_id[c.id] = c
            for name in [c.name, c.code, *(c.aliases or [])]:
                self.index.setdefault(normalize_name(name), c.id)

    def resolve(self, raw: str) -> Resolution:
        cid = self.index.get(normalize_name(raw))
        if cid is None:
            return Resolution(None, 0.0, "UNRESOLVED", f"competizione {raw!r} non nel registro")
        return Resolution(cid, 1.0, "ALIAS")
