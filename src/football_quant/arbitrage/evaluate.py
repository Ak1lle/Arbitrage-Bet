"""Valutazione pura di una combinazione (F1_PLAN §1, M3–M13). Nessun accesso al database.

`evaluate(inp)` restituisce `None` se non c'è nulla da registrare (non lordo e nessuna istanza
aperta, oppure solutore non ottimale o struttura non realizzata senza istanza aperta), altrimenti
una `Evaluation` con il payload canonico salvato nella decisione. Stessi input ⇒ stesso payload
byte per byte (R1): solo razionali esatti, Decimal canonici e tempi a formato fisso.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

from football_quant.arbitrage.capacity import CapacityValue, to_units
from football_quant.arbitrage.exact import dec_text, frac_text, to_fraction
from football_quant.arbitrage.general import UndefinedOutcomeError, solve_general
from football_quant.arbitrage.inputs import CombinationInput, QuoteView
from football_quant.arbitrage.lp import LPStatus
from football_quant.arbitrage.model import T_UNITS, ZERO, Leg, liabilities
from football_quant.arbitrage.opportunities import opportunity_key
from football_quant.arbitrage.rounding import RoundingStatus, round_stakes
from football_quant.arbitrage.simple import effective_odds
from football_quant.arbitrage.structures import LegShape, classify_structure
from football_quant.arbitrage.text import RESIDUAL_RISKS, SIMULATION_NOTICE, THEORETICAL_LABEL, UNITS_LABEL
from football_quant.core.enums import (
    ArbClass,
    BookmakerKind,
    BookmakerNature,
    BookmakerRole,
    CapacityKind,
    CheckStatus,
    ClassReason,
    DataNature,
    EvaluationContext,
    EventPhase,
    FeeBasis,
    KnownStatus,
    LicenseRegime,
    LicenseStatus,
    OperationalAvailability,
    QualityFlag,
    QuoteAvailability,
    Side,
    Structure,
    ValueStatus,
)
from football_quant.core.time import to_fixed
from football_quant.fees.schedule import FeeSpec, fees_check
from football_quant.lineage.composition import InputDescriptor, Purpose, check_policies
from football_quant.markets.rulesets import Ruleset, ruleset_check
from football_quant.markets.scenarios import MAIN_SCENARIOS, irregular_outcome, irregular_scenarios, main_outcome

EVAL_VERSION = "f1-eval-1"

#: Controlli bloccanti (M10), nell'ordine di presentazione.
BLOCKING_CHECKS: tuple[str, ...] = (
    "IDENTITY", "EVENT_STATE", "RULESET", "COVERAGE", "IRREGULAR", "FEES", "NATURE",
    "FRESHNESS", "ALIGNMENT", "CLOCK_SKEW", "AVAILABILITY", "ROLE", "LICENSE_REGIME", "OPERATIONAL",
    "SOLVER", "ROUNDING", "CAPITAL", "LIQUIDITY", "LIMIT", "MIN_STAKE", "NET_PROFIT",
)
#: Controlli che possono essere WARN (non bloccanti); FAIL e UNKNOWN restano bloccanti.
WARN_ALLOWED: frozenset[str] = frozenset({"LIQUIDITY", "LIMIT", "OPERATIONAL"})

_SEVERITY = {CheckStatus.PASS: 0, CheckStatus.WARN: 1, CheckStatus.UNKNOWN: 2, CheckStatus.FAIL: 3}


def worst(*statuses: str) -> str:
    return max(statuses, key=lambda s: _SEVERITY[CheckStatus(s)]) if statuses else CheckStatus.PASS


@dataclass
class Evaluation:
    opportunity_key: str
    structure: str
    arb_class: str
    class_reason: str
    gross_positive: bool | None
    net_positive: bool | None
    payload: dict
    legs: list[dict] = field(default_factory=list)
    scenarios: list[dict] = field(default_factory=list)
    net_min_profit: str | None = None  # Decimal canonico esatto
    capital_units: str | None = None
    pivots: int = 0
    programs: int = 0
    candidates: int = 0


# --------------------------------------------------------------------------------------------
# Controlli
# --------------------------------------------------------------------------------------------


def _ruleset_of(inp: CombinationInput, q: QuoteView) -> Ruleset | None:
    d = inp.bookmakers[q.bookmaker].ruleset
    return None if d is None else Ruleset.from_dict(d)


def _fee_of(inp: CombinationInput, q: QuoteView) -> FeeSpec | None:
    d = inp.bookmakers[q.bookmaker].fees.get(q.side)
    if d is None:
        return None
    return FeeSpec.from_values(d.get("basis"), d.get("rate"), d.get("stake_fee_on_void"), d.get("min_fee"),
                               d.get("code", ""))


def _cap(inp: CombinationInput, bookmaker: str, kind: CapacityKind) -> CapacityValue:
    return CapacityValue.from_dict(inp.bookmakers[bookmaker].capacity.get(kind.value))


def temporal_checks(inp: CombinationInput) -> dict[str, tuple[str, str]]:
    th, at = inp.thresholds, inp.decision_at
    checks: dict[str, tuple[str, str]] = {}
    # Stato dell'evento e prossimità al calcio d'inizio (M11)
    ev = inp.event
    if ev.fact_uid is None or ev.phase is None:
        checks["EVENT_STATE"] = (CheckStatus.UNKNOWN, "stato dell'evento assente")
    elif ev.phase != EventPhase.SCHEDULED:
        checks["EVENT_STATE"] = (CheckStatus.FAIL, f"evento non pre-partita ({ev.phase})")
    elif (ev.kickoff_at - at).total_seconds() < th.min_seconds_before_kickoff:
        checks["EVENT_STATE"] = (CheckStatus.FAIL, "troppo vicino al calcio d'inizio")
    else:
        checks["EVENT_STATE"] = (CheckStatus.PASS, "pre-partita")
    fresh, details = [], []
    for q in inp.legs:
        if q.observed_at is None or q.observed_at_status != ValueStatus.PRESENT:
            fresh.append(CheckStatus.UNKNOWN)
            details.append(f"{q.fact_uid}: observed_at mancante")
            continue
        src_age = (at - q.observed_at).total_seconds()
        copy_age = (at - q.fetched_at).total_seconds()
        if src_age > th.max_source_age_s or copy_age > th.max_copy_age_s:
            fresh.append(CheckStatus.FAIL)
            details.append(f"{q.fact_uid}: età fonte {int(src_age)} s, copia {int(copy_age)} s")
        else:
            fresh.append(CheckStatus.PASS)
    checks["FRESHNESS"] = (worst(*fresh), "; ".join(details) or "quote fresche")
    obs = [q.observed_at for q in inp.legs if q.observed_at is not None]
    if len(obs) < len(inp.legs):
        checks["ALIGNMENT"] = (CheckStatus.UNKNOWN, "observed_at mancante")
    else:
        spread = (max(obs) - min(obs)).total_seconds()
        checks["ALIGNMENT"] = ((CheckStatus.PASS, f"distanza {int(spread)} s") if spread <= th.max_leg_alignment_s
                               else (CheckStatus.FAIL, f"gambe non allineate: {int(spread)} s"))
    skew = [q.fact_uid for q in inp.legs if QualityFlag.CLOCK_SKEW in q.quality_flags]
    checks["CLOCK_SKEW"] = ((CheckStatus.FAIL, f"orologio della fonte sfasato: {skew}") if skew
                            else (CheckStatus.PASS, "nessuno scostamento"))
    unavailable = [q.fact_uid for q in inp.legs if q.availability != QuoteAvailability.OPEN]
    checks["AVAILABILITY"] = ((CheckStatus.FAIL, f"gamba sospesa o chiusa: {unavailable}") if unavailable
                              else (CheckStatus.PASS, "gambe aperte"))
    return checks


def bookmaker_checks(inp: CombinationInput) -> dict[str, tuple[str, str]]:
    checks = {}
    roles, regimes, ops = [], [], []
    for q in inp.legs:
        b = inp.bookmakers[q.bookmaker]
        roles.append(CheckStatus.PASS if b.role == BookmakerRole.PLAYABLE else CheckStatus.FAIL)
        if b.license_regime is None:
            regimes.append(CheckStatus.UNKNOWN)
        elif b.nature == BookmakerNature.SIMULATED:
            regimes.append(CheckStatus.PASS if (b.license_regime == LicenseRegime.SIMULATION and
                                                b.license_status == LicenseStatus.SIMULATED_ACTIVE)
                           else CheckStatus.FAIL)
        else:
            regimes.append(CheckStatus.PASS if (b.license_regime == LicenseRegime.ADM and
                                                b.license_status == LicenseStatus.VERIFIED_ACTIVE)
                           else CheckStatus.FAIL)
        ops.append({OperationalAvailability.AVAILABLE: CheckStatus.PASS,
                    OperationalAvailability.UNAVAILABLE: CheckStatus.FAIL}.get(b.operational, CheckStatus.WARN))
    checks["ROLE"] = (worst(*roles), "ruolo PLAYABLE richiesto per ogni gamba")
    checks["LICENSE_REGIME"] = (worst(*regimes), "regime di licenza coerente con la natura del bookmaker")
    checks["OPERATIONAL"] = (worst(*ops), "disponibilità operativa dichiarata dall'utente (UNKNOWN o LIMITED ⇒ WARN)")
    natures = [InputDescriptor(f"LEG_{i}", q.data_nature) for i, q in enumerate(inp.legs)]
    if inp.event.data_nature:
        natures.append(InputDescriptor("EVENT_STATE", inp.event.data_nature))
    violations = check_policies(natures, Purpose.ANALYSIS)
    non_sim = [d.role for d in natures if d.data_nature != DataNature.SIMULATED]
    if violations:
        checks["NATURE"] = (CheckStatus.FAIL, "; ".join(f"{v.policy}: {v.detail}" for v in violations))
    elif non_sim:
        checks["NATURE"] = (CheckStatus.FAIL, f"F1 ammette solo dati SIMULATED: {non_sim}")
    else:
        checks["NATURE"] = (CheckStatus.PASS, "solo dati SIMULATED")
    same_event = all(q.event_id == inp.event.event_id for q in inp.legs)
    checks["IDENTITY"] = ((CheckStatus.PASS, "gambe sullo stesso evento") if same_event and inp.event.fact_uid
                          else (CheckStatus.FAIL if not same_event else CheckStatus.UNKNOWN,
                                "evento non identificato in modo univoco"))
    return checks


# --------------------------------------------------------------------------------------------
# Indizi di anomalia (M12)
# --------------------------------------------------------------------------------------------


def _median(values: list[Fraction]) -> Fraction:
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def consensus_medians(inp: CombinationInput) -> dict[int, Fraction | None]:
    """Mediana delle quote correnti degli altri bookmaker per (selezione, lato) di ogni gamba."""
    out = {}
    for q in inp.legs:
        others = [to_fraction(c.odds) for c in inp.consensus
                  if c.selection == q.selection and c.side == q.side and c.bookmaker != q.bookmaker]
        out[q.fact_uid] = _median(others) if len(others) >= inp.thresholds.anomaly_consensus_min_bookmakers else None
    return out


def _deviation(q: QuoteView, median: Fraction) -> Fraction:
    o = to_fraction(q.odds)
    return (o - median) / median if q.side == Side.BACK else (median - o) / median


# --------------------------------------------------------------------------------------------
# Valutazione
# --------------------------------------------------------------------------------------------


def _engine_legs(inp: CombinationInput, fees: list[FeeSpec | None], with_fees: bool) -> list[Leg]:
    legs = []
    for q, fee in zip(inp.legs, fees, strict=True):
        rs = _ruleset_of(inp, q)
        outcomes = {w: main_outcome(q.selection, w) for w in MAIN_SCENARIOS}
        for scen in irregular_scenarios(rs):
            outcomes[scen] = irregular_outcome(q.selection, scen)
        group = (f"{q.bookmaker}|{q.event_id}|{q.market}|{q.period}"
                 if fee is not None and fee.basis == FeeBasis.NET_MARKET_WINNINGS else None)
        legs.append(Leg(q.selection, q.side, to_fraction(q.odds), q.bookmaker, q.fact_uid,
                        fee if (fee is not None and with_fees) else FeeSpec.none(), group, outcomes))
    # scenari irregolari: unione su tutte le gambe; esito mancante per una gamba ⇒ None
    irr = sorted({s for leg in legs for s in leg.outcomes if s not in MAIN_SCENARIOS})
    for leg in legs:
        for s in irr:
            leg.outcomes.setdefault(s, None)
    return legs


def _gross(structure: str, legs: list[Leg], max_pivots: int) -> tuple[LPStatus, Fraction | None, str, int]:
    if structure == Structure.S_A:
        s = sum((1 / leg.odds for leg in legs), ZERO)
        return LPStatus.OPTIMAL, T_UNITS * (1 / s - 1), "simple", 0
    sol = solve_general(legs, with_fees=False, max_pivots=max_pivots, second_stage=False)
    return sol.status, sol.t, "general", sol.pivots


def classify(*, open_instance: bool, expired_reason: str | None, gross_positive: bool | None,
             net_positive: bool | None, checks: dict[str, tuple[str, str]], flags: list[str]) -> tuple[str, str] | None:
    """Tabella di decisione di ARCHITECTURE §3.3.5, valutata in ordine (F1_PLAN §1.12)."""
    if open_instance and expired_reason is not None:
        return ArbClass.EXPIRED_ARB, expired_reason
    if not gross_positive:
        return None if not open_instance else (ArbClass.EXPIRED_ARB, ClassReason.GROSS_GONE)
    if net_positive is False:
        return ArbClass.THEORETICAL_ARB, ClassReason.NET_NOT_POSITIVE
    # Ogni controllo bloccante assente conta come UNKNOWN: mai VALIDATED per omissione.
    statuses = {name: checks[name][0] if name in checks else CheckStatus.UNKNOWN for name in BLOCKING_CHECKS}
    blocking = [st for name, st in statuses.items()
                if st == CheckStatus.FAIL or st == CheckStatus.UNKNOWN or
                (st == CheckStatus.WARN and name not in WARN_ALLOWED)]
    if net_positive is None or blocking:
        if CheckStatus.FAIL in blocking:
            return ArbClass.THEORETICAL_ARB, ClassReason.CHECK_FAILED
        return ArbClass.THEORETICAL_ARB, ClassReason.CHECK_UNKNOWN
    if flags:
        return ArbClass.SUSPICIOUS_ARB, ClassReason.SUSPICION_FLAGS
    return ArbClass.VALIDATED_ARB, ClassReason.ALL_CHECKS_PASSED


def _expired_reason(inp: CombinationInput, checks: dict, gross_positive: bool | None) -> str | None:
    ev = inp.event
    if ev.phase is None or ev.phase != EventPhase.SCHEDULED:
        return ClassReason.EVENT_STATE
    if (ev.kickoff_at - inp.decision_at).total_seconds() < inp.thresholds.min_seconds_before_kickoff:
        return ClassReason.KICKOFF
    if inp.missing_slots or checks["AVAILABILITY"][0] != CheckStatus.PASS or \
            checks["ROLE"][0] != CheckStatus.PASS or checks["OPERATIONAL"][0] == CheckStatus.FAIL:
        return ClassReason.LEG_UNAVAILABLE
    if checks["FRESHNESS"][0] == CheckStatus.FAIL:
        return ClassReason.STALE
    if not gross_positive:
        return ClassReason.GROSS_GONE
    return None


def evaluate(inp: CombinationInput) -> Evaluation | None:
    th = inp.thresholds
    slots = [q.slot for q in inp.legs] + list(inp.missing_slots)
    shapes = [LegShape(sel, side, inp.bookmakers[b].kind) for b, sel, side in slots]
    structure = classify_structure(shapes)  # solleva UnsupportedStructureError per strutture fuori perimetro
    key = opportunity_key(inp.event.event_id, inp.market, inp.period, structure, slots)
    checks: dict[str, tuple[str, str]] = {}
    checks.update(bookmaker_checks(inp))
    checks.update(temporal_checks(inp))
    rulesets = [_ruleset_of(inp, q) for q in inp.legs]
    checks["RULESET"] = ruleset_check(rulesets, simulated_bookmakers=[
        inp.bookmakers[q.bookmaker].nature == BookmakerNature.SIMULATED for q in inp.legs]) if inp.legs else \
        (CheckStatus.UNKNOWN, "nessuna gamba")
    fees = [_fee_of(inp, q) for q in inp.legs]
    checks["FEES"] = fees_check(fees) if inp.legs else (CheckStatus.UNKNOWN, "nessuna gamba")
    programs = pivots = 0

    # Istanza aperta con gamba mancante: nessun calcolo possibile ⇒ EXPIRED / LEG_UNAVAILABLE
    if inp.missing_slots:
        if not inp.open_instance:
            return None
        return _finish(inp, key, structure, checks, ArbClass.EXPIRED_ARB, ClassReason.LEG_UNAVAILABLE,
                       None, None, gross=None, net=None, rounding=None, legs=None, flags=[], warnings=[],
                       programs=0, pivots=0)

    gross_legs = _engine_legs(inp, fees, with_fees=False)
    g_status, t_gross, g_engine, g_piv = _gross(structure, gross_legs, th.max_pivots)
    programs += 1
    pivots += g_piv
    gross_positive = (t_gross > 0) if g_status == LPStatus.OPTIMAL else None
    gross_info = {"engine": g_engine, "status": g_status.value,
                  "t": None if t_gross is None else frac_text(t_gross)}
    if g_status != LPStatus.OPTIMAL:
        checks["SOLVER"] = (CheckStatus.UNKNOWN, f"programma lordo: {g_status.value}")
        if not inp.open_instance:
            return None
        return _finish(inp, key, structure, checks, ArbClass.THEORETICAL_ARB, ClassReason.CHECK_UNKNOWN,
                       None, None, gross=gross_info, net=None, rounding=None, legs=None, flags=[], warnings=[],
                       programs=programs, pivots=pivots)

    expired = _expired_reason(inp, checks, gross_positive) if inp.open_instance else None
    if expired is not None:
        return _finish(inp, key, structure, checks, ArbClass.EXPIRED_ARB, expired, gross_positive, None,
                       gross=gross_info, net=None, rounding=None, legs=None, flags=[], warnings=[],
                       programs=programs, pivots=pivots)
    if not gross_positive:
        return None  # riga 2: nulla da registrare

    # ---- netto: solutore esatto con certificato (solo se le commissioni sono note)
    net_info = None
    legs_engine = None
    rounding = None
    net_positive: bool | None = None
    stakes_cont = None
    scenarios_all: list[tuple[str, str]] = [(w, "MAIN") for w in MAIN_SCENARIOS]
    if checks["FEES"][0] != CheckStatus.PASS:
        checks["SOLVER"] = (CheckStatus.UNKNOWN, "commissioni non note: programma netto non costruito")
        checks["ROUNDING"] = (CheckStatus.UNKNOWN, "non eseguito")
        checks["NET_PROFIT"] = (CheckStatus.UNKNOWN, "commissioni non note")
        checks["COVERAGE"] = (CheckStatus.UNKNOWN, "non valutata senza commissioni")
        checks["IRREGULAR"] = (CheckStatus.UNKNOWN, "non valutato")
    else:
        legs_engine = _engine_legs(inp, fees, with_fees=True)
        try:
            sol = solve_general(legs_engine, with_fees=True, max_pivots=th.max_pivots)
        except UndefinedOutcomeError as exc:
            sol = None
            checks["SOLVER"] = (CheckStatus.UNKNOWN, str(exc))
        programs += 2
        if sol is not None:
            pivots += sol.pivots
            net_info = {"engine": "general", "status": sol.status.value,
                        "t": None if sol.t is None else frac_text(sol.t),
                        "certificate": sol.certificate_dict()}
        if sol is None or not sol.optimal:
            if sol is not None:
                checks["SOLVER"] = (CheckStatus.UNKNOWN, f"solutore: {sol.status.value} {sol.detail}".strip())
            if not inp.open_instance:
                return None  # §1.8: nessuna opportunità nuova
            checks.setdefault("NET_PROFIT", (CheckStatus.UNKNOWN, "solutore non ottimale"))
        else:
            checks["SOLVER"] = (CheckStatus.PASS, "OPTIMAL con certificato primale-duale esatto")
            stakes_cont = list(sol.stakes)
            irr = sorted({s for leg in legs_engine for s in leg.outcomes if s not in MAIN_SCENARIOS})
            undefined = [s for s in irr if any(leg.outcomes[s] is None for leg in legs_engine)]
            if any(s == 0 for s in stakes_cont):
                checks["COVERAGE"] = (CheckStatus.FAIL, "INCOMPLETE: gamba con puntata ottima nulla")
                if not inp.open_instance:
                    return None
            elif undefined:
                checks["COVERAGE"] = (CheckStatus.UNKNOWN, f"esito non definito negli scenari {undefined}")
            else:
                checks["COVERAGE"] = (CheckStatus.PASS, "COMPLETE: Ω_main partizione, esiti definiti")
            scenarios_all += [(s, "IRREGULAR") for s in irr if s not in undefined]
            steps, mins = [], []
            for q in inp.legs:
                steps.append(to_units(_cap(inp, q.bookmaker, CapacityKind.STAKE_STEP), inp.unit_values))
                mins.append(to_units(_cap(inp, q.bookmaker, CapacityKind.MIN_STAKE), inp.unit_values))
            rounding = round_stakes(legs_engine, stakes_cont, steps, mins, scenarios_all)
            checks.update(rounding.checks)
            if rounding.status == RoundingStatus.DONE:
                best = rounding.best
                net_positive = bool(best is not None and best.p_min > 0)
                irr_profits = [p for p in (best.profits if best else ()) if p.kind == "IRREGULAR"]
                if undefined:
                    checks["IRREGULAR"] = (CheckStatus.UNKNOWN, "scenari irregolari non definiti")
                elif best is None:
                    checks["IRREGULAR"] = (CheckStatus.UNKNOWN, "nessun candidato ammissibile")
                elif all(p.net >= 0 for p in irr_profits):
                    checks["IRREGULAR"] = (CheckStatus.PASS, "profitto ≥ 0 in ogni scenario irregolare")
                else:
                    checks["IRREGULAR"] = (CheckStatus.FAIL, "profitto < 0 in uno scenario irregolare")
            else:
                net_positive = False if sol.t <= 0 else None
                checks["IRREGULAR"] = (CheckStatus.UNKNOWN, "puntate effettive non disponibili")

    # ---- capacità (liquidità e limite) sulle puntate arrotondate
    warnings: list[str] = []
    best = rounding.best if rounding else None
    liq, lim = [], []
    for j, q in enumerate(inp.legs):
        stake = best.stakes[j] if best else None
        kind = inp.bookmakers[q.bookmaker].kind
        if kind == BookmakerKind.EXCHANGE:
            if q.liquidity_status == ValueStatus.PRESENT and q.liquidity is not None and q.data_nature == DataNature.SIMULATED:
                liq.append(CheckStatus.UNKNOWN if stake is None else
                           (CheckStatus.PASS if stake <= to_fraction(q.liquidity) else CheckStatus.FAIL))
            else:
                liq.append(CheckStatus.WARN)
        maxes = []
        if q.limit_status == KnownStatus.KNOWN and q.max_stake is not None and q.data_nature == DataNature.SIMULATED:
            maxes.append(to_fraction(q.max_stake))
        cap_max = to_units(_cap(inp, q.bookmaker, CapacityKind.MAX_STAKE), inp.unit_values)
        if cap_max is not None:
            maxes.append(cap_max)
        if not maxes:
            lim.append(CheckStatus.WARN)
        else:
            lim.append(CheckStatus.UNKNOWN if stake is None else
                       (CheckStatus.PASS if stake <= min(maxes) else CheckStatus.FAIL))
    checks["LIQUIDITY"] = (worst(*liq) if liq else CheckStatus.PASS,
                           "liquidità dell'exchange rispetto alla puntata accettata")
    checks["LIMIT"] = (worst(*lim), "puntata massima nota rispetto alla puntata")
    for name in ("LIQUIDITY", "LIMIT", "OPERATIONAL"):
        if checks[name][0] == CheckStatus.WARN:
            warnings.append(f"{name}: capacità o disponibilità non nota")
    if rounding is not None and rounding.min_fee_applied:
        warnings.append("MIN_FEE_APPLIED")

    # ---- indizi di anomalia
    flags: list[str] = []
    if best is not None and best.capital > 0 and best.p_min / best.capital > th.anomaly_max_net_roi:
        flags.append("NET_ROI_ABOVE_THRESHOLD")
    medians = consensus_medians(inp)
    outliers = [q for q in inp.legs if medians[q.fact_uid] is not None
                and _deviation(q, medians[q.fact_uid]) > th.anomaly_consensus_deviation]
    if outliers:
        flags.append("ODDS_OUT_OF_CONSENSUS")
        for q in outliers:
            replaced = [Leg(leg.selection, leg.side, medians[q.fact_uid] if leg.fact_uid == q.fact_uid else leg.odds,
                            leg.bookmaker, leg.fact_uid, leg.fee, leg.group, leg.outcomes) for leg in gross_legs]
            st, t_rep, _, piv = _gross(structure, replaced, th.max_pivots)
            programs += 1
            pivots += piv
            if st == LPStatus.OPTIMAL and t_rep <= 0:
                flags.append("SINGLE_OUTLIER_ADVANTAGE")
                break
    refs = {r.slot: r for r in inp.jump_refs}
    for q in inp.legs:
        r = refs.get(q.slot)
        if r is not None:
            o, o0 = to_fraction(q.odds), to_fraction(r.odds)
            if abs(o - o0) / o0 > th.anomaly_jump:
                flags.append("ODDS_JUMP")
                break

    cls = classify(open_instance=inp.open_instance, expired_reason=None, gross_positive=gross_positive,
                   net_positive=net_positive, checks=checks, flags=flags)
    if cls is None:  # pragma: no cover - lordo positivo qui
        return None
    leg_rows = _leg_rows(inp, fees, stakes_cont, best)
    return _finish(inp, key, structure, checks, cls[0], cls[1], gross_positive, net_positive,
                   gross=gross_info, net=net_info, rounding=rounding, legs=leg_rows, flags=flags,
                   warnings=warnings, programs=programs, pivots=pivots)


def _leg_rows(inp: CombinationInput, fees, stakes_cont, best) -> list[dict]:
    rows = []
    for j, q in enumerate(inp.legs):
        stake = best.stakes[j] if best else None
        fee = fees[j]
        eff = None
        if fee is not None and fee.complete and q.side == Side.BACK and fee.basis in (FeeBasis.WINNINGS_PER_BET,
                                                                                     FeeBasis.NONE,
                                                                                     FeeBasis.NET_MARKET_WINNINGS):
            eff = frac_text(effective_odds(Leg(q.selection, q.side, to_fraction(q.odds), q.bookmaker, q.fact_uid,
                                               fee, None, {})))
        b = inp.bookmakers[q.bookmaker]
        rows.append({
            "index": j, "fact_uid": q.fact_uid, "bookmaker": q.bookmaker, "selection": q.selection, "side": q.side,
            "odds": dec_text(to_fraction(q.odds)), "effective_odds": eff,
            "stake_continuous": None if stakes_cont is None else frac_text(stakes_cont[j]),
            "stake": None if stake is None else dec_text(stake),
            "liability": None if stake is None or q.side != Side.LAY else dec_text(stake * (to_fraction(q.odds) - 1)),
            "fee_schedule": None if b.fees.get(q.side) is None else b.fees[q.side].get("code"),
            "ruleset": None if b.ruleset is None else b.ruleset.get("code"),
            "stake_step": b.capacity.get(CapacityKind.STAKE_STEP.value),
            "min_stake": b.capacity.get(CapacityKind.MIN_STAKE.value),
        })
    return rows


def _finish(inp, key, structure, checks, arb_class, reason, gross_positive, net_positive, *, gross, net, rounding,
            legs, flags, warnings, programs, pivots) -> Evaluation:
    best = rounding.best if rounding else None
    ordered_checks = {name: [checks[name][0].value if hasattr(checks[name][0], "value") else checks[name][0],
                             checks[name][1]] for name in BLOCKING_CHECKS if name in checks}
    scen_rows = [] if best is None else [
        {"scenario": p.scenario, "kind": p.kind, "gross": dec_text(p.gross), "fee_op": dec_text(p.fee_op),
         "fee_mkt": dec_text(p.fee_mkt), "net": dec_text(p.net)} for p in best.profits]
    roi = None if best is None or best.capital == 0 else frac_text(best.p_min / best.capital)
    payload = {
        "version": EVAL_VERSION,
        "context": EvaluationContext.SIMULATION.value,
        "real_world_eligible": False,
        "notice": SIMULATION_NOTICE,
        "label": THEORETICAL_LABEL,
        "units": UNITS_LABEL,
        "residual_risks": list(RESIDUAL_RISKS),
        "decision_at": to_fixed(inp.decision_at),
        "event_id": inp.event.event_id,
        "event_state_fact_uid": inp.event.fact_uid,
        "market": inp.market, "period": inp.period,
        "structure": structure.value if hasattr(structure, "value") else structure,
        "opportunity_key": key,
        "open_instance_before": inp.open_instance,
        "missing_slots": [list(s) for s in inp.missing_slots],
        "total_stake_target": dec_text(T_UNITS),
        "gross": gross, "gross_positive": gross_positive,
        "net": net, "net_positive": net_positive,
        "rounding": None if rounding is None else {
            "status": rounding.status.value,
            "candidates": [c.as_dict() for c in rounding.candidates],
            "chosen": rounding.chosen},
        "net_min_profit": None if best is None else dec_text(best.p_min),
        "capital_units": None if best is None else dec_text(best.capital),
        "roi": roi,
        "legs": legs or [],
        "scenarios": scen_rows,
        "checks": ordered_checks,
        "warnings": warnings,
        "flags": flags,
        "class": arb_class.value if hasattr(arb_class, "value") else arb_class,
        "class_reason": reason.value if hasattr(reason, "value") else reason,
    }
    return Evaluation(key, payload["structure"], payload["class"], payload["class_reason"], gross_positive,
                      net_positive, payload, legs or [], scen_rows, payload["net_min_profit"],
                      payload["capital_units"], pivots, programs, 0 if rounding is None else len(rounding.candidates))


__all__ = ["evaluate", "Evaluation", "classify", "BLOCKING_CHECKS", "liabilities"]
