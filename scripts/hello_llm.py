"""Smoke test: config -> client -> local LLM."""
from flights.llm import chat

prompt = "Write a SQL SELECT counting rows in a table named flights. Reply with SQL only."
print(chat([{"role": "user", "content": prompt}]))
