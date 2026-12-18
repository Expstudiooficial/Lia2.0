"""Message reactions and pinned messages for the GUI, UI-independent.

MCC cell: CELL-015 (Reactions, GUI support)
Pure logic (no Flet): gui.py renders these results and forwards taps.
Both stores are thread-safe and persist to a JSON file path given by
the caller, written atomically (temp file in the same directory +
os.replace), so a crash mid-write never leaves a torn file. The two
stores may share one file: each preserves the other's top-level key
("reactions" / "pins") when saving. Passing path=None keeps a store
in memory only (tests, previews).

Message ids may be int or str (engine message ids are ints); they are
normalised to str internally, so 42 and "42" are the same message.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

# The reaction picker, in display order.
ALLOWED_EMOJIS = ("❤️", "👍", "👎", "😂", "😮", "😢", "🔥", "🎉",
                  "🤔", "👀")
ALLOWED_EMOJI = ALLOWED_EMOJIS  # singular alias
_EMOJI_ORDER = {emoji: i for i, emoji in enumerate(ALLOWED_EMOJIS)}
# Accept the same emoji with/without the U+FE0F variation selector
# (e.g. "❤" typed on some keyboards) and store the canonical form.
_CANONICAL = {emoji.replace("\ufe0f", ""): emoji
              for emoji in ALLOWED_EMOJIS}

SNIPPET_LIMIT = 160
_FORMAT_VERSION = 1


# ------------------------------------------------------------------ helpers
def _message_key(message_id) -> str:
    """Validate a message id and return its canonical string key."""
    if isinstance(message_id, bool) or message_id is None:
        raise ValueError(f"invalid message_id: {message_id!r}")
    if isinstance(message_id, int):
        return str(message_id)
    if isinstance(message_id, str) and message_id.strip():
        return message_id.strip()
    raise ValueError(f"invalid message_id: {message_id!r}")


def _user_key(user) -> str:
    if not isinstance(user, str) or not user.strip():
        raise ValueError(f"invalid user: {user!r}")
    return user.strip()


def canonical_emoji(emoji) -> str:
    """Return the canonical allowed emoji, or raise ValueError."""
    if isinstance(emoji, str):
        found = _CANONICAL.get(emoji.strip().replace("\ufe0f", ""))
        if found is not None:
            return found
    raise ValueError(
        f"emoji not allowed: {emoji!r} "
        f"(allowed: {' '.join(ALLOWED_EMOJIS)})")


def is_allowed_emoji(emoji) -> bool:
    try:
        canonical_emoji(emoji)
    except ValueError:
        return False
    return True


def make_snippet(text: str, limit: int = SNIPPET_LIMIT) -> str:
    """One-line excerpt of *text*, whitespace collapsed, truncated."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[:max(0, limit - 1)].rstrip() + "…"


class _JsonStore:
    """Atomic JSON persistence for one top-level key of a file."""

    _key = ""  # overridden: "reactions" or "pins"

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else None
        self._lock = threading.RLock()

    def _read_file(self) -> dict:
        """Whole file as a dict; missing/corrupt file reads as {}."""
        if self.path is None:
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _load_section(self):
        """This store's section of the file (None if absent/invalid)."""
        return self._read_file().get(self._key)

    def _save_section(self, value) -> None:
        """Atomically persist this store's section, keeping other keys.

        Caller must hold self._lock. No-op for in-memory stores.
        """
        if self.path is None:
            return
        data = self._read_file()  # preserve a sibling store's section
        data["version"] = _FORMAT_VERSION
        data[self._key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent), prefix=self.path.name + ".",
            suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2,
                          sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise


# ---------------------------------------------------------------- reactions
class ReactionStore(_JsonStore):
    """Emoji reactions per message, with toggle semantics.

    Internal shape: {message_id: {emoji: [user, ...]}} with users in
    first-reacted order and no duplicates.
    """

    _key = "reactions"

    def __init__(self, path: str | Path | None = None):
        super().__init__(path)
        self._data: dict[str, dict[str, list[str]]] = {}
        section = self._load_section()
        if isinstance(section, dict):
            # Filter anything invalid instead of crashing the app on a
            # hand-edited or partially written file.
            try:
                self._data = self._validated(section)
            except ValueError:
                self._data = {}

    # ---------------------------------------------------------- validation
    @staticmethod
    def _validated(section) -> dict[str, dict[str, list[str]]]:
        """Strictly validate an export-shaped reactions mapping."""
        if not isinstance(section, dict):
            raise ValueError("reactions must be a dict "
                             "{message_id: {emoji: [users]}}")
        clean: dict[str, dict[str, list[str]]] = {}
        for message_id, per_emoji in section.items():
            key = _message_key(message_id)
            if not isinstance(per_emoji, dict):
                raise ValueError(f"reactions for {message_id!r} "
                                 "must be a dict {emoji: [users]}")
            entry: dict[str, list[str]] = {}
            for emoji, users in per_emoji.items():
                canonical = canonical_emoji(emoji)
                if not isinstance(users, (list, tuple)):
                    raise ValueError(f"users for {emoji!r} must be a list")
                deduped: list[str] = []
                for user in users:
                    name = _user_key(user)
                    if name not in deduped:
                        deduped.append(name)
                if deduped:
                    merged = entry.setdefault(canonical, [])
                    merged.extend(u for u in deduped if u not in merged)
            if entry:
                clean[key] = entry
        return clean

    def _persist(self) -> None:
        self._save_section(self._data)

    # -------------------------------------------------------------- mutate
    def react(self, message_id, emoji: str, user: str = "me") -> bool:
        """Toggle *user*'s *emoji* reaction on a message.

        Reacting again with the same emoji removes it. Returns True if
        the reaction is now present, False if it was toggled off.
        Raises ValueError for a disallowed emoji or invalid id/user.
        """
        key = _message_key(message_id)
        canonical = canonical_emoji(emoji)
        name = _user_key(user)
        with self._lock:
            per_emoji = self._data.setdefault(key, {})
            users = per_emoji.setdefault(canonical, [])
            if name in users:
                users.remove(name)
                if not users:
                    del per_emoji[canonical]
                if not per_emoji:
                    del self._data[key]
                present = False
            else:
                users.append(name)
                present = True
            self._persist()
            return present

    def remove_reaction(self, message_id, emoji: str,
                        user: str = "me") -> bool:
        """Remove one reaction if present; True if something changed."""
        key = _message_key(message_id)
        canonical = canonical_emoji(emoji)
        name = _user_key(user)
        with self._lock:
            users = self._data.get(key, {}).get(canonical, [])
            if name not in users:
                return False
            users.remove(name)
            if not users:
                del self._data[key][canonical]
            if not self._data[key]:
                del self._data[key]
            self._persist()
            return True

    def clear(self, message_id=None) -> int:
        """Clear one message's reactions, or all when id is None.

        Returns the number of (emoji, user) reactions removed.
        """
        with self._lock:
            if message_id is None:
                removed = sum(len(users)
                              for per_emoji in self._data.values()
                              for users in per_emoji.values())
                self._data = {}
            else:
                per_emoji = self._data.pop(_message_key(message_id), {})
                removed = sum(len(users) for users in per_emoji.values())
            if removed:
                self._persist()
            return removed

    def prune(self, known_message_ids) -> int:
        """Drop reactions for messages not in *known_message_ids*.

        Returns the number of message entries removed. Use after a
        conversation/message deletion so the file cannot grow stale
        entries forever.
        """
        known = {_message_key(mid) for mid in known_message_ids}
        with self._lock:
            stale = [key for key in self._data if key not in known]
            for key in stale:
                del self._data[key]
            if stale:
                self._persist()
            return len(stale)

    # --------------------------------------------------------------- query
    def reactions_for(self, message_id) -> dict:
        """{emoji: {"count": n, "users": [...]}} for one message.

        Ordered by count descending, then picker order, so the GUI can
        render chips directly. Empty dict when nobody reacted.
        """
        key = _message_key(message_id)
        with self._lock:
            per_emoji = self._data.get(key, {})
            ordered = sorted(
                per_emoji.items(),
                key=lambda kv: (-len(kv[1]), _EMOJI_ORDER[kv[0]]))
            return {emoji: {"count": len(users), "users": list(users)}
                    for emoji, users in ordered}

    def has_reacted(self, message_id, emoji: str,
                    user: str = "me") -> bool:
        """True if *user* currently has *emoji* on the message."""
        key = _message_key(message_id)
        canonical = canonical_emoji(emoji)
        name = _user_key(user)
        with self._lock:
            return name in self._data.get(key, {}).get(canonical, [])

    def total_for(self, message_id) -> int:
        """Total reaction count across all emojis on one message."""
        key = _message_key(message_id)
        with self._lock:
            return sum(len(users)
                       for users in self._data.get(key, {}).values())

    def summary_line(self, message_id) -> str:
        """Compact chip text, e.g. "❤️ 2 · 👍 1"; "" when none."""
        return " · ".join(
            f"{emoji} {info['count']}"
            for emoji, info in self.reactions_for(message_id).items())

    def message_ids(self) -> list[str]:
        """Ids of all messages that have at least one reaction."""
        with self._lock:
            return list(self._data)

    def stats(self, limit: int = 5) -> dict:
        """Totals, per-emoji counts and the most-reacted messages.

        {"total_reactions", "reacted_messages",
         "by_emoji": {emoji: count} (picker order, zeros omitted),
         "most_reacted": [{"message_id", "count", "summary"}, ...]}
        most_reacted is sorted by count desc (ties: message id) and
        capped at *limit* entries.
        """
        with self._lock:
            by_emoji: Counter = Counter()
            per_message = []
            for key, per_emoji in self._data.items():
                count = 0
                for emoji, users in per_emoji.items():
                    by_emoji[emoji] += len(users)
                    count += len(users)
                per_message.append((key, count))
            per_message.sort(key=lambda kv: (-kv[1], kv[0]))
            return {
                "total_reactions": sum(by_emoji.values()),
                "reacted_messages": len(self._data),
                "by_emoji": {emoji: by_emoji[emoji]
                             for emoji in ALLOWED_EMOJIS
                             if by_emoji[emoji]},
                "most_reacted": [
                    {"message_id": key, "count": count,
                     "summary": self.summary_line(key)}
                    for key, count in per_message[:max(0, limit)]],
            }

    # --------------------------------------------------------- export/import
    def export_dict(self) -> dict:
        """JSON-serialisable snapshot: {"version", "reactions"}."""
        with self._lock:
            return {"version": _FORMAT_VERSION,
                    "reactions": {key: {emoji: list(users)
                                        for emoji, users in
                                        per_emoji.items()}
                                  for key, per_emoji in
                                  self._data.items()}}

    def import_dict(self, data, replace: bool = False) -> int:
        """Import an export_dict() snapshot (or a bare reactions dict).

        Merges by union unless replace=True. Validation is all-or-
        nothing: invalid data raises ValueError and changes nothing.
        Returns the number of new (message, emoji, user) reactions
        added (with replace=True, the total now stored).
        """
        if isinstance(data, dict) and "reactions" in data:
            section = data["reactions"]
        else:
            section = data
        incoming = self._validated(section)
        with self._lock:
            if replace:
                self._data = incoming
                self._persist()
                return sum(len(users) for per_emoji in
                           self._data.values()
                           for users in per_emoji.values())
            added = 0
            for key, per_emoji in incoming.items():
                target = self._data.setdefault(key, {})
                for emoji, users in per_emoji.items():
                    existing = target.setdefault(emoji, [])
                    for name in users:
                        if name not in existing:
                            existing.append(name)
                            added += 1
            if added:
                self._persist()
            return added

    def __len__(self) -> int:
        """Number of messages with at least one reaction."""
        with self._lock:
            return len(self._data)

    def __contains__(self, message_id) -> bool:
        try:
            key = _message_key(message_id)
        except ValueError:
            return False
        with self._lock:
            return key in self._data


# --------------------------------------------------------------------- pins
class PinnedMessages(_JsonStore):
    """Bookmarked/pinned messages with a text snippet and timestamp.

    Each pin is a dict: {"message_id": str, "snippet": str,
    "conversation_id": str | None, "role": str | None,
    "pinned_at": float epoch seconds}.
    """

    _key = "pins"

    def __init__(self, path: str | Path | None = None):
        super().__init__(path)
        self._pins: dict[str, dict] = {}
        section = self._load_section()
        if isinstance(section, list):
            try:
                for entry in self._validated(section):
                    self._pins[entry["message_id"]] = entry
            except ValueError:
                self._pins = {}

    @staticmethod
    def _validated(section) -> list[dict]:
        if not isinstance(section, list):
            raise ValueError("pins must be a list of pin dicts")
        clean = []
        for item in section:
            if not isinstance(item, dict) or "message_id" not in item:
                raise ValueError(f"invalid pin entry: {item!r}")
            pinned_at = item.get("pinned_at", item.get("timestamp"))
            if not isinstance(pinned_at, (int, float)) \
                    or isinstance(pinned_at, bool):
                pinned_at = time.time()
            conversation_id = item.get("conversation_id")
            role = item.get("role")
            clean.append({
                "message_id": _message_key(item["message_id"]),
                "snippet": make_snippet(
                    item.get("snippet", item.get("text", ""))),
                "conversation_id": (str(conversation_id)
                                    if conversation_id is not None
                                    else None),
                "role": str(role) if role is not None else None,
                "pinned_at": float(pinned_at),
            })
        return clean

    def _persist(self) -> None:
        # Oldest first on disk; list() presents newest first.
        ordered = sorted(self._pins.values(),
                         key=lambda pin: pin["pinned_at"])
        self._save_section(ordered)

    # -------------------------------------------------------------- mutate
    def pin(self, message_id, text: str = "",
            conversation_id=None, role: str | None = None,
            timestamp: float | None = None) -> dict:
        """Pin a message (idempotent) and return the pin entry.

        Re-pinning refreshes the snippet/conversation/role when new
        values are given but keeps the original pinned_at unless an
        explicit *timestamp* is passed.
        """
        key = _message_key(message_id)
        with self._lock:
            existing = self._pins.get(key)
            entry = {
                "message_id": key,
                "snippet": (make_snippet(text) if text
                            else existing["snippet"] if existing else ""),
                "conversation_id": (
                    str(conversation_id) if conversation_id is not None
                    else existing["conversation_id"] if existing
                    else None),
                "role": (str(role) if role is not None
                         else existing["role"] if existing else None),
                "pinned_at": (float(timestamp) if timestamp is not None
                              else existing["pinned_at"] if existing
                              else time.time()),
            }
            self._pins[key] = entry
            self._persist()
            return dict(entry)

    def unpin(self, message_id) -> bool:
        """Remove a pin; True if the message was pinned."""
        key = _message_key(message_id)
        with self._lock:
            if key not in self._pins:
                return False
            del self._pins[key]
            self._persist()
            return True

    def toggle_pin(self, message_id, text: str = "",
                   conversation_id=None, role: str | None = None,
                   timestamp: float | None = None) -> bool:
        """Pin if unpinned, unpin if pinned. Returns now-pinned."""
        key = _message_key(message_id)
        with self._lock:
            if key in self._pins:
                self.unpin(key)
                return False
            self.pin(key, text=text, conversation_id=conversation_id,
                     role=role, timestamp=timestamp)
            return True

    def clear(self, conversation_id=None) -> int:
        """Remove all pins, or only one conversation's. Returns count."""
        with self._lock:
            if conversation_id is None:
                removed = len(self._pins)
                self._pins = {}
            else:
                wanted = str(conversation_id)
                stale = [key for key, pin in self._pins.items()
                         if pin["conversation_id"] == wanted]
                for key in stale:
                    del self._pins[key]
                removed = len(stale)
            if removed:
                self._persist()
            return removed

    def prune(self, known_message_ids) -> int:
        """Drop pins whose message no longer exists. Returns count."""
        known = {_message_key(mid) for mid in known_message_ids}
        with self._lock:
            stale = [key for key in self._pins if key not in known]
            for key in stale:
                del self._pins[key]
            if stale:
                self._persist()
            return len(stale)

    # --------------------------------------------------------------- query
    def is_pinned(self, message_id) -> bool:
        key = _message_key(message_id)
        with self._lock:
            return key in self._pins

    def get(self, message_id) -> dict | None:
        """The pin entry for a message, or None."""
        key = _message_key(message_id)
        with self._lock:
            entry = self._pins.get(key)
            return dict(entry) if entry is not None else None

    def list(self, conversation_id=None,
             limit: int | None = None) -> list[dict]:
        """Pins newest first, optionally only one conversation's."""
        with self._lock:
            pins = sorted(self._pins.values(),
                          key=lambda pin: pin["pinned_at"],
                          reverse=True)
            if conversation_id is not None:
                wanted = str(conversation_id)
                pins = [pin for pin in pins
                        if pin["conversation_id"] == wanted]
            if limit is not None:
                pins = pins[:max(0, limit)]
            return [dict(pin) for pin in pins]

    def stats(self) -> dict:
        """{"total_pins", "by_conversation": {conversation_id: count}}.

        Pins without a conversation are counted under None's string
        key only in total_pins, not in by_conversation.
        """
        with self._lock:
            by_conversation: Counter = Counter(
                pin["conversation_id"] for pin in self._pins.values()
                if pin["conversation_id"] is not None)
            return {"total_pins": len(self._pins),
                    "by_conversation": dict(by_conversation)}

    # --------------------------------------------------------- export/import
    def export_dict(self) -> dict:
        """JSON-serialisable snapshot: {"version", "pins": [...]}."""
        with self._lock:
            return {"version": _FORMAT_VERSION, "pins": self.list()}

    def import_dict(self, data, replace: bool = False) -> int:
        """Import an export_dict() snapshot (or a bare pins list).

        Merges by message id (existing pins win) unless replace=True.
        All-or-nothing validation. Returns pins added (with
        replace=True, the total now stored).
        """
        section = data.get("pins") if isinstance(data, dict) else data
        incoming = self._validated(section)
        with self._lock:
            if replace:
                self._pins = {pin["message_id"]: pin for pin in incoming}
                self._persist()
                return len(self._pins)
            added = 0
            for pin in incoming:
                if pin["message_id"] not in self._pins:
                    self._pins[pin["message_id"]] = pin
                    added += 1
            if added:
                self._persist()
            return added

    def __len__(self) -> int:
        with self._lock:
            return len(self._pins)

    def __contains__(self, message_id) -> bool:
        try:
            key = _message_key(message_id)
        except ValueError:
            return False
        with self._lock:
            return key in self._pins


__all__ = ["ALLOWED_EMOJIS", "ALLOWED_EMOJI", "SNIPPET_LIMIT",
           "ReactionStore", "PinnedMessages", "canonical_emoji",
           "is_allowed_emoji", "make_snippet"]
