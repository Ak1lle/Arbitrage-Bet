"""Fixture comuni. Ogni test che usa `db` gira su SQLite e, se FQ_TEST_PG_URL è impostata, anche su
PostgreSQL. Lo schema è sempre creato con le migrazioni Alembic (mai con create_all).

- SQLite: un database modello migrato una volta per sessione, copiato in un file nuovo per ogni test.
- PostgreSQL: un database migrato una volta per sessione; prima di ogni test le tabelle vengono
  svuotate con TRUNCATE (i trigger append-only sono di riga e non intervengono sul TRUNCATE).
"""

from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from hypothesis import HealthCheck, settings
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from football_quant.core.settings import Settings
from football_quant.core.time import ManualClock
from football_quant.db.engine import make_engine, make_session_factory
from football_quant.db.migrate import upgrade

settings.register_profile("default", deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
settings.register_profile("ci", deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture],
                          derandomize=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))

PG_URL = os.environ.get("FQ_TEST_PG_URL")
BACKENDS = ["sqlite"] + (["postgresql"] if PG_URL else [])
T0 = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)
KEEP_TABLES = {"alembic_version", "allowed_signal_transition", "market_def"}


@dataclass
class DB:
    backend: str
    url: str
    engine: Engine
    sf: sessionmaker[Session]

    def session(self) -> Session:
        return self.sf()


def admin_pg_engine() -> Engine:
    url = make_url(PG_URL).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


def create_pg_database(prefix: str) -> str:
    name = f"{prefix}_{uuid.uuid4().hex[:8]}"
    eng = admin_pg_engine()
    with eng.connect() as c:
        c.exec_driver_sql(f'CREATE DATABASE "{name}"')
    eng.dispose()
    return make_url(PG_URL).set(database=name).render_as_string(hide_password=False)


def drop_pg_database(url: str) -> None:
    name = make_url(url).database
    eng = admin_pg_engine()
    with eng.connect() as c:
        c.exec_driver_sql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '{name}' "
                          "AND pid <> pg_backend_pid()")
        c.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}"')
    eng.dispose()


@pytest.fixture(scope="session")
def sqlite_template(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("tpl") / "template.db"
    eng = make_engine(f"sqlite:///{path}")
    upgrade(eng)
    eng.dispose()  # chiudendo l'ultima connessione SQLite esegue il checkpoint del WAL
    assert not path.with_name(path.name + "-wal").exists() or path.with_name(path.name + "-wal").stat().st_size == 0
    return str(path)


@pytest.fixture(scope="session")
def pg_session_db():
    if not PG_URL:
        yield None
        return
    url = create_pg_database("fq_test")
    eng = make_engine(url)
    upgrade(eng)
    eng.dispose()
    yield url
    drop_pg_database(url)


@pytest.fixture(params=BACKENDS)
def db(request, tmp_path, sqlite_template, pg_session_db) -> DB:
    if request.param == "sqlite":
        path = tmp_path / "test.db"
        shutil.copy(sqlite_template, path)
        url = f"sqlite:///{path}"
        engine = make_engine(url)
    else:
        url = pg_session_db
        engine = make_engine(url)
        with engine.begin() as c:
            tables = [r[0] for r in c.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")) if r[0] not in KEEP_TABLES]
            c.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " RESTART IDENTITY CASCADE"))
    yield DB(request.param, url, engine, make_session_factory(engine))
    engine.dispose()


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


@pytest.fixture
def app_settings() -> Settings:
    return Settings(_env_file=None, database_url="sqlite://", lease_ttl_s=60, lease_heartbeat_s=20,
                    lease_commit_margin_s=0, clock_skew_tolerance_s=5, day_publication_lag_s=6 * 3600)
