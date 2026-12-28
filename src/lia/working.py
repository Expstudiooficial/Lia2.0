"""Small, data-only checkpoints. Never execute archived prompts to restore context."""

from __future__ import annotations

import json

FIELDS = frozenset("""
    last_intent last_language last_topic last_topics last_text last_user_text
    last_reply last_uncertain notes places last_place last_note counts count_subject
    count_pending count_proof frames reasoning_state checkpoints media_specs scene_memory people
""".split())
MAX_SIZE = 98_304


def _encode(obj):
    if isinstance(obj, tuple):
        return {"tuple": [_encode(x) for x in obj]}
    if isinstance(obj, list):
        return [_encode(x) for x in obj]
    if isinstance(obj, dict):
        return {"items": [[_encode(k), _encode(v)] for k, v in obj.items()]}
    if obj is None or type(obj) in (str, int, bool, float):
        return obj
    raise TypeError("Store plain data only")


def _decode(obj, depth=0):
    if depth > 20:
        raise ValueError("Invalid working state")

    def child(x):
        return _decode(x, depth + 1)

    if isinstance(obj, list):
        return [child(x) for x in obj]
    if isinstance(obj, dict):
        if set(obj) == {"tuple"}:
            return tuple(map(child, obj["tuple"]))
        if set(obj) == {"items"}:
            return {child(k): child(v) for k, v in obj["items"]}
        raise ValueError("Unknown schema")
    return obj


def serialize(ctx):
    """Retain bounded conversational data, never attachment buffers, paths or executable objects."""
    fields = {key: v for key, v in ctx.items() if key in FIELDS}
    if ctx.get("last_intent") == "subagents":
        for key in ("last_user_text", "last_reply", "last_text"):
            fields.pop(key, None)
    try:

        def encode():
            return json.dumps(
                _encode(fields),
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

        text = encode()
        if len(text.encode()) > MAX_SIZE:
            return ""
        return text
    except (ValueError, TypeError, RecursionError):
        return ""


def restore(text):
    if not text or len(text) > MAX_SIZE:
        return {}
    try:
        data = _decode(json.loads(text))
        if not isinstance(data, dict) or not set(data) <= FIELDS:
            return {}
        for key in (
            "notes",
            "places",
            "counts",
            "frames",
            "reasoning_state",
            "scene_memory",
            "people",
            "checkpoints",
        ):
            if not isinstance(data.get(key, {}), dict):
                return {}
        data.pop("media_specs", None)
        return data
    except (ValueError, TypeError, RecursionError, KeyError):
        return {}
