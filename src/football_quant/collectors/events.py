"""Event Collector: importa gli eventi dai provider e li identifica univocamente.

- ID canonico deterministico: competizione + squadre + data del calcio d'inizio.
- Un evento esterno è collegato a un evento canonico con le stesse squadre (stesso ordine
  casa/trasferta) e calcio d'inizio entro la tolleranza. Squadre invertite → quarantena.
- Solo i provider con `creates_events` creano eventi nuovi; gli altri si collegano o vanno in
  quarantena.
- Fase (pre-match/live/...) e punteggio: autorità del provider principale; gli altri aggiornano
  solo se il principale non ha aggiornato di recente.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from football_quant.collectors.entity_resolution import CompetitionResolver, TeamResolver
from football_quant.collectors.quarantine import quarantine
from football_quant.core.enums import ProviderStatus
from football_quant.core.settings import Settings
from football_quant.db.models import Competition, Event, EventSourceRef, IngestionRun, Team
from football_quant.providers.base import EventProvider

MASTER_STALE_S = 120


def canonical_event_id(comp_code: str, home_code: str, away_code: str, kickoff: datetime) -> str:
    raw = f"{comp_code}|{home_code}|{away_code}|{kickoff:%Y-%m-%d}"
    return "EV-" + hashlib.sha1(raw.encode()).hexdigest()[:12].upper()


@dataclass
class CollectStats:
    items_in: int = 0
    stored: int = 0
    rejected: int = 0
    errors: list[str] = field(default_factory=list)


def collect_events(
    session: Session, provider: EventProvider, now: datetime, settings: Settings, cycle_id: int | None = None
) -> IngestionRun:
    run = IngestionRun(cycle_id=cycle_id, source=provider.name, kind="EVENTS", started_at=now, status="RUNNING",
                       data_nature=str(provider.data_nature))
    session.add(run)
    session.flush()
    try:
        result = provider.fetch_events(now)
    except Exception as exc:  # un provider non deve mai bloccare il ciclo
        run.status, run.error, run.finished_at = str(ProviderStatus.UNAVAILABLE), f"eccezione: {exc!r}", now
        return run
    run.status = str(result.status)
    if not result.usable:
        run.error = "; ".join(result.errors) or "provider non disponibile"
        run.finished_at = now
        return run

    teams = TeamResolver(session)
    comps = CompetitionResolver(session)
    run.items_in = len(result.items)
    for pe in result.items:
        if pe.source != provider.name:
            quarantine(session, provider.name, "EVENT", "SOURCE_MISMATCH", pe.external_id, now)
            run.items_rejected += 1
            continue
        cres = comps.resolve(pe.competition)
        if not cres.ok:
            quarantine(session, provider.name, "COMPETITION", "UNRESOLVED", cres.reason, now)
            run.items_rejected += 1
            continue
        comp = comps.by_id[cres.entity_id]  # type: ignore[index]
        h = teams.resolve(pe.home, provider.name, comp.country, now)
        a = teams.resolve(pe.away, provider.name, comp.country, now)
        bad = [r for r in (h, a) if not r.ok]
        if bad:
            for r in bad:
                quarantine(session, provider.name, "TEAM", r.method, r.reason, now)
            run.items_rejected += 1
            continue
        if h.entity_id == a.entity_id:
            quarantine(session, provider.name, "EVENT", "SAME_TEAM", f"{pe.home} vs {pe.away}", now)
            run.items_rejected += 1
            continue
        confidence = min(h.confidence, a.confidence)
        event = _link(session, provider, pe, comp, h.entity_id, a.entity_id, confidence, now, settings)  # type: ignore[arg-type]
        if event is None:
            run.items_rejected += 1
            continue
        _update_state(event, pe, provider, now)
        run.items_stored += 1
    run.finished_at = now
    return run


def _link(session, provider, pe, comp: Competition, home_id: int, away_id: int, confidence: float, now, settings) -> Event | None:
    ref = session.scalar(select(EventSourceRef).where(EventSourceRef.source == provider.name, EventSourceRef.external_id == pe.external_id))
    if ref is not None:
        event = session.get(Event, ref.event_id)
        if event.home_team_id != home_id or event.away_team_id != away_id:
            quarantine(session, provider.name, "EVENT", "REF_CONFLICT",
                       f"{pe.external_id}: squadre cambiate rispetto all'evento {event.id}", now)
            return None
        ref.last_seen_at = now
        ref.raw_home, ref.raw_away, ref.raw_kickoff = pe.home, pe.away, pe.kickoff_utc
        ref.confidence = confidence
        return event

    tol = settings.kickoff_tolerance_s
    candidates = session.scalars(
        select(Event).where(Event.competition_id == comp.id,
                            ((Event.home_team_id == home_id) & (Event.away_team_id == away_id))
                            | ((Event.home_team_id == away_id) & (Event.away_team_id == home_id)))
    ).all()
    near = [e for e in candidates if abs((e.kickoff_utc - pe.kickoff_utc).total_seconds()) <= tol]
    same = [e for e in near if e.home_team_id == home_id]
    if not same and near:
        quarantine(session, provider.name, "EVENT", "HOME_AWAY_SWAPPED",
                   f"{pe.external_id}: {pe.home} - {pe.away} risulta invertito rispetto a {near[0].id}", now)
        return None
    if len(same) > 1:
        quarantine(session, provider.name, "EVENT", "AMBIGUOUS", f"{pe.external_id}: più eventi compatibili", now)
        return None
    if same:
        event = same[0]
    elif provider.creates_events:
        home = session.get(Team, home_id)
        away = session.get(Team, away_id)
        eid = canonical_event_id(comp.code, home.code, away.code, pe.kickoff_utc)
        event = session.get(Event, eid)
        if event is None:
            event = Event(id=eid, competition_id=comp.id, home_team_id=home_id, away_team_id=away_id,
                          kickoff_utc=pe.kickoff_utc, phase=str(pe.phase), data_nature=str(pe.data_nature),
                          phase_source=provider.name, created_at=now, updated_at=now)
            session.add(event)
            session.flush()
    else:
        quarantine(session, provider.name, "EVENT", "EVENT_NOT_FOUND",
                   f"{pe.external_id}: {pe.home} - {pe.away} {pe.kickoff_utc:%Y-%m-%d %H:%M} non presente nel calendario", now)
        return None
    session.add(EventSourceRef(event_id=event.id, source=provider.name, external_id=pe.external_id, raw_home=pe.home,
                               raw_away=pe.away, raw_competition=pe.competition, raw_kickoff=pe.kickoff_utc,
                               confidence=confidence, first_seen_at=now, last_seen_at=now))
    session.flush()
    return event


def _update_state(event: Event, pe, provider, now: datetime) -> None:
    master_recent = event.phase_source != provider.name and (now - event.updated_at).total_seconds() < MASTER_STALE_S
    if not provider.creates_events and master_recent:
        return
    if provider.creates_events:
        event.kickoff_utc = pe.kickoff_utc
    event.phase = str(pe.phase)
    event.minute = pe.minute
    event.home_score = pe.home_score
    event.away_score = pe.away_score
    event.phase_source = provider.name
    event.updated_at = now
