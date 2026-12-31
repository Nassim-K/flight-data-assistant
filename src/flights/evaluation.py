"""Execution-accuracy comparison between a generated result and a reference result.

Rules:
  - column names are ignored; column order is ignored
  - the generated result may contain extra columns, but must contain every reference column
  - numbers match within a 1% relative tolerance
  - text matches ignoring case and surrounding whitespace
  - row order matters only when `ordered` is True
"""
import math
from datetime import date, datetime
from decimal import Decimal


def normalize(value):
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, (date, datetime)):
        return str(value)
    if isinstance(value, str):
        return value.strip().lower()
    return value


def values_equal(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=0.01, abs_tol=0.01)
    return a == b


def sort_key(row: tuple):
    # (type name, value) keeps mixed types sortable; None sorts first.
    return [(type(v).__name__, v if v is not None else 0) for v in row]


def rows_equal(gold: list[tuple], pred: list[tuple], ordered: bool) -> bool:
    if len(gold) != len(pred):
        return False
    if not ordered:
        gold, pred = sorted(gold, key=sort_key), sorted(pred, key=sort_key)
    return all(len(g) == len(p) and all(values_equal(x, y) for x, y in zip(g, p))
               for g, p in zip(gold, pred))


def map_columns(gold: list[tuple], pred: list[tuple]) -> list[int] | None:
    """For each reference column, the index of a generated column holding the same values (None if one is missing).

    Matching is done on sorted values per column; row alignment is checked afterwards."""
    def sorted_column(rows, i):
        return sorted((r[i] for r in rows), key=lambda v: sort_key((v,)))

    used, mapping = set(), []
    for gi in range(len(gold[0])):
        gold_col = sorted_column(gold, gi)
        match = next((pi for pi in range(len(pred[0])) if pi not in used
                      and all(values_equal(a, b) for a, b in zip(gold_col, sorted_column(pred, pi)))), None)
        if match is None:
            return None
        used.add(match)
        mapping.append(match)
    return mapping


def results_match(gold_rows: list[tuple], pred_rows: list[tuple], ordered: bool) -> bool:
    gold = [tuple(normalize(v) for v in row) for row in gold_rows]
    pred = [tuple(normalize(v) for v in row) for row in pred_rows]
    if not gold or not pred:
        return gold == pred
    if len(gold) != len(pred):
        return False
    mapping = map_columns(gold, pred)
    if mapping is None:
        return False
    return rows_equal(gold, [tuple(row[i] for i in mapping) for row in pred], ordered)


def chart_parts(spec: dict) -> tuple[set[str], dict[str, str]]:
    """Mark types used, and the field on each channel (taken from the first view for layered specs)."""
    marks = set()
    for node in _walk_dicts(spec):
        mark = node.get("mark")
        if isinstance(mark, str):
            marks.add(mark)
        elif isinstance(mark, dict) and "type" in mark:
            marks.add(mark["type"])
    view = spec if "encoding" in spec else (spec.get("layer") or [{}])[0]
    channels = {ch: d["field"] for ch, d in view.get("encoding", {}).items()
                if isinstance(d, dict) and isinstance(d.get("field"), str)}
    return marks, channels


def _walk_dicts(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk_dicts(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_dicts(v)


def chart_matches(spec: dict, accept: list[dict]) -> tuple[bool, str]:
    """True if the spec satisfies ANY accepted variant: a mark among `marks` and every expected channel field.

    A variant may set "swap_xy": true (a horizontal bar chart is as good as a vertical one).
    """
    marks, channels = chart_parts(spec)
    reasons = []
    for variant in accept:
        if not marks & set(variant["marks"]):
            reasons.append(f"mark {sorted(marks)} not in {variant['marks']}")
            continue
        expected = variant["channels"]
        candidates = [channels]
        if variant.get("swap_xy"):
            candidates.append({{"x": "y", "y": "x"}.get(k, k): v for k, v in channels.items()})
        if any(all(c.get(ch) == f for ch, f in expected.items()) for c in candidates):
            return True, "ok"
        reasons.append(f"channels {channels} do not match {expected}")
    return False, "; ".join(reasons)
