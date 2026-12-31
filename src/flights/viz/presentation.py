"""Choose how to present a SQL result: text, table or chart."""
import re

from flights.viz.chartgen import describe_result
from flights.llm import chat
from flights.prompts import load_prompt

FORMATS = ("text", "table", "chart")
MAX_ROWS_FOR_TABLE_ONLY = 2

SYSTEM_PROMPT = load_prompt("viz_format")
REQUESTED_PROMPT = load_prompt("viz_requested_chart")


def rule_based_format(columns: list[str], rows: list[tuple]) -> str | None:
    """Cases that need no model: nothing to chart in one value, and an empty result is just a message."""
    if not rows or (len(rows) == 1 and len(columns) <= 2):
        return "text"
    if len(rows) <= MAX_ROWS_FOR_TABLE_ONLY:
        return "table"  # a chart of two bars shows nothing the numbers do not
    return None


def parse_format(reply: str) -> str:
    """First format word in the reply. An unreadable reply falls back to a table, which is always valid."""
    match = re.search(r"\b(text|table|chart)\b", reply.lower())
    return match.group(1) if match else "table"


def parse_requested(reply: str, question: str) -> str | None:
    """The kind of graph the user asked for ("pie", "line"...), "any" for an unspecified graph, or None.

    The model must quote the word of the message that asks for it; a word that is not in the question means it guessed."""
    word, _, kind = reply.partition("|")
    word = word.strip().strip("\"'.").lower()
    if len(word) < 3 or word == "none" or word not in question.lower():
        return None
    kinds = re.findall(r"[a-z]+", kind.lower())
    return kinds[0] if kinds else "any"


def requested_chart(question: str, model: str | None = None) -> str | None:
    """A small, focused call: did the user ask for a graph (and which kind)? An explicit request wins over any guess."""
    messages = [{"role": "system", "content": REQUESTED_PROMPT}, {"role": "user", "content": question}]
    return parse_requested(chat(messages, model=model, label="check requested chart"), question)


def choose_format(question: str, columns: list[str], rows: list[tuple], model: str | None = None) -> dict:
    """{"format", "decided_by"} and, when the user asked for a kind of graph, {"requested": kind}."""
    fixed = rule_based_format(columns, rows)
    if fixed:
        return {"format": fixed, "decided_by": "rule"}
    requested = requested_chart(question, model)
    if requested:
        return {"format": "chart", "decided_by": "user request", "requested": requested}
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": describe_result(question, columns, rows)}]
    return {"format": parse_format(chat(messages, model=model, label="choose format")), "decided_by": "model"}
