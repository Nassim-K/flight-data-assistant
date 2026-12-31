import psycopg
import pytest

from flights.config import load_config
from flights.guardrails.grounding import exact_entities, unsupported_entities


@pytest.fixture(autouse=True)
def db():
    try:
        psycopg.connect(load_config().database.readonly_dsn).close()
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL is not running")


def test_names_in_the_source_are_supported():
    assert not unsupported_entities("Combien de vols Spirit ont décollé de Denver ?", "et combien de vols Spirit y ont décollé", "Denver")


def test_invented_names_are_flagged():
    flagged = unsupported_entities("What is the average delay of Frontier and Spirit?", "et a chicago?")
    assert {code for _, code in flagged} >= {"NK", "F9"}


def test_generic_text_names_nothing():
    assert exact_entities("How many flights were cancelled?") == set()
