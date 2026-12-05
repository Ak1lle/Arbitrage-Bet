"""DDL non esprimibile con i metadati: trigger append-only e trigger di fencing (ADR-018, ADR-025).

Usato dalla migrazione Alembic iniziale. Stessa semantica su SQLite e PostgreSQL.
"""

from __future__ import annotations

APPEND_ONLY_ERROR = "append-only"
FENCING_ERROR = "fencing token non corrente"


def sqlite_create(tables: tuple[str, ...]) -> list[str]:
    stmts = []
    for t in tables:
        for op in ("UPDATE", "DELETE"):
            stmts.append(
                f"CREATE TRIGGER trg_{t}_no_{op.lower()} BEFORE {op} ON {t} "
                f"BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_ERROR}: {t}'); END"
            )
    stmts.append(
        "CREATE TRIGGER trg_decision_fencing BEFORE INSERT ON decision "
        "WHEN NEW.cycle_id IS NOT NULL AND (NEW.fencing_token IS NULL OR NEW.fencing_token <> COALESCE(("
        "SELECT l.fencing_token FROM cycle_lease l JOIN cycle c ON c.lease_name = l.name "
        "WHERE c.id = NEW.cycle_id), -1)) "
        f"BEGIN SELECT RAISE(ABORT, '{FENCING_ERROR}'); END"
    )
    return stmts


def sqlite_drop(tables: tuple[str, ...]) -> list[str]:
    stmts = [f"DROP TRIGGER IF EXISTS trg_{t}_no_{op}" for t in tables for op in ("update", "delete")]
    stmts.append("DROP TRIGGER IF EXISTS trg_decision_fencing")
    return stmts


def postgres_create(tables: tuple[str, ...]) -> list[str]:
    stmts = [
        "CREATE OR REPLACE FUNCTION fq_forbid_modification() RETURNS trigger LANGUAGE plpgsql AS $$ "
        f"BEGIN RAISE EXCEPTION '{APPEND_ONLY_ERROR}: %', TG_TABLE_NAME; END $$",
        "CREATE OR REPLACE FUNCTION fq_check_decision_fencing() RETURNS trigger LANGUAGE plpgsql AS $$ "
        "DECLARE current_token BIGINT; "
        "BEGIN "
        "IF NEW.cycle_id IS NULL THEN RETURN NEW; END IF; "
        "SELECT l.fencing_token INTO current_token FROM cycle_lease l JOIN cycle c ON c.lease_name = l.name "
        "WHERE c.id = NEW.cycle_id; "
        "IF NEW.fencing_token IS NULL OR NEW.fencing_token IS DISTINCT FROM COALESCE(current_token, -1) THEN "
        f"RAISE EXCEPTION '{FENCING_ERROR}'; END IF; "
        "RETURN NEW; END $$",
    ]
    for t in tables:
        stmts.append(
            f"CREATE TRIGGER trg_{t}_append_only BEFORE UPDATE OR DELETE ON {t} "
            "FOR EACH ROW EXECUTE FUNCTION fq_forbid_modification()"
        )
    stmts.append(
        "CREATE TRIGGER trg_decision_fencing BEFORE INSERT ON decision "
        "FOR EACH ROW EXECUTE FUNCTION fq_check_decision_fencing()"
    )
    return stmts


def postgres_drop(tables: tuple[str, ...]) -> list[str]:
    stmts = [f"DROP TRIGGER IF EXISTS trg_{t}_append_only ON {t}" for t in tables]
    stmts += [
        "DROP TRIGGER IF EXISTS trg_decision_fencing ON decision",
        "DROP FUNCTION IF EXISTS fq_check_decision_fencing()",
        "DROP FUNCTION IF EXISTS fq_forbid_modification()",
    ]
    return stmts


# --------------------------------------------------------------------------------------------
# F1 (migrazione 0002): append-only sulle nuove tabelle, regimi di licenza, ruolo PLAYABLE
# --------------------------------------------------------------------------------------------

LICENSE_REGIME_ERROR = "regime di licenza incoerente con la natura del bookmaker"
PLAYABLE_ERROR = "ruolo PLAYABLE senza licenza VERIFIED_ACTIVE o SIMULATED_ACTIVE"

_LATEST_LICENSE_STATUS = (
    "(SELECT l.status FROM bookmaker_license l WHERE l.bookmaker_id = NEW.bookmaker_id "
    "AND l.valid_from <= NEW.valid_from ORDER BY l.valid_from DESC, l.id DESC LIMIT 1)"
)
_EXPECTED_REGIME = (
    "(SELECT CASE b.nature WHEN 'SIMULATED' THEN 'SIMULATION' ELSE 'ADM' END FROM bookmaker b "
    "WHERE b.id = NEW.bookmaker_id)"
)


def sqlite_append_only(tables: tuple[str, ...]) -> list[str]:
    return [
        f"CREATE TRIGGER trg_{t}_no_{op.lower()} BEFORE {op} ON {t} "
        f"BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_ERROR}: {t}'); END"
        for t in tables for op in ("UPDATE", "DELETE")
    ]


def postgres_append_only(tables: tuple[str, ...]) -> list[str]:
    return [f"CREATE TRIGGER trg_{t}_append_only BEFORE UPDATE OR DELETE ON {t} "
            "FOR EACH ROW EXECUTE FUNCTION fq_forbid_modification()" for t in tables]


def f1_sqlite_create(tables: tuple[str, ...]) -> list[str]:
    return sqlite_append_only(tables) + [
        "CREATE TRIGGER trg_bookmaker_license_regime BEFORE INSERT ON bookmaker_license "
        f"WHEN NEW.regime IS NOT {_EXPECTED_REGIME} "
        f"BEGIN SELECT RAISE(ABORT, '{LICENSE_REGIME_ERROR}'); END",
        "CREATE TRIGGER trg_bookmaker_role_playable BEFORE INSERT ON bookmaker_role "
        f"WHEN NEW.role = 'PLAYABLE' AND COALESCE({_LATEST_LICENSE_STATUS}, 'NONE') "
        "NOT IN ('VERIFIED_ACTIVE', 'SIMULATED_ACTIVE') "
        f"BEGIN SELECT RAISE(ABORT, '{PLAYABLE_ERROR}'); END",
    ]


def f1_sqlite_drop(tables: tuple[str, ...]) -> list[str]:
    return [f"DROP TRIGGER IF EXISTS trg_{t}_no_{op}" for t in tables for op in ("update", "delete")] + [
        "DROP TRIGGER IF EXISTS trg_bookmaker_license_regime",
        "DROP TRIGGER IF EXISTS trg_bookmaker_role_playable",
    ]


def f1_postgres_create(tables: tuple[str, ...]) -> list[str]:
    return postgres_append_only(tables) + [
        "CREATE OR REPLACE FUNCTION fq_check_license_regime() RETURNS trigger LANGUAGE plpgsql AS $$ "
        f"BEGIN IF NEW.regime IS DISTINCT FROM {_EXPECTED_REGIME} THEN "
        f"RAISE EXCEPTION '{LICENSE_REGIME_ERROR}'; END IF; RETURN NEW; END $$",
        "CREATE TRIGGER trg_bookmaker_license_regime BEFORE INSERT ON bookmaker_license "
        "FOR EACH ROW EXECUTE FUNCTION fq_check_license_regime()",
        "CREATE OR REPLACE FUNCTION fq_check_playable_role() RETURNS trigger LANGUAGE plpgsql AS $$ "
        f"BEGIN IF NEW.role = 'PLAYABLE' AND COALESCE({_LATEST_LICENSE_STATUS}, 'NONE') "
        "NOT IN ('VERIFIED_ACTIVE', 'SIMULATED_ACTIVE') THEN "
        f"RAISE EXCEPTION '{PLAYABLE_ERROR}'; END IF; RETURN NEW; END $$",
        "CREATE TRIGGER trg_bookmaker_role_playable BEFORE INSERT ON bookmaker_role "
        "FOR EACH ROW EXECUTE FUNCTION fq_check_playable_role()",
    ]


def f1_postgres_drop(tables: tuple[str, ...]) -> list[str]:
    return [f"DROP TRIGGER IF EXISTS trg_{t}_append_only ON {t}" for t in tables] + [
        "DROP TRIGGER IF EXISTS trg_bookmaker_license_regime ON bookmaker_license",
        "DROP TRIGGER IF EXISTS trg_bookmaker_role_playable ON bookmaker_role",
        "DROP FUNCTION IF EXISTS fq_check_license_regime()",
        "DROP FUNCTION IF EXISTS fq_check_playable_role()",
    ]
