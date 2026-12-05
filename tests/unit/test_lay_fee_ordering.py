"""Verifica richiesta in revisione F1 (punto 3): ordinamento delle quote LAY con basi commissionali diverse
e separazione tra quota effettiva (solo ordinamento `K_top`) e calcolo di payoff e profitto netto.

Quota effettiva (`pool.effective_price`):
- LAY con base WINNINGS_PER_BET o NET_MARKET_WINNINGS e aliquota c: `1 + (o − 1)/(1 − c)`, più bassa è migliore;
- BACK con le stesse basi: `1 + (o − 1)(1 − c)`, più alta è migliore;
- base NONE, STAKE, commissione ignota o incompleta, aliquota 0: quota nominale.

Payoff e profitto netto sono ricalcolati qui **a mano** (formule di F1_PLAN §1.3–1.4) dalla quota nominale
e dalla fee schedule, e confrontati con il payload della valutazione: la quota effettiva non vi entra mai.
Dati di test SIMULATED.
"""

from __future__ import annotations

from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from football_quant.arbitrage.evaluate import evaluate
from football_quant.arbitrage.exact import dec_text
from football_quant.arbitrage.pool import effective_price, top_k
from tests.f1_engine_helpers import bk, combo, qv


def fee(basis: str | None, rate: str | None, code: str, *, void: str | None = None) -> dict | None:
    if basis is None:
        return None
    return {"code": code, "basis": basis, "rate": rate, "stake_fee_on_void": void, "min_fee": "0"}


LAY_FEES = {
    "SIM_X_NONE": fee("NONE", "0", "F_NONE"),
    "SIM_X_PB5": fee("WINNINGS_PER_BET", "0.05", "F_PB5"),
    "SIM_X_NM2": fee("NET_MARKET_WINNINGS", "0.02", "F_NM2"),
    "SIM_X_NM5": fee("NET_MARKET_WINNINGS", "0.05", "F_NM5"),
    "SIM_X_STK": fee("STAKE", "0.01", "F_STK", void="REFUNDED"),
    "SIM_X_UNK": None,  # commissione ignota
    "SIM_X_INC": fee("NET_MARKET_WINNINGS", None, "F_INC"),  # schedule incompleta (aliquota mancante)
    "SIM_X_ZERO": fee("WINNINGS_PER_BET", "0", "F_ZERO"),
}


def exchange(code: str, lay_fee: dict | None, back_fee: dict | None = None):
    return bk(code, "EXCHANGE", step="0.01", min_stake="0.01", fee_back=back_fee or fee("NONE", "0", "F_NONE"),
              fee_lay=lay_fee)


CONFIGS = {c: exchange(c, f) for c, f in LAY_FEES.items()}


# ------------------------------------------------------------------ quota effettiva per base


@pytest.mark.parametrize(("code", "expected"), [
    ("SIM_X_NONE", Fraction(21, 10)),
    ("SIM_X_PB5", 1 + Fraction(11, 10) / Fraction(95, 100)),   # 41/19
    ("SIM_X_NM2", 1 + Fraction(11, 10) / Fraction(98, 100)),   # 104/49
    ("SIM_X_NM5", 1 + Fraction(11, 10) / Fraction(95, 100)),
    ("SIM_X_STK", Fraction(21, 10)),   # base sulla puntata: nominale
    ("SIM_X_UNK", Fraction(21, 10)),   # commissione ignota: nominale
    ("SIM_X_INC", Fraction(21, 10)),   # schedule incompleta: nominale
    ("SIM_X_ZERO", Fraction(21, 10)),
])
def test_lay_effective_price_by_basis(code, expected):
    q = qv(1, code, "HOME", "LAY", "2.10")
    assert effective_price(q, CONFIGS[code]) == expected


def test_lay_ordering_differs_from_nominal_ordering():
    """Ordinamento LAY per quota effettiva crescente; diverso dall'ordinamento per quota nominale."""
    quotes = [qv(1, "SIM_X_PB5", "HOME", "LAY", "2.10"),   # eff 2,157894…
              qv(2, "SIM_X_STK", "HOME", "LAY", "2.11"),   # nominale 2,11
              qv(3, "SIM_X_NM2", "HOME", "LAY", "2.12"),   # eff 2,142857…
              qv(4, "SIM_X_UNK", "HOME", "LAY", "2.13"),   # nominale 2,13
              qv(5, "SIM_X_NONE", "HOME", "LAY", "2.16")]  # 2,16
    res = top_k(quotes, CONFIGS, "LAY", 3)
    assert [q.bookmaker for q in res.chosen] == ["SIM_X_STK", "SIM_X_UNK", "SIM_X_NM2"]
    assert res.excluded == 2
    nominal = sorted(quotes, key=lambda q: q.odds)
    assert nominal[0].bookmaker == "SIM_X_PB5"  # la migliore nominale finisce fuori da K_top


def test_same_nominal_lay_higher_commission_ranks_worse():
    quotes = [qv(i, c, "DRAW", "LAY", "3.40") for i, c in enumerate(["SIM_X_NM5", "SIM_X_NM2", "SIM_X_NONE"], 1)]
    res = top_k(quotes, CONFIGS, "LAY", 3)
    assert [q.bookmaker for q in res.chosen] == ["SIM_X_NONE", "SIM_X_NM2", "SIM_X_NM5"]


def test_lay_ties_broken_by_bookmaker_then_fact_uid():
    """PB5 e NM5 a parità di quota nominale hanno la stessa quota effettiva: decide il codice, poi fact_uid."""
    quotes = [qv(9, "SIM_X_PB5", "AWAY", "LAY", "4.00"), qv(3, "SIM_X_NM5", "AWAY", "LAY", "4.00"),
              qv(7, "SIM_X_NM5", "AWAY", "LAY", "4.00")]
    res = top_k(quotes, CONFIGS, "LAY", 3)
    assert [(q.bookmaker, q.fact_uid) for q in res.chosen] == [("SIM_X_NM5", 3), ("SIM_X_NM5", 7), ("SIM_X_PB5", 9)]
    assert effective_price(quotes[0], CONFIGS["SIM_X_PB5"]) == effective_price(quotes[1], CONFIGS["SIM_X_NM5"])


def test_back_and_lay_use_opposite_directions():
    cfg = exchange("SIM_X_B", fee("NET_MARKET_WINNINGS", "0.05", "F"), back_fee=fee("NET_MARKET_WINNINGS", "0.05", "F"))
    back, lay = qv(1, "SIM_X_B", "HOME", "BACK", "2.10"), qv(2, "SIM_X_B", "HOME", "LAY", "2.10")
    assert effective_price(back, cfg) == 1 + Fraction(11, 10) * Fraction(95, 100) < Fraction(21, 10)
    assert effective_price(lay, cfg) > Fraction(21, 10)


@settings(max_examples=300, deadline=None)
@given(st.integers(101, 2000), st.integers(0, 49), st.integers(0, 49), st.sampled_from(
    ["WINNINGS_PER_BET", "NET_MARKET_WINNINGS"]))
def test_lay_effective_price_monotone(cents, r1, r2, basis):
    """LAY: quota effettiva ≥ nominale, crescente nell'aliquota; BACK: ≤ nominale, decrescente."""
    o = f"{cents // 100}.{cents % 100:02d}"
    lo, hi = sorted((r1, r2))
    def p(side, r):
        cfg = exchange("SIM_X_P", fee(basis, f"0.{r:02d}", "F"), back_fee=fee(basis, f"0.{r:02d}", "F"))
        return effective_price(qv(1, "SIM_X_P", "HOME", side, o), cfg)
    nominal = Fraction(cents, 100)
    assert nominal <= p("LAY", lo) <= p("LAY", hi)
    assert nominal >= p("BACK", lo) >= p("BACK", hi)


# ------------------------------------------------------------------ payoff e netto: mai dalla quota effettiva


def _sb_eval(lay_code: str, back_odds="2.30", lay_odds="2.20"):
    back_cfg = bk("SIM_B", step="0.01", min_stake="0.01")
    legs = [qv(1, "SIM_B", "HOME", "BACK", back_odds), qv(2, lay_code, "HOME", "LAY", lay_odds, liquidity="1000")]
    ev = evaluate(combo(legs, [back_cfg, CONFIGS[lay_code]]))
    assert ev is not None and ev.payload["rounding"] is not None
    return ev.payload


def _hand_net(basis: str | None, rate: Fraction, ob: Fraction, ol: Fraction, b: Fraction, lay: Fraction) -> dict:
    """F1_PLAN §1.3–1.4 a mano, quota nominale: BACK b su HOME (nessuna commissione), LAY l su HOME."""
    home_gross = b * (ob - 1) - lay * (ol - 1)
    other_gross = -b + lay
    if basis in ("WINNINGS_PER_BET", "NET_MARKET_WINNINGS"):
        home_fee, other_fee = Fraction(0), rate * lay  # la LAY vince solo se HOME non esce
    elif basis == "STAKE":
        home_fee = other_fee = rate * lay
    else:
        home_fee = other_fee = Fraction(0)
    return {"H": home_gross - home_fee, "D": other_gross - other_fee, "A": other_gross - other_fee}


@pytest.mark.parametrize(("code", "basis", "rate"), [
    ("SIM_X_NM5", "NET_MARKET_WINNINGS", Fraction(5, 100)),
    ("SIM_X_PB5", "WINNINGS_PER_BET", Fraction(5, 100)),
    ("SIM_X_NM2", "NET_MARKET_WINNINGS", Fraction(2, 100)),
    ("SIM_X_STK", "STAKE", Fraction(1, 100)),
    ("SIM_X_NONE", "NONE", Fraction(0)),
])
def test_net_profit_uses_nominal_odds_and_fee_schedule(code, basis, rate):
    p = _sb_eval(code)
    legs = {leg["side"]: leg for leg in p["legs"]}
    # la gamba salva la quota nominale; per la LAY nessuna quota effettiva
    assert legs["LAY"]["odds"] == dec_text(Fraction(22, 10)) and legs["LAY"]["effective_odds"] is None
    assert legs["BACK"]["odds"] == dec_text(Fraction(23, 10))
    b, lay = Fraction(legs["BACK"]["stake"]), Fraction(legs["LAY"]["stake"])
    expected = _hand_net(basis, rate, Fraction(23, 10), Fraction(22, 10), b, lay)
    stored = {s["scenario"]: Fraction(s["net"]) for s in p["scenarios"] if s["kind"] == "MAIN"}
    assert stored == expected
    assert Fraction(p["net_min_profit"]) == min(expected.values())
    # liability e capitale dalla quota nominale
    assert Fraction(legs["LAY"]["liability"]) == lay * Fraction(12, 10)
    assert Fraction(p["capital_units"]) == b + lay * Fraction(12, 10)
    # controprova: sostituire la quota effettiva (senza commissione) darebbe un altro risultato
    eff = effective_price(qv(2, code, "HOME", "LAY", "2.20"), CONFIGS[code])
    if eff != Fraction(22, 10):
        wrong = _hand_net(None, Fraction(0), Fraction(23, 10), eff, b, lay)
        assert wrong != stored


def test_back_effective_odds_are_informational_only():
    """S-A con commissione sulla vincita su una BACK: il payload riporta la quota effettiva, ma lordo e netto
    per scenario sono calcolati dalla quota nominale e dalla commissione."""
    c = Fraction(5, 100)
    cfgs = [bk("SIM_A", step="0.01", min_stake="0.01", fee_back=fee("WINNINGS_PER_BET", "0.05", "F_PB5")),
            bk("SIM_B", step="0.01", min_stake="0.01"), bk("SIM_C", step="0.01", min_stake="0.01")]
    legs = [qv(1, "SIM_A", "HOME", "BACK", "2.20"), qv(2, "SIM_B", "DRAW", "BACK", "3.70"),
            qv(3, "SIM_C", "AWAY", "BACK", "4.40")]
    p = evaluate(combo(legs, cfgs)).payload
    rows = {leg["selection"]: leg for leg in p["legs"]}
    assert Fraction(rows["HOME"]["effective_odds"]) == 1 + Fraction(12, 10) * (1 - c)
    assert rows["HOME"]["odds"] == dec_text(Fraction(22, 10))
    s = {k[0]: Fraction(v["stake"]) for k, v in rows.items()}  # scenari H, D, A
    odds = {"H": Fraction(22, 10), "D": Fraction(37, 10), "A": Fraction(44, 10)}
    for sc in (x for x in p["scenarios"] if x["kind"] == "MAIN"):
        w = sc["scenario"]
        gross = s[w] * (odds[w] - 1) - sum(v for k, v in s.items() if k != w)
        fee_op = c * s[w] * (odds[w] - 1) if w == "H" else Fraction(0)
        assert Fraction(sc["gross"]) == gross and Fraction(sc["fee_op"]) == fee_op
        assert Fraction(sc["net"]) == gross - fee_op
