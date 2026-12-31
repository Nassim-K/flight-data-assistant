from flights.web.titles import MAX_TITLE_CHARS, clean_title


def test_quotes_final_period_and_extra_lines_are_removed():
    assert clean_title('"Delta delays by airport."\nBecause ...') == "Delta delays by airport"
    assert clean_title("**Retards Delta**") == "Retards Delta"


def test_unusable_replies_give_none():
    assert clean_title("") is None and clean_title('""') is None


def test_title_is_capped():
    assert len(clean_title("x" * 200)) == MAX_TITLE_CHARS
