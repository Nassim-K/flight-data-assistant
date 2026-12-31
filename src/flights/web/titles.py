"""Chat titles written by the model after the first exchange (the provisional title is the first words)."""
from flights.llm import chat
from flights.prompts import load_prompt

TITLE_PROMPT = load_prompt("chat_title")
MAX_TITLE_CHARS = 60


def clean_title(reply: str) -> str | None:
    """First line without quotes or final punctuation, or None if the reply is unusable."""
    lines = reply.strip().splitlines()
    title = lines[0].strip().strip("\"'«»“”*#").strip().rstrip(".!") if lines else ""
    return title[:MAX_TITLE_CHARS].rstrip() or None


def write_title(question: str, answer: str, model: str | None = None) -> str | None:
    prompt = f"{TITLE_PROMPT}\n\nUser message: {question}\n\nAnswer: {answer}"
    return clean_title(chat([{"role": "user", "content": prompt}], model=model, label="write chat title"))
