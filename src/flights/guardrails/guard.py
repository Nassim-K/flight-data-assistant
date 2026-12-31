"""Static validation of LLM-generated SQL, before it reaches the database.

This is one layer among several: the database role is read-only, the connection
has a statement timeout, and the row count is capped (see sql.execute.run_query).
"""
import sqlglot
from sqlglot import exp


class UnsafeSQLError(ValueError):
    pass


class QueryTooExpensiveError(UnsafeSQLError):
    pass


# Node types that write data or change schema, even when nested (e.g. in a CTE).
FORBIDDEN = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop,
             exp.Alter, exp.Command, exp.Set, exp.Grant, exp.TruncateTable,
             exp.Copy, exp.Transaction, exp.CurrentVersion)

# sqlglot parses standard SQL functions (COUNT, ROUND, EXTRACT, ...) into typed nodes and
# anything PostgreSQL-specific (pg_sleep, pg_read_file, dblink, ...) into exp.Anonymous.
# Anonymous functions are therefore denied unless explicitly allowed here (allowlist).
ALLOWED_ANONYMOUS_FUNCTIONS = {"age"}


def parse_single_statement(sql: str) -> exp.Expression:
    try:
        statements = sqlglot.parse(sql, dialect="postgres")
    except sqlglot.errors.SqlglotError as e:  # covers ParseError and TokenError
        raise UnsafeSQLError(f"SQL could not be parsed: {e}") from e
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise UnsafeSQLError("Exactly one SQL statement is allowed.")
    return statements[0]


def check_read_only(root: exp.Expression) -> None:
    if not isinstance(root, (exp.Select, exp.Union, exp.Subquery)):
        raise UnsafeSQLError("Only SELECT statements are allowed.")
    if root.args.get("into"):
        raise UnsafeSQLError("SELECT ... INTO is not allowed.")
    for node in root.walk():
        if isinstance(node, FORBIDDEN):
            raise UnsafeSQLError(f"Forbidden operation: {type(node).__name__}")
        if isinstance(node, exp.Anonymous) and node.name.lower() not in ALLOWED_ANONYMOUS_FUNCTIONS:
            raise UnsafeSQLError(f"Function not allowed: {node.name}")


def validate_select(sql: str) -> str:
    """Return the SQL if it is a single read-only query, else raise UnsafeSQLError."""
    check_read_only(parse_single_statement(sql))
    return sql.strip().rstrip(";")


def with_row_limit(sql: str, max_rows: int) -> str:
    """Cap the result size whatever the model wrote (wrapping also overrides a larger LIMIT)."""
    return f"SELECT * FROM ({sql}) AS limited LIMIT {max_rows}"


def check_plan_cost(conn, sql: str, max_cost: float) -> None:
    """Ask the planner for its cost estimate (EXPLAIN does not execute) and refuse expensive queries."""
    plan = conn.execute(f"EXPLAIN (FORMAT JSON) {sql}").fetchone()[0][0]["Plan"]
    if plan["Total Cost"] > max_cost:
        raise QueryTooExpensiveError(
            f"Estimated query cost {plan['Total Cost']:.3g} exceeds the limit of {max_cost:.3g}.")
