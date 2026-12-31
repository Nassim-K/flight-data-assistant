"""Orchestration only: every stage is replaced by a stub, so no model and no database are needed."""
from flights import pipeline
from flights.types import QueryResult


def stub_stages(monkeypatch, rows, fmt="table", ok=True):
    query = QueryResult("SELECT 1", 1, ["x -> X"], ["n"], rows) if ok else QueryResult("SELECT 1", 3, error="bad")
    monkeypatch.setattr(pipeline, "plan_message", lambda m, model=None: [m])
    monkeypatch.setattr(pipeline, "standalone_question", lambda q, h, model, mode: q + " (standalone)")
    monkeypatch.setattr(pipeline, "generate_and_run", lambda *a, **k: query)
    monkeypatch.setattr(pipeline, "choose_format", lambda *a, **k: {"format": fmt, "decided_by": "stub"})
    monkeypatch.setattr(pipeline, "summarize_result", lambda *a, **k: "the answer")


def test_successful_question_fills_answer_trace_and_history(monkeypatch):
    stub_stages(monkeypatch, [(1,), (2,), (3,)])
    history = []
    [answer] = pipeline.answer_message("how many?", history=history)
    assert answer.question == "how many? (standalone)" and answer.asked == "how many?"
    assert answer.format == "table" and answer.text == "the answer"
    assert [s["step"] for s in answer.trace.steps] == ["plan", "memory", "sql", "format", "summary"]
    assert history == [answer.turn]


def test_failed_sql_stops_early_and_adds_no_turn(monkeypatch):
    stub_stages(monkeypatch, [], ok=False)
    history = []
    [answer] = pipeline.answer_message("q", history=history)
    assert not answer.query.ok and answer.text is None and history == []
    assert [s["step"] for s in answer.trace.steps] == ["plan", "memory", "sql"]


def test_failed_chart_falls_back_to_a_table(monkeypatch):
    stub_stages(monkeypatch, [(1,), (2,), (3,)], fmt="chart")
    monkeypatch.setattr(pipeline, "generate_chart_spec", lambda *a, **k: {"error": "no spec", "attempts": 3})
    [answer] = pipeline.answer_message("plot it")
    assert answer.format == "table" and answer.chart_error == "no spec" and answer.chart_path is None


def test_several_parts_share_one_trace_and_get_a_combined_answer(monkeypatch):
    stub_stages(monkeypatch, [(1,), (2,), (3,)])
    monkeypatch.setattr(pipeline, "plan_message", lambda m, model=None: ["a", "b"])
    monkeypatch.setattr(pipeline, "combine_answers", lambda *a, **k: "both")
    first, second = pipeline.answer_message("a and b")
    assert first.trace is second.trace and (first.part, second.part, second.parts) == (1, 2, 2)
    assert second.combined_answer == "both" and first.combined_answer is None
