import json

from flights import tracing
from flights.tracing import Trace, log_event, log_trace


def test_step_records_name_part_time_and_info():
    trace = Trace()
    with trace.step("sql", part=2) as info:
        info["attempts"] = 3
    step = trace.steps[0]
    assert step["step"] == "sql" and step["part"] == 2 and step["attempts"] == 3 and step["seconds"] >= 0


def test_step_is_recorded_even_when_the_block_fails():
    trace = Trace()
    try:
        with trace.step("sql"):
            raise ValueError("boom")
    except ValueError:
        pass
    assert [s["step"] for s in trace.steps] == ["sql"]


def test_journal_lines_are_appended_as_json(tmp_path, monkeypatch):
    monkeypatch.setattr(tracing, "LOG_PATH", tmp_path / "logs" / "j.jsonl")
    log_event({"type": "feedback", "rating": "bad"})
    trace = Trace()
    with trace.step("plan"):
        pass
    log_trace(trace, "hello")
    lines = [json.loads(l) for l in (tmp_path / "logs" / "j.jsonl").read_text().splitlines()]
    assert lines[0]["rating"] == "bad" and "ts" in lines[0]
    assert lines[1]["type"] == "trace" and lines[1]["trace_id"] == trace.id and lines[1]["steps"][0]["step"] == "plan"


def test_spans_nest_and_keep_input_output_and_meta():
    from flights.tracing import annotate, span
    trace = Trace()
    with trace.step("sql", part=1) as info:
        with span("attempt 1", "sql") as node:
            node.input = {"sql": "SELECT 1"}
            with span("write SQL", "llm", model="m") as call:
                call.output = "SELECT 1"
            node.output = {"rows": 1}
        annotate(note="hello")
        info["rows"] = 1
    tree = trace.to_dict()["spans"]
    assert [s["name"] for s in tree] == ["sql"] and tree[0]["kind"] == "stage" and tree[0]["output"] == {"rows": 1}
    assert tree[0]["meta"]["note"] == "hello"
    attempt = tree[0]["children"][0]
    assert attempt["input"] == {"sql": "SELECT 1"} and attempt["children"][0]["kind"] == "llm"
    assert attempt["children"][0]["meta"] == {"model": "m"} and attempt["children"][0]["output"] == "SELECT 1"
    assert 0 <= attempt["start"] <= attempt["start"] + attempt["seconds"] <= tree[0]["seconds"] + 0.01


def test_an_exception_is_recorded_on_its_span_and_still_raised():
    import pytest
    from flights.tracing import span
    trace = Trace()
    with pytest.raises(ValueError):
        with trace.step("sql"):
            with span("execute SQL", "db"):
                raise ValueError("syntax error")
    inner = trace.to_dict()["spans"][0]["children"][0]
    assert inner["error"] == "ValueError: syntax error"
    assert trace.to_dict()["spans"][0]["error"] == "ValueError: syntax error"


def test_spans_outside_a_trace_do_nothing():
    from flights.tracing import annotate, span
    with span("loose", "llm") as node:
        node.output = "x"  # a throwaway span: nothing to record, nothing breaks
    annotate(anything=True)


def fake_stream_client(pieces, closed):
    """A stand-in for the OpenAI client that streams `pieces`, then a usage chunk."""
    from types import SimpleNamespace

    def chunk(text=None, usage=None):
        choices = [SimpleNamespace(delta=SimpleNamespace(content=text))] if text is not None else []
        return SimpleNamespace(choices=choices, usage=usage)

    class FakeStream:
        def __iter__(self):
            for piece in pieces:
                yield chunk(piece)
            yield chunk(usage=SimpleNamespace(prompt_tokens=10, completion_tokens=3))

        def close(self):
            closed.append(True)

    class FakeCompletions:
        def create(self, **kwargs):
            assert kwargs["stream"] is True
            return FakeStream()

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    return FakeClient


def test_chat_records_its_prompt_reply_and_label(monkeypatch):
    from flights import llm
    monkeypatch.setattr(llm, "OpenAI", fake_stream_client(["SEL", "ECT 1"], []))
    seen = []
    trace = Trace()
    with trace.step("sql"):
        reply = llm.chat([{"role": "user", "content": "hi"}], label="write SQL", on_text=seen.append)
    assert reply == "SELECT 1" and seen == ["SEL", "ECT 1"]
    call = trace.to_dict()["spans"][0]["children"][0]
    assert call["name"] == "write SQL" and call["kind"] == "llm"
    assert call["input"] == [{"role": "user", "content": "hi"}] and call["output"] == "SELECT 1"
    assert call["meta"]["tokens"] == {"prompt": 10, "completion": 3}


def test_stopping_interrupts_a_reply_and_closes_the_stream(monkeypatch):
    import pytest
    from flights import llm
    from flights.tracing import Cancelled
    closed = []
    monkeypatch.setattr(llm, "OpenAI", fake_stream_client(["a", "b", "c"], closed))
    trace = Trace()
    pieces = []

    def stop_after_first(piece):
        pieces.append(piece)
        trace.cancel()

    with pytest.raises(Cancelled):
        with trace.step("summary"):
            llm.chat([{"role": "user", "content": "hi"}], on_text=stop_after_first)
    assert pieces == ["a"] and closed == [True]


def test_a_stopped_trace_refuses_to_open_new_spans():
    import pytest
    from flights.tracing import Cancelled, check_cancelled, span
    check_cancelled()  # outside a trace: nothing happens
    trace = Trace()
    with trace.step("memory"):
        pass
    trace.cancel()
    with pytest.raises(Cancelled):
        with trace.step("sql"):
            pass
    assert [s["step"] for s in trace.steps] == ["memory"]


def test_a_stage_adds_up_the_tokens_of_the_model_calls_below_it():
    from flights.tracing import span
    events = []
    trace = Trace(listener=events.append)
    with trace.step("sql"):
        with span("attempt 1", "sql"):
            with span("write SQL", "llm") as call:
                call.meta["tokens"] = {"prompt": 100, "completion": 20}
        with span("extract names", "llm") as call:
            call.meta["tokens"] = {"prompt": 10, "completion": 2}
    with trace.step("format"):
        pass
    assert trace.steps[0]["tokens"] == {"prompt": 110, "completion": 22}
    assert "tokens" not in trace.steps[1]  # a stage without model calls reports none
    ends = [e for e in events if e["type"] == "step" and e["status"] == "end"]
    assert ends[0]["tokens"] == {"prompt": 110, "completion": 22} and ends[1]["tokens"] is None


def test_the_listener_hears_the_running_token_total_after_each_model_call():
    from flights.tracing import span
    events = []
    trace = Trace(listener=events.append)
    with trace.step("sql", part=2):
        with span("extract names", "llm") as call:
            call.meta["tokens"] = {"prompt": 10, "completion": 2}
        with span("write SQL", "llm") as call:
            call.meta["tokens"] = {"prompt": 100, "completion": 20}
    reports = [e for e in events if e["type"] == "tokens"]
    assert [(e["name"], e["part"], e["tokens"]) for e in reports] == [
        ("sql", 2, {"prompt": 10, "completion": 2}), ("sql", 2, {"prompt": 110, "completion": 22})]
