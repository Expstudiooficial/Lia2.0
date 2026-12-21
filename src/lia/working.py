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
    if ctx.get("last_intent") in ("music", "image", "subagents"):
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
        # Prefer conversation memory to undo stacks for unusually large projects.
        if len(text.encode()) > MAX_SIZE:
            return ""
        if "picture" in ctx or "song" in ctx:
            from .projects import pack_spec

            specs = {}
            fields["media_specs"] = specs
            for key, kind in (("picture", "image"), ("song", "music")):
                if ctx.get(key) is None:
                    continue
                specs[key] = pack_spec(ctx[key])
                candidate = encode()
                if len(candidate.encode()) <= MAX_SIZE:
                    text = candidate
                else:
                    del specs[key]
            for key, kind in (("picture", "image"), ("song", "music")):
                if key not in specs:
                    continue
                for action in ("undo", "redo"):
                    stack = kind + "_" + action
                    for obj in reversed(ctx.get(stack, [])[-4:]):
                        specs.setdefault(stack, []).insert(0, pack_spec(obj))
                        candidate = encode()
                        if len(candidate.encode()) > MAX_SIZE:
                            return text
                        text = candidate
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
        specs = data.pop("media_specs", None)
        if isinstance(specs, dict):
            from .projects import unpack_spec

            for name, kind, engine in (
                ("song", "music", "pulse"),
                ("picture", "image", "prism"),
            ):
                if name not in specs:
                    continue
                try:
                    if specs[name]["engine"] != engine:
                        continue
                    data[name] = unpack_spec(specs[name])
                    for action in ("undo", "redo"):
                        k = kind + "_" + action
                        data[k] = [
                            unpack_spec(v)
                            for v in specs.get(k, [])[-4:]
                            if v["engine"] == engine
                        ]
                except (
                    ValueError,
                    TypeError,
                    KeyError,
                    AttributeError,
                    RecursionError,
                ):
                    continue
        return data
    except (ValueError, TypeError, RecursionError, KeyError):
        return {}
