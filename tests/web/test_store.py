from flights.web.store import DEFAULT_TITLE, ChatStore


def test_create_list_rename_delete():
    store = ChatStore(":memory:")
    a, b = store.create_chat(), store.create_chat()
    assert store.list_chats()[0]["id"] == b["id"]  # newest first
    assert store.rename_chat(a["id"], "Delays") and store.get_chat(a["id"])["title"] == "Delays"
    assert store.delete_chat(a["id"]) and store.get_chat(a["id"]) is None
    assert not store.delete_chat("missing") and not store.rename_chat("missing", "x")


def test_messages_come_back_in_order_with_their_payload():
    store = ChatStore(":memory:")
    chat = store.create_chat()
    store.add_message(chat["id"], "user", "hello")
    store.add_message(chat["id"], "assistant", "hi", {"format": "text", "rows": [[1]]})
    messages = store.get_chat(chat["id"])["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["payload"] is None and messages[1]["payload"]["rows"] == [[1]]


def test_deleting_a_chat_deletes_its_messages():
    store = ChatStore(":memory:")
    chat = store.create_chat()
    store.add_message(chat["id"], "user", "hello")
    store.delete_chat(chat["id"])
    assert store.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0


def test_history_is_the_turns_of_all_answers_in_order():
    store = ChatStore(":memory:")
    chat = store.create_chat()
    store.add_message(chat["id"], "user", "q1")
    store.add_message(chat["id"], "assistant", "a1", {"turns": [{"question": "q1"}]})
    store.add_message(chat["id"], "user", "q2")
    store.add_message(chat["id"], "assistant", "a2", {"turns": [{"question": "q2a"}, {"question": "q2b"}]})
    assert [t["question"] for t in store.history(chat["id"])] == ["q1", "q2a", "q2b"]


def test_provisional_title_only_replaces_the_default_one():
    store = ChatStore(":memory:")
    chat = store.create_chat()
    store.set_provisional_title(chat["id"], "x" * 100)
    title = store.get_chat(chat["id"])["title"]
    assert title != DEFAULT_TITLE and len(title) <= 41
    store.set_provisional_title(chat["id"], "another question")
    assert store.get_chat(chat["id"])["title"] == title


def test_old_databases_get_the_feedback_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE chats (id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);"
                      "CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL, role TEXT NOT NULL,"
                      " text TEXT NOT NULL, payload TEXT, created_at TEXT NOT NULL);")
    old.close()
    store = ChatStore(path)
    chat = store.create_chat()
    store.add_message(chat["id"], "assistant", "hi")
    assert store.rate_message(chat["id"], 1, "good")["rating"] == "good"
