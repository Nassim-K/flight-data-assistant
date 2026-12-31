from flights.session.planner import MAX_PARTS, parse_plan


def test_valid_list_is_returned_in_order():
    assert parse_plan('["a?", "b?"]', "a? b?") == ["a?", "b?"]


def test_fenced_or_chatty_reply_is_accepted():
    assert parse_plan('Sure:\n```json\n["a?", "b?"]\n```', "m") == ["a?", "b?"]


def test_unusable_replies_fall_back_to_the_original_message():
    for reply in ("no list", "[broken", "{}", "[]", "[1, 2]", '["", "  "]'):
        assert parse_plan(reply, "original") == ["original"]


def test_number_of_parts_is_capped():
    assert len(parse_plan(str([f"q{i}?" for i in range(10)]).replace("'", '"'), "m")) == MAX_PARTS


def test_single_part_plan_keeps_the_original_message(monkeypatch):
    # The model paraphrased/translated a short follow-up ("What airports are available?"): context would be lost.
    import flights.session.planner as planner
    monkeypatch.setattr(planner, "chat", lambda *a, **k: '["What airports are available?"]')
    assert planner.plan_message("ok maintenant des aeroports") == ["ok maintenant des aeroports"]
