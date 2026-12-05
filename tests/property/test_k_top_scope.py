"""Verifica richiesta in revisione F1 (punto 2): `K_top` sull'intero pool dell'evento (comportamento
attuale, `pool.combinations`) confrontato con `K_top` applicato separatamente per ruleset (variante di
riferimento definita **solo in questo test**; il codice di produzione non cambia).

Variante per ruleset: per ogni ruleset completo R presente nel pool, `pool.combinations` applicato al
sotto-pool delle quote con ruleset R o con ruleset assente/incompleto (che il pool non esclude a monte,
ARCHITECTURE §3.3.6-bis); unione delle combinazioni per insieme di `fact_uid`. Con un solo ruleset (o
nessuno) le due varianti coincidono per costruzione.

Si misura:
- combinazioni formate dalle due varianti e quelle presenti solo nella variante per ruleset;
- opportunità perse = combinazioni presenti solo nella variante per ruleset per cui `evaluate` produce
  una valutazione (arbitraggio lordo positivo), divise per classe;
- eventi in cui la migliore opportunità (massimo `P̂_min`) non è raggiungibile con `K_top` globale.

Si verifica che **nessuna** delle due varianti formi combinazioni con ruleset completi e diversi e che
ogni combinazione della variante globale sia anche nella variante per ruleset (il sotto-pool può solo
migliorare il rango di una quota).

Dati di test SIMULATED, generati con `random.Random(seed)` su interi: nessun float.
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


def per_ruleset_combinations(quotes, configs, k):
    """Variante di riferimento: K_top applicato separatamente per ogni ruleset completo."""
    keys = sorted({_ruleset_key(configs[q.bookmaker]) for q in quotes} - {None})
    groups = keys or [None]
    out = {}
    for key in groups:
        sub = [q for q in quotes if _ruleset_key(configs[q.bookmaker]) in (key, None)]
        for c in combinations(sub, configs, k):
            out.setdefault(tuple(q.fact_uid for q in c.legs), c)
    return out


def _complete_rulesets(legs, configs):
    rs = [configs[q.bookmaker].ruleset for q in legs]
    return {Ruleset.from_dict(r).canonical() for r in rs if r is not None and Ruleset.from_dict(r).complete}


def _evaluate(c, configs):
    ev = replace(event(), event_id=c.legs[0].event_id)
    return evaluate(combo(c.legs, list(configs.values()), ev=ev))


def measure(seed: int, events: int, mix: tuple) -> dict:
    r = random.Random(seed)
    m = Counter({k: 0 for k in ("combinations_global", "combinations_per_ruleset", "combinations_only_per_ruleset",
                                "opportunities_global", "opportunities_per_ruleset", "opportunities_lost",
                                "opportunities_lost_net_positive")})
    lost_by_class = Counter()
    global_by_class = Counter()
    best_lost_events = 0
    for e in range(1, events + 1):
        configs, quotes = _event(r, e, mix)
        glob = {tuple(q.fact_uid for q in c.legs): c for c in combinations(quotes, configs, K_TOP)}
        per = per_ruleset_combinations(quotes, configs, K_TOP)
        for combos in (glob.values(), per.values()):  # nessuna combinazione con ruleset incompatibili
            for c in combos:
                assert rulesets_compatible(c.legs, configs)
                assert len(_complete_rulesets(c.legs, configs)) <= 1
        assert set(glob) <= set(per)
        m["combinations_global"] += len(glob)
        m["combinations_per_ruleset"] += len(per)
        only_per = [per[key] for key in sorted(set(per) - set(glob))]
        m["combinations_only_per_ruleset"] += len(only_per)
        best_glob, best_per = None, None
        for key, c in per.items():
            ev = _evaluate(c, configs)
            if ev is None:
                continue
            p = ev.payload
            profit = p.get("net_min_profit")
            if key in glob:
                m["opportunities_global"] += 1
                global_by_class[f'{p["class"]}/{p["class_reason"]}'] += 1
                if profit is not None:
                    best_glob = profit if best_glob is None else max(best_glob, profit, key=_dec)
            else:
                m["opportunities_lost"] += 1
                lost_by_class[f'{p["class"]}/{p["class_reason"]}'] += 1
                m["opportunities_lost_net_positive"] += bool(ev.net_positive)
            m["opportunities_per_ruleset"] += 1
            if profit is not None:
                best_per = profit if best_per is None else max(best_per, profit, key=_dec)
        if best_per is not None and (best_glob is None or _dec(best_per) > _dec(best_glob)):
            best_lost_events += 1
    return {"seed": seed, "events": events, "k_top": K_TOP, **dict(sorted(m.items())),
            "opportunities_global_by_class": dict(sorted(global_by_class.items())),
            "opportunities_lost_by_class": dict(sorted(lost_by_class.items())),
            "events_best_opportunity_lost": best_lost_events}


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


def test_single_ruleset_variants_coincide():
    """Profilo SIMULATION F1 di riferimento: ruleset identico per tutti ⇒ nessuna opportunità persa."""
    res = measure(seed=11, events=60, mix=(RS_A,))
    _report("single_ruleset", res)
    assert res["combinations_global"] == res["combinations_per_ruleset"]
    assert res["opportunities_lost"] == 0 and res["events_best_opportunity_lost"] == 0


def test_mixed_rulesets_measure_lost_opportunities():
    """Due ruleset completi e diversi (+ ruleset ignoto): misura delle opportunità perse dal K_top globale."""
    res = measure(seed=23, events=200, mix=(RS_A, RS_B, RS_UNKNOWN))
    _report("mixed_rulesets", res)
    assert res["combinations_only_per_ruleset"] >= 0  # misura: il test non impone un valore
    assert res["opportunities_global"] + res["opportunities_lost"] == res["opportunities_per_ruleset"]


def test_two_complete_rulesets_only():
    res = measure(seed=37, events=200, mix=(RS_A, RS_B))
    _report("two_rulesets", res)
    assert res["opportunities_global"] + res["opportunities_lost"] == res["opportunities_per_ruleset"]
