"""AC-F0-08: composizione della natura e politiche P1–P4."""

from __future__ import annotations

import pytest

from football_quant.core.enums import DataNature, OutboxChannel
from football_quant.lineage.composition import (
    InputDescriptor,
    NatureComposition,
    NaturePolicyError,
    Purpose,
    channel_for,
    check_policies,
    enforce_policies,
)

R, S, E = DataNature.REAL, DataNature.SIMULATED, DataNature.ESTIMATED


def inputs(*pairs):
    return [InputDescriptor(role, nature) for role, nature in pairs]


def test_composition_counts_categories_without_ranking():
    comp = NatureComposition.of([R, R, E, S])
    assert comp.as_dict() == {"ESTIMATED": 1, "REAL": 2, "SIMULATED": 1}
    assert comp.total == 4


def test_p2_real_and_simulated_never_mixed():
    v = check_policies(inputs(("LEG_0", R), ("LEG_1", S)), Purpose.ANALYSIS)
    assert [x.policy for x in v] == ["P2"]
    with pytest.raises(NaturePolicyError):
        enforce_policies(inputs(("LEG_0", R), ("EVENT", S)), Purpose.ANALYSIS)


def test_p1_operational_signal_requires_only_real():
    assert check_policies(inputs(("LEG_0", R), ("EVENT", R)), Purpose.OPERATIONAL_SIGNAL) == []
    assert [x.policy for x in check_policies(inputs(("LEG_0", S), ("EVENT", S)), Purpose.OPERATIONAL_SIGNAL)] == ["P1"]
    assert "P1" in [x.policy for x in check_policies(inputs(("LEG_0", R), ("MODEL", E)), Purpose.OPERATIONAL_SIGNAL)]


def test_p3_simulated_goes_to_demo_channel_only():
    assert channel_for(NatureComposition.of([S, S])) == OutboxChannel.DEMO
    assert channel_for(NatureComposition.of([R, R])) == OutboxChannel.LIVE
    assert channel_for(NatureComposition.of([R, E])) == OutboxChannel.LIVE


def test_p4_estimated_never_a_leg_but_allowed_elsewhere():
    assert [x.policy for x in check_policies(inputs(("LEG_1", E)), Purpose.ANALYSIS)] == ["P4"]
    assert check_policies(inputs(("TRAINING_SET", E), ("EVENT_STATE", R)), Purpose.ANALYSIS) == []


def test_simulated_only_analysis_is_allowed():
    assert check_policies(inputs(("LEG_0", S), ("LEG_1", S)), Purpose.ANALYSIS) == []
