import pytest

from flights.guardrails.guard import UnsafeSQLError, validate_select, with_row_limit


@pytest.mark.parametrize("sql", [
    "SELECT * FROM flights",
    "SELECT a.name, COUNT(*) FROM flights f JOIN airlines a ON a.code = f.airline_code GROUP BY a.name;",
    "WITH d AS (SELECT * FROM flights) SELECT COUNT(*) FROM d",
    "SELECT 1 UNION SELECT 2",
    "SELECT ROUND(AVG(arr_delay_minutes), 1), COALESCE(MAX(dep_delay_minutes), 0) FROM flights",
    "SELECT EXTRACT(dow FROM flight_date), TO_CHAR(flight_date, 'Dy') FROM flights",
    "SELECT AGE(flight_date) FROM flights",
])
def test_accepts_read_queries(sql):
    assert validate_select(sql)


@pytest.mark.parametrize("sql", [
    "DROP TABLE flights",
    "DELETE FROM flights",
    "UPDATE flights SET cancelled = TRUE",
    "INSERT INTO airlines VALUES ('XX', 'Fake')",
    "SELECT 1; DROP TABLE flights",
    "WITH d AS (DELETE FROM flights RETURNING *) SELECT * FROM d",
    "SELECT * INTO backup FROM flights",
    "SET statement_timeout = 0",
    "COPY flights TO '/tmp/x'",
    "this is not sql at all (",
    "SELECT * FROM flights WHERE dest IN ('DEN', 'DE",  # truncated LLM output (tokenizer error)
    "SELECT pg_sleep(10)",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT current_setting('server_version')",
    "SELECT version()",
])
def test_rejects_unsafe_queries(sql):
    with pytest.raises(UnsafeSQLError):
        validate_select(sql)


def test_row_limit_wraps_query():
    assert with_row_limit("SELECT 1", 10) == "SELECT * FROM (SELECT 1) AS limited LIMIT 10"
