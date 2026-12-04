"""AC-F0-05: as_of(T) confrontato con un'implementazione di riferimento a forza bruta.

Ogni esempio usa un evento nuovo, così gli esempi restano indipendenti senza ricreare il database.
Il numero di esempi è ≥ 500 per backend (profilo "ci"); in locale si può ridurre con
HYPOTHESIS_PROFILE=default.
"""

from __future__ import annotations

from datetime import timedelta

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from football_quant.db.models import OddsQuoteFact
from football_quant.repository.pit import as_of
from tests.conftest import T0
from tests.helpers import add_quote, make_event, make_world

SELECTIONS = ["HOME", "DRAW", "AWAY"]

version = st.tuples(
    st.sampled_from(SELECTIONS),      # chiave logica (con evento, bookmaker, lato fissi)
    st.integers(min_value=0, max_value=2),   # bookmaker
    st.integers(min_value=0, max_value=40),  # available_at in secondi da T0 (con collisioni)
    st.integers(min_value=101, max_value=999),  # quota × 100
)


@settings(max_examples=500, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(versions=st.lists(version, min_size=0, max_size=12), probe=st.integers(min_value=-5, max_value=45))
def test_ac_f0_05_as_of_matches_brute_force(db, versions, probe):
    with db.session() as s, s.begin():
        w = getattr(db, "_world", None)
        if w is None:
            w = make_world(s, T0)
            db._world = w
        ev = make_event(s, w, T0)
        inserted = []
        for sel, bk, sec, odds in versions:
            q = add_quote(s, w, ev, odds=f"{odds / 100:.2f}", available_at=T0 + timedelta(seconds=sec),
                          bookmaker=bk, selection=sel)
            inserted.append((q.fact_uid, (sel, bk), q.available_at))
    T = T0 + timedelta(seconds=probe)
    expected: dict[tuple, tuple] = {}
    for uid, key, avail in inserted:
        if avail <= T:
            cur = expected.get(key)
            if cur is None or (avail, uid) > (cur[1], cur[0]):
                expected[key] = (uid, avail)
    with db.session() as s:
        got = as_of(s, OddsQuoteFact, T, {"event_id": [ev]})
        got_uids = sorted(f.fact_uid for f in got)
        assert all(f.available_at <= T for f in got)
    assert got_uids == sorted(v[0] for v in expected.values())
