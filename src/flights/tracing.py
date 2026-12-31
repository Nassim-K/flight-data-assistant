"""One structured trace per user message, and the append-only JSONL journal (logs/interactions.jsonl).

The journal is additive: lines written before traces existed stay valid, new `interaction` lines carry a `trace_id`
and a `trace` line holds the timed steps of the message.
"""
import functools
import json
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from flights.config import ROOT

LOG_PATH = ROOT / "logs" / "interactions.jsonl"


class Cancelled(Exception):
    """The user stopped the answer. Raised at the next checkpoint (start of a span, next piece of a model reply)."""


@dataclass
class Span:
    """One node of the trace tree: a pipeline stage, a model call, a SQL attempt... with what went in and came out."""
    id: int
    name: str
    kind: str                      # stage | llm | sql | db | check | tool
    start: float                   # seconds since the trace began
    seconds: float = 0.0
    input: Any = None
    output: Any = None
    meta: dict = field(default_factory=dict)
    error: str | None = None
    children: list["Span"] = field(default_factory=list)

    def tokens(self) -> dict | None:
        """Prompt and completion tokens of this span and everything below it (None when no model call reported any)."""
        found = [self.meta["tokens"]] if "tokens" in self.meta else []
        found += [t for c in self.children if (t := c.tokens())]
        if not found:
            return None
        return {"prompt": sum(t["prompt"] for t in found), "completion": sum(t["completion"] for t in found)}

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "kind": self.kind, "start": round(self.start, 3),
                "seconds": round(self.seconds, 3), "input": self.input, "output": self.output, "meta": self.meta,
                "error": self.error, "children": [c.to_dict() for c in self.children]}


# The trace of the message being answered, visible to any code running inside one of its spans (e.g. `chat()`).
_active: ContextVar["Trace | None"] = ContextVar("active_trace", default=None)


@dataclass
class Trace:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    steps: list[dict] = field(default_factory=list)  # flat list of stages (journal, "thinking" block)
    spans: list[Span] = field(default_factory=list)  # the tree: stages contain model calls, SQL attempts...
    listener: Callable[[dict], None] | None = field(default=None, repr=False)  # told when a step starts and ends
    started: float = field(default_factory=time.time, repr=False)
    _stack: list[Span] = field(default_factory=list, repr=False)
    _count: int = field(default=0, repr=False)
    _cancelled: threading.Event = field(default_factory=threading.Event, repr=False)

    def cancel(self) -> None:
        self._cancelled.set()

    def check_cancelled(self) -> None:
        if self._cancelled.is_set():
            raise Cancelled()

    @contextmanager
    def span(self, name: str, kind: str = "stage", **meta):
        """Open a child of the current span for the duration of the block. An exception is recorded, then re-raised."""
        self.check_cancelled()
        self._count += 1
        node = Span(self._count, name, kind, time.time() - self.started, meta=dict(meta))
        (self._stack[-1].children if self._stack else self.spans).append(node)
        self._stack.append(node)
        token = _active.set(self)
        try:
            yield node
        except BaseException as e:
            node.error = f"{type(e).__name__}: {e}"
            raise
        finally:
            node.seconds = time.time() - self.started - node.start
            self._stack.pop()
            _active.reset(token)
            if kind == "llm" and "tokens" in node.meta:
                self._report_tokens()

    @contextmanager
    def step(self, name: str, part: int = 1):
        """Time a pipeline stage; the block may fill `info` with what is worth knowing afterwards."""
        self.check_cancelled()  # a stage that never started leaves no trace
        info: dict = {}
        start = time.time()
        self._notify({"type": "step", "name": name, "part": part, "status": "start"})
        node = None
        try:
            with self.span(name, "stage", part=part) as node:
                yield info
                node.output = info
        finally:
            tokens = node.tokens() if node else None
            self.steps.append({"step": name, "part": part, "seconds": round(time.time() - start, 2), **info,
                               **({"tokens": tokens} if tokens else {})})
            self._notify({"type": "step", "name": name, "part": part, "status": "end", "info": info, "tokens": tokens})

    def _report_tokens(self) -> None:
        """A model call just finished: tell the listener the running total of the stage it belongs to."""
        stage = next((s for s in reversed(self._stack) if s.kind == "stage"), None)
        if stage:
            self._notify({"type": "tokens", "name": stage.name, "part": stage.meta.get("part", 1), "tokens": stage.tokens()})

    def live(self, prompt: int, completion: int) -> None:
        """Running token count of the model call in progress (prompt is an estimate until the call ends)."""
        stage = next((s for s in reversed(self._stack) if s.kind == "stage"), None)
        if stage:
            self._notify({"type": "live", "name": stage.name, "part": stage.meta.get("part", 1), "prompt": prompt, "completion": completion})

    def to_dict(self) -> dict:
        return {"id": self.id, "seconds": round(time.time() - self.started, 3), "spans": [s.to_dict() for s in self.spans]}

    def _notify(self, event: dict) -> None:
        if self.listener:
            self.listener(event)


@contextmanager
def span(name: str, kind: str = "tool", **meta):
    """A span in the active trace, or a throwaway one when nothing is being traced (scripts, evals)."""
    trace = _active.get()
    if trace is None:
        yield Span(0, name, kind, 0.0, meta=dict(meta))
    else:
        with trace.span(name, kind, **meta) as node:
            yield node


def check_cancelled() -> None:
    """Raise Cancelled if the user stopped the message being answered (no-op outside a trace)."""
    trace = _active.get()
    if trace:
        trace.check_cancelled()


def report_live(prompt: int, completion: int) -> None:
    """Tell the listener how many tokens the current model call has used so far (no-op outside a trace)."""
    trace = _active.get()
    if trace:
        trace.live(prompt, completion)


def annotate(**facts) -> None:
    """Attach facts to the span currently open (no-op outside a trace)."""
    trace = _active.get()
    if trace and trace._stack:
        trace._stack[-1].meta.update(facts)


def traced(name: str, describe=None):
    """Time a pipeline stage `fn(answer, ...)` in `answer.trace`; `describe(answer)` adds facts about its outcome."""
    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(answer, *args, **kwargs):
            with answer.trace.step(name, answer.part) as info:
                answer.trace._stack[-1].input = {"question": answer.question}
                result = fn(answer, *args, **kwargs)
                if describe:
                    info.update(describe(answer))
                return result
        return wrapper
    return decorate


def log_event(event: dict) -> None:
    LOG_PATH.parent.mkdir(exist_ok=True)
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), **event},
                           default=str, ensure_ascii=False) + "\n")


def log_trace(trace: Trace, message: str) -> None:
    log_event({"type": "trace", "trace_id": trace.id, "message": message, "steps": trace.steps})


def log_answer(message: str, answer, had_history: bool) -> None:
    """One `interaction` line per answered question (the terminal and the web server write the same format)."""
    q = answer.query
    log_event({"type": "interaction", "question": message, "part": answer.part, "parts": answer.parts,
               "understood_as": answer.question, "had_history": had_history,
               "sql": q.sql, "entities": q.entities, "attempts": q.attempts, "format": answer.format,
               "decided_by": answer.decided_by, "trace_id": answer.trace.id, "chart_error": answer.chart_error,
               "error": q.error, "seconds": answer.seconds, "chart_path": answer.chart_path, "n_rows": len(q.rows)})
