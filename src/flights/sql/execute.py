"""Run SQL safely (validation, cost check, read-only role, timeout, row cap) and check its values against the data."""
import re

import psycopg

from flights.config import load_config
from flights.guardrails.guard import UnsafeSQLError, check_plan_cost, validate_select, with_row_limit
from flights.guardrails.literals import unknown_values
from flights.tracing import span

ANSI_CODES = re.compile(r"\x1b\[[0-9;]*m")


def run_query(sql: str, max_rows: int | None = None) -> tuple[list[str], list[tuple], bool]:
    """Validate, check the estimated cost, then run with the read-only role, a timeout and a row cap.

    Returns (columns, rows, truncated).
    """
    cfg = load_config()
    max_rows = max_rows or cfg.guardrails.max_rows
    with span("execute SQL", "db", sql=sql) as node:
        safe_sql = validate_select(sql)
        limited = with_row_limit(safe_sql, max_rows + 1)  # one extra row tells us if we truncated
        options = f"-c statement_timeout={cfg.guardrails.statement_timeout_ms}"
        with psycopg.connect(cfg.database.readonly_dsn, options=options) as conn:
            conn.read_only = True
            check_plan_cost(conn, limited, cfg.guardrails.max_plan_cost)
            with conn.cursor() as cur:
                cur.execute(limited)
                columns = [d.name for d in cur.description]
                rows = cur.fetchall()
        node.output = {"columns": columns, "rows": len(rows[:max_rows]), "truncated": len(rows) > max_rows}
    return columns, rows[:max_rows], len(rows) > max_rows


def check_values(sql: str) -> list[str]:
    """Messages for string values in the SQL that do not exist in their column (empty if the SQL cannot be checked)."""
    with span("check values", "check") as node:
        try:
            with psycopg.connect(load_config().database.readonly_dsn, options="-c statement_timeout=3000") as conn:
                conn.read_only = True
                problems = unknown_values(conn, validate_select(sql))
        except (UnsafeSQLError, psycopg.Error):
            problems = []  # the normal execution path reports these errors
        node.output = {"problems": problems}
        return problems


def error_text(e: Exception) -> str:
    """Short, model-friendly error message (psycopg's default one echoes our wrapper query)."""
    if isinstance(e, psycopg.Error) and e.diag.message_primary:
        hint = f" Hint: {e.diag.message_hint}" if e.diag.message_hint else ""
        return e.diag.message_primary + hint
    return ANSI_CODES.sub("", str(e)).strip()  # sqlglot underlines the bad token with terminal escape codes
