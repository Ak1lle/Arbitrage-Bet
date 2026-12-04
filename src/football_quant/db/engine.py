"""Creazione del motore SQLAlchemy con le impostazioni obbligatorie per dialetto (DATA_MODEL §10).

SQLite:
- chiavi esterne attive su ogni connessione (PRAGMA foreign_keys = ON);
- ogni transazione inizia con BEGIN IMMEDIATE: un solo scrittore alla volta, come richiesto dal
  fencing (ADR-018);
- busy_timeout per attendere invece di fallire subito.
PostgreSQL: driver psycopg 3.
"""

from __future__ import annotations

import sqlite3

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

SQLITE_BUSY_TIMEOUT_MS = 30_000
MIN_SQLITE_VERSION = (3, 25, 0)  # funzioni finestra


def make_engine(url: str, *, echo: bool = False) -> Engine:
    if url.startswith("sqlite"):
        if sqlite3.sqlite_version_info < MIN_SQLITE_VERSION:
            raise RuntimeError(f"SQLite {sqlite3.sqlite_version} troppo vecchio: servono le funzioni finestra")
        engine = create_engine(url, echo=echo, connect_args={"timeout": SQLITE_BUSY_TIMEOUT_MS / 1000})

        @event.listens_for(engine, "connect")
        def _on_connect(dbapi_conn, _record):  # pragma: no cover - eseguito a ogni connessione
            dbapi_conn.isolation_level = None  # transazioni gestite da SQLAlchemy (vedi "begin")
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON")
            cur.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
            cur.execute("PRAGMA journal_mode = WAL")
            cur.close()

        @event.listens_for(engine, "begin")
        def _on_begin(conn):  # pragma: no cover
            conn.exec_driver_sql("BEGIN IMMEDIATE")

        return engine
    if url.startswith("postgresql"):
        return create_engine(url, echo=echo, pool_pre_ping=True)
    raise ValueError(f"database non supportato: {url.split(':', 1)[0]}")


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def foreign_keys_enabled(engine: Engine) -> bool:
    if engine.dialect.name != "sqlite":
        return True
    with engine.connect() as conn:
        return bool(conn.exec_driver_sql("PRAGMA foreign_keys").scalar())
