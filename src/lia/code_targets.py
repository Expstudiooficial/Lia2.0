"""Language targets for ordered list programs. Never evaluate user text here."""

from __future__ import annotations

import json
import keyword
import re
from .group_queries import JS_RESERVED

IDENT = r"[A-Za-z][A-Za-z_0-9]{0,62}"
SHADOWED = set(
    "abs min max dict str zip list sorted set len sum range int float bool any all enumerate ValueError map print math round reversed Array Set String Number Math JSON console".split()
)


def identifier(raw, default):
    m = re.search(
        r"\b(?:function|method|func|routine)\s+(?:called|named|with (?:the )?name)\s+([^\s(:.,]+)",
        raw,
        re.I,
    )
    if not m:
        return default
    return checked_name(m[1])


def checked_name(name):
    if (
        not re.fullmatch(IDENT, name)
        or keyword.iskeyword(name)
        or name in JS_RESERVED
        or name in SHADOWED
    ):
        raise ValueError(
            "Choose a function name that starts with a letter and doesn't shadow a language keyword or built-in."
        )
    return name


def language(q, default="python"):
    if re.search(
        r"\b(?:typescript|rust|java(?! script)|php|ruby|go(?:lang)?|csharp|swift|kotlin|scala|lua|dart|bash|powershell|perl|zig)\b|\bc(?:\+\+|#)",
        q,
    ):
        return None
    if re.search(r"\b(?:js|javascript|java script|node\.?js)\b", q):
        return "javascript"
    if re.search(r"\b(?:python|py)\b", q):
        return "python"
    return default


def javascript(steps, name, kind):
    """Compile the same validated plan as Python, with JS array semantics."""
    from .sequence_program import compile_program, COMPARE

    compile_program(steps)
    checked_name(name)
    lines = [f"function {name}(items) {{", "  let values = Array.from(items);"]
    for op, k in steps:
        expr = {
            "unique": "[...new Set(values)]",
            "sort": (
                "values.sort((a, b) => a - b)" if kind == "numeric" else "values.sort()"
            ),
            "descending": (
                "values.sort((a, b) => b - a)"
                if kind == "numeric"
                else "values.sort().reverse()"
            ),
            "reverse": "values.reverse()",
            "alphabetical": "values.sort((a, b) => { const x = a.toLowerCase(), y = b.toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; })",
            "by_length": "values.sort((a, b) => Array.from(a).length - Array.from(b).length)",
            "take": f"values.slice(0, {k})",
            "drop": f"values.slice({k})",
            "tail": f"values.slice(-{k})" if k else "[]",
            "window": f"Array.from({{ length: Math.max(0, values.length - {k} + 1) }}, (_, i) => values.slice(i, i + {k}))",
            "chunk": f"Array.from({{ length: Math.ceil(values.length / {k}) }}, (_, i) => values.slice(i * {k}, (i + 1) * {k}))",
            "differences": "values.slice(1).map((v, i) => v - values[i])",
            "min": "values.length ? values.reduce((a, b) => a < b ? a : b) : null",
            "max": "values.length ? values.reduce((a, b) => a > b ? a : b) : null",
            "sum": "values.reduce((a, b) => a + b, 0)",
            "product": "values.reduce((a, b) => a * b, 1)",
            "mean": "values.length ? values.reduce((a, b) => a + b, 0) / values.length : null",
            "count": "values.length",
        }.get(op)
        if op == "running_sum":
            lines.append("  { let sum = 0; values = values.map(v => (sum += v)); }")
            continue
        transform = {
            "strip": "v.trim()",
            "lower": "v.toLowerCase()",
            "upper": "v.toUpperCase()",
            "lengths": "Array.from(v).length",
            "absolute": "Math.abs(v)",
            "negate": "-v",
            "scale": f"v * {k}",
            "offset": f"v + ({k})",
            "double": "v * 2",
            "square": "v ** 2",
            "cube": "v ** 3",
        }.get(op)
        if transform:
            expr = f"values.map(v => {transform})"
        predicate = {
            "positive": "v > 0",
            "negative": "v < 0",
            "odd": "v % 2 !== 0",
            "even": "v % 2 === 0",
            "divisible": f"v % {k} === 0",
            "nonempty": "v.length > 0",
        }.get(op)
        if op in COMPARE:
            symbol = {"==": "===", "!=": "!=="}.get(op, op)
            predicate = f"v {symbol} {k}"
        if predicate:
            expr = f"values.filter(v => {predicate})"
        if not expr:
            raise ValueError(f"I can't translate {op} to JavaScript precisely.")
        lines.append("  values = " + expr + ";")
    return "\n".join(lines + ["  return values;", "}"])


def code_checks(lang, name, pairs):
    """Show assertions for supplied examples or small representative cases."""
    lines = []
    for xs, out in pairs:
        if len(xs) > 20:
            continue
        if lang == "python":
            lines.append(f"assert {name}({xs!r}) == {out!r}")
        else:
            args = json.dumps(xs, ensure_ascii=True).replace(chr(96), r"\u0060")
            target = json.dumps(out, ensure_ascii=True).replace(chr(96), r"\u0060")
            lines.append(
                f"console.assert(JSON.stringify({name}({args})) === JSON.stringify({target}));"
            )
    return "\n".join(lines)
