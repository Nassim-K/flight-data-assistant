from flights.display import format_table


def test_aligned_table_with_header_and_none():
    out = format_table(["name", "n"], [("Delta", 5), ("United", None)]).splitlines()
    assert out[0].startswith("name") and set(out[1]) <= {"-", " "} and "Delta" in out[2]


def test_rows_beyond_the_limit_are_summarised():
    out = format_table(["n"], [(i,) for i in range(60)], max_rows=50)
    assert out.endswith("... and 10 more rows") and "49" in out and "\n50" not in out
