"""HTTP API for the chat front end. Run: uvicorn flights.web.api:create_app --factory --port 8000

Routes are thin: they store messages and call the pipeline.

`create_app` receives its dependencies (chat store, function that answers a message), so tests can use a fake
pipeline and an in-memory store.
"""
import json
import queue
import threading
from pathlib import Path

from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from flights.config import ROOT
from flights.pipeline import answer_message
from flights.tracing import Cancelled, Trace, log_answer, log_event, log_trace
from flights.types import Answer
from flights.web.store import ChatStore
from flights.web.titles import write_title


DEFAULT_STATIC_DIR = ROOT / "frontend" / "dist"  # the built page (cd frontend && npm run build)


class NewMessage(BaseModel):
    text: str


class Feedback(BaseModel):
    rating: Literal["good", "bad"] | None  # None clears the rating
    comment: str = ""


class Rename(BaseModel):
    title: str


def answer_to_dict(answer: Answer) -> dict:
    """What the page needs to draw one answered question (JSON-safe: dates and decimals become strings)."""
    q = answer.query
    data = {"asked": answer.asked, "question": answer.question, "part": answer.part, "parts": answer.parts,
            "sql": q.sql, "entities": q.entities, "attempts": q.attempts, "error": q.error,
            "format": answer.format, "decided_by": answer.decided_by, "columns": q.columns, "rows": q.rows,
            "truncated": q.truncated, "chart_error": answer.chart_error, "chart_spec": answer.chart_spec,
            "chart_path": str(answer.chart_path) if answer.chart_path else None,
            "text": answer.text, "seconds": answer.seconds, "trace_id": answer.trace.id}
    return json.loads(json.dumps(data, default=str))


def reply_text(answers: list[Answer]) -> str:
    """The one text shown for a message: the combined answer, else the parts' texts, else the failure."""
    if answers[-1].combined_answer:
        return answers[-1].combined_answer
    texts = [a.text for a in answers if a.text]
    if texts:
        return "\n\n".join(texts)
    return f"I could not answer this: {answers[-1].query.error}"


def create_app(store: ChatStore | None = None, answer_fn=answer_message, title_fn=write_title,
               static_dir: Path | None = DEFAULT_STATIC_DIR) -> FastAPI:
    store = store or ChatStore()
    app = FastAPI(title="Ask the Flights")
    running: dict[str, Trace] = {}  # chat id -> trace of the answer being produced, so it can be stopped

    def chat_or_404(chat_id: str) -> dict:
        chat = store.get_chat(chat_id)
        if not chat:
            raise HTTPException(404, "Chat not found")
        return chat

    @app.get("/api/chats")
    def list_chats():
        return store.list_chats()

    @app.post("/api/chats")
    def create_chat():
        return store.create_chat()

    @app.get("/api/chats/{chat_id}")
    def get_chat(chat_id: str):
        return chat_or_404(chat_id)

    @app.patch("/api/chats/{chat_id}")
    def rename_chat(chat_id: str, body: Rename):
        chat_or_404(chat_id)
        store.rename_chat(chat_id, body.title.strip() or "Untitled")
        return store.get_chat(chat_id)

    @app.delete("/api/chats/{chat_id}", status_code=204)
    def delete_chat(chat_id: str):
        chat_or_404(chat_id)
        store.delete_chat(chat_id)

    @app.put("/api/chats/{chat_id}/messages/{message_id}/feedback")
    def rate_message(chat_id: str, message_id: int, body: Feedback):
        """Thumbs up/down. Stored with the message and appended to the journal like the terminal's /good and /bad."""
        message = store.rate_message(chat_id, message_id, body.rating, body.comment.strip())
        if not message:
            raise HTTPException(404, "Assistant message not found")
        parts = (message["payload"] or {}).get("parts", [])
        log_event({"type": "feedback", "source": "web", "rating": body.rating or "cleared", "comment": body.comment.strip(),
                   "question": store.question_before(chat_id, message_id),
                   "sql": "\n".join(p["sql"] for p in parts), "format": ",".join(str(p["format"]) for p in parts),
                   "trace_id": parts[0]["trace_id"] if parts else None})
        return message

    def process_message(chat_id: str, text: str, trace: Trace | None = None, on_text=None) -> dict:
        """Store the user message, run the pipeline, store and return the assistant message."""
        store.add_message(chat_id, "user", text)
        store.set_provisional_title(chat_id, text)
        history = store.history(chat_id)
        known_turns = len(history)
        pieces: list[str] = []

        def collect(piece: str) -> None:
            pieces.append(piece)
            if on_text:
                on_text(piece)

        try:
            answers = answer_fn(text, history=history, trace=trace, on_text=collect)  # extends `history`
        except Cancelled:  # keep what was already written, and the trace so far
            payload = {"parts": [], "turns": [], "steps": trace.steps, "trace": trace.to_dict(), "stopped": True}
            return store.add_message(chat_id, "assistant", "".join(pieces), payload)
        for a in answers:
            log_answer(text, a, had_history=known_turns > 0)
        log_trace(answers[0].trace, text)
        payload = {"parts": [answer_to_dict(a) for a in answers], "turns": history[known_turns:],
                   "steps": answers[0].trace.steps, "trace": answers[0].trace.to_dict()}
        return store.add_message(chat_id, "assistant", reply_text(answers), payload)

    @app.post("/api/chats/{chat_id}/messages")
    def send_message(chat_id: str, body: NewMessage):
        chat_or_404(chat_id)
        return process_message(chat_id, body.text)

    @app.post("/api/chats/{chat_id}/stop")
    def stop_message(chat_id: str):
        """Stop the answer being produced for this chat (the stream then ends with the partial answer)."""
        trace = running.get(chat_id)
        if trace:
            trace.cancel()
        return {"stopped": trace is not None}

    @app.post("/api/chats/{chat_id}/messages/stream")
    def stream_message(chat_id: str, body: NewMessage):
        """Server-sent events: `step` (a stage starts/ends), `delta` (a piece of the written answer),
        then `done` with the stored assistant message, or `error`."""
        chat_or_404(chat_id)
        events: queue.Queue = queue.Queue()

        trace = Trace(listener=events.put)
        running[chat_id] = trace

        def work():
            try:
                message = process_message(chat_id, body.text, trace,
                                          on_text=lambda piece: events.put({"type": "delta", "text": piece}))
                events.put({"type": "done", "message": message})
                stopped = bool((message["payload"] or {}).get("stopped"))
                if not stopped and len(store.get_chat(chat_id)["messages"]) == 2:  # first exchange: ask for a real title
                    title = title_fn(body.text, message["text"])
                    if title:
                        store.rename_chat(chat_id, title)
                        events.put({"type": "title", "title": title})
            except Exception as e:  # the page must always get an ending
                events.put({"type": "error", "error": str(e)})
            finally:
                if running.get(chat_id) is trace:
                    running.pop(chat_id)
            events.put(None)

        threading.Thread(target=work, daemon=True).start()

        def sse():
            while (event := events.get()) is not None:
                yield f"data: {json.dumps(event, default=str)}\n\n"

        return StreamingResponse(sse(), media_type="text/event-stream")

    if static_dir and static_dir.is_dir():  # last, so the /api routes win
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="page")
    return app

