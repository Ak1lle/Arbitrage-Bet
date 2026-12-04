import pytest

from football_quant.core.enums import MarketType, Period
from football_quant.markets.settlement import LOSS, PUSH, WIN, Outcome, asian, score_scenarios, settle
from football_quant.markets.spec import InvalidMarketSpec, MarketSpec

AH = lambda line: MarketSpec(MarketType.ASIAN_HANDICAP, line=line)  # noqa: E731
OU = lambda line: MarketSpec(MarketType.TOTALS, line=line)  # noqa: E731


def test_1x2_and_double_chance():
    x12 = MarketSpec(MarketType.MATCH_1X2)
    assert settle(x12, "HOME", 2, 1) == WIN and settle(x12, "DRAW", 1, 1) == WIN and settle(x12, "AWAY", 0, 1) == WIN
    dc = MarketSpec(MarketType.DOUBLE_CHANCE)
    assert settle(dc, "HOME_DRAW", 1, 1) == WIN and settle(dc, "HOME_AWAY", 1, 1) == LOSS


@pytest.mark.parametrize(
    "line,home,away,expected",
    [
        (-0.5, 1, 0, WIN), (-0.5, 1, 1, LOSS), (0.0, 1, 1, PUSH), (-1.0, 2, 1, PUSH), (-1.0, 3, 1, WIN),
        (-0.25, 1, 1, Outcome(0.0, 0.5)),  # mezza perdita
        (-0.75, 2, 1, Outcome(0.5, 0.5)),  # mezza vincita
        (0.25, 1, 1, Outcome(0.5, 0.5)),
    ],
)
def test_asian_handicap_home(line, home, away, expected):
    assert settle(AH(line), "HOME", home, away) == expected


def test_asian_handicap_sides_are_complementary():
    for line in [x / 4 for x in range(-10, 11)]:
        for h, a in score_scenarios(6):
            home, away = settle(AH(line), "HOME", h, a), settle(AH(line), "AWAY", h, a)
            # una parte vinta da un lato corrisponde a una parte persa dall'altro
            assert home.win == pytest.approx(away.loss) and away.win == pytest.approx(home.loss)


@pytest.mark.parametrize("line,goals,over", [(2.5, 3, WIN), (2.5, 2, LOSS), (2.0, 2, PUSH), (2.25, 2, Outcome(0, 0.5)), (2.75, 3, Outcome(0.5, 0.5))])
def test_totals(line, goals, over):
    assert settle(OU(line), "OVER", goals, 0) == over


def test_team_totals_btts_odd_even():
    tt = MarketSpec(MarketType.TEAM_TOTALS, line=0.5, team="AWAY")
    assert settle(tt, "OVER", 3, 0) == LOSS and settle(tt, "OVER", 0, 1) == WIN
    btts = MarketSpec(MarketType.BTTS)
    assert settle(btts, "YES", 1, 1) == WIN and settle(btts, "NO", 2, 0) == WIN
    oe = MarketSpec(MarketType.ODD_EVEN)
    assert settle(oe, "ODD", 2, 1) == WIN and settle(oe, "EVEN", 0, 0) == WIN


def test_european_handicap_three_way():
    eh = MarketSpec(MarketType.EURO_HANDICAP, line=-1)
    assert settle(eh, "DRAW", 2, 1) == WIN  # 2-1 con -1 = pareggio
    assert settle(eh, "HOME", 3, 1) == WIN
    assert settle(eh, "AWAY", 1, 1) == WIN


def test_correct_score_and_exact_goals():
    cs = MarketSpec(MarketType.CORRECT_SCORE)
    assert settle(cs, "2-1", 2, 1) == WIN and settle(cs, "2-1", 1, 2) == LOSS
    eg = MarketSpec(MarketType.EXACT_GOALS)
    assert settle(eg, "3", 2, 1) == WIN and settle(eg, "5+", 4, 2) == WIN and settle(eg, "5+", 2, 2) == LOSS


def test_quarter_split_helper():
    assert asian(1) == Outcome(0.5, 0.5)
    assert asian(-1) == Outcome(0.0, 0.5)


def test_invalid_specs():
    with pytest.raises(InvalidMarketSpec):
        MarketSpec(MarketType.TOTALS, line=2.3)
    with pytest.raises(InvalidMarketSpec):
        MarketSpec(MarketType.EURO_HANDICAP, line=0.5)
    with pytest.raises(InvalidMarketSpec):
        MarketSpec(MarketType.MATCH_1X2, line=1)
    with pytest.raises(InvalidMarketSpec):
        MarketSpec(MarketType.TEAM_TOTALS, line=1.5)


def test_spec_key_roundtrip_and_distinct_lines():
    spec = MarketSpec(MarketType.TOTALS, Period.FIRST_HALF, 1.5)
    assert MarketSpec.from_key(spec.key) == spec
    assert OU(2.5).key != OU(2.25).key
    assert AH(-0.0).key == AH(0.0).key
