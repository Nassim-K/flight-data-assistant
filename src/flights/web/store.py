"""Chat storage: a SQLite file holding the list of chats and their messages (separate from the flights database)."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone

from flights.config import ROOT

DEFAULT_DB = ROOT / "data" / "chats.db"
DEFAULT_TITLE = "New chat"
TITLE_FROM_MESSAGE = 40  # provisional title until a better one is written

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id TEXT NOT NULL REFERENCES chats (id) ON DELETE CASCADE,
    role TEXT NOT NULL,          -- user | assistant
    text TEXT NOT NULL,
    payload TEXT,                -- JSON: everything the page needs to draw an assistant answer
    created_at TEXT NOT NULL,
    rating TEXT,                 -- good | bad | NULL (user feedback on an assistant message)
    comment TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ChatStore:
    def __init__(self, path=DEFAULT_DB):
        path = str(path)
        if path != ":memory:":
            DEFAULT_DB.parent.mkdir(exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)  # FastAPI runs sync routes in a thread pool
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        self._add_missing_columns()

    def _add_missing_columns(self) -> None:
        """Databases created before feedback existed get the new columns."""
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(messages)")}
        for column in ("rating", "comment"):
            if column not in have:
                self.db.execute(f"ALTER TABLE messages ADD COLUMN {column} TEXT")
        self.db.commit()

    def create_chat(self, title: str = DEFAULT_TITLE) -> dict:
        chat = {"id": uuid.uuid4().hex[:12], "title": title, "created_at": now(), "updated_at": now()}
        self.db.execute("INSERT INTO chats VALUES (:id, :title, :created_at, :updated_at)", chat)
        self.db.commit()
        return chat

    def list_chats(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM chats ORDER BY updated_at DESC, rowid DESC").fetchall()
        return [dict(r) for r in rows]

    def get_chat(self, chat_id: str) -> dict | None:
        row = self.db.execute("SELECT * FROM chats WHERE id = ?", (chat_id,)).fetchone()
        if not row:
            return None
        messages = self.db.execute("SELECT * FROM messages WHERE chat_id = ? ORDER BY id", (chat_id,)).fetchall()
        return {**dict(row), "messages": [self._message(m) for m in messages]}

    def rename_chat(self, chat_id: str, title: str) -> bool:
        cursor = self.db.execute("UPDATE chats SET title = ? WHERE id = ?", (title, chat_id))
        self.db.commit()
        return cursor.rowcount == 1

    def delete_chat(self, chat_id: str) -> bool:
        cursor = self.db.execute("DELETE FROM chats WHERE id = ?", (chat_id,))
        self.db.commit()
        return cursor.rowcount == 1

    def add_message(self, chat_id: str, role: str, text: str, payload: dict | None = None) -> dict:
        self.db.execute("INSERT INTO messages (chat_id, role, text, payload, created_at) VALUES (?, ?, ?, ?, ?)",
                        (chat_id, role, text, json.dumps(payload, default=str) if payload else None, now()))
        self.db.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (now(), chat_id))
        self.db.commit()
        return self.get_chat(chat_id)["messages"][-1]

    def rate_message(self, chat_id: str, message_id: int, rating: str | None, comment: str = "") -> dict | None:
        """Store feedback on an assistant message (None clears it). Returns the message, or None if it does not exist."""
        cursor = self.db.execute("UPDATE messages SET rating = ?, comment = ? WHERE id = ? AND chat_id = ? AND role = 'assistant'",
                                 (rating, comment if rating else None, message_id, chat_id))
        self.db.commit()
        if cursor.rowcount != 1:
            return None
        return next(m for m in self.get_chat(chat_id)["messages"] if m["id"] == message_id)

    def question_before(self, chat_id: str, message_id: int) -> str:
        """Text of the user message that an assistant message answers."""
        row = self.db.execute("SELECT text FROM messages WHERE chat_id = ? AND role = 'user' AND id < ? ORDER BY id DESC LIMIT 1",
                              (chat_id, message_id)).fetchone()
        return row["text"] if row else ""

    def set_provisional_title(self, chat_id: str, message: str) -> None:
        """First message of a chat that still has the default title: use its first words."""
        title = message.strip().replace("\n", " ")
        title = title if len(title) <= TITLE_FROM_MESSAGE else title[:TITLE_FROM_MESSAGE].rstrip() + "…"
        self.db.execute("UPDATE chats SET title = ? WHERE id = ? AND title = ?", (title, chat_id, DEFAULT_TITLE))
        self.db.commit()

    def history(self, chat_id: str) -> list[dict]:
        """Conversation memory of the chat: the `turn` of every answered question, in order."""
        rows = self.db.execute("SELECT payload FROM messages WHERE chat_id = ? AND payload IS NOT NULL ORDER BY id",
                               (chat_id,)).fetchall()
        return [turn for r in rows for turn in json.loads(r["payload"]).get("turns", [])]

    @staticmethod
    def _message(row: sqlite3.Row) -> dict:
        message = dict(row)
        message["payload"] = json.loads(message["payload"]) if message["payload"] else None
        return message
