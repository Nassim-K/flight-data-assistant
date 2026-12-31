import re

import pytest

from flights.prompts import PROMPTS_DIR, load_prompt

NAMES = sorted(p.stem for p in PROMPTS_DIR.glob("*.txt"))


def test_prompt_files_exist_and_are_not_empty():
    assert len(NAMES) >= 13
    assert all(load_prompt(n).strip() for n in NAMES)


def test_templates_keep_their_placeholders():
    assert "{schema}" in load_prompt("sql_system")
    assert "{coverage}" in load_prompt("answer_no_data")
    assert {"{message}", "{parts}"} <= set(re.findall(r"\{\w+\}", load_prompt("combine_parts")))


def test_missing_prompt_is_an_error():
    with pytest.raises(FileNotFoundError):
        load_prompt("does_not_exist")
