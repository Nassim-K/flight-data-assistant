from decimal import Decimal

from flights.evaluation import results_match


def test_ignores_column_names_by_position_of_values():
    assert results_match([("Delta", 10)], [("Delta", 10)], ordered=False)


def test_extra_columns_allowed():
    assert results_match([("Delta",)], [("Delta", 10)], ordered=False)


def test_extra_columns_in_any_order():
    assert results_match([("Delta", 10)], [(10, "x", "Delta")], ordered=False)


def test_missing_column_fails():
    assert not results_match([("Delta", 10)], [("Delta",)], ordered=False)


def test_number_tolerance_and_decimal():
    assert results_match([(Decimal("9.00"),)], [(9,)], ordered=False)
    assert results_match([(1357.0,)], [(1356.9,)], ordered=False)
    assert not results_match([(100,)], [(120,)], ordered=False)


def test_text_ignores_case_and_padding():
    assert results_match([("Saturday",)], [("saturday  ",)], ordered=False)


def test_row_order_only_matters_when_ordered():
    a, b = [("x", 1), ("y", 2)], [("y", 2), ("x", 1)]
    assert results_match(a, b, ordered=False)
    assert not results_match(a, b, ordered=True)


def test_row_count_must_match():
    assert not results_match([(1,), (2,)], [(1,)], ordered=False)


def test_pairs_stay_aligned():
    assert not results_match([("a", 1), ("b", 2)], [("a", 2), ("b", 1)], ordered=False)
