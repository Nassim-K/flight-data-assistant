import psycopg
import pytest

from flights.config import load_config
from flights.guardrails.literals import extract_comparisons, unknown_values

COLUMNS = {"flights": {"origin", "dest", "airline_code"}, "airlines": {"code", "name"}}


def test_extract_equality_and_in_with_alias():
    sql = ("SELECT 1 FROM flights f JOIN airlines a ON a.code = f.airline_code "
           "WHERE f.origin = 'DIA' AND a.name IN ('Delta Air Lines', 'X') AND f.dest <> 'JFK'")
    assert extract_comparisons(sql, COLUMNS) == [("flights", "origin", "DIA"), ("airlines", "name", "Delta Air Lines"),
                                                 ("airlines", "name", "X")]


def test_unqualified_ambiguous_column_is_skipped():
    sql = "SELECT 1 FROM a, b WHERE x = 'DL'"
    assert extract_comparisons(sql, {"a": {"x"}, "b": {"x"}}) == []


def test_unparseable_sql_gives_nothing():
    assert extract_comparisons("SELEC (", COLUMNS) == []


@pytest.fixture
def conn():
    try:
        c = psycopg.connect(load_config().database.readonly_dsn)
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL is not running")
    yield c
    c.close()


def test_unknown_value_is_reported_with_suggestions(conn):
    problems = unknown_values(conn, "SELECT COUNT(*) FROM flights WHERE origin = 'DIA'")
    assert len(problems) == 1 and "'DIA' does not exist in flights.origin" in problems[0]


def test_existing_value_passes(conn):
    assert unknown_values(conn, "SELECT COUNT(*) FROM flights WHERE origin = 'DEN'") == []
