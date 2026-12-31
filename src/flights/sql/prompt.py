"""Prompt building for text-to-SQL: schema, rules, few-shot examples, and SQL extraction from the reply."""
import re

from flights.config import ROOT
from flights.session.memory import CONVERSATION_RULE
from flights.prompts import load_prompt


def load_schema() -> str:
    """Schema DDL (with comments) as shown to the model; DROP and INDEX lines are noise."""
    lines = (ROOT / "db" / "schema.sql").read_text().splitlines()
    return "\n".join(l for l in lines if not l.startswith(("DROP", "CREATE INDEX")))


SYSTEM_PROMPT = load_prompt("sql_system") + "\n"  # trailing newline kept: the text sent to the model is unchanged

# Few-shot examples: each shows the expected style and one non-obvious convention.
EXAMPLES = [
    ("Which airline had the most cancelled flights?",
     "SELECT a.name, COUNT(*) AS cancelled_flights\n"
     "FROM flights f JOIN airlines a ON a.code = f.airline_code\n"
     "WHERE f.cancelled GROUP BY a.name ORDER BY cancelled_flights DESC LIMIT 1;"),
    ("Quel est le retard moyen à l'arrivée à Chicago O'Hare ?",
     "SELECT ROUND(AVG(arr_delay_minutes), 1) AS avg_arrival_delay\n"
     "FROM flights WHERE dest = 'ORD' AND NOT cancelled;"),
]


def build_messages(question: str, entity_hint: str = "", history_text: str = "") -> list[dict]:
    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(schema=load_schema())}]
    for q, sql in EXAMPLES:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": f"```sql\n{sql}\n```"})
    if history_text:
        question = f"Conversation so far:\n{history_text}\n\nNew message: {question}\n\n{CONVERSATION_RULE}"
    messages.append({"role": "user", "content": f"{question}\n\n{entity_hint}".strip()})
    return messages


def extract_sql(text: str) -> str:
    """Models often wrap SQL in markdown fences or add prose; keep only the SQL."""
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    return (match.group(1) if match else text).strip()
