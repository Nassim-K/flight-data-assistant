"""Integration tests: need the Docker PostgreSQL to be up and loaded."""
import psycopg
import pytest

from flights.config import load_config
from flights.guardrails.guard import QueryTooExpensiveError
from flights.sql.execute import run_query


@pytest.fixture(scope="module")
def dsn():
    dsn = load_config().database.readonly_dsn
    try:
        psycopg.connect(dsn, connect_timeout=2).close()
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL not available")
    return dsn


def test_readonly_role_cannot_write(dsn):
    with psycopg.connect(dsn) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM airlines")


def test_timeout_kills_slow_query(dsn):
    # pg_sleep is blocked by the guard, so exercise the timeout at the connection level.
    with psycopg.connect(dsn, options="-c statement_timeout=500") as conn:
        with pytest.raises(psycopg.errors.QueryCanceled):
            conn.execute("SELECT pg_sleep(30)")


def test_row_cap_and_truncation_flag(dsn):
    columns, rows, truncated = run_query("SELECT * FROM flights")
    assert len(rows) == load_config().guardrails.max_rows
    assert truncated


def test_expensive_query_is_refused_before_running(dsn):
    with pytest.raises(QueryTooExpensiveError):
        run_query("SELECT COUNT(*) FROM flights a CROSS JOIN flights b")


def test_normal_aggregation_is_allowed(dsn):
    columns, rows, _ = run_query(
        "SELECT origin, dest, COUNT(*) FROM flights GROUP BY origin, dest ORDER BY 3 DESC")
    assert rows
