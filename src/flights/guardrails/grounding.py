"""Reject model-written questions that mention entities which are nowhere in their sources.

Small models sometimes answer a vague message with an example from their own prompt ("et a chicago?" became a
question about Frontier and Spirit). An airline or airport that is in neither the user's message nor the
conversation cannot be part of a faithful rewrite. The check uses the entity table, no model call.
"""
from flights.sql.entities import EXACT, find_entities


def _found(text: str) -> list[dict]:
    # n-gram mode: no model call; the usual selection already drops generic words ("International")
    return [e for e in find_entities(text, "ngram") if e["score"] >= EXACT]


def exact_entities(text: str) -> set[tuple[str, str]]:
    """(kind, code) of every airline/airport named in the text."""
    return {(e["kind"], e["code"]) for e in _found(text)}


def unsupported_entities(new_text: str, *sources: str) -> set[tuple[str, str]]:
    """Entities named in new_text that the sources support neither by entity nor by the words that matched.

    The second test absorbs n-gram noise: "Southwest effectues" may reach an airport that the full message does not.
    """
    source_text = " ".join(sources)
    lowered, known = source_text.lower(), exact_entities(source_text)
    return {(e["kind"], e["code"]) for e in _found(new_text)
            if (e["kind"], e["code"]) not in known and e["mention"].lower() not in lowered}
