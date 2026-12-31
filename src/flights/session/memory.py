"""Conversation memory: turn a follow-up message into a standalone question using the previous turns."""
import json
import re

from flights.guardrails.grounding import unsupported_entities
from flights.llm import chat
from flights.tracing import annotate
from flights.prompts import load_prompt

MAX_TURNS = 3
ROWS_KEPT = 5

SYSTEM_PROMPT = load_prompt("session_rewrite")


EDIT_PROMPT = load_prompt("session_rewrite_edit")

STATE_PROMPT = load_prompt("session_rewrite_state")

# For variant C (history given directly to the SQL generator, no rewriting).
CONVERSATION_RULE = load_prompt("session_conversation_rule")


def make_turn(question: str, columns: list[str], rows: list[tuple], answer: str) -> dict:
    """What we remember about one exchange: the question, the first rows and the written answer."""
    return {"question": question, "columns": columns, "rows": rows[:ROWS_KEPT], "answer": answer}


def format_history(history: list[dict]) -> str:
    blocks = []
    for turn in history[-MAX_TURNS:]:
        data = json.dumps({"columns": turn["columns"], "rows": turn["rows"]}, default=str)
        blocks.append(f"User: {turn['question']}\nResult (first rows): {data}\nAssistant: {turn['answer']}")
    return "\n\n".join(blocks)


def parse_state_reply(reply: str) -> str | None:
    """The "question" field of the JSON reply, or None if the reply cannot be used."""
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    try:
        question = json.loads(match.group(0)).get("question") if match else None
    except (json.JSONDecodeError, AttributeError):
        return None
    return question.strip() if isinstance(question, str) and question.strip() else None


PROMPTS = {"rewrite": SYSTEM_PROMPT, "rewrite_edit": EDIT_PROMPT, "rewrite_state": STATE_PROMPT}


def standalone_question(question: str, history: list[dict], model: str | None = None, mode: str = "rewrite") -> str:
    if not history:
        return question
    prompt = f"Conversation:\n{format_history(history)}\n\nLatest message: {question}"
    reply = chat([{"role": "system", "content": PROMPTS[mode]}, {"role": "user", "content": prompt}], model=model,
                 label="rewrite question")
    if mode == "rewrite_state":  # a reply we cannot parse must never lose the user's question
        rewritten = parse_state_reply(reply)
        if rewritten and unsupported_entities(rewritten, question, format_history(history)):
            annotate(rewrite_rejected="names an airline or airport found nowhere in the conversation", rewrite=rewritten)
            return question  # the rewrite names an airline/airport found nowhere in the conversation
        return rewritten or question
    lines = [line.strip().strip('"') for line in reply.strip().splitlines() if line.strip()]
    return lines[0] if lines else question  # an empty reply must never lose the user's question
