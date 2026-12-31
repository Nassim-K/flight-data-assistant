from flights.session.memory import MAX_TURNS, ROWS_KEPT, format_history, make_turn, standalone_question


def turn(i):
    return make_turn(f"question {i}", ["a"], [(j,) for j in range(10)], f"answer {i}")


def test_turn_keeps_only_the_first_rows():
    assert len(turn(1)["rows"]) == ROWS_KEPT


def test_history_includes_question_rows_and_answer_and_keeps_the_last_turns():
    text = format_history([turn(i) for i in range(10)])
    assert "question 9" in text and "answer 9" in text and "question 0" not in text
    assert text.count("User:") == MAX_TURNS


def test_no_history_means_no_llm_call():
    assert standalone_question("how many flights?", []) == "how many flights?"


from flights.session.memory import parse_state_reply


def test_parse_state_reply():
    reply = 'Sure:\n{"previous_conditions": ["a"], "change": "x", "question": "How many flights did X operate?"}'
    assert parse_state_reply(reply) == "How many flights did X operate?"
    assert parse_state_reply("no json") is None
    assert parse_state_reply('{"question": ""}') is None
    assert parse_state_reply('{"question": 5}') is None
    assert parse_state_reply("{broken") is None
