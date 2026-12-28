"""One case is one complete request or dialogue with a single verdict."""

from dataclasses import dataclass
import re
import math
import json


@dataclass(frozen=True)
class Case:
    group: str
    conversation: str | tuple[str, ...]
    check: str
    expected: object

    @property
    def prompts(self):
        return (
            (self.conversation,)
            if isinstance(self.conversation, str)
            else self.conversation
        )


def number_in(text, value):
    for v in re.findall(
        r"(?<![\w.])-?\d+(?:\.\d+)?(?!\w|\.\d)", text.replace("−", "-")
    ):
        if math.isclose(float(v), value, abs_tol=0.00001, rel_tol=0.0000001):
            return True
    return False


def verdict(case, replies):
    """Check observable answers. No dependency on routing, templates or model internals."""
    text = replies[-1]
    expected = case.expected
    mode = case.check
    if mode == "exact":
        return text.strip() == expected
    if mode == "json":
        return json.loads(text) == expected
    if mode == "number":
        return number_in(text, expected)
    if mode == "contains":
        return all(s.casefold() in text.casefold() for s in expected)
    if mode == "pattern":
        return bool(re.search(expected, text, re.I | re.S))
    if mode == "terms":
        need, avoid = expected
        return all(re.search(s, text, re.I) for s in need) and not any(
            re.search(s, text, re.I) for s in avoid
        )
    if mode == "turns":
        return len(replies) == len(expected) and all(
            re.search(pattern, answer, re.I | re.S)
            for pattern, answer in zip(expected, replies)
        )
    if mode == "quantity":
        n, units = expected
        return number_in(text, n) and re.search(units, text, re.I) is not None
    raise ValueError(f"No validator for {mode}")
