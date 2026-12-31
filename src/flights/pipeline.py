"""Full pipeline: question -> SQL -> result -> format (text / table / chart) -> answer.

Each stage is a small function `stage(answer, request)` that fills in part of the `Answer`;
`answer_question` just calls them in order and stops early when the SQL failed.
"""
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from flights.answer import summarize_result
from flights.config import load_config
from flights.llm import chat
from flights.session.memory import format_history, make_turn, standalone_question
from flights.session.planner import plan_message
from flights.sql.generate import generate_and_run
from flights.tracing import Trace, traced
from flights.types import Answer
from flights.viz.chartgen import generate_chart_spec
from flights.viz.charts import build_html, complete_spec, save_chart
from flights.viz.presentation import choose_format
from flights.prompts import load_prompt


@dataclass
class Request:
    """What the user asked and the context around it; stages read it, they do not change it."""
    model: str | None = None
    history: list[dict] = field(default_factory=list)
    memory: str = "rewrite_state"  # rewrite | rewrite_edit | rewrite_state | history
    on_text: Callable[[str], None] | None = None  # receives the written answer piece by piece (streaming)


@traced("memory", lambda a: {"rewritten": True, "became": a.question} if a.question != a.asked else {"rewritten": False})
def rewrite_question(answer: Answer, request: Request) -> None:
    """Turn a follow-up ("and in Chicago?") into a standalone question. Mode "history" skips it (see run_sql)."""
    if request.memory != "history":
        answer.question = standalone_question(answer.asked, request.history, request.model, mode=request.memory)


@traced("sql", lambda a: {"attempts": a.query.attempts, "ok": a.query.ok,
                          "entities": a.query.entities, "rows": len(a.query.rows)})
def run_sql(answer: Answer, request: Request) -> None:
    history_text = format_history(request.history) if request.memory == "history" and request.history else ""
    answer.query = generate_and_run(answer.question, request.model, history_text=history_text,
                                    max_rows=load_config().guardrails.chart_max_rows)


@traced("format", lambda a: {"format": a.format, "decided_by": a.decided_by,
                             **({"requested": a.requested_chart} if a.requested_chart else {})})
def pick_format(answer: Answer, request: Request) -> None:
    decision = choose_format(answer.question, answer.query.columns, answer.query.rows, request.model)
    answer.format, answer.decided_by = decision["format"], decision["decided_by"]
    answer.requested_chart = decision.get("requested")


@traced("chart", lambda a: {"error": a.chart_error[:200]} if a.chart_error else {})
def draw_chart(answer: Answer, request: Request) -> None:
    """Chart spec by the model, page built by our code. A table is always a valid fallback."""
    query = answer.query
    chart = generate_chart_spec(answer.question, query.columns, query.rows, request.model, requested=answer.requested_chart)
    if "error" in chart:
        answer.format, answer.chart_error = "table", chart["error"]
        return
    answer.shown_rows = chart["rows"]
    answer.chart_spec = complete_spec(chart["spec"], query.columns, chart["rows"])
    page = build_html(chart["spec"], query.columns, chart["rows"], answer.question, query.sql)
    answer.chart_path = save_chart(page)


@traced("summary")
def write_answer(answer: Answer, request: Request) -> None:
    query = answer.query
    rows = answer.shown_rows if answer.shown_rows is not None else query.rows
    answer.text = summarize_result(answer.question, query.sql, query.columns, rows, request.model, request.on_text)
    answer.turn = make_turn(answer.question, query.columns, query.rows, answer.text)


def answer_question(question: str, model: str | None = None, history: list[dict] | None = None,
                    memory: str | None = None, sql_only: bool = False, trace: Trace | None = None,
                    part: int = 1, on_text: Callable[[str], None] | None = None) -> Answer:
    """`history` is the list of previous turns (see memory.make_turn); the answer carries the new `turn` to append.

    memory: "rewrite" | "rewrite_edit" | "rewrite_state" (turn the message into a standalone question first) or
    "history" (give the conversation directly to the SQL generator). sql_only stops after the SQL result.
    """
    request = Request(model, history or [], memory or load_config().pipeline.memory, on_text)
    answer = Answer(asked=question, question=question, part=part, trace=trace or Trace())
    start = time.time()
    rewrite_question(answer, request)
    run_sql(answer, request)
    if answer.query.ok and not sql_only:
        pick_format(answer, request)
        if answer.format == "chart":
            draw_chart(answer, request)
        write_answer(answer, request)
    answer.seconds = round(time.time() - start, 1)
    return answer


COMBINE_PROMPT = load_prompt("combine_parts")


def combine_answers(message: str, results: list[Answer], model: str | None = None, on_text=None) -> str:
    parts = "\n".join(f"Part {r.part} ({r.question}): {r.text}" for r in results if r.text)
    return chat([{"role": "user", "content": COMBINE_PROMPT.format(message=message, parts=parts)}],
                model=model, on_text=on_text, label="combine answers")


def answer_message(message: str, model: str | None = None, history: list[dict] | None = None,
                   memory: str | None = None, trace: Trace | None = None,
                   on_text: Callable[[str], None] | None = None) -> list[Answer]:
    """Answer a message that may hold several questions. Parts run in order, each one seeing the earlier
    answers; `history` is extended in place with every turn so later messages can refer to any of them.

    `on_text` streams the text the user will read: the answer of a single question, or the combined answer."""
    history = history if history is not None else []
    trace = trace or Trace()
    with trace.step("plan") as info:
        parts = plan_message(message, model)
        info["parts"] = len(parts)
    results = []
    for i, part in enumerate(parts, 1):
        result = answer_question(part, model, history, memory, trace=trace, part=i,
                                 on_text=on_text if len(parts) == 1 else None)
        result.part, result.parts = i, len(parts)
        results.append(result)
        if result.turn:
            history.append(result.turn)
    if len(results) > 1 and all(r.text for r in results):
        with trace.step("combine"):
            results[-1].combined_answer = combine_answers(message, results, model, on_text)
    return results
