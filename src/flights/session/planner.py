"""Split a message that asks several different things into separate questions."""
import json
import re

from flights.guardrails.grounding import unsupported_entities
from flights.llm import chat
from flights.tracing import annotate
from flights.prompts import load_prompt

MAX_PARTS = 4

PLAN_PROMPT = load_prompt("session_plan")


def parse_plan(reply: str, message: str) -> list[str]:
    """The list of questions, or the original message alone if the reply cannot be used."""
    match = re.search(r"\[.*\]", reply, re.DOTALL)
    try:
        parts = json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        parts = None
    if not isinstance(parts, list):
        return [message]
    parts = [p.strip() for p in parts if isinstance(p, str) and p.strip()][:MAX_PARTS]
    return parts or [message]


def plan_message(message: str, model: str | None = None) -> list[str]:
    reply = chat([{"role": "system", "content": PLAN_PROMPT}, {"role": "user", "content": f"Message: {message}"}],
                 model=model, label="split message")
    parts = parse_plan(reply, message)
    if len(parts) == 1:
        return [message]  # the planner only splits: its single "question" may be a paraphrase that loses the context
    if any(unsupported_entities(part, message) for part in parts):
        annotate(split_rejected="a part names an entity that is not in the message", parts=parts)
        return [message]  # the model invented entities (copied its own examples): do not split
    return parts
