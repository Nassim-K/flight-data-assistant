from flights.sql.prompt import extract_sql


def test_fenced_sql():
    assert extract_sql("```sql\nSELECT 1;\n```") == "SELECT 1;"


def test_fence_with_prose_around():
    assert extract_sql("Here you go:\n```sql\nSELECT 1;\n```\nHope it helps") == "SELECT 1;"


def test_plain_sql():
    assert extract_sql("  SELECT 1;  ") == "SELECT 1;"


from flights.answer import has_no_data


def test_no_data_detection():
    assert has_no_data([]) and has_no_data([(None,)]) and has_no_data([(None, None)])
    assert not has_no_data([(0,)])  # a zero count is a real answer
    assert not has_no_data([("Delta", None)])


def test_error_text_strips_terminal_escape_codes():
    from flights.sql.execute import error_text
    assert error_text(ValueError("bad token \x1b[4mor\x1b[0m here")) == "bad token or here"
