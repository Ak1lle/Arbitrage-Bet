"""Validation Engine: un'opportunità è VERIFIED solo se nessun controllo è FAIL.

Un dato essenziale mancante (timestamp, fonte, quota corrente, esito) produce sempre FAIL.
I limiti di puntata non forniti dal provider producono WARN: l'informazione è dichiarata come
mancante, non inventata.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from football_quant.arbitrage.detector import calculate_for, max_age_for
from football_quant.arbitrage.models import BoardQuote, Check, Opportunity
from football_quant.core.enums import CheckStatus, EventPhase, QuoteStatus
from football_quant.core.settings import Settings

PASS, WARN, FAIL = CheckStatus.PASS, CheckStatus.WARN, CheckStatus.FAIL

BoardLookup = Callable[[tuple[str, int, str, str]], BoardQuote | None]


def _skew_for(phase: EventPhase, settings: Settings) -> float:
    return settings.max_leg_skew_live_s if phase is EventPhase.LIVE else settings.max_leg_skew_prematch_s


def validate(opp: Opportunity, now: datetime, settings: Settings, lookup: BoardLookup | None = None) -> Opportunity:
    checks: list[Check] = []
    ev = opp.event
    legs = opp.legs

    # 1. Dati essenziali presenti
    missing = [
        f"{q.bookmaker_code}/{q.selection}"
        for q in legs
        if q.source_updated_at is None or q.fetched_at is None or not q.source
    ]
    checks.append(
        Check("DATA_COMPLETE", FAIL, f"timestamp o fonte mancanti: {', '.join(missing)}")
        if missing
        else Check("DATA_COMPLETE", PASS, "fonte e timestamp presenti su ogni quota")
    )

    # 2. Stesso evento, identificato con confidenza sufficiente, ancora giocabile
    if any(q.event_id != ev.event_id for q in legs):
        checks.append(Check("SAME_EVENT", FAIL, "le quote appartengono a eventi diversi"))
    elif (conf := ev.confidence_for({q.source for q in legs})) < settings.min_entity_confidence:
        checks.append(Check("SAME_EVENT", FAIL, f"identificazione evento incerta ({conf:.2f}) per le fonti usate"))
    else:
        checks.append(Check("SAME_EVENT", PASS, f"evento unico, confidenza {conf:.2f}, fonti: {', '.join(ev.sources)}"))

    if ev.phase is not opp.phase:
        checks.append(Check("EVENT_STATE", FAIL, f"fase cambiata: {opp.phase} → {ev.phase}"))
    elif ev.phase is EventPhase.PRE_MATCH and now >= ev.kickoff_utc:
        checks.append(Check("EVENT_STATE", FAIL, "calcio d'inizio già passato per un'opportunità pre-match"))
    elif ev.phase not in (EventPhase.PRE_MATCH, EventPhase.LIVE):
        checks.append(Check("EVENT_STATE", FAIL, f"evento non giocabile: {ev.phase}"))
    else:
        checks.append(Check("EVENT_STATE", PASS, str(ev.phase)))

    # 3. Stesso mercato, stessa linea, stessa regola di liquidazione
    specs = {leg.spec for leg in opp.cover.legs}
    if any((q.spec, q.selection) != (cl.spec, cl.selection) for q, cl in zip(legs, opp.cover.legs)) or len(legs) != len(opp.cover.legs):
        checks.append(Check("SAME_MARKET", FAIL, "le quote non corrispondono all'insieme di esiti"))
    elif len({(s.period, s.settlement) for s in specs}) > 1:
        checks.append(Check("SAME_MARKET", FAIL, "periodi o regole di liquidazione diversi"))
    elif opp.cover.kind == "SINGLE_MARKET" and len(specs) != 1:
        checks.append(Check("SAME_MARKET", FAIL, "mercati diversi nello stesso insieme"))
    else:
        checks.append(Check("SAME_MARKET", PASS, opp.cover.label))

    lines = {(s.market_type, s.line, s.team) for s in specs if s.line is not None}
    if len({(mt, team) for mt, _, team in lines}) != len(lines):
        checks.append(Check("SAME_LINE", FAIL, "linee diverse sullo stesso mercato"))
    else:
        checks.append(Check("SAME_LINE", PASS, "linee identiche" if lines else "mercato senza linea"))

    # 4. Regole dei bookmaker compatibili, natura dei dati omogenea
    profiles = {q.settlement_profile for q in legs}
    if len(profiles) > 1:
        checks.append(Check("RULES_COMPATIBLE", FAIL, f"regolamenti dei bookmaker diversi: {', '.join(sorted(profiles))}"))
    else:
        checks.append(Check("RULES_COMPATIBLE", PASS, f"regolamento {next(iter(profiles))}"))
    natures = {q.data_nature for q in legs} | {ev.data_nature}
    if len(natures) > 1:
        checks.append(Check("DATA_NATURE", FAIL, f"dati di natura diversa combinati: {', '.join(sorted(natures))}"))
    else:
        checks.append(Check("DATA_NATURE", PASS, next(iter(natures))))

    # 5. Freschezza e allineamento temporale
    max_age = max_age_for(opp.phase, settings)
    ages = [q.age_s(now) for q in legs]
    stale = [f"{q.bookmaker_code}/{q.selection} {a:.0f}s" for q, a in zip(legs, ages) if a is not None and a > max_age]
    future = [q.bookmaker_code for q, a in zip(legs, ages) if a is not None and a < -5]
    if stale:
        checks.append(Check("QUOTES_FRESH", FAIL, f"quote obsolete (max {max_age:.0f}s): {', '.join(stale)}"))
    elif future:
        checks.append(Check("QUOTES_FRESH", FAIL, f"timestamp nel futuro: {', '.join(future)}"))
    elif any(a is None for a in ages):
        checks.append(Check("QUOTES_FRESH", FAIL, "timestamp di aggiornamento mancante"))
    else:
        checks.append(Check("QUOTES_FRESH", PASS, f"età massima {max(ages):.0f}s su {max_age:.0f}s"))
    if all(a is not None for a in ages):
        skew = max(ages) - min(ages)  # type: ignore[type-var]
        max_skew = _skew_for(opp.phase, settings)
        checks.append(
            Check("QUOTES_ALIGNED", FAIL, f"quote rilevate a {skew:.0f}s di distanza (max {max_skew:.0f}s)")
            if skew > max_skew
            else Check("QUOTES_ALIGNED", PASS, f"scarto {skew:.0f}s")
        )

    # 6. Disponibilità: la quota corrente esiste, è disponibile e non è peggiorata
    if lookup is not None:
        problems = []
        for q in legs:
            cur = lookup(q.board_key)
            if cur is None:
                problems.append(f"{q.bookmaker_code}/{q.selection} non più quotata")
            elif cur.status is not QuoteStatus.AVAILABLE:
                problems.append(f"{q.bookmaker_code}/{q.selection} {cur.status}")
            elif cur.price < q.price - 1e-9:
                problems.append(f"{q.bookmaker_code}/{q.selection} scesa {q.price:.2f}→{cur.price:.2f}")
        checks.append(
            Check("AVAILABILITY", FAIL, "; ".join(problems)) if problems else Check("AVAILABILITY", PASS, "tutte le quote disponibili")
        )
    else:
        bad = [f"{q.bookmaker_code}/{q.selection} {q.status}" for q in legs if q.status is not QuoteStatus.AVAILABLE]
        checks.append(Check("AVAILABILITY", FAIL, "; ".join(bad)) if bad else Check("AVAILABILITY", PASS, "tutte le quote disponibili"))

    # 7. Completezza degli esiti: ogni risultato possibile deve restituire almeno il capitale
    calc = opp.calc
    unround = calculate_for(opp.cover, legs, settings.total_stake)
    uncovered = [o for o in unround.outcomes if o.gross_return <= 1e-9]
    if uncovered:
        sample = uncovered[0].sample_score
        checks.append(Check("OUTCOMES_COMPLETE", FAIL, f"esiti scoperti (es. risultato {sample[0]}-{sample[1]})"))
    else:
        checks.append(Check("OUTCOMES_COMPLETE", PASS, f"{len(unround.outcomes)} classi di esito coperte"))

    # 8. Limiti di puntata
    if not calc.stake_feasible:
        checks.append(Check("STAKE_LIMITS", FAIL, f"limiti incompatibili: minimo {calc.min_total_stake:.2f} > massimo {calc.max_total_stake:.2f}"))
    else:
        unknown = [q.bookmaker_code for q in legs if q.max_stake is None]
        if unknown:
            checks.append(Check("STAKE_LIMITS", WARN, f"limite massimo non fornito da: {', '.join(sorted(set(unknown)))}"))
        elif calc.limited_by_max_stake:
            checks.append(Check("STAKE_LIMITS", WARN, f"capitale ridotto a {calc.total_stake:.2f} dai limiti massimi"))
        else:
            checks.append(Check("STAKE_LIMITS", PASS, f"capitale {calc.total_stake:.2f} entro i limiti"))

    # 9. Profitto netto garantito (dopo commissioni, costi e arrotondamenti)
    if calc.min_roi < settings.min_net_roi:
        checks.append(Check("NET_PROFIT", FAIL, f"ROI minimo netto {calc.min_roi:.2%} < soglia {settings.min_net_roi:.2%}"))
    else:
        checks.append(Check("NET_PROFIT", PASS, f"profitto minimo {calc.min_profit:.2f} ({calc.min_roi:.2%})"))

    # 10. Plausibilità
    if len({q.bookmaker_code for q in legs}) == 1:
        checks.append(Check("SINGLE_BOOKMAKER", WARN, "tutte le quote dallo stesso bookmaker: probabile errore di quotazione, rischio di annullamento"))
    if calc.roi_gross > settings.suspicious_roi:
        checks.append(Check("PLAUSIBILITY", FAIL, f"ROI {calc.roi_gross:.1%} sospetto: probabile quota errata, verificare manualmente"))
    else:
        checks.append(Check("PLAUSIBILITY", PASS, f"ROI {calc.roi_gross:.2%} plausibile"))

    opp.checks = checks
    opp.quality_score = quality_score(opp, now, settings)
    return opp


def quality_score(opp: Opportunity, now: datetime, settings: Settings) -> float:
    """Punteggio 0–100 sulla qualità dei dati (non sulla convenienza). Vedi docs/modules/validation.md."""
    max_age = max_age_for(opp.phase, settings)
    ages = [q.age_s(now) for q in opp.legs]
    if any(a is None for a in ages):
        return 0.0
    worst = max(ages)  # type: ignore[type-var]
    freshness = max(0.0, 1.0 - worst / max_age) if max_age > 0 else 0.0
    skew = max(ages) - min(ages)  # type: ignore[type-var]
    max_skew = _skew_for(opp.phase, settings)
    alignment = max(0.0, 1.0 - skew / max_skew) if max_skew > 0 else 0.0
    limits = 1.0 if all(q.max_stake is not None for q in opp.legs) else 0.0
    sources = 1.0 if len(opp.event.sources) >= 2 else 0.5
    warns = sum(1 for c in opp.checks if c.status is CheckStatus.WARN)
    fails = sum(1 for c in opp.checks if c.status is CheckStatus.FAIL)
    score = (
        40 * freshness
        + 10 * alignment
        + 20 * max(0.0, min(1.0, opp.event.confidence_for({q.source for q in opp.legs})))
        + 10 * limits
        + 10 * sources
        + max(0.0, 10 - 5 * warns)
    )
    if fails:
        score = min(score, 25.0)
    return round(score, 1)
