"""Ask the model for a Vega-Lite spec that fits a question and a SQL result."""
import json
import re
from datetime import date, datetime
from decimal import Decimal

from flights.viz.charts import ChartSpecError, _walk, validate_spec
from flights.config import load_config
from flights.llm import chat
from flights.tracing import span
from flights.prompts import load_prompt

SAMPLE_ROWS = 3
MAX_SERIES = 20  # more distinct colours than this make a chart unreadable
MAX_SHOWN_VALUES = 8
DEFAULT_PALETTE_SIZE = 10  # Vega-Lite's default categorical palette repeats colours beyond this

SYSTEM_PROMPT = load_prompt("viz_chart_spec")

EXAMPLES = [
    ("Question: How did cancellations evolve per day for each airline?\n"
     "Columns: flight_date (temporal), airline (nominal), cancelled_flights (quantitative)",
     {"title": "Cancelled flights per day", "mark": {"type": "line", "point": True},
      "encoding": {"x": {"field": "flight_date", "type": "temporal", "title": "Date"},
                   "y": {"field": "cancelled_flights", "type": "quantitative", "title": "Cancelled flights"},
                   "color": {"field": "airline", "type": "nominal", "title": "Airline"}}}),
    ("Question: Compare the average arrival delay of the airlines\n"
     "Columns: airline (nominal), avg_delay (quantitative)",
     {"title": "Average arrival delay by airline", "mark": "bar",
      "encoding": {"x": {"field": "avg_delay", "type": "quantitative", "title": "Average delay (min)"},
                   "y": {"field": "airline", "type": "nominal", "sort": "-x", "title": "Airline"}}}),
]


def column_kind(values: list) -> str:
    """Vega-Lite type of a column, from its Python values (so the model does not have to guess)."""
    value = next((v for v in values if v is not None), None)
    if isinstance(value, (date, datetime)):
        return "temporal"
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return "quantitative"
    return "nominal"


def describe_result(question: str, columns: list[str], rows: list[tuple]) -> str:
    kinds = [f"{c} ({column_kind([r[i] for r in rows])})" for i, c in enumerate(columns)]
    sample = json.dumps([dict(zip(columns, r)) for r in rows[:SAMPLE_ROWS]], default=str)
    return f"Question: {question}\nColumns: {', '.join(kinds)}\nRows: {len(rows)} (first {SAMPLE_ROWS}: {sample})"


def extract_json(text: str) -> dict:
    match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    try:
        return json.loads((match.group(1) if match else text).strip())
    except json.JSONDecodeError as e:
        raise ChartSpecError(f"Reply is not valid JSON: {e}") from e


def check_readability(spec: dict, columns: list[str], rows: list[tuple]) -> None:
    """Reject a colour/shape encoding on a column with too many distinct values, and a pie without categories."""
    for node in _walk(spec):
        mark = node.get("mark")
        if (mark == "arc" or (isinstance(mark, dict) and mark.get("type") == "arc")) \
                and "color" not in (node.get("encoding") or {}):
            raise ChartSpecError('An arc (pie) chart needs a "color" encoding on the category column; '
                                 'without it every slice has the same colour.')
    for encoding in (d["encoding"] for d in _walk(spec) if isinstance(d.get("encoding"), dict)):
        for channel in ("color", "shape"):
            spec_channel = encoding.get(channel) or {}
            field = spec_channel.get("field")
            # A continuous scale (heatmap intensity) has no legend of series: only categorical colours count.
            if field in columns and spec_channel.get("type") not in ("quantitative", "temporal"):
                distinct = len({r[columns.index(field)] for r in rows})
                if distinct > MAX_SERIES:
                    raise ChartSpecError(
                        f"'{field}' has {distinct} distinct values, too many for {channel} (max {MAX_SERIES}). "
                        f"Remove {channel} or use a column with fewer values; show '{field}' in a tooltip instead.")


KEEP_SLICES = 10


def collapse_small_slices(spec: dict, columns: list[str], rows: list[tuple]) -> tuple[list[tuple], bool]:
    """A pie with hundreds of slices is unreadable: keep the biggest ones and sum the rest into 'Other'."""
    marks = {m.get("type") if isinstance(m, dict) else m for m in (d.get("mark") for d in _walk(spec))}
    encoding = spec.get("encoding") or {}
    theta, color = (encoding.get(ch, {}).get("field") for ch in ("theta", "color"))
    if "arc" not in marks or theta not in columns or color not in columns:
        return rows, False
    t, c = columns.index(theta), columns.index(color)
    if len({r[c] for r in rows}) <= MAX_SERIES:
        return rows, False
    ranked = sorted(rows, key=lambda r: r[t] or 0, reverse=True)
    other = [None] * len(columns)
    other[c], other[t] = "Other", sum(r[t] or 0 for r in ranked[KEEP_SLICES:])
    return ranked[:KEEP_SLICES] + [tuple(other)], True


def with_wide_palette(spec: dict, columns: list[str], rows: list[tuple]) -> dict:
    """Beyond 10 categories the default palette repeats colours: switch to a 20-colour scheme."""
    for encoding in (d["encoding"] for d in _walk(spec) if isinstance(d.get("encoding"), dict)):
        channel = encoding.get("color") or {}
        field = channel.get("field")
        if field in columns and channel.get("type") not in ("quantitative", "temporal") and "scale" not in channel:
            if len({r[columns.index(field)] for r in rows}) > DEFAULT_PALETTE_SIZE:
                channel["scale"] = {"scheme": "category20"}
    return spec


ORDER_PROMPT = load_prompt("viz_ordered_axis")


def ordered_axis(question: str, columns: list[str], rows: list[tuple], model: str | None = None) -> str | None:
    """A text column that is an ordered sequence. Dates and numbers are typed in code; only text needs a judgment."""
    kinds = [column_kind([r[i] for r in rows]) for i in range(len(columns))]
    text_columns = [c for c, k in zip(columns, kinds) if k == "nominal"]
    # One measure only: with two numeric columns (weekday x hour x delay) a heatmap can be the better chart.
    if not text_columns or kinds.count("quantitative") != 1:
        return None
    values = "\n".join(f"- {c}: " + ", ".join(sorted({str(r[columns.index(c)]) for r in rows})[:MAX_SHOWN_VALUES])
                       for c in text_columns)
    reply = chat([{"role": "system", "content": ORDER_PROMPT},
                  {"role": "user", "content": f"Text columns and some of their values:\n{values}"}],
                 model=model, label="check ordered axis")
    return next((c for c in text_columns if re.search(rf"\b{re.escape(c)}\b", reply)), None)


def check_ordered_axis(spec: dict, column: str) -> None:
    marks = set()
    for node in _walk(spec):
        mark = node.get("mark")
        marks.add(mark.get("type") if isinstance(mark, dict) else mark)
    if not marks & {"line", "area"}:
        raise ChartSpecError(f"'{column}' is an ordered sequence: show how the measure changes along it with a "
                             f"line mark (one line per series if there is a second categorical column), not {sorted(m for m in marks if m)}.")


def build_chart_messages(description: str, ordered: str | None, requested: str | None = None) -> list[dict]:
    """System prompt, worked examples, then the question with the result description."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for example_description, spec in EXAMPLES:
        messages += [{"role": "user", "content": example_description},
                     {"role": "assistant", "content": f"```json\n{json.dumps(spec, indent=1)}\n```"}]
    if requested and requested != "any":
        description += f"\nThe user asked for a {requested} chart: use that kind of chart."
    if ordered:
        description += f"\nThe column '{ordered}' is an ordered sequence: use it as the x axis of a line chart."
    return messages + [{"role": "user", "content": description}]


def check_reply(reply: str, columns: list[str], rows: list[tuple], ordered: str | None) -> dict:
    """Parse and check the model's spec; returns {"spec", "rows"} or raises ChartSpecError."""
    spec = validate_spec(extract_json(reply), columns)
    shown_rows, collapsed = collapse_small_slices(spec, columns, rows)
    check_readability(spec, columns, shown_rows)
    if collapsed:
        spec["title"] = f'{spec.get("title", "")} (top {KEEP_SLICES} and others)'.strip()
    if ordered:
        check_ordered_axis(spec, ordered)
    return {"spec": with_wide_palette(spec, columns, shown_rows), "rows": shown_rows}


def generate_chart_spec(question: str, columns: list[str], rows: list[tuple],
                        model: str | None = None, max_retries: int | None = None, requested: str | None = None) -> dict:
    """Returns {"spec", "rows", "attempts"} or {"error", "attempts"}; validation errors are fed back to the model.

    `requested` is the kind of chart the user asked for: it is passed on, and a NAMED kind wins over the ordered-axis rule."""
    if max_retries is None:
        max_retries = load_config().pipeline.max_retries
    named_kind = requested not in (None, "any")  # "a chart" without a kind does not override the ordered-axis rule
    ordered = None if named_kind else ordered_axis(question, columns, rows, model)
    messages = build_chart_messages(describe_result(question, columns, rows), ordered, requested)
    for attempt in range(1, max_retries + 2):
        with span(f"chart attempt {attempt}", "check") as node:
            reply = chat(messages, model=model, label="write chart spec")
            try:
                result = {**check_reply(reply, columns, rows, ordered), "attempts": attempt}
                node.output = {"accepted": True}
                return result
            except ChartSpecError as e:
                error = str(e)
                node.output = {"rejected": error}
                messages += [{"role": "assistant", "content": reply},
                             {"role": "user", "content": f"That spec was rejected: {error}\n"
                              "Return a corrected JSON spec in a ```json block."}]
    return {"error": error, "attempts": attempt}
