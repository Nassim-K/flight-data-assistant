"""Written answer: summarize a result in the user's language, or explain that there is no data."""
import json
from functools import lru_cache

import psycopg
from psycopg import sql as pgsql

from flights.config import load_config
from flights.llm import chat
from flights.prompts import load_prompt


MAX_ROWS_SUMMARIZED = 30  # the explanation call never needs thousands of rows

ANSWER_RULES = load_prompt("answer_summary")
NO_DATA_RULES = load_prompt("answer_no_data")


@lru_cache(maxsize=1)
def data_coverage() -> str:
    """Period covered by every date column of the database, read from the data itself."""
    with psycopg.connect(load_config().database.readonly_dsn) as conn:
        columns = conn.execute("SELECT table_name, column_name FROM information_schema.columns "
                               "WHERE table_schema = 'public' AND data_type = 'date'").fetchall()
        parts = []
        for table, column in columns:
            low, high = conn.execute(pgsql.SQL("SELECT MIN({c}), MAX({c}) FROM {t}").format(
                c=pgsql.Identifier(column), t=pgsql.Identifier(table))).fetchone()
            parts.append(f"{table}.{column} runs from {low} to {high}")
    return ("The data covers: " + "; ".join(parts) + ". ") if parts else ""


def has_no_data(rows: list[tuple]) -> bool:
    """No rows, or only NULLs. A zero count is a real result and does not count as 'no data'."""
    return not rows or all(v is None for row in rows for v in row)


def summarize_result(question: str, sql: str, columns: list[str], rows: list[tuple],
                     model: str | None = None, on_text=None) -> str:
    data = json.dumps({"columns": columns, "total_rows": len(rows), "rows": rows[:MAX_ROWS_SUMMARIZED]}, default=str)
    rules = NO_DATA_RULES.format(coverage=data_coverage()) if has_no_data(rows) else ANSWER_RULES
    prompt = f"Question: {question}\nSQL used: {sql}\nResult: {data}\n\n{rules}"
    return chat([{"role": "user", "content": prompt}], model=model, on_text=on_text,
                label="write answer")
