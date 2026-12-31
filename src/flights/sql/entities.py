"""Entity resolution: map names mentioned in a question to exact database values.

Example: "flights landed in Denver" -> airports.iata_code = 'DEN'.
Candidates come from the `entities` table (see db/entities.sql) via trigram similarity.
"""
import json
import re

import psycopg

from flights.config import load_config
from flights.llm import chat
from flights.prompts import load_prompt

MAX_NGRAM = 3
MIN_SCORE = 0.7      # minimum word_similarity for a candidate
MAX_MATCHES_PER_TERM = 6  # a term matching more values than this is a category word, not a name
MARGIN = 0.2         # keep candidates within this distance of the best score
EXACT = 0.95         # whole-alias similarity above which a match counts as exact
MAX_ENTITIES = 6

QUERY = """
SELECT t.term, e.kind, e.code, e.label,
       MAX(word_similarity(t.term, e.alias)) AS score,
       MAX(similarity(t.term, e.alias))      AS whole,
       BOOL_OR(e.alias_type = 'city' AND word_similarity(t.term, e.alias) >= 0.95) AS city_hit
FROM unnest(%(terms)s::text[]) AS t(term)
JOIN entities e ON (
       length(t.term) > 3 AND word_similarity(t.term, e.alias) >= %(min_score)s
    OR length(t.term) = 3 AND e.alias_type = 'code' AND upper(e.alias) = upper(t.term)
)
GROUP BY t.term, e.kind, e.code, e.label
"""


def candidate_terms(question: str) -> list[str]:
    """All runs of 1..3 consecutive words. Three-letter terms must be uppercase (airport codes)."""
    words = re.findall(r"[\w']+", question.replace("’", "'"))
    terms = {" ".join(words[i:i + n]) for n in range(1, MAX_NGRAM + 1)
             for i in range(len(words) - n + 1)}
    return sorted(t for t in terms if len(t) > 3 or (len(t) == 3 and t.isupper()))


EXTRACT_PROMPT = load_prompt("entities_extract")

EXTRACT_EXAMPLES = [
    ("How many flights landed in Denver?", ["Denver"]),
    ("Combien de vols JetBlue sont partis de New York ?", ["JetBlue", "New York"]),
    ("Quel jour a eu le plus d'annulations ?", []),
]


def parse_mentions(text: str) -> list[str]:
    """Pull a JSON list of strings out of a model reply; anything unparseable means no mentions."""
    match = re.search(r"\[.*?\]", text, re.DOTALL)
    try:
        mentions = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        return []
    return [m for m in mentions if isinstance(m, str) and m.strip()]


def extract_mentions(question: str, model: str | None = None) -> list[str]:
    messages = [{"role": "system", "content": EXTRACT_PROMPT}]
    for q, mentions in EXTRACT_EXAMPLES:
        messages += [{"role": "user", "content": q}, {"role": "assistant", "content": json.dumps(mentions)}]
    messages.append({"role": "user", "content": question})
    return parse_mentions(chat(messages, model=model, label="extract names"))


def lookup(terms: list[str]) -> list[tuple]:
    if not terms:
        return []
    with psycopg.connect(load_config().database.readonly_dsn) as conn:
        return conn.execute(QUERY, {"terms": terms, "min_score": MIN_SCORE}).fetchall()


def select_for_term(rows: list[tuple]) -> list[dict]:
    """Candidates for ONE mention: drop weak ones, prefer exact alias matches."""
    candidates = [{"mention": term, "kind": kind, "code": code, "label": label,
                   "score": round(score, 2), "whole": round(whole, 2), "city_hit": city_hit}
                  for term, kind, code, label, score, whole, city_hit in rows]
    exact = [c for c in candidates if c["whole"] >= EXACT]
    if exact:  # the user wrote an alias exactly: "Denver" is the city Denver, not "...Denver Road"
        # ...but a city name also covers airports filed under a longer city ("Dallas" -> "Dallas-Fort Worth").
        return exact + [c for c in candidates if c["city_hit"] and c not in exact]
    top = max(c["score"] for c in candidates)
    return [c for c in candidates if c["score"] >= top - MARGIN]


def lookup_mentions(question: str, mode: str, model: str | None) -> tuple[list[tuple], dict[str, str]]:
    """Database rows for the words of the question, and {piece: mention it was split from}.

    mode 'ngram': try every run of words. mode 'llm': ask the model which words are names."""
    if mode == "ngram":
        return lookup(candidate_terms(question)), {}
    mentions = extract_mentions(question, model)
    rows = lookup(mentions)
    # A mention nobody recognises ("New York JFK") is retried piece by piece.
    found = {r[0] for r in rows}
    parent = {t: m for m in mentions if m not in found for t in candidate_terms(m) if t != m}
    return rows + lookup(sorted(parent)), parent


def select_per_term(rows: list[tuple]) -> dict[str, list[dict]]:
    """Candidates kept for each mention; a mention that matches too many things is generic and names none."""
    by_term: dict[str, list[tuple]] = {}
    for row in rows:
        by_term.setdefault(row[0], []).append(row)
    selected = {}
    for term, term_rows in by_term.items():
        chosen = select_for_term(term_rows)  # an exact alias match wins before the size check below
        if len({(c["kind"], c["code"]) for c in chosen}) <= MAX_MATCHES_PER_TERM:
            selected[term] = chosen  # ("airlines" matches every airline, so it is dropped)
    return selected


def prefer_explicit_codes(selected: dict[str, list[dict]], parent: dict[str, str]) -> None:
    """In "New York JFK", the explicit code JFK is more specific than the city: keep only JFK."""
    for group in {parent[t] for t in selected if t in parent}:
        terms = [t for t in selected if parent.get(t) == group]
        coded = {c["code"] for t in terms for c in selected[t] if t.upper() == c["code"]}
        for t in terms:
            narrowed = [c for c in selected[t] if c["code"] in coded]
            if coded and narrowed:
                selected[t] = narrowed


def drop_contained_terms(selected: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """"York" adds nothing once "New York" matched exactly: drop terms contained in a longer exact one."""
    exact_terms = [t for t, cs in selected.items() if any(c["whole"] >= EXACT for c in cs)]
    return {t: cs for t, cs in selected.items()
            if not any(t != t2 and t.lower() in t2.lower() for t2 in exact_terms)}


def best_mention_per_value(selected: dict[str, list[dict]]) -> list[dict]:
    """One entry per database value, from its best mention, strongest first."""
    best: dict[tuple, dict] = {}
    for cs in selected.values():
        for c in cs:
            key = (c["kind"], c["code"])
            if key not in best or (c["score"], c["whole"]) > (best[key]["score"], best[key]["whole"]):
                best[key] = c
    return sorted(best.values(), key=lambda c: (c["score"], c["whole"]), reverse=True)[:MAX_ENTITIES]


def find_entities(question: str, mode: str = "ngram", model: str | None = None) -> list[dict]:
    """Airports and airlines named in the question, as database values."""
    rows, parent = lookup_mentions(question, mode, model)
    selected = select_per_term(rows)
    prefer_explicit_codes(selected, parent)
    return best_mention_per_value(drop_contained_terms(selected))


def format_entities(entities: list[dict]) -> str:
    """Text block appended to the prompt so the model copies exact values instead of guessing."""
    if not entities:
        return ""
    lines = []
    for e in entities:
        if e["kind"] == "airport":
            lines.append(f'- "{e["mention"]}" -> airport {e["label"]}: iata_code = \'{e["code"]}\'')
        else:
            lines.append(f'- "{e["mention"]}" -> airline: airlines.name = \'{e["label"]}\' '
                         f"(flights.airline_code = \'{e['code']}\')")
    return ("Database values matching names in the question (use these exact values; a city can have "
            "several airports, use IN (...) when the whole city is meant):\n" + "\n".join(lines))
