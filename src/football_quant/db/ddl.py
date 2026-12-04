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
