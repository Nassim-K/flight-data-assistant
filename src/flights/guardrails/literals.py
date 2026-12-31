"""Check that string values written in the SQL (WHERE origin = 'DIA') exist in the column they are compared to.

Generic: columns and values come from the SQL and from the database itself, nothing is specific to this dataset.
A wrong value is the typical silent failure: the query runs, returns nothing, and the answer looks plausible.
"""
import sqlglot
from psycopg import sql as pgsql
from sqlglot import exp

MAX_SUGGESTIONS = 5
MAX_LISTED_VALUES = 30  # a column with few distinct values is listed in full


def text_columns(conn) -> dict[str, set[str]]:
    """{table: {text columns}} for the public schema."""
    rows = conn.execute("SELECT table_name, column_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND data_type = 'text'").fetchall()
    tables: dict[str, set[str]] = {}
    for table, column in rows:
        tables.setdefault(table, set()).add(column)
    return tables


def table_aliases(root: exp.Expression) -> dict[str, str]:
    return {t.alias_or_name: t.name for t in root.find_all(exp.Table)}


def owning_table(col: exp.Column, aliases: dict[str, str], columns: dict[str, set[str]]) -> str | None:
    """The table a column belongs to, or None when it is not a known text column or the name is ambiguous."""
    if col.table:
        table = aliases.get(col.table)
        return table if table in columns and col.name in columns[table] else None
    owners = {t for t in aliases.values() if t in columns and col.name in columns[t]}
    return owners.pop() if len(owners) == 1 else None


def compared_values(node: exp.Expression):
    """(column, [values]) when the node is `column = value` or `column IN (...)`, else None."""
    if isinstance(node, exp.EQ):
        left, right = node.left, node.right
        if isinstance(right, exp.Column):
            left, right = right, left
        return left, [right]
    if isinstance(node, exp.In):
        return node.this, node.expressions
    return None


def extract_comparisons(sql: str, columns: dict[str, set[str]]) -> list[tuple[str, str, str]]:
    """(table, column, value) for every `column = 'value'` / `column IN ('a', 'b')` on a known text column."""
    try:
        root = sqlglot.parse_one(sql, dialect="postgres")
    except sqlglot.errors.SqlglotError:
        return []
    aliases = table_aliases(root)
    found = []
    for node in root.walk():
        pair = compared_values(node)
        if not pair or not isinstance(pair[0], exp.Column):
            continue
        col, values = pair
        table = owning_table(col, aliases, columns)
        if table:
            found += [(table, col.name, v.name) for v in values if isinstance(v, exp.Literal) and v.is_string]
    return list(dict.fromkeys(found))


def describe_missing(conn, table: str, column: str, value: str) -> str | None:
    """None if the value exists in the column, else a message that tells the model what does exist."""
    t, c = pgsql.Identifier(table), pgsql.Identifier(column)
    if conn.execute(pgsql.SQL("SELECT 1 FROM {} WHERE {} = %s LIMIT 1").format(t, c), (value,)).fetchone():
        return None
    message = f"The value '{value}' does not exist in {table}.{column}."
    distinct = conn.execute(pgsql.SQL("SELECT DISTINCT {} FROM {} WHERE {} IS NOT NULL LIMIT %s").format(c, t, c),
                            (MAX_LISTED_VALUES + 1,)).fetchall()
    if len(distinct) <= MAX_LISTED_VALUES:
        return message + " Existing values: " + ", ".join(sorted(v for (v,) in distinct)) + "."
    similar = conn.execute(pgsql.SQL(
        "SELECT v FROM (SELECT DISTINCT {c} AS v FROM {t}) s ORDER BY similarity(v, %s) DESC LIMIT %s"
    ).format(c=c, t=t), (value, MAX_SUGGESTIONS)).fetchall()
    return message + " Closest existing values: " + ", ".join(v for (v,) in similar) + "."


def unknown_values(conn, sql: str) -> list[str]:
    """One message per compared value that does not exist in its column."""
    problems = []
    for table, column, value in extract_comparisons(sql, text_columns(conn)):
        message = describe_missing(conn, table, column, value)
        if message:
            problems.append(message)
    return problems
