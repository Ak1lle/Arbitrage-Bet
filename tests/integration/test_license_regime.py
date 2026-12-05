"""Matrice #23 (DB), AC-F1-24: regimi ADM e SIMULATION non incrociabili, PLAYABLE solo con licenza attiva,
natura del bookmaker calcolata dal codice, tabelle di configurazione append-only."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError

from football_quant.core.enums import BookmakerKind, KnownStatus
from football_quant.db.models import Bookmaker, BookmakerLicense, BookmakerRoleAssignment

AT = datetime(2026, 12, 5, 11, 0, tzinfo=UTC)


def _bk(s, code):
    b = Bookmaker(code=code, name=code, kind=BookmakerKind.BOOKMAKER, stake_step_status=KnownStatus.UNKNOWN,
                  min_stake_status=KnownStatus.UNKNOWN)
    s.add(b)
    s.flush()
    return b


def _lic(bid, regime, status, evidence=False):
    ev = dict(verified_at=AT, verified_by="utente", document_ref="doc") if evidence else {}
    return BookmakerLicense(bookmaker_id=bid, regime=regime, status=status, source="test", valid_from=AT,
                            created_at=AT, **ev)


def _expect_rejected(db, build):
    with db.sf() as s, pytest.raises(DBAPIError), s.begin():
        build(s)
        s.flush()


def test_nature_is_computed_from_code(db):
    with db.sf() as s, s.begin():
        sim, real = _bk(s, "SIM_Z"), _bk(s, "REALBOOK")
        s.flush()
        s.refresh(sim)
        s.refresh(real)
        assert (sim.nature, real.nature) == ("SIMULATED", "REAL")


@pytest.mark.parametrize("code,regime,status,evidence", [
    ("REALBOOK", "SIMULATION", "SIMULATED_ACTIVE", False),   # licenza SIMULATION su bookmaker reale
    ("SIM_Z", "ADM", "UNVERIFIED", False),                   # licenza ADM su bookmaker simulato
    ("SIM_Z", "ADM", "SIMULATED_ACTIVE", False),             # SIMULATED_ACTIVE in regime ADM
    ("SIM_Z", "SIMULATION", "VERIFIED_ACTIVE", True),        # VERIFIED_* in regime SIMULATION
    ("REALBOOK", "ADM", "VERIFIED_ACTIVE", False),           # VERIFIED senza prove
])
def test_crossed_regimes_rejected(db, code, regime, status, evidence):
    with db.sf() as s, s.begin():
        bid = _bk(s, code).id
    _expect_rejected(db, lambda s: s.add(_lic(bid, regime, status, evidence)))


def test_consistent_regimes_accepted(db):
    with db.sf() as s, s.begin():
        sim, real = _bk(s, "SIM_Z"), _bk(s, "REALBOOK")
        s.add(_lic(sim.id, "SIMULATION", "SIMULATED_ACTIVE"))
        s.add(_lic(real.id, "ADM", "VERIFIED_ACTIVE", evidence=True))
        s.add(_lic(real.id, "ADM", "NOT_LICENSED"))


def _role(bid, role="PLAYABLE"):
    return BookmakerRoleAssignment(bookmaker_id=bid, role=role, reason="test", valid_from=AT, created_at=AT)


def test_playable_requires_active_license(db):
    with db.sf() as s, s.begin():
        none_ = _bk(s, "SIM_NOLIC").id
        not_lic = _bk(s, "REALBOOK").id
        s.add(_lic(not_lic, "ADM", "NOT_LICENSED"))
    _expect_rejected(db, lambda s: s.add(_role(none_)))
    _expect_rejected(db, lambda s: s.add(_role(not_lic)))
    with db.sf() as s, s.begin():
        s.add(_role(none_, "REFERENCE"))  # REFERENCE e DISABLED non richiedono licenza


def test_regime_cannot_be_converted(db):
    with db.sf() as s, s.begin():
        bid = _bk(s, "SIM_Z").id
        s.add(_lic(bid, "SIMULATION", "SIMULATED_ACTIVE"))
    _expect_rejected(db, lambda s: s.execute(update(BookmakerLicense).values(regime="ADM", status="UNVERIFIED")))
    _expect_rejected(db, lambda s: s.execute(text("DELETE FROM bookmaker_license")))
