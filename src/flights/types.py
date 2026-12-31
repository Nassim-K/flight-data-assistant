"""Typed results passed between pipeline stages (instead of loose dicts with implicit keys)."""
from dataclasses import dataclass, field
from pathlib import Path

from flights.tracing import Trace


@dataclass
class QueryResult:
    """Outcome of text-to-SQL: the last SQL tried and either its rows or the error that stopped us."""
    sql: str
    attempts: int
    entities: list[str] = field(default_factory=list)  # "mention -> code" labels shown to the model
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    truncated: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class Answer:
    """What the user gets for one question. If `query.ok` is False nothing after the SQL stage is filled in."""
    asked: str                      # the user's words
    question: str                   # standalone version after the memory rewrite
    query: QueryResult | None = None  # filled by the SQL stage
    format: str | None = None       # text | table | chart
    decided_by: str | None = None   # rule | model | user request
    requested_chart: str | None = None  # kind of graph the user asked for (pie, line...), if any
    chart_path: Path | None = None
    chart_error: str | None = None
    chart_spec: dict | None = None  # complete Vega-Lite spec with its data (for the web page)
    text: str | None = None         # written answer
    turn: dict | None = None        # to append to the conversation history
    seconds: float = 0.0
    part: int = 1                   # position when a message was split into several questions
    parts: int = 1
    combined_answer: str | None = None  # set on the last part of a multi-part message
    trace: Trace = field(default_factory=Trace)  # shared by all parts of one message
    shown_rows: list[tuple] | None = None  # rows the chart shows (e.g. top slices + Other); the text describes these
