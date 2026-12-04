import pytest

from football_quant.core.enums import MarketType, Period, Settlement
from football_quant.markets.normalizer import NormalizationError, RawMarket, normalize


def n(market, sel, line=None, period=None, line_team=None, et=False, home="Inter", away="Milan"):
    return normalize(RawMarket(market, sel, line, period, line_team, et), home, away)


@pytest.mark.parametrize("market,sel,expected", [
    ("1X2", "1", "HOME"), ("Match Result", "Draw", "DRAW"), ("Full Time Result", "2", "AWAY"),
    ("Match Result", "Inter", "HOME"), ("Match Result", "Milan", "AWAY"),
])
def test_1x2_synonyms_and_team_names(market, sel, expected):
    r = n(market, sel)
    assert r.spec.market_type is MarketType.MATCH_1X2 and r.selection == expected


def test_same_market_from_two_dialects_has_same_key():
    a = n("Over/Under", "Over", 2.5, "FT")
    b = n("Total Goals", "Over 2.5", None, "Full Time")
    assert a.spec.key == b.spec.key and a.selection == b.selection == "OVER"


def test_different_lines_never_share_key():
    assert n("Over/Under", "Over", 2.5).spec.key != n("Over/Under", "Over", 2.25).spec.key


def test_period_and_extra_time_are_part_of_the_key():
    ft = n("1X2", "1", period="FT").spec
    h1 = n("1X2", "1", period="1st Half").spec
    et = n("1X2", "1", et=True).spec
    assert h1.period is Period.FIRST_HALF
    assert et.settlement is Settlement.INCLUDING_EXTRA_TIME
    assert len({ft.key, h1.key, et.key}) == 3


def test_asian_handicap_selection_perspective_converted_to_home():
    home = n("Asian Handicap", "1", -0.75, line_team="HOME")
    away = n("Asian Handicap", "2", 0.75, line_team="AWAY")  # ospite +0.75 == casa -0.75
    assert home.spec == away.spec and home.spec.line == -0.75
    assert (home.selection, away.selection) == ("HOME", "AWAY")


def test_handicap_without_perspective_is_rejected():
    with pytest.raises(NormalizationError) as e:
        n("Asian Handicap", "1", -0.5)
    assert e.value.code == "LINE_PERSPECTIVE_UNKNOWN"


def test_european_handicap_away_perspective():
    r = n("3-Way Handicap", "Draw", 1, line_team="AWAY")  # ospite +1 == casa -1
    assert r.spec.market_type is MarketType.EURO_HANDICAP and r.spec.line == -1 and r.selection == "DRAW"


def test_draw_no_bet_is_asian_zero():
    assert n("Draw No Bet", "Home").spec == n("AH", "Home", 0, line_team="HOME").spec


@pytest.mark.parametrize("market,sel,line,code", [
    ("Corners Over/Under", "Over", 9.5, "UNKNOWN_MARKET"),
    ("Correct Score", "Any Other", None, "UNSUPPORTED_SELECTION"),
    ("Over/Under", "Over", None, "MISSING_LINE"),
    ("Over/Under", "Over", 2.3, "INVALID_LINE"),
    ("Total Goals", "Over 2.5", 3.5, "LINE_CONFLICT"),
    ("1X2", "Juventus", None, "UNKNOWN_SELECTION"),
    ("BTTS", "Yes", 1.5, "UNEXPECTED_LINE"),
])
def test_unrecognised_inputs_are_rejected_not_guessed(market, sel, line, code):
    with pytest.raises(NormalizationError) as e:
        n(market, sel, line)
    assert e.value.code == code


def test_other_markets():
    assert n("Double Chance", "Home or Draw").selection == "HOME_DRAW"
    assert n("Correct Score", "2:1").selection == "2-1"
    assert n("Exact Total Goals", "6+").selection == "6+"
    assert n("Odd/Even", "Odd").selection == "ODD"
    tt = n("Team Total", "Under", 1.5, line_team="AWAY")
    assert tt.spec.team == "AWAY" and tt.spec.market_type is MarketType.TEAM_TOTALS
    assert n("Home Team Over/Under", "Over", 0.5).spec.team == "HOME"
