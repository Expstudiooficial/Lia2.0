"""Generate Python converters over a small, validated table-plan vocabulary.

The generated CLI writes a new file only. Validation runs the pure in-memory
portion on synthetic records and never accesses a user's input or output file.
"""

from __future__ import annotations

import csv
import io
import json
import re
from .deliberation import Answer

FORMATS = ("jsonl", "ndjson", "csv", "json", "tsv")
TYPES = re.compile(r"\b(" + "|".join(FORMATS) + r")\b", re.I)
FIELD = r"[A-Za-z_][A-Za-z0-9_]{0,40}"
OPS = {">", ">=", "<", "<=", "==", "!="}
SEP = {"csv": ",", "tsv": "\t"}

READ_TABLE = """    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=SEP_IN, strict=True)
    fields = reader.fieldnames or []
    if len(set(fields)) != len(fields) or not all(fields):
        raise ValueError("Column names must be nonempty and unique")
    rows = list(reader)
    if any(None in r or None in r.values() for r in rows):
        raise ValueError("A row does not match the header")"""
READ_JSON = """    rows = json.loads(text)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected a JSON array of objects")"""
READ_LINES = """    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected one JSON object per line")"""
WRITE_TABLE = """    fields = list(dict.fromkeys(key for row in rows for key in row))
    if not fields:
        return ""
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=SEP_OUT)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                         for k, v in row.items()})
    return stream.getvalue()"""
WRITE_JSON = '''    return json.dumps(rows, indent=2, ensure_ascii=False, allow_nan=False) + "\\n"'''
WRITE_LINES = """    return "".join(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\\n"
                   for row in rows)"""

CLI = """if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    with args.source.open(encoding="utf-8-sig", newline="") as src:
        result = convert(src.read())
    with args.destination.open("x", encoding="utf-8", newline="") as dst:
        dst.write(result)"""


def compile_flow(plan):
    src, dst = plan["source"], plan["destination"]
    if src not in FORMATS or dst not in FORMATS:
        raise ValueError("Unknown format")
    names = plan.get("names", [])
    order = plan.get("order")
    condition = plan.get("where")
    if len(names) > 16:
        raise ValueError("Too many fields")
    for field in [
        *names,
        *([order] if order else []),
        *([condition[0]] if condition else []),
    ]:
        if not re.fullmatch(FIELD, field):
            raise ValueError("Invalid column name")
    lines = ["import csv", "import io", "import json", "", "", "def convert(text):"]
    lines.append(
        READ_TABLE.replace("SEP_IN", repr(SEP[src]))
        if src in SEP
        else READ_JSON if src == "json" else READ_LINES
    )
    if condition:
        key, op, threshold = condition
        if op not in OPS or type(threshold) != int or abs(threshold) > 10**10:
            raise ValueError("Invalid comparison")
        lines.append(
            f"    rows = [row for row in rows if float(row[{key!r}]) {op} {threshold}]"
        )
    if order:
        exp = f"row[{order!r}]"
        if plan.get("numeric"):
            exp = f"float({exp})"
        lines.append(
            f"    rows.sort(key=lambda row: {exp}, reverse={bool(plan.get('descending'))})"
        )
    if names:
        lines.extend(
            [
                f"    columns = {tuple(names)!r}",
                "    rows = [{key: row[key] for key in columns} for row in rows]",
            ]
        )
    lines.append(
        WRITE_TABLE.replace("SEP_OUT", repr(SEP[dst]))
        if dst in SEP
        else WRITE_JSON if dst == "json" else WRITE_LINES
    )
    return "\n".join(lines)


def dump(kind, rows):
    if kind == "json":
        return json.dumps(rows, ensure_ascii=False)
    if kind in SEP:
        dest = io.StringIO(newline="")
        w = csv.writer(dest, delimiter=SEP[kind])
        if rows:
            w.writerow(rows[0].keys())
            w.writerows(r.values() for r in rows)
        return dest.getvalue()
    return "\n".join(map(json.dumps, rows))


def load(kind, text):
    if kind == "json":
        return json.loads(text)
    if kind in SEP:
        return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=SEP[kind]))
    return list(map(json.loads, text.splitlines()))


def verify(plan, turn):
    src = compile_flow(plan)
    compile(src + "\n\n" + CLI, "<generated record command>", "exec", dont_inherit=True)
    # Only closed stdlib code from compile_flow, with validated literal field names.
    env = {}
    exec(compile(src, "<in-memory record converter>", "exec", dont_inherit=True), env)
    order = plan.get("order")
    cond = plan.get("where")
    names = plan.get("names", [])
    keys = list(
        dict.fromkeys(
            (names or ["item"])
            + ["sample"]
            + ([order] if order else [])
            + ([cond[0]] if cond else [])
        )
    )
    rows = []
    for i, txt in enumerate(['Žilina, "west"', "text\nnext line", "✨", ""]):
        row = {k: txt for k in keys}
        if order:
            row[order] = str([5, 12, 100, 6][i])
        if cond:
            row[cond[0]] = str(cond[2] + i - 2)
        rows.append(row)
    for data in ([], rows[:1], rows, rows[::-1]):
        turn.charge()
        actual = load(plan["destination"], env["convert"](dump(plan["source"], data)))
        expected = list(data)
        if cond:
            from .sequence_program import COMPARE

            k, op, limit = cond
            expected = [r for r in expected if COMPARE[op](int(r[k]), limit)]
        if order:
            expected = sorted(
                expected,
                key=lambda row: (int if plan.get("numeric") else str)(row[order]),
                reverse=plan.get("descending", False),
            )
        if names:
            expected = [{k: row[k] for k in names} for row in expected]
        if expected != actual:
            raise ValueError("Output records did not match")
    turn.event(
        "verify", "Compiled the CLI and checked four in-memory record conversions"
    )
    return src


def flow(raw, prior, state, turn):
    if len(raw) > 1000 or "\n" in raw:
        return
    q = re.sub(r"\bjson lines\b", "JSONL", raw.strip(" .!?"), flags=re.I)
    hits = list(TYPES.finditer(q))
    plan = prior.get("table")
    if not hits and not plan:
        return
    if re.search(
        r"\b(excel|xlsx|node|javascript|php|ruby|java|typescript|rust|shell|bash|pandas|sql|xml|yaml|web|curl|what is|what's|difference|vs)\b",
        q,
        re.I,
    ):
        return
    if len(hits) >= 2 and re.search(
        r"\b(?:python|script|function|program|code|utility|converter|command line|cli|convert)\b",
        q,
        re.I,
    ):
        if len(hits) != 2:
            return Answer(
                "Which format is the input and which is the output?", "clarify", 0.25
            )
        source, target = [m[0].lower() for m in hits]
        if re.search(r"\bfrom\b", q[hits[0].end() : hits[1].start()], re.I):
            source, target = target, source
        plan = {"source": source, "destination": target}
    elif plan and re.search(
        r"^(?:(?:now|actually|please|also|and|can you|instead) )*(?:only|keep|use|sort|order|filter|where|convert|read|output|write|save|change|show|add|export|make|include|just|how|explain)\b",
        q,
        re.I,
    ):
        plan = dict(plan)
        if len(hits) == 1:
            plan[
                "source" if re.search("read|input|from", q, re.I) else "destination"
            ] = hits[0][0].lower()
        elif not re.search(
            r"\b(only|keep|columns?|fields?|rows?|sort|order|where|filter|how do i run|test|explain)\b",
            q,
            re.I,
        ):
            return
    else:
        return
    turn.select(3)
    if re.search(
        r"\b(group|merge|sum|average|mean|join|exclude|skip|remove|ignore|overwrite|append|gzip|stream|streaming|nested|deduplicate|without|except|don't|do not)\b",
        q,
        re.I,
    ):
        state["table"] = plan
        return Answer(
            "I can read, filter, sort, select columns and write a new file. Which of those operations should the first version perform?",
            "clarify",
            0.25,
        )
    projected = re.search(
        rf"\b(?:keep(?: only)?|select|include only|only (?:the )?)(?: the)?(?: columns?| fields?)?\s+((?:{FIELD},\s*)*{FIELD}(?: and {FIELD})?)(?: (?:columns?|fields?))?(?=$|[,.;]| and (?:filter|sort|order|save|write))",
        q,
        re.I,
    )
    if projected:
        keys = re.split(r",\s*| and ", projected[1])
        if any(
            k.lower()
            in ("the", "only", "rows", "fields", "columns", "and", "sort", "order")
            for k in keys
        ):
            return Answer("Which column names should be included?", "clarify", 0.2)
        plan["names"] = list(dict.fromkeys(keys))
    where = re.search(
        rf"\b({FIELD})\s*(>=|<=|==|!=|>|<|above |below |at least |at most )\s*(-?\d{{1,10}})(?![.\d])",
        q,
        re.I,
    )
    if where:
        op = where[2].lower().strip()
        plan["where"] = (
            where[1],
            {"above": ">", "below": "<", "at least": ">=", "at most": "<="}.get(op, op),
            int(where[3]),
        )
    order = re.search(
        rf"\b(?:sort|order)(?: (?:it|them|rows|the rows|the results?|numerically))? by ({FIELD})",
        q,
        re.I,
    )
    if order:
        plan.update(
            order=order[1],
            numeric=bool(re.search("numeric", q, re.I)),
            descending=bool(re.search("desc|largest|highest|decreasing", q, re.I)),
        )
    if (
        re.search(r"\b(?:where|filter)\b", q, re.I)
        and not where
        or re.search(r"\b(?:sort|order)\b", q, re.I)
        and not order
    ):
        state["table"] = plan
        return Answer(
            "Which field should I use? For instance, “filter where score >= 10” or “sort by name”.",
            "clarify",
            0.25,
        )
    if (
        re.search(r"\b(?:columns|fields)\b", q, re.I)
        and not projected
        and not plan.get("names")
    ):
        state["table"] = plan
        return Answer(
            "Give the exact column names, for example “keep only id, name”.",
            "clarify",
            0.25,
        )
    try:
        src = verify(plan, turn)
    except (ValueError, TypeError, SyntaxError, KeyError):
        return Answer(
            "The generated converter failed verification. Which input columns should it expect?",
            "clarify",
            0.2,
        )
    state["table"] = plan
    code = src + "\n\n\n" + CLI
    a, b = plan["source"], plan["destination"]
    note = f"Save this as `convert.py`, then run `python convert.py input.{a} output.{b}`. The destination must be new. It fits the table in memory."
    if a in SEP:
        note += " It reads cells as strings."
    else:
        note += " It expects flat objects with named fields."
    if plan.get("order") and not plan.get("numeric"):
        note += " Sort keys use their original types."
    if b in SEP:
        note += (
            " Check untrusted cell values before opening the output in a spreadsheet."
        )
    return Answer(
        f"```python\n{code}\n```\n\n{note} Four conversion checks passed.",
        "how_to_code",
        0.89,
        (
            f"Compiled {a.upper()} → {b.upper()} with a non-overwriting output CLI.",
            "Compared decoded rows on empty, single, mixed and reversed inputs.",
        ),
        f"```python\n{code}\n```",
    )
