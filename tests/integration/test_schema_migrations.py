"""AC-F0-02 (migrazioni) e AC-F0-03 (blocco di provenienza)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from football_quant.core.enums import DataNature, TimePrecision, ValueStatus
from football_quant.db.engine import foreign_keys_enabled, make_engine
from football_quant.db.migrate import downgrade, upgrade
from football_quant.db.models import FACT_MODELS, Base, EventStateFact
from football_quant.lineage.facts import add_fact
from tests.conftest import BACKENDS, PG_URL, T0, create_pg_database, drop_pg_database
from tests.helpers import add_quote, make_event, make_world, provenance

PROVENANCE_NOT_NULL = {"fact_uid", "fact_table", "data_nature", "observed_at_status", "time_precision",
                       "fetched_at", "available_at", "availability_basis", "quality_flags"}
PROVENANCE_NULLABLE = {"source_id", "ingestion_run_id", "simulation_run_id", "estimation_decision_id", "observed_at"}


@pytest.fixture(params=BACKENDS)
def empty_db_url(request, tmp_path):
    if request.param == "sqlite":
        yield f"sqlite:///{tmp_path / 'empty.db'}"
    else:
        url = create_pg_database("fq_mig")
        yield url
        drop_pg_database(url)


def test_ac_f0_02_upgrade_downgrade_roundtrip_and_schema_matches_models(empty_db_url):
    engine = make_engine(empty_db_url)
    upgrade(engine)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
        assert diff == []
        tables = set(inspect(conn).get_table_names())
    assert set(Base.metadata.tables) <= tables
    downgrade(engine)
    with engine.connect() as conn:
        assert set(inspect(conn).get_table_names()) <= {"alembic_version"}
    upgrade(engine)  # di nuovo, da zero
    with engine.connect() as conn:
        assert set(Base.metadata.tables) <= set(inspect(conn).get_table_names())
    engine.dispose()


def test_ac_f0_03_every_fact_table_has_full_provenance_block(db):
    insp = inspect(db.engine)
    for table in FACT_MODELS:
        cols = {c["name"]: c for c in insp.get_columns(table)}
        for name in PROVENANCE_NOT_NULL:
            assert name in cols and cols[name]["nullable"] is False, (table, name)
        for name in PROVENANCE_NULLABLE:
            assert name in cols, (table, name)
        fks = {(tuple(fk["constrained_columns"]), fk["referred_table"]) for fk in insp.get_foreign_keys(table)}
        assert (("fact_uid", "fact_table"), "fact_registry") in fks
        assert (("fact_uid", "available_at"), "fact_registry") in fks


@pytest.mark.parametrize("override,label", [
    ({"data_nature": DataNature.REAL, "source_id": None}, "REAL senza fonte"),
    ({"simulation_run_id": None}, "SIMULATED senza simulation_run"),
    ({"data_nature": DataNature.ESTIMATED, "simulation_run_id": None}, "ESTIMATED senza decisione"),
    ({"observed_at": None}, "observed_at nullo con stato PRESENT"),
    ({"observed_at_status": ValueStatus.MISSING}, "observed_at presente con stato MISSING"),
])
def test_ac_f0_03_provenance_constraints_enforced_by_database(db, override, label):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            w2 = w
            p = provenance(w2, available_at=T0)
            p.update(override)
            fact = EventStateFact(event_id=ev, kickoff_at=T0, phase="SCHEDULED", minute=None,
                                  minute_status=ValueStatus.NOT_APPLICABLE, score_home=None, score_away=None,
                                  score_status=ValueStatus.NOT_APPLICABLE, **p)
            add_fact(s, fact, created_at=T0)


def test_ac_f0_04_available_before_fetched_rejected_by_database(db):
    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
    with db.session() as s:
        with pytest.raises(IntegrityError), s.begin():
            add_quote(s, w, ev, odds="2.0", available_at=T0, fetched_at=T0 + timedelta(seconds=1),
                      observed_at=T0)


def test_enum_values_rejected_by_application_and_checked_by_database(db):
    from sqlalchemy.exc import StatementError

    with db.session() as s, s.begin():
        w = make_world(s, T0)
        ev = make_event(s, w, T0)
    with db.session() as s:
        with pytest.raises(StatementError), s.begin():
            add_quote(s, w, ev, odds="2.0", available_at=T0, precision="WEEK")
    checks = {c["name"]: c["sqltext"] for c in inspect(db.engine).get_check_constraints("odds_quote_fact")}
    tp = next(v for k, v in checks.items() if "time_precision" in k)
    assert all(p.value in tp for p in TimePrecision)


def test_ac_f0_16_sqlite_foreign_keys_enabled_on_every_connection(db):
    assert foreign_keys_enabled(db.engine)


@pytest.mark.skipif(not PG_URL, reason="FQ_TEST_PG_URL non impostata")
def test_postgres_backend_is_exercised():
    assert "postgresql" in BACKENDS


def test_ac_f0_16_integrity_tests_depend_on_sqlite_foreign_keys(db):
    """Controprova: con PRAGMA foreign_keys disattivato l'input orfano passerebbe, quindi i test di
    integrità fallirebbero. Il motore dell'applicazione li attiva sempre."""
    if db.backend != "sqlite":
        pytest.skip("specifico di SQLite")
    raw = db.engine.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("PRAGMA foreign_keys = OFF")
        cur.execute("BEGIN")
        cur.execute("INSERT INTO decision_input (decision_id, decision_at, fact_uid, available_at, role, data_nature) "
                    "VALUES (777, '2026-12-04T10:00:00.000000Z', 888, '2026-12-04T10:00:00.000000Z', 'X', "
                    "'SIMULATED')")  # né la decisione né il fatto esistono
        cur.execute("SELECT count(*) FROM decision_input")
        assert cur.fetchone()[0] == 1
        raw.rollback()
    finally:
        raw.close()
