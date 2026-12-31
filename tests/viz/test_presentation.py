from flights.viz.presentation import parse_format, rule_based_format


def test_single_value_or_entity_is_text_without_the_model():
    assert rule_based_format(["n"], [(5,)]) == "text"
    assert rule_based_format(["airline", "n"], [("Delta", 5)]) == "text"
    assert rule_based_format(["n"], []) == "text"


def test_larger_results_are_left_to_the_model():
    assert rule_based_format(["a", "n"], [("x", 1), ("y", 2), ("z", 3)]) is None
    assert rule_based_format(["a", "b", "c"], [("x", 1, 2)]) == "table"  # one row, several measures


def test_parse_format():
    assert parse_format("chart") == "chart"
    assert parse_format("I would use a Table here.") == "table"
    assert parse_format("text") == "text"
    assert parse_format("no idea") == "table"  # safe fallback


def test_two_rows_are_a_table_not_a_chart():
    assert rule_based_format(["part", "n"], [("Morning", 10), ("Afternoon", 20)]) == "table"
    assert rule_based_format(["part", "n"], [("A", 1), ("B", 2), ("C", 3)]) is None


def test_requested_kind_needs_a_word_that_is_really_in_the_question():
    from flights.viz.presentation import parse_requested
    q = "camembert de la part de marché des compagnies"
    assert parse_requested("camembert | pie", q) == "pie"
    assert parse_requested('"Camembert" | Pie.', q) == "pie"
    assert parse_requested("graphique | any", "fais un graphique des retards") == "any"
    assert parse_requested("camembert", q) == "any"  # a quoted word without a kind still shows an explicit request
    assert parse_requested("none", q) is None and parse_requested("", q) is None
    assert parse_requested("evolution | line", "How did cancellations evolve?") is None  # guessed word, not in the question
    assert parse_requested("a | pie", q) is None  # too short to be evidence


def test_a_requested_graph_decides_the_format_without_asking_for_a_format(monkeypatch):
    from flights.viz import presentation
    calls = []

    def fake_chat(messages, model=None, label=""):
        calls.append(label)
        return "camembert | pie"

    monkeypatch.setattr(presentation, "chat", fake_chat)
    rows = [("a", 1), ("b", 2), ("c", 3)]
    decision = presentation.choose_format("camembert des compagnies", ["name", "n"], rows)
    assert decision == {"format": "chart", "decided_by": "user request", "requested": "pie"}
    assert calls == ["check requested chart"]  # the format question was never needed


def test_rules_still_come_first_even_when_a_graph_is_requested(monkeypatch):
    from flights.viz import presentation
    monkeypatch.setattr(presentation, "chat", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no model call expected")))
    assert presentation.choose_format("camembert", ["name", "n"], [("a", 1), ("b", 2)])["format"] == "table"
    assert presentation.choose_format("camembert", ["n"], [(1,)])["format"] == "text"
