from datetime import date
from decimal import Decimal

import pytest

from flights.viz.chartgen import column_kind, describe_result, extract_json
from flights.viz.charts import ChartSpecError


def test_column_kinds():
    assert column_kind([date(2025, 1, 1)]) == "temporal"
    assert column_kind([None, Decimal("1.5")]) == "quantitative"
    assert column_kind([3]) == "quantitative"
    assert column_kind(["Delta"]) == "nominal"
    assert column_kind([True]) == "nominal"


def test_describe_result_lists_typed_columns_and_sample():
    text = describe_result("q?", ["d", "n"], [(date(2025, 1, 1), 5)])
    assert "d (temporal), n (quantitative)" in text and "Rows: 1" in text


def test_extract_json_from_fence_prose_or_garbage():
    assert extract_json('Here:\n```json\n{"mark": "bar"}\n```') == {"mark": "bar"}
    assert extract_json('{"mark": "bar"}') == {"mark": "bar"}
    with pytest.raises(ChartSpecError):
        extract_json("no json here")


from flights.viz.chartgen import check_readability


def test_too_many_colours_is_rejected_with_actionable_message():
    spec = {"mark": "point", "encoding": {"color": {"field": "route", "type": "nominal"}}}
    rows = [(f"r{i}", i) for i in range(50)]
    with pytest.raises(ChartSpecError, match="50 distinct values.*tooltip"):
        check_readability(spec, ["route", "n"], rows)
    check_readability(spec, ["route", "n"], rows[:5])  # few series: fine


def test_continuous_colour_scale_is_not_limited():
    spec = {"mark": "rect", "encoding": {"color": {"field": "delay", "type": "quantitative"}}}
    check_readability(spec, ["delay"], [(i / 10,) for i in range(200)])


def test_pie_without_colour_is_rejected():
    import pytest
    from flights.viz.charts import ChartSpecError
    from flights.viz.chartgen import check_readability
    cols, rows = ["name", "n"], [("A", 1), ("B", 2)]
    bad = {"mark": "arc", "encoding": {"theta": {"field": "n", "type": "quantitative"}}}
    good = {"mark": "arc", "encoding": {"theta": {"field": "n", "type": "quantitative"},
                                        "color": {"field": "name", "type": "nominal"}}}
    with pytest.raises(ChartSpecError):
        check_readability(bad, cols, rows)
    check_readability(good, cols, rows)


def test_wide_palette_only_beyond_ten_categories():
    from flights.viz.chartgen import with_wide_palette
    cols = ["name", "n"]
    spec = lambda: {"mark": "bar", "encoding": {"color": {"field": "name", "type": "nominal"}}}
    few = with_wide_palette(spec(), cols, [(str(i), 1) for i in range(5)])
    many = with_wide_palette(spec(), cols, [(str(i), 1) for i in range(14)])
    assert "scale" not in few["encoding"]["color"]
    assert many["encoding"]["color"]["scale"] == {"scheme": "category20"}


def test_ordered_axis_requires_a_line():
    import pytest
    from flights.viz.charts import ChartSpecError
    from flights.viz.chartgen import check_ordered_axis
    check_ordered_axis({"mark": {"type": "line"}}, "day_name")
    with pytest.raises(ChartSpecError):
        check_ordered_axis({"mark": "bar"}, "day_name")


def test_pie_with_too_many_slices_is_collapsed_into_other():
    from flights.viz.chartgen import KEEP_SLICES, collapse_small_slices
    cols = ["name", "n"]
    rows = [(f"A{i}", i) for i in range(1, 41)]
    spec = {"mark": "arc", "encoding": {"theta": {"field": "n"}, "color": {"field": "name"}}}
    out, collapsed = collapse_small_slices(spec, cols, rows)
    assert collapsed and len(out) == KEEP_SLICES + 1
    assert out[-1] == ("Other", sum(range(1, 31)))  # the 30 smallest
    assert collapse_small_slices(spec, cols, rows[:5]) == (rows[:5], False)


def test_requested_kind_is_told_to_the_model_and_skips_the_ordered_axis_check(monkeypatch):
    from flights.viz import chartgen
    seen = {}
    monkeypatch.setattr(chartgen, "ordered_axis", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ordered axis must be skipped")))

    def fake_chat(messages, model=None, label=""):
        seen["prompt"] = messages[-1]["content"]
        return '```json\n{"mark": "arc", "encoding": {"theta": {"field": "n", "type": "quantitative"}, "color": {"field": "day", "type": "nominal"}}}\n```'

    monkeypatch.setattr(chartgen, "chat", fake_chat)
    result = chartgen.generate_chart_spec("camembert", ["day", "n"], [("Mon", 1), ("Tue", 2), ("Wed", 3)], requested="pie")
    assert "The user asked for a pie chart" in seen["prompt"]
    assert result["spec"]["mark"] == "arc"


def test_a_chart_without_a_named_kind_keeps_the_ordered_axis_rule(monkeypatch):
    from flights.viz import chartgen
    asked = []
    monkeypatch.setattr(chartgen, "ordered_axis", lambda *a, **k: asked.append(True))  # no ordered column found
    monkeypatch.setattr(chartgen, "chat", lambda *a, **k: '{"mark": "bar", "encoding": {"x": {"field": "day", "type": "nominal"}, "y": {"field": "n", "type": "quantitative"}}}')
    chartgen.generate_chart_spec("fais un graphique", ["day", "n"], [("Mon", 1), ("Tue", 2), ("Wed", 3)], requested="any")
    assert asked == [True]
