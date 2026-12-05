"""Matrice #39, AC-F1-29: il profilo SIMULATION di riferimento dichiara passo e minimo KNOWN (SIM_UNITS) per
ogni bookmaker simulato; licenza SIMULATED_ACTIVE, ruolo PLAYABLE, ruleset identico, fee complete."""

from datetime import timedelta

from football_quant.arbitrage.profile import SIM_F1_PROFILE, load_bookmaker_configs, seed_f1_sim_profile
from football_quant.fees.schedule import FeeSpec
from football_quant.markets.rulesets import Ruleset, identical
from tests.f1_db_helpers import T0


def test_reference_profile_declares_step_and_min(db):
    with db.sf() as s, s.begin():
        seed_f1_sim_profile(s, T0 - timedelta(hours=1))
        seed_f1_sim_profile(s, T0 - timedelta(hours=1))  # idempotente
    with db.sf() as s:
        cfg = load_bookmaker_configs(s, T0, "MATCH_1X2", "FT_REGULAR")
    codes = [p.code for p in SIM_F1_PROFILE]
    assert len(codes) == 12 and sum(p.kind == "EXCHANGE" for p in SIM_F1_PROFILE) == 2
    rulesets = [Ruleset.from_dict(cfg[c].ruleset) for c in codes]
    for c in codes:
        b = cfg[c]
        assert b.nature == "SIMULATED" and b.role == "PLAYABLE" and b.operational == "AVAILABLE"
        assert (b.license_regime, b.license_status) == ("SIMULATION", "SIMULATED_ACTIVE")
        for kind in ("STAKE_STEP", "MIN_STAKE"):
            cap = b.capacity[kind]
            assert cap["status"] == "KNOWN" and cap["denomination"] == "SIM_UNITS" and cap["value"] is not None
            assert "simulat" in cap["source"]
        sides = ["BACK", "LAY"] if b.kind == "EXCHANGE" else ["BACK"]
        for side in sides:
            d = b.fees[side]
            assert FeeSpec.from_values(d["basis"], d["rate"], d["stake_fee_on_void"], d["min_fee"]).complete
    assert all(identical(rulesets[0], r) for r in rulesets[1:])
    assert all(r.verification_status == "SIMULATION" for r in rulesets)


def test_profile_not_visible_before_valid_from(db):
    with db.sf() as s, s.begin():
        seed_f1_sim_profile(s, T0 + timedelta(hours=1))
    with db.sf() as s:
        cfg = load_bookmaker_configs(s, T0, "MATCH_1X2", "FT_REGULAR")
    b = cfg["SIM_F1_B01"]
    assert b.role is None and b.ruleset is None and b.capacity["STAKE_STEP"] is None and b.operational == "UNKNOWN"
