from datetime import date
from decimal import Decimal

import pytest

from flights.viz.charts import ChartSpecError, build_html, validate_spec

COLS = ["flight_date", "airline", "cancelled_flights"]
BAR = {"mark": "bar", "encoding": {"x": {"field": "airline", "type": "nominal"},
                                    "y": {"field": "cancelled_flights", "type": "quantitative"}}}
LINE = {"mark": "line", "encoding": {"x": {"field": "flight_date", "type": "temporal"},
                                      "y": {"field": "cancelled_flights", "type": "quantitative"},
                                      "color": {"field": "airline", "type": "nominal"}}}


@pytest.mark.parametrize("spec", [
    BAR,
    LINE,
    {"layer": [LINE, {"mark": "point", "encoding": LINE["encoding"]}]},
    {"mark": "bar", "encoding": {"x": {"field": "airline", "type": "nominal", "sort": "-y"},
                                  "y": {"aggregate": "sum", "field": "cancelled_flights", "type": "quantitative"}}},
    {"mark": "bar", "encoding": {"x": {"field": "airline", "type": "nominal"}, "y": {"aggregate": "count"}}},
])
def test_valid_specs_pass(spec):
    assert validate_spec(spec, COLS)


def test_derived_fields_from_transforms_are_allowed():
    spec = {"mark": "bar", "transform": [{"aggregate": [{"op": "sum", "field": "cancelled_flights", "as": "total"}],
                                          "groupby": ["airline"]}],
            "encoding": {"x": {"field": "airline", "type": "nominal"}, "y": {"field": "total", "type": "quantitative"}}}
    assert validate_spec(spec, COLS)


def test_invalid_mark_is_rejected():
    with pytest.raises(ChartSpecError, match="Invalid Vega-Lite spec"):
        validate_spec({"mark": "sparkles", "encoding": BAR["encoding"]}, COLS)


def test_unknown_field_lists_available_columns():
    spec = {"mark": "bar", "encoding": {"x": {"field": "carrier", "type": "nominal"}}}
    with pytest.raises(ChartSpecError, match="carrier.*flight_date"):
        validate_spec(spec, COLS)


@pytest.mark.parametrize("spec", [
    {"mark": {"type": "image", "url": "https://evil.example/x.png"}, "encoding": {}},
    {"mark": "bar", "params": [{"name": "p", "value": 1}], "encoding": BAR["encoding"]},
    {"mark": "bar", "encoding": {"opacity": {"condition": {"test": "datum.x > 1", "value": 1}, "value": 0.2}}},
    {"mark": "bar", "transform": [{"calculate": "datum.a * 2", "as": "b"}], "encoding": BAR["encoding"]},
    {"mark": "bar", "transform": [{"filter": "datum.a > 1"}], "encoding": BAR["encoding"]},
])
def test_unsafe_specs_are_rejected(spec):
    with pytest.raises(ChartSpecError):
        validate_spec(spec, COLS)


def test_model_supplied_data_is_dropped():
    spec = {**BAR, "data": {"values": [{"airline": "FAKE", "cancelled_flights": 10**9}]}}
    assert "data" not in validate_spec(spec, COLS)


def test_build_html_injects_query_rows_and_escapes_script_breakouts():
    rows = [(date(2025, 1, 1), "</script><script>alert(1)</script>", Decimal("2.5"))]
    page = build_html(LINE, COLS, rows, title="<b>title</b>", sql="SELECT 1 -- </pre>")
    assert "2025-01-01" in page and "2.5" in page
    assert page.count("<script") == 4  # three libraries + one inline script, nothing injected
    assert "<b>title</b>" not in page
