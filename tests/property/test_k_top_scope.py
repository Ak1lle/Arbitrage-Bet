"""K_top per ruleset (ADR-033, approvato il 2026-12-05) confrontato con il K_top globale precedente.

- produzione: `pool.combinations`, un pool per ogni ruleset completo (più le quote con ruleset ignoto);
- `global_reference`: l'algoritmo precedente (K_top sull'intero pool), ricostruito **solo in questo test**;
- `per_ruleset_reference`: riferimento indipendente (algoritmo precedente applicato a ogni sotto-pool);
  la produzione deve coincidere con esso.

Si verifica: nessuna combinazione tra ruleset completi diversi; ogni combinazione del comportamento
precedente resta prodotta; opportunità recuperate (per classe) e aumento delle combinazioni; nessun
VALIDATED/SUSPICIOUS con ruleset ignoto o non identico; con soli ruleset ignoti un unico pool e mai VALIDATED.

Dati di test SIMULATED, generati con `random.Random(seed)` su interi: nessun float. Il generatore è
volutamente ricco di arbitraggi lordi: contano i confronti, non i valori assoluti.
Riepilogo stampato (`pytest -s`) e, se `FQ_KTOP_OUT` è impostata, salvato in JSON.
"""

from __future__ import annotations

import json
import os
import random
from collections import Counter
from dataclasses import replace
from decimal import Decimal

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.pool import _ruleset_key, combinations, rulesets_compatible
from football_quant.markets.rulesets import Ruleset
from tests.f1_engine_helpers import FEE_EX5, SIM_RULESET, bk, combo, event, qv
from tests.k_top_legacy import legacy_global_combinations

K_TOP = 3
RS_A = SIM_RULESET
RS_B = {**SIM_RULESET, "code": "SIM_RS_ALT", "postponement_deadline_hours": 72}
RS_UNKNOWN = None
FAIR = {"HOME": 230, "DRAW": 340, "AWAY": 360}
BOOKMAKERS = [f"SIM_B{i}" for i in range(8)]
EXCHANGES = ["SIM_X1", "SIM_X2"]


def _odds(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def _event(r: random.Random, event_id: int, mix: tuple):
    """Un evento: 8 bookmaker BACK + 2 exchange BACK/LAY, ruleset assegnati da `mix`."""
    configs = {c: bk(c, step="0.01", min_stake="0.01", ruleset=r.choice(mix)) for c in BOOKMAKERS}
    for c in EXCHANGES:
        configs[c] = bk(c, "EXCHANGE", step="0.01", min_stake="0.01", fee_back=FEE_EX5, fee_lay=FEE_EX5,
                        ruleset=r.choice(mix))
    quotes, uid = [], event_id * 1000
    for code in BOOKMAKERS + EXCHANGES:
        for sel, fair in FAIR.items():
            uid += 1
            back = fair * (1000 + r.randrange(-70, 60)) // 1000
            quotes.append(qv(uid, code, sel, "BACK", _odds(back), event_id=event_id))
            if code in EXCHANGES:
                uid += 1
                quotes.append(qv(uid, code, sel, "LAY", _odds(back + 1 + r.randrange(6)), event_id=event_id,
                                 liquidity="1000"))
    return configs, quotes


def global_reference(quotes, configs, k):
    """Algoritmo precedente (K_top sull'intero pool), conservato solo nei test (`tests/k_top_legacy.py`)."""
    return {tuple(q.fact_uid for q in c.legs) for c in legacy_global_combinations(quotes, configs, k)}


def per_ruleset_reference(quotes, configs, k):
    """Riferimento indipendente dalla produzione: l'algoritmo globale su ogni sotto-pool (R ∪ ignoti)."""
    keys = sorted({_ruleset_key(configs[q.bookmaker]) for q in quotes} - {None})
    out = set()
    for key in keys or [None]:
        out |= global_reference([q for q in quotes if _ruleset_key(configs[q.bookmaker]) in (key, None)], configs, k)
    return out


def _complete_rulesets(legs, configs):
    rs = [configs[q.bookmaker].ruleset for q in legs]
    return {Ruleset.from_dict(r).canonical() for r in rs if r is not None and Ruleset.from_dict(r).complete}


def _evaluate(c, configs):
    ev = replace(event(), event_id=c.legs[0].event_id)
    return evaluate(combo(c.legs, list(configs.values()), ev=ev))


def measure(seed: int, events: int, mix: tuple) -> dict:
    r = random.Random(seed)
    m = Counter({k: 0 for k in ("combinations_global_before", "combinations_per_ruleset", "combinations_recovered",
                                "opportunities_global_before", "opportunities_per_ruleset", "opportunities_recovered",
                                "opportunities_recovered_net_positive", "validated_or_suspicious",
                                "validated_with_unknown_ruleset")})
    recovered_by_class, before_by_class, after_by_class = Counter(), Counter(), Counter()
    best_recovered_events = 0
    for e in range(1, events + 1):
        configs, quotes = _event(r, e, mix)
        prod = combinations(quotes, configs, K_TOP)  # produzione: K_top per ruleset (ADR-033)
        per = {tuple(q.fact_uid for q in c.legs): c for c in prod}
        assert len(per) == len(prod)  # nessun duplicato
        assert set(per) == per_ruleset_reference(quotes, configs, K_TOP)
        glob = global_reference(quotes, configs, K_TOP)
        assert glob <= set(per)  # nessuna combinazione del comportamento precedente va persa
        for c in prod:  # nessuna combinazione con ruleset completi diversi
            assert rulesets_compatible(c.legs, configs)
            assert len(_complete_rulesets(c.legs, configs)) <= 1
        m["combinations_global_before"] += len(glob)
        m["combinations_per_ruleset"] += len(per)
        m["combinations_recovered"] += len(set(per) - glob)
        best_glob, best_per = None, None
        for key in sorted(per):
            c = per[key]
            ev = _evaluate(c, configs)
            if ev is None:
                continue
            p = ev.payload
            cls = f'{p["class"]}/{p["class_reason"]}'
            after_by_class[cls] += 1
            m["opportunities_per_ruleset"] += 1
            if p["class"] in ("VALIDATED_ARB", "SUSPICIOUS_ARB"):  # nessun falso VALIDATED
                m["validated_or_suspicious"] += 1
                rs = [configs[q.bookmaker].ruleset for q in c.legs]
                if any(x is None or not Ruleset.from_dict(x).complete for x in rs):
                    m["validated_with_unknown_ruleset"] += 1
                assert len(_complete_rulesets(c.legs, configs)) == 1
                assert p["checks"]["RULESET"][0] == "PASS"
            profit = p.get("net_min_profit")
            if key in glob:
                m["opportunities_global_before"] += 1
                before_by_class[cls] += 1
                if profit is not None:
                    best_glob = profit if best_glob is None else max(best_glob, profit, key=_dec)
            else:
                m["opportunities_recovered"] += 1
                recovered_by_class[cls] += 1
                m["opportunities_recovered_net_positive"] += bool(ev.net_positive)
            if profit is not None:
                best_per = profit if best_per is None else max(best_per, profit, key=_dec)
        if best_per is not None and (best_glob is None or _dec(best_per) > _dec(best_glob)):
            best_recovered_events += 1
    assert m["validated_with_unknown_ruleset"] == 0
    return {"seed": seed, "events": events, "k_top": K_TOP, **dict(sorted(m.items())),
            "combinations_ratio": round(m["combinations_per_ruleset"] / max(1, m["combinations_global_before"]), 3),
            "by_class_before": dict(sorted(before_by_class.items())),
            "by_class_after": dict(sorted(after_by_class.items())),
            "recovered_by_class": dict(sorted(recovered_by_class.items())),
            "events_best_opportunity_recovered": best_recovered_events}


def _dec(text):
    return Decimal(text)


def _report(name: str, res: dict) -> None:
    print(f"\n[K_top {name}] " + json.dumps(res, sort_keys=True))
    out = os.environ.get("FQ_KTOP_OUT")
    if out:
        data = json.loads(open(out).read()) if os.path.exists(out) else {}
        data[name] = res
        with open(out, "w") as fh:
            json.dump(data, fh, sort_keys=True, indent=2)


def test_single_ruleset_unchanged():
    """Profilo SIMULATION F1 di riferimento: ruleset identico per tutti ⇒ stesso insieme di combinazioni di prima."""
    res = measure(seed=11, events=60, mix=(RS_A,))
    _report("single_ruleset", res)
    assert res["combinations_global_before"] == res["combinations_per_ruleset"]
    assert res["opportunities_recovered"] == 0 and res["events_best_opportunity_recovered"] == 0


def test_mixed_rulesets_recover_opportunities():
    """Due ruleset completi diversi + ruleset ignoto: il K_top per ruleset recupera le opportunità perse."""
    res = measure(seed=23, events=200, mix=(RS_A, RS_B, RS_UNKNOWN))
    _report("mixed_rulesets", res)
    assert res["opportunities_recovered"] > 0 and res["events_best_opportunity_recovered"] > 0
    assert res["opportunities_global_before"] + res["opportunities_recovered"] == res["opportunities_per_ruleset"]


def test_two_complete_rulesets_recover_opportunities():
    res = measure(seed=37, events=200, mix=(RS_A, RS_B))
    _report("two_rulesets", res)
    assert res["opportunities_recovered"] > 0
    assert res["opportunities_global_before"] + res["opportunities_recovered"] == res["opportunities_per_ruleset"]


def test_only_unknown_rulesets_single_pool():
    """Nessun ruleset completo: un solo pool; ogni valutazione ha RULESET UNKNOWN e non è mai VALIDATED."""
    res = measure(seed=41, events=40, mix=(RS_UNKNOWN,))
    _report("only_unknown", res)
    assert res["combinations_global_before"] == res["combinations_per_ruleset"]
    assert res["validated_or_suspicious"] == 0
    assert all(k.startswith("THEORETICAL_ARB/") for k in res["by_class_after"])
