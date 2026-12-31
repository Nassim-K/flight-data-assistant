"""Validate and render Vega-Lite chart specs written by the model.

The model only writes the encoding (which column on which axis, which mark). The data comes
from the SQL result and is injected here, so a chart never holds a value the database did not return.
"""
import copy
import json
from datetime import datetime
from decimal import Decimal
from functools import lru_cache
from html import escape
from pathlib import Path

from jsonschema import Draft7Validator
from jsonschema.exceptions import best_match

from flights.config import ROOT

SCHEMA_PATH = Path(__file__).parent / "schemas" / "vega-lite-v5.21.0.json"
SCHEMA_URL = "https://vega.github.io/schema/vega-lite/v5.21.0.json"

# Anything that loads external resources or evaluates expressions is refused.
FORBIDDEN_KEYS = {"url", "params", "param", "selection", "expr", "signal", "test"}
# Pre-aggregated SQL results only need simple transforms; calculate/filter/lookup take expressions or other data.
ALLOWED_TRANSFORMS = {"aggregate", "bin", "fold", "window", "stack", "pivot", "timeUnit", "impute", "joinaggregate"}
ALL_TRANSFORMS = ALLOWED_TRANSFORMS | {"calculate", "filter", "lookup", "flatten", "sample", "density",
                                       "extent", "loess", "quantile", "regression"}


class ChartSpecError(ValueError):
    """The spec is invalid or unsafe. The message is written to be fed back to the model."""


@lru_cache(maxsize=1)
def _validator() -> Draft7Validator:
    return Draft7Validator(json.loads(SCHEMA_PATH.read_text()))


def _walk(node):
    """Yield every dict in a nested JSON structure."""
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _strip_data(node):
    for d in _walk(node):
        d.pop("data", None)
        d.pop("datasets", None)


def _root_cause(error):
    """For 'not valid under any of the given schemas', the deepest sub-error is usually the real problem."""
    informative = {"enum": 0, "additionalProperties": 0, "required": 1}  # "is not one of [...]" beats "wrong type"
    while error.context:
        error = max(error.context, key=lambda e: (len(e.absolute_path), -informative.get(e.validator, 3)))
    return error


def _reject_forbidden_keys(spec: dict) -> None:
    for d in _walk(spec):
        bad = FORBIDDEN_KEYS & d.keys()
        if bad:
            raise ChartSpecError(f"Not allowed in a chart spec: {sorted(bad)} (no URLs, expressions or interactions).")


def _derived_fields(spec: dict) -> set[str]:
    """Names created by the spec's own transforms (`as`); only allowed transforms may appear."""
    derived = set()
    for d in _walk(spec):
        for t in d.get("transform", []) if isinstance(d.get("transform"), list) else []:
            kinds = ALL_TRANSFORMS & set(t)
            if not kinds <= ALLOWED_TRANSFORMS:
                raise ChartSpecError(f"Transform not allowed: {sorted(kinds - ALLOWED_TRANSFORMS)}. "
                                     f"Allowed: {sorted(ALLOWED_TRANSFORMS)}.")
        for t in _walk(d.get("transform", [])):
            alias = t.get("as")
            derived.update([alias] if isinstance(alias, str) else alias if isinstance(alias, list) else [])
    return derived


def _check_against_schema(spec: dict) -> None:
    # The schema requires a top-level `data`; the real rows are injected later, so check with an empty stand-in.
    error = best_match(_validator().iter_errors({**spec, "data": {"values": []}}))
    if error:
        error = _root_cause(error)
        where = "/".join(str(p) for p in error.absolute_path) or "(top level)"
        raise ChartSpecError(f"Invalid Vega-Lite spec at {where}: {error.message[:200]}")


def _check_fields_exist(spec: dict, columns: list[str], derived: set[str]) -> None:
    used = {d["field"] for d in _walk(spec) if isinstance(d.get("field"), str)}
    unknown = sorted(used - (set(columns) | derived))
    if unknown:
        raise ChartSpecError(f"Unknown field(s) {unknown}. The result has these columns: {columns}.")


def validate_spec(spec: dict, columns: list[str]) -> dict:
    """Return a cleaned copy of the spec (model-provided data removed), or raise ChartSpecError."""
    if not isinstance(spec, dict):
        raise ChartSpecError("The chart spec must be a JSON object.")
    spec = copy.deepcopy(spec)
    _strip_data(spec)
    _reject_forbidden_keys(spec)
    derived = _derived_fields(spec)
    _check_against_schema(spec)
    _check_fields_exist(spec, columns, derived)
    return spec


def _json_default(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime) or hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def to_values(columns: list[str], rows: list[tuple]) -> list[dict]:
    """Rows as the list of records Vega-Lite expects; dates become ISO strings."""
    return json.loads(json.dumps([dict(zip(columns, row)) for row in rows], default=_json_default))


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<script src="https://cdn.jsdelivr.net/npm/vega@5.30.0/build/vega.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-lite@5.21.0/build/vega-lite.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-embed@6.26.0/build/vega-embed.min.js"></script>
<style>body{{font-family:system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem}}
pre{{background:#f5f5f5;padding:.75rem;overflow:auto}}</style></head>
<body><h2>{title}</h2><div id="chart"></div>
<details><summary>SQL</summary><pre>{sql}</pre></details>
<script>vegaEmbed("#chart", {spec}, {{actions: {{export: true, source: false, compiled: false, editor: false}}}});</script>
</body></html>
"""


def complete_spec(spec: dict, columns: list[str], rows: list[tuple]) -> dict:
    """Validate the model's spec and inject the query result as its data: a spec any Vega-Lite renderer can draw."""
    spec = validate_spec(spec, columns)
    spec["$schema"] = SCHEMA_URL
    spec["data"] = {"values": to_values(columns, rows)}
    return spec


def build_html(spec: dict, columns: list[str], rows: list[tuple], title: str, sql: str) -> str:
    """Validate the spec, inject the query result as its data, and return a standalone HTML page."""
    spec = complete_spec(spec, columns, rows)
    # "<" is escaped so a value like "</script>" cannot break out of the inline script.
    spec_json = json.dumps(spec).replace("<", "\\u003c")
    return PAGE.format(title=escape(title), sql=escape(sql), spec=spec_json)


def save_chart(html_page: str, directory: Path = ROOT / "charts") -> Path:
    directory.mkdir(exist_ok=True)
    path = directory / f"chart_{datetime.now():%Y%m%d_%H%M%S}.html"
    path.write_text(html_page)
    return path
