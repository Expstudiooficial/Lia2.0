"""SQLite-backed conversation archive and long-term memory.

MCC cell: CELL-003 (Memory)
Disk-backed by design: archives can grow without loading every message into
RAM. Context retrieval is selective (recent + keyword-relevant messages).
"""
from __future__ import annotations

import functools
import json
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .language import keywords


def _locked(method):
    """Serialize SQLite access: the GUI creates the engine in a
    background thread but reads memory (Settings) from the UI thread,
    so the connection must be usable across threads under a lock."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


@dataclass
class Message:
    id: int
    conversation_id: str
    role: str
    text: str
    created_at: float
    details: str = ""


class Memory:
    def __init__(self, path: str | Path = ":memory:",
                 max_messages_per_conversation: Optional[int] = None) -> None:
        self.path = str(path)
        self.max_messages_per_conversation = max_messages_per_conversation
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False,
                                   timeout=30.0)
        self._db.row_factory = sqlite3.Row
        # Bug hunt: enforce FKs (no orphan messages after delete),
        # wait instead of "database is locked" when GUI+CLI share
        # the file, WAL for concurrent readers on disk databases.
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=30000")
        if self.path != ":memory:":
            self._db.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations(
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                created_at REAL NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL REFERENCES conversations(id),
                role TEXT NOT NULL, text TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_messages_conv
                ON messages(conversation_id, id);
            CREATE TABLE IF NOT EXISTS long_term(
                key TEXT PRIMARY KEY, value TEXT NOT NULL,
                updated_at REAL NOT NULL);
            """
        )
        # Serialize upgrades when the CLI and app open the same old archive.
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            columns = {r["name"] for r in self._db.execute("PRAGMA table_info(messages)")}
            if "details" not in columns:
                self._db.execute("ALTER TABLE messages ADD COLUMN details TEXT NOT NULL DEFAULT ''")

    @_locked
    def close(self) -> None:
        self._db.close()

    # -- conversations -------------------------------------------------------
    @_locked
    def create_conversation(self, title: str = "Conversation") -> str:
        cid = uuid.uuid4().hex[:12]
        self._db.execute("INSERT INTO conversations VALUES (?,?,?,0)",
                         (cid, title, time.time()))
        self._db.commit()
        return cid

    @_locked
    def list_conversations(self, include_archived: bool = False) -> list[dict]:
        sql = "SELECT * FROM conversations"
        if not include_archived:
            sql += " WHERE archived=0"
        sql += " ORDER BY created_at DESC"
        return [dict(r) for r in self._db.execute(sql)]

    @_locked
    def rename_conversation(self, cid: str, title: str) -> None:
        self._db.execute("UPDATE conversations SET title=? WHERE id=?", (title, cid))
        self._db.commit()

    @_locked
    def archive_conversation(self, cid: str, archived: bool = True) -> None:
        self._db.execute("UPDATE conversations SET archived=? WHERE id=?",
                         (1 if archived else 0, cid))
        self._db.commit()

    @_locked
    def delete_conversation(self, cid: str) -> bool:
        cur = self._db.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        cur2 = self._db.execute("DELETE FROM conversations WHERE id=?", (cid,))
        self._db.commit()
        return cur2.rowcount > 0 or cur.rowcount > 0

    # -- messages --------------------------------------------------------------
    @_locked
    def add_message(self, cid: str, role: str, text: str, *, details: str = "") -> int:
        # Deleted-conversation race: never crash, never orphan.
        if not self._db.execute(
                "SELECT 1 FROM conversations WHERE id=?",
                (cid,)).fetchone():
            return -1
        cur = self._db.execute(
            "INSERT INTO messages(conversation_id, role, text, created_at, details) VALUES (?,?,?,?,?)",
            (cid, role, text, time.time(), details[:16_000]))
        if self.max_messages_per_conversation:
            self._db.execute(
                """DELETE FROM messages WHERE conversation_id=? AND id NOT IN
                   (SELECT id FROM messages WHERE conversation_id=?
                    ORDER BY id DESC LIMIT ?)""",
                (cid, cid, self.max_messages_per_conversation))
        self._db.commit()
        return int(cur.lastrowid)

    @_locked
    def history(self, cid: str, limit: int = 100) -> list[Message]:
        rows = self._db.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (cid, limit)).fetchall()
        return [Message(**dict(r)) for r in reversed(rows)]

    @_locked
    def message_count(self, cid: Optional[str] = None) -> int:
        if cid:
            row = self._db.execute(
                "SELECT COUNT(*) c FROM messages WHERE conversation_id=?", (cid,)).fetchone()
        else:
            row = self._db.execute("SELECT COUNT(*) c FROM messages").fetchone()
        return int(row["c"])

    @_locked
    def search(self, query: str, limit: int = 20) -> list[Message]:
        """Keyword search across all conversations (archive search)."""
        terms = keywords(query) or [query.lower()]
        clauses = " OR ".join("LOWER(text) LIKE ?" for _ in terms)
        rows = self._db.execute(
            f"SELECT * FROM messages WHERE {clauses} ORDER BY id DESC LIMIT ?",
            [f"%{t}%" for t in terms] + [limit]).fetchall()
        # Rank by number of distinct terms matched, newest first within ties.
        scored = []
        for r in rows:
            msg = Message(**dict(r))
            hits = sum(1 for t in terms if t in msg.text.lower())
            scored.append((hits, msg.id, msg))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [m for _, _, m in scored]

    @_locked
    def context(self, cid: str, query: str = "", recent: int = 6,
                relevant: int = 4) -> list[Message]:
        """Selective context: recent messages plus keyword-relevant older ones."""
        recent_msgs = self.history(cid, limit=recent)
        if not query or relevant <= 0:
            return recent_msgs
        seen = {m.id for m in recent_msgs}
        extra = [m for m in self.search(query, limit=relevant * 3)
                 if m.conversation_id == cid and m.id not in seen][:relevant]
        return sorted(extra + recent_msgs, key=lambda m: m.id)

    # -- long-term memory --------------------------------------------------------
    @_locked
    def remember(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO long_term VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key.lower(), value, time.time()))
        self._db.commit()

    @_locked
    def recall(self, key: str) -> Optional[str]:
        row = self._db.execute("SELECT value FROM long_term WHERE key=?",
                               (key.lower(),)).fetchone()
        return row["value"] if row else None

    @_locked
    def correct(self, key: str, value: str) -> None:
        """Memory correction is an explicit overwrite, same path as remember."""
        self.remember(key, value)

    @_locked
    def forget(self, key: str) -> bool:
        cur = self._db.execute("DELETE FROM long_term WHERE key=?", (key.lower(),))
        self._db.commit()
        return cur.rowcount > 0

    @_locked
    def all_long_term(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self._db.execute("SELECT * FROM long_term")}

    # -- export / import ------------------------------------------------------------
    @_locked
    def export_json(self, path: str | Path | None = None) -> dict:
        data = {
            "conversations": self.list_conversations(include_archived=True),
            "messages": [dict(r) for r in self._db.execute("SELECT * FROM messages ORDER BY id")],
            "long_term": self.all_long_term(),
        }
        if path:
            Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False),
                                  encoding="utf-8")
        return data

    @_locked
    def import_json(self, data: dict | str | Path) -> dict:
        if isinstance(data, (str, Path)) and Path(data).exists():
            data = json.loads(Path(data).read_text(encoding="utf-8"))
        counts = {"conversations": 0, "messages": 0, "long_term": 0}
        for conv in data.get("conversations", []):
            self._db.execute(
                "INSERT OR IGNORE INTO conversations VALUES (?,?,?,?)",
                (conv["id"], conv["title"], conv["created_at"], conv.get("archived", 0)))
            counts["conversations"] += 1
        for msg in data.get("messages", []):
            self._db.execute(
                "INSERT INTO messages(conversation_id, role, text, created_at, details) VALUES (?,?,?,?,?)",
                (msg["conversation_id"], msg["role"], msg["text"], msg["created_at"],
                 str(msg.get("details") or "")[:16_000]))
            counts["messages"] += 1
        for key, value in data.get("long_term", {}).items():
            self.remember(key, value)
            counts["long_term"] += 1
        self._db.commit()
        return counts
