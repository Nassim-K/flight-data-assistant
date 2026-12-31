"""API tests with an in-memory store and a fake pipeline: no model, no flights database."""
import json

import pytest
from fastapi.testclient import TestClient

from flights import tracing
from flights.session.memory import make_turn
from flights.tracing import Trace
from flights.types import Answer, QueryResult
from flights.web.api import create_app, reply_text
from flights.web.store import ChatStore


def fake_answer(message, history=None, trace=None, on_text=None, **kwargs):
    for piece in ("On", "e."):
        if on_text:
            on_text(piece)
    trace = trace or Trace()
    with trace.step("sql"):
        pass
    query = QueryResult("SELECT 1", 1, ["x -> X"], ["n"], [(1,)])
    answer = Answer(asked=message, question=message, query=query, format="text", text="One.")
    answer.trace = trace
    answer.turn = make_turn(message, query.columns, query.rows, "One.")
    history.append(answer.turn)
    return [answer]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "LOG_PATH", tmp_path / "journal.jsonl")  # never touch the real journal
    return TestClient(create_app(ChatStore(":memory:"), answer_fn=fake_answer, title_fn=lambda q, a: "Flight counts", static_dir=None))


def test_chat_lifecycle(client):
    chat = client.post("/api/chats").json()
    assert client.get("/api/chats").json()[0]["id"] == chat["id"]
    assert client.patch(f"/api/chats/{chat['id']}", json={"title": "  Delays "}).json()["title"] == "Delays"
    assert client.delete(f"/api/chats/{chat['id']}").status_code == 204
    assert client.get(f"/api/chats/{chat['id']}").status_code == 404


def test_unknown_chat_is_404_everywhere(client):
    assert client.post("/api/chats/nope/messages", json={"text": "hi"}).status_code == 404
    assert client.patch("/api/chats/nope", json={"title": "x"}).status_code == 404
    assert client.delete("/api/chats/nope").status_code == 404


def test_sending_a_message_stores_both_sides_and_sets_a_title(client):
    chat = client.post("/api/chats").json()
    reply = client.post(f"/api/chats/{chat['id']}/messages", json={"text": "How many flights?"}).json()
    assert reply["role"] == "assistant" and reply["text"] == "One."
    part = reply["payload"]["parts"][0]
    assert part["sql"] == "SELECT 1" and part["rows"] == [[1]] and part["format"] == "text"
    stored = client.get(f"/api/chats/{chat['id']}").json()
    assert [m["role"] for m in stored["messages"]] == ["user", "assistant"]
    assert stored["title"] == "How many flights?"


def test_follow_up_receives_the_history_of_earlier_turns(client, monkeypatch):
    seen = []

    def spy(message, history=None, **kwargs):
        seen.append(len(history))
        return fake_answer(message, history, **kwargs)

    app_client = TestClient(create_app(ChatStore(":memory:"), answer_fn=spy, static_dir=None))
    chat = app_client.post("/api/chats").json()
    for text in ("first", "second"):
        app_client.post(f"/api/chats/{chat['id']}/messages", json={"text": text})
    assert seen == [0, 1]


def test_interactions_are_written_to_the_journal(client, tmp_path):
    chat = client.post("/api/chats").json()
    client.post(f"/api/chats/{chat['id']}/messages", json={"text": "hi"})
    types = [__import__("json").loads(l)["type"] for l in (tmp_path / "journal.jsonl").read_text().splitlines()]
    assert types == ["interaction", "trace"]


def test_reply_text_falls_back_to_the_failure():
    failed = Answer(asked="q", question="q", query=QueryResult("SELECT", 3, error="boom"))
    assert "boom" in reply_text([failed])


def read_events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_stream_sends_steps_then_text_pieces_then_the_stored_message(client):
    chat = client.post("/api/chats").json()
    response = client.post(f"/api/chats/{chat['id']}/messages/stream", json={"text": "hi"})
    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response)
    assert [e["type"] for e in events] == ["delta", "delta", "step", "step", "done", "title"]
    assert events[-1]["title"] == "Flight counts"
    assert client.get(f"/api/chats/{chat['id']}").json()["title"] == "Flight counts"
    assert events[3]["info"] == {}
    assert "".join(e["text"] for e in events if e["type"] == "delta") == "One."
    assert [e["status"] for e in events if e["type"] == "step"] == ["start", "end"]
    assert events[-2]["message"]["text"] == "One."
    assert len(client.get(f"/api/chats/{chat['id']}").json()["messages"]) == 2


def test_stream_reports_a_failure_as_an_error_event(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "LOG_PATH", tmp_path / "journal.jsonl")

    def broken(message, history=None, **kwargs):
        raise RuntimeError("model is down")

    c = TestClient(create_app(ChatStore(":memory:"), answer_fn=broken, static_dir=None))
    chat = c.post("/api/chats").json()
    events = read_events(c.post(f"/api/chats/{chat['id']}/messages/stream", json={"text": "hi"}))
    assert events == [{"type": "error", "error": "model is down"}]


def test_stream_of_unknown_chat_is_404(client):
    assert client.post("/api/chats/nope/messages/stream", json={"text": "hi"}).status_code == 404


def test_title_is_only_written_after_the_first_exchange(client):
    chat = client.post("/api/chats").json()
    for text in ("first", "second"):
        events = read_events(client.post(f"/api/chats/{chat['id']}/messages/stream", json={"text": text}))
    assert "title" not in [e["type"] for e in events]


def test_answer_payload_keeps_the_trace_steps(client):
    chat = client.post("/api/chats").json()
    reply = client.post(f"/api/chats/{chat['id']}/messages", json={"text": "hi"}).json()
    assert [s["step"] for s in reply["payload"]["steps"]] == ["sql"]


def test_feedback_is_stored_and_journaled_like_the_terminal(client, tmp_path):
    chat = client.post("/api/chats").json()
    reply = client.post(f"/api/chats/{chat['id']}/messages", json={"text": "How many?"}).json()
    url = f"/api/chats/{chat['id']}/messages/{reply['id']}/feedback"
    rated = client.put(url, json={"rating": "bad", "comment": "wrong airline"}).json()
    assert rated["rating"] == "bad" and rated["comment"] == "wrong airline"
    stored = client.get(f"/api/chats/{chat['id']}").json()["messages"][-1]
    assert stored["rating"] == "bad"
    lines = [json.loads(l) for l in (tmp_path / "journal.jsonl").read_text().splitlines()]
    event = [l for l in lines if l["type"] == "feedback"][0]
    assert (event["rating"], event["question"], event["sql"], event["source"]) == ("bad", "How many?", "SELECT 1", "web")
    assert event["trace_id"]
    assert client.put(url, json={"rating": None}).json()["rating"] is None


def test_feedback_only_applies_to_assistant_messages_of_that_chat(client):
    chat = client.post("/api/chats").json()
    client.post(f"/api/chats/{chat['id']}/messages", json={"text": "hi"})
    user_message_id = client.get(f"/api/chats/{chat['id']}").json()["messages"][0]["id"]
    assert client.put(f"/api/chats/{chat['id']}/messages/{user_message_id}/feedback", json={"rating": "good"}).status_code == 404
    assert client.put(f"/api/chats/other/messages/2/feedback", json={"rating": "good"}).status_code == 404
    assert client.put(f"/api/chats/{chat['id']}/messages/2/feedback", json={"rating": "meh"}).status_code == 422


def test_built_page_is_served_and_api_routes_still_win(tmp_path):
    (tmp_path / "index.html").write_text("<title>page</title>")
    c = TestClient(create_app(ChatStore(":memory:"), answer_fn=fake_answer, static_dir=tmp_path))
    assert "<title>page</title>" in c.get("/").text
    assert c.get("/api/chats").json() == []


def test_answer_payload_carries_the_trace_tree(client):
    chat = client.post("/api/chats").json()
    reply = client.post(f"/api/chats/{chat['id']}/messages", json={"text": "hi"}).json()
    tree = reply["payload"]["trace"]
    assert tree["id"] and tree["spans"][0]["name"] == "sql" and tree["spans"][0]["kind"] == "stage"


def test_stop_ends_the_stream_with_the_partial_answer_and_keeps_the_trace(tmp_path, monkeypatch):
    import threading
    import time
    monkeypatch.setattr(tracing, "LOG_PATH", tmp_path / "journal.jsonl")
    started = threading.Event()

    def slow(message, history=None, trace=None, on_text=None, **kwargs):
        with trace.step("sql"):
            on_text("partial")
            started.set()
            for _ in range(200):  # waits for a stop request, like a long model call
                trace.check_cancelled()
                time.sleep(0.02)
        raise AssertionError("was not stopped")

    c = TestClient(create_app(ChatStore(":memory:"), answer_fn=slow, title_fn=lambda q, a: "never", static_dir=None))
    chat = c.post("/api/chats").json()
    result = {}
    worker = threading.Thread(target=lambda: result.update(r=c.post(f"/api/chats/{chat['id']}/messages/stream", json={"text": "hi"})))
    worker.start()
    assert started.wait(5)
    assert c.post(f"/api/chats/{chat['id']}/stop").json() == {"stopped": True}
    worker.join(5)
    events = read_events(result["r"])
    done = [e for e in events if e["type"] == "done"][0]["message"]
    assert done["text"] == "partial" and done["payload"]["stopped"] is True
    assert done["payload"]["trace"]["spans"][0]["name"] == "sql"
    assert "title" not in [e["type"] for e in events]
    assert c.post(f"/api/chats/{chat['id']}/stop").json() == {"stopped": False}  # nothing left to stop
    assert [m["role"] for m in c.get(f"/api/chats/{chat['id']}").json()["messages"]] == ["user", "assistant"]
