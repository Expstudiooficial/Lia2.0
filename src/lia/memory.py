"""SQLite-backed conversation archive and long-term memory.

MCC cell: CELL-003 (Memory)
Disk-backed by design: archives can grow without loading every message into
RAM. Context retrieval is selective (recent + keyword-relevant messages).
"""

from __future__ import annotations

import functools
import json
import math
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
    def __init__(
        self,
        path: str | Path = ":memory:",
        max_messages_per_conversation: Optional[int] = None,
    ) -> None:
        self.path = str(path)
        self.max_messages_per_conversation = max_messages_per_conversation
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False, timeout=30.0)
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
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations(
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                created_at REAL NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS code_threads(
                cid TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS chat_labels(
                cid TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
                folder TEXT NOT NULL DEFAULT '', pinned INTEGER NOT NULL DEFAULT 0,
                trash INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS working_state(
                cid TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
                state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL REFERENCES conversations(id),
                role TEXT NOT NULL, text TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_messages_conv
                ON messages(conversation_id, id);
            CREATE TABLE IF NOT EXISTS long_term(
                key TEXT PRIMARY KEY, value TEXT NOT NULL,
                updated_at REAL NOT NULL);
            """)
        # Serialize upgrades when the CLI and app open the same old archive.
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            columns = {
                r["name"] for r in self._db.execute("PRAGMA table_info(messages)")
            }
            if "details" not in columns:
                self._db.execute(
                    "ALTER TABLE messages ADD COLUMN details TEXT NOT NULL DEFAULT ''"
                )

    @_locked
    def close(self) -> None:
        self._db.close()

    # -- conversations -------------------------------------------------------
    @_locked
    def create_conversation(self, title: str = "Conversation", *, space="chat") -> str:
        """Store only the thread kind. A folder grant never belongs in the archive."""
        if space not in ("chat", "code"):
            raise ValueError("Invalid conversation space")
        cid = uuid.uuid4().hex[:12]
        with self._db:
            self._db.execute(
                "INSERT INTO conversations VALUES (?,?,?,0)", (cid, title, time.time())
            )
            if space == "code":
                self._db.execute("INSERT INTO code_threads VALUES (?)", (cid,))
        return cid

    @_locked
    def space(self, cid):
        row = self._db.execute(
            "SELECT t.cid FROM conversations c LEFT JOIN code_threads t ON c.id=t.cid WHERE c.id=?",
            (cid,),
        ).fetchone()
        if row is not None:
            return "code" if row["cid"] else "chat"
        return None

    @staticmethod
    def _space_filter(space):
        if space is None:
            return ""
        if space not in ("chat", "code"):
            raise ValueError("Invalid conversation space")
        return " AND t.cid IS " + ("NOT NULL" if space == "code" else "NULL")

    @_locked
    def list_conversations(
        self, include_archived: bool = False, *, space=None
    ) -> list[dict]:
        sql = """SELECT c.*,CASE WHEN t.cid IS NULL THEN 'chat' ELSE 'code' END AS space
                   FROM conversations c LEFT JOIN code_threads t ON c.id=t.cid
                  WHERE NOT EXISTS (SELECT 1 FROM chat_labels l WHERE l.cid=c.id AND l.trash=1)"""
        if not include_archived:
            sql += " AND c.archived=0"
        sql += self._space_filter(space) + " ORDER BY c.created_at DESC"
        return [dict(r) for r in self._db.execute(sql)]

    @_locked
    def rename_conversation(self, cid: str, title: str) -> None:
        self._db.execute("UPDATE conversations SET title=? WHERE id=?", (title, cid))
        self._db.commit()

    @_locked
    def archive_conversation(self, cid: str, archived: bool = True) -> None:
        self._db.execute(
            "UPDATE conversations SET archived=? WHERE id=?",
            (1 if archived else 0, cid),
        )
        self._db.commit()

    @_locked
    def delete_conversation(self, cid: str) -> bool:
        cur = self._db.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        cur2 = self._db.execute("DELETE FROM conversations WHERE id=?", (cid,))
        self._db.commit()
        return cur2.rowcount > 0 or cur.rowcount > 0

    @_locked
    def organize(self, cid, *, folder=None, pinned=None, trash=None):
        """Metadata lives outside legacy conversation rows for backup compatibility."""
        if not self._db.execute(
            "SELECT id FROM conversations WHERE id=?", (cid,)
        ).fetchone():
            raise KeyError("Unknown chat")
        with self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO chat_labels(cid) VALUES (?)", (cid,)
            )
            updates = {"folder": folder, "pinned": pinned, "trash": trash}
            for field, value in updates.items():
                if value is not None:
                    if field == "folder":
                        value = " ".join(str(value).split())[:64]
                    else:
                        value = int(bool(value))
                    self._db.execute(
                        f"UPDATE chat_labels SET {field}=? WHERE cid=?", (value, cid)
                    )

    @_locked
    def chats(
        self, view="active", query="", folder=None, limit=100, offset=0, *, space=None
    ):
        """Seek past the visible page without instantiating the whole conversation archive."""
        if view not in ("active", "archive", "trash", "all"):
            raise ValueError("Invalid chat view")
        where = ["coalesce(l.trash,0)=?"]
        args = [int(view == "trash")]
        if view in ("active", "archive"):
            where.append("c.archived=?")
            args.append(int(view == "archive"))
        if folder is not None:
            where.append("coalesce(l.folder,'')=?")
            args.append(folder)
        if query:
            where.append(
                "(instr(lower(c.title),lower(?)) OR EXISTS (SELECT 1 FROM messages AS m WHERE m.conversation_id=c.id AND instr(lower(m.text),lower(?))))"
            )
            args.extend((query, query))
        sql = (
            """SELECT c.*,CASE WHEN t.cid IS NULL THEN 'chat' ELSE 'code' END AS space,coalesce(l.folder,'') AS folder,coalesce(l.pinned,0) AS pinned,
                       coalesce(l.trash,0) AS trash,
                       coalesce((SELECT m.created_at FROM messages AS m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1),c.created_at) AS recent
                 FROM conversations AS c LEFT JOIN chat_labels AS l ON c.id=l.cid
                 LEFT JOIN code_threads t ON t.cid=c.id
                 WHERE """
            + " AND ".join(where)
            + self._space_filter(space)
            + " ORDER BY pinned DESC,recent DESC,c.id LIMIT ? OFFSET ?"
        )
        return [
            dict(row)
            for row in self._db.execute(
                sql, (*args, min(max(limit, 1), 500), max(0, offset))
            )
        ]

    @_locked
    def earlier(self, cid, before=None, limit=60):
        rows = self._db.execute(
            "SELECT * FROM messages WHERE conversation_id=? AND id<? ORDER BY id DESC LIMIT ?",
            (cid, before if before is not None else 2**63 - 1, min(500, max(1, limit))),
        ).fetchall()
        return [Message(**dict(row)) for row in reversed(rows)]

    @_locked
    def working_state(self, cid):
        row = self._db.execute(
            "SELECT state FROM working_state WHERE cid=?", (cid,)
        ).fetchone()
        return row[0] if row else ""

    @_locked
    def forget_state(self, cid):
        with self._db:
            self._db.execute("DELETE FROM working_state WHERE cid=?", (cid,))

    @_locked
    def add_turn(self, cid, prompt, answer, details="", snapshot=None, changes=None):
        """Commit a complete result and its state in the same SQLite transaction."""
        with self._db:
            if not self._db.execute(
                "SELECT 1 FROM conversations WHERE id=?", (cid,)
            ).fetchone():
                return -1
            self._apply(changes or {})
            for role, text, info in (
                ("user", prompt, ""),
                ("lia", answer, details[:16000]),
            ):
                cur = self._db.execute(
                    "INSERT INTO messages(conversation_id,role,text,created_at,details) VALUES(?,?,?,?,?)",
                    (cid, role, text, time.time(), info),
                )
            if self.max_messages_per_conversation:
                self._db.execute(
                    """DELETE FROM messages WHERE conversation_id=? AND id NOT IN
                    (SELECT id FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?)""",
                    (cid, cid, self.max_messages_per_conversation),
                )
            if snapshot is not None:
                self._db.execute(
                    "INSERT OR REPLACE INTO working_state(cid,state) VALUES(?,?)",
                    (cid, snapshot),
                )
            return int(cur.lastrowid)

    # -- messages --------------------------------------------------------------
    @_locked
    def add_message(
        self, cid: str, role: str, text: str, *, details: str = "", snapshot=None
    ) -> int:
        # Deleted-conversation race: never crash, never orphan.
        if not self._db.execute(
            "SELECT 1 FROM conversations WHERE id=?", (cid,)
        ).fetchone():
            return -1
        with self._db:
            cur = self._db.execute(
                "INSERT INTO messages(conversation_id, role, text, created_at, details) VALUES (?,?,?,?,?)",
                (cid, role, text, time.time(), details[:16_000]),
            )
            if self.max_messages_per_conversation:
                self._db.execute(
                    """DELETE FROM messages WHERE conversation_id=? AND id NOT IN
                       (SELECT id FROM messages WHERE conversation_id=?
                        ORDER BY id DESC LIMIT ?)""",
                    (cid, cid, self.max_messages_per_conversation),
                )
            if snapshot is not None:
                self._db.execute(
                    "INSERT OR REPLACE INTO working_state(cid,state) VALUES(?,?)",
                    (cid, snapshot),
                )
        return int(cur.lastrowid)

    @_locked
    def history(self, cid: str, limit: int = 100) -> list[Message]:
        rows = self._db.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
            (cid, limit),
        ).fetchall()
        return [Message(**dict(r)) for r in reversed(rows)]

    @_locked
    def message_count(self, cid: Optional[str] = None) -> int:
        if cid:
            row = self._db.execute(
                "SELECT COUNT(*) c FROM messages WHERE conversation_id=?", (cid,)
            ).fetchone()
        else:
            row = self._db.execute("SELECT COUNT(*) c FROM messages").fetchone()
        return int(row["c"])

    @_locked
    def search(
        self, query: str, limit: int = 20, *, cid=None, role=None
    ) -> list[Message]:
        """Rank across the requested chat before applying a limit. Treat % and _ literally."""
        if limit <= 0 or not query.strip():
            return []
        terms = list(dict.fromkeys(keywords(query[:1024]) or [query.strip().lower()]))[
            :12
        ]
        score = " + ".join("(instr(lower(text), ?) > 0)" for _ in terms)
        filters = [
            "NOT EXISTS (SELECT 1 FROM chat_labels l WHERE l.cid=messages.conversation_id AND l.trash=1)"
        ]
        params = list(terms)
        for key, value in (("conversation_id", cid), ("role", role)):
            if value is not None:
                filters.append(f"{key}=?")
                params.append(value)
        sql = (
            "SELECT *, ("
            + score
            + ") AS hits FROM messages WHERE "
            + " AND ".join(filters)
        )
        rows = self._db.execute(
            "SELECT * FROM ("
            + sql
            + ") WHERE hits>0 ORDER BY hits DESC,id DESC LIMIT ?",
            (*params, limit),
        )
        return [Message(**{k: r[k] for k in r.keys() if k != "hits"}) for r in rows]

    @_locked
    def context(
        self, cid: str, query: str = "", recent: int = 6, relevant: int = 4
    ) -> list[Message]:
        """Selective context: recent messages plus keyword-relevant older ones."""
        recent_msgs = self.history(cid, limit=recent)
        if not query or relevant <= 0:
            return recent_msgs
        seen = {m.id for m in recent_msgs}
        extra = [
            m
            for m in self.search(query, limit=relevant + recent, cid=cid)
            if m.conversation_id == cid and m.id not in seen
        ][:relevant]
        return sorted(extra + recent_msgs, key=lambda m: m.id)

    # -- long-term memory --------------------------------------------------------
    def _pending(self):
        from .deliberation import active

        turn = active.get()
        return turn.writes if turn and turn.store is self else None

    def _apply(self, changes):
        for key, value in changes.items():
            if value is None:
                self._db.execute("DELETE FROM long_term WHERE key=?", (key,))
            else:
                self._db.execute(
                    "INSERT OR REPLACE INTO long_term VALUES (?,?,?)",
                    (key, value, time.time()),
                )

    @_locked
    def apply(self, changes):
        with self._db:
            self._apply(changes)

    @_locked
    def remember(self, key, value):
        pending = self._pending()
        if pending is None:
            self.apply({key.lower(): value})
        else:
            pending[key.lower()] = value

    @_locked
    def recall(self, key):
        key = key.lower()
        pending = self._pending()
        if pending is not None and key in pending:
            return pending[key]
        row = self._db.execute(
            "SELECT value FROM long_term WHERE key=?", (key,)
        ).fetchone()
        return row[0] if row else None

    def correct(self, key, value):
        self.remember(key, value)

    @_locked
    def forget(self, key):
        existed = self.recall(key) is not None
        self.remember(key, None)
        return existed

    @_locked
    def all_long_term(self):
        values = {
            r["key"]: r["value"] for r in self._db.execute("SELECT * FROM long_term")
        }
        values.update(self._pending() or {})
        return {k: v for k, v in values.items() if v is not None}

    @_locked
    def duplicate_chat(self, cid, through=None, title="Branch"):
        """Copy a history prefix. An older branch must not see future working memory."""
        if not self._db.execute(
            "SELECT id FROM conversations WHERE id=?", (cid,)
        ).fetchone():
            raise KeyError("Unknown chat")
        new = uuid.uuid4().hex[:12]
        with self._db:
            self._db.execute(
                "INSERT INTO conversations VALUES (?,?,?,0)", (new, title, time.time())
            )
            self._db.execute(
                "INSERT INTO code_threads SELECT ? FROM code_threads WHERE cid=?",
                (new, cid),
            )
            self._db.execute(
                """INSERT INTO messages(conversation_id,role,text,created_at,details)
                SELECT ?,role,text,created_at,details FROM messages
                WHERE conversation_id=? AND id<=? ORDER BY id""",
                (new, cid, through if through is not None else 2**63 - 1),
            )
            if (
                through is None
                or not self._db.execute(
                    "SELECT 1 FROM messages WHERE conversation_id=? AND id>?",
                    (cid, through),
                ).fetchone()
            ):
                self._db.execute(
                    "INSERT INTO working_state SELECT ?,state FROM working_state WHERE cid=?",
                    (new, cid),
                )
        return new

    # -- export / import ------------------------------------------------------------
    @_locked
    def export_json(self, path=None, *, cid=None, include_memories=None):
        """Export active/archived chats only. A single chat never includes global notes by default."""
        chats = [
            c
            for c in self.list_conversations(include_archived=True)
            if cid is None or cid == c["id"]
        ]
        ids = {c["id"] for c in chats}
        if cid is not None and not ids:
            raise KeyError("Unknown chat")
        query = (
            "SELECT * FROM messages"
            + (" WHERE conversation_id=?" if cid else "")
            + " ORDER BY id"
        )
        data = {
            "conversations": chats,
            "messages": [
                dict(r)
                for r in self._db.execute(query, (cid,) if cid else ())
                if r["conversation_id"] in ids
            ],
            "labels": [
                dict(r)
                for r in self._db.execute("SELECT * FROM chat_labels WHERE trash=0")
                if r["cid"] in ids
            ],
            "long_term": (
                self.all_long_term()
                if (include_memories if include_memories is not None else cid is None)
                else {}
            ),
        }
        if path:
            Path(path).write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        return data

    @_locked
    def import_json(self, data, *, include_memories=True):
        """Validate a whole export. Import colliding conversations under fresh ids, never merge."""
        if isinstance(data, (str, Path)):
            path = Path(data)
            if path.stat().st_size > 64 * 1024 * 1024:
                raise ValueError("Archive exceeds 64 MiB")
            data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not any(
            k in data for k in ("messages", "conversations", "long_term")
        ):
            raise ValueError("Expected a LIA chat archive")

        def valid(value, limit=512):
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError("Invalid archive field")
            return value

        def stamp(record):
            t = record.get("created_at")
            if (
                type(t) not in (int, float)
                or not math.isfinite(t)
                or not 0 <= t < 253402300800
            ):
                raise ValueError("Invalid timestamp")
            return t

        mapping = {}
        counts = {"conversations": 0, "messages": 0, "long_term": 0}
        if not isinstance(data.get("long_term", {}), dict):
            raise ValueError("Invalid memories")
        for field in ("conversations", "messages", "labels"):
            if not isinstance(data.get(field, []), list) or not all(
                isinstance(rec, dict) for rec in data.get(field, [])
            ):
                raise ValueError("Invalid archive rows")
        with self._db:
            for c in data.get("conversations", []):
                old = valid(c.get("id"), 128)
                if not old or old in mapping:
                    raise ValueError("Invalid or duplicate chat ID")
                cid = (
                    uuid.uuid4().hex[:12]
                    if self._db.execute(
                        "SELECT 1 FROM conversations WHERE id=?", (old,)
                    ).fetchone()
                    else old
                )
                mapping[old] = cid
                self._db.execute(
                    "INSERT INTO conversations VALUES (?,?,?,?)",
                    (
                        cid,
                        valid(c.get("title"), 8192),
                        stamp(c),
                        int(bool(c.get("archived"))),
                    ),
                )
                if c.get("space", "chat") not in ("chat", "code"):
                    raise ValueError("Invalid conversation space")
                if c.get("space") == "code":
                    self._db.execute("INSERT INTO code_threads VALUES (?)", (cid,))
                counts["conversations"] += 1
            for record in data.get("labels", []):
                if valid(record.get("cid")) not in mapping:
                    raise ValueError("Orphan chat label")
                self._db.execute(
                    "INSERT INTO chat_labels(cid,folder,pinned) VALUES(?,?,?)",
                    (
                        mapping[record["cid"]],
                        valid(record.get("folder", ""), 64),
                        int(bool(record.get("pinned"))),
                    ),
                )
            for msg in data.get("messages", []):
                if valid(msg.get("conversation_id")) not in mapping or msg.get(
                    "role"
                ) not in ("lia", "user", "assistant", "system"):
                    raise ValueError("Invalid role or orphan message")
                self._db.execute(
                    "INSERT INTO messages(conversation_id,role,text,created_at,details) VALUES(?,?,?,?,?)",
                    (
                        mapping[msg["conversation_id"]],
                        msg["role"],
                        valid(msg.get("text"), 4_000_000),
                        stamp(msg),
                        valid(msg.get("details") or "", 16_000),
                    ),
                )
                counts["messages"] += 1
            if include_memories:
                for key, value in data.get("long_term", {}).items():
                    cur = self._db.execute(
                        "INSERT OR IGNORE INTO long_term VALUES (?,?,?)",
                        (valid(key).lower(), valid(value, 65536), time.time()),
                    )
                    counts["long_term"] += cur.rowcount
        return counts
