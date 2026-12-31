"""Text-to-SQL: generate a query, run it, and on failure show the model its error so it can retry."""
import psycopg

from flights.config import load_config
from flights.guardrails.guard import UnsafeSQLError
from flights.llm import chat
from flights.sql.entities import find_entities, format_entities
from flights.sql.execute import check_values, error_text, run_query
from flights.sql.prompt import build_messages, extract_sql
from flights.tracing import span
from flights.types import QueryResult


def generate_sql(question: str, model: str | None = None, messages: list[dict] | None = None) -> str:
    return extract_sql(chat(messages or build_messages(question), model=model, label="write SQL"))


def retry_messages(sql: str, feedback: str) -> list[dict]:
    """The failed query and what was wrong with it, appended to the conversation for the next attempt."""
    return [{"role": "assistant", "content": f"```sql\n{sql}\n```"}, {"role": "user", "content": feedback}]


def generate_and_run(question: str, model: str | None = None, max_retries: int | None = None,
                     entities: str | None = None, max_rows: int | None = None, history_text: str = "") -> QueryResult:
    """Generate SQL and run it. On failure, show the model its error and let it try again."""
    cfg = load_config().pipeline
    max_retries = cfg.max_retries if max_retries is None else max_retries
    entities = entities or cfg.entities  # none | ngram | llm
    with span("find entities", "tool", mode=entities) as node:
        found = [] if entities == "none" else find_entities(question, entities, model)
        labels = [f'{e["mention"]} -> {e["code"]}' for e in found]
        node.output = labels
    messages = build_messages(question, format_entities(found), history_text)
    for attempt in range(1, max_retries + 2):
        with span(f"attempt {attempt}", "sql") as node:
            sql = generate_sql(question, model, messages)
            node.input = {"sql": sql}
            problems = check_values(sql) if attempt <= max_retries else []  # last attempt: run what we have
            if problems:
                error = " ".join(problems)
                node.output = {"rejected": error}
                messages += retry_messages(sql, f"That query uses a value that is not in the data: {error}\n"
                                           "If the question came with entity hints, use their exact codes. "
                                           "Return a corrected query in a ```sql block.")
                continue
            try:
                columns, rows, truncated = run_query(sql, max_rows)
                node.output = {"rows": len(rows), "truncated": truncated}
                return QueryResult(sql, attempt, labels, columns, rows, truncated)
            except (UnsafeSQLError, psycopg.Error) as e:
                error = error_text(e)
                node.output = {"failed": error}
                messages += retry_messages(sql, f"That query failed: {error}\nReturn a corrected query in a ```sql block.")
    return QueryResult(sql, attempt, labels, error=error)
