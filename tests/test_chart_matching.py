from flights.evaluation import chart_matches

LINE = {"mark": {"type": "line", "point": True},
        "encoding": {"x": {"field": "d", "type": "temporal"}, "y": {"field": "n", "type": "quantitative"},
                     "color": {"field": "a", "type": "nominal"}}}


def test_matching_variant():
    assert chart_matches(LINE, [{"marks": ["line", "area"], "channels": {"x": "d", "y": "n", "color": "a"}}])[0]


def test_wrong_mark_or_field_fails_with_reason():
    ok, reason = chart_matches(LINE, [{"marks": ["bar"], "channels": {"x": "d", "y": "n"}}])
    assert not ok and "mark" in reason
    ok, reason = chart_matches(LINE, [{"marks": ["line"], "channels": {"x": "n", "y": "d"}}])
    assert not ok and "channels" in reason


def test_swap_xy_allows_horizontal_bars():
    bar = {"mark": "bar", "encoding": {"x": {"field": "n", "type": "quantitative"}, "y": {"field": "a", "type": "nominal"}}}
    variant = {"marks": ["bar"], "channels": {"x": "a", "y": "n"}}
    assert not chart_matches(bar, [variant])[0]
    assert chart_matches(bar, [{**variant, "swap_xy": True}])[0]


def test_any_accepted_variant_counts():
    pie = {"mark": "arc", "encoding": {"theta": {"field": "n", "type": "quantitative"}, "color": {"field": "a", "type": "nominal"}}}
    accept = [{"marks": ["bar"], "channels": {"x": "a", "y": "n"}}, {"marks": ["arc"], "channels": {"theta": "n", "color": "a"}}]
    assert chart_matches(pie, accept)[0]


def test_layered_spec_uses_first_layer():
    layered = {"layer": [LINE, {"mark": "point", "encoding": LINE["encoding"]}]}
    assert chart_matches(layered, [{"marks": ["line"], "channels": {"x": "d", "y": "n"}}])[0]
