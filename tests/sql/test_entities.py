import psycopg
import pytest

from flights.config import load_config
from flights.sql.entities import candidate_terms, find_entities


def test_candidate_terms_are_ngrams():
    terms = candidate_terms("flights to New York")
    assert "New York" in terms and "flights to New" in terms
    assert "to" not in terms  # too short to be a name


def test_three_letter_terms_need_uppercase():
    assert "JFK" in candidate_terms("delay at JFK") and "sea" not in candidate_terms("the sea")


@pytest.fixture(scope="module")
def db():
    try:
        psycopg.connect(load_config().database.readonly_dsn, connect_timeout=2).close()
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL not available")


def codes(question):
    return [e["code"] for e in find_entities(question)]


def test_city_name(db):
    assert codes("How many flights landed in Denver?") == ["DEN"]


def test_alias_inside_airport_name(db):
    assert codes("flights from O'Hare") == ["ORD"]


def test_typo(db):
    assert codes("vols à Phoenx") == ["PHX"]


def test_airline_partial_name(db):
    assert codes("JetBlue cancellations") == ["B6"]


def test_ambiguous_city_returns_all_candidates(db):
    assert {"JFK", "LGA"} <= set(codes("flights from New York"))


def test_airline_ranks_first_for_southwest(db):
    assert codes("cancellation rate of Southwest")[0] == "WN"


def test_category_words_are_not_entities(db):
    assert codes("How many airlines are in the data?") == []


from flights.sql.entities import format_entities, parse_mentions


def test_parse_mentions_handles_fenced_and_garbage_replies():
    assert parse_mentions('```json\n["Denver", "JetBlue"]\n```') == ["Denver", "JetBlue"]
    assert parse_mentions("no names here") == []
    assert parse_mentions("[not json]") == []
    assert parse_mentions("[1, 2]") == []


def test_format_entities_empty_and_nonempty():
    assert format_entities([]) == ""
    hint = format_entities([{"mention": "Denver", "kind": "airport", "code": "DEN",
                             "label": "Denver International Airport"}])
    assert "iata_code = 'DEN'" in hint


def test_city_covers_airports_filed_under_a_longer_city_name(db):
    assert {"DAL", "DFW"} <= set(codes("flights from Dallas"))


def test_name_only_match_is_still_excluded_when_the_city_matches_exactly(db):
    assert codes("flights from Seattle") == ["SEA"]  # Paine Field is in Everett: only its name says Seattle


def test_exact_match_survives_a_generic_phrase():
    # "Denver International Airport" is close to ~200 airports ("International Airport"), but DEN matches exactly.
    rows = [("Denver International Airport", "airport", f"X{i:02d}", "Some International Airport", 0.76, 0.5, False)
            for i in range(30)]
    rows.append(("Denver International Airport", "airport", "DEN", "Denver International Airport", 1.0, 1.0, False))
    from flights.sql.entities import select_for_term
    assert [c["code"] for c in select_for_term(rows)] == ["DEN"]
