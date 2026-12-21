"""Small code generators for aggregation requests with explicit schemas.

No database is connected. Identifiers come from closed lexical productions,
and JavaScript data literals are JSON-escaped. No generated code is run here.
"""

from __future__ import annotations
import re
import json
from .deliberation import Answer

IDENT = r"[A-Za-z_][A-Za-z_0-9]{0,47}"
RESERVED = set(
    "select where from by order limit group desc asc values join union drop having index case update delete insert table user primary key unique default create between into in then if end and or exists null as all distinct database add set on with foreign like left right full inner outer constraint count alter date timestamp view when check references not".split()
)
JS_RESERVED = set(
    "arguments eval break case catch class const continue debugger default delete do else enum export extends false finally for function if implements import in instanceof interface let new null package private protected public return static super switch this throw true try typeof var void while with yield await".split()
)
OPS = {
    "fewer than": "<",
    "less than": "<",
    "below": "<",
    "more than": ">",
    "above": ">",
    "over": ">",
    "at least": ">=",
    "at most": "<=",
    "exactly": "=",
}
INVERSE = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "=": "<>"}


def sql_name(s):
    return '"' + s + '"' if s.lower() in RESERVED else s


def grouped(raw, turn):
    text = re.sub(
        r"^(?:(?:could you|can you|please|give me|write|show me|generate|find|calculate|a|an|in|sql|sqlite|query|to|for|that|using|the)[ ,:]+){1,12}",
        "",
        raw,
        flags=re.I,
    )
    # First identify the filter on the aggregate rather than emitting WHERE.
    having = ""
    m = re.search(
        r"(?:,? (excluding|excluding all|omitting|exclude|keeping|including|only|with|keep) (?:[\w]+ )?(?:with )?("
        + ("|".join(OPS))
        + r") (\d{1,8})(?: rows?| records?| entries| times)?)$",
        text,
        re.I,
    )
    if m:
        op = OPS[m[2].lower()]
        if m[1].lower().startswith(("exclu", "omitt")):
            op = INVERSE[op]
        having = f"\nHAVING COUNT(*) {op} {int(m[3])}"
        text = text[: m.start()]
    measure = rf"(?:count(?: of)?(?: the)? (?:rows|records|entries|items)|(?:sum|total|average|mean|min|max|minimum|maximum)(?: of)? ({IDENT}))"
    front = re.fullmatch(
        rf"{measure} (?:per|by|for each|grouped by) ({IDENT}) (?:in|from|of) (?:the )?(?:table )?({IDENT})",
        text,
        re.I,
    )
    back = re.fullmatch(
        rf"{measure} (?:in|from|of) (?:the )?(?:table )?({IDENT}) (?:per|by|for each|grouped by) ({IDENT})",
        text,
        re.I,
    )
    if not (front or back):
        return
    col, group, table = (front or back).groups()
    if back:
        table, group = group, table
    group, table = map(sql_name, (group, table))
    fn = {
        "sum": "SUM",
        "total": "SUM",
        "average": "AVG",
        "mean": "AVG",
        "min": "MIN",
        "minimum": "MIN",
        "max": "MAX",
        "maximum": "MAX",
        "count": "COUNT",
    }[text.lower().split()[0]]
    expression = f"{fn}({sql_name(col) if col else '*'})"
    query = f"SELECT {group}, {expression} AS aggregate_value\nFROM {table}\nGROUP BY {group}{having};"
    turn.charge(4 + bool(having))
    detail = "One row per group."
    if having:
        detail += " HAVING filters the groups by row count after aggregation."
    detail += " Check the table and column names against your schema before running it."
    snippet = f"```sql\n{query}\n```"
    return Answer(snippet + "\n\n" + detail, "how_to_code", 0.9, (detail,), snippet)


def array_count(raw, turn):
    m = re.fullmatch(
        rf"(?:(?:please|could you|can you|write|create|give me|build|show me|generate|a|an|in|using|javascript|js|array)[ ,:]+){{1,12}}function(?: (?:called|named) ({IDENT}))? (?:that |to |which )?counts? (?:the )?(?:(?:number of )?(?:occurrences|instances) of )?(?:'([^'\n]{{0,64}})'|\"([^\"\n]{{0,64}})\"|(-?\d{{1,12}})|(?:matching )?(?:values?|items?|elements?)) in (?:an? |the )?(?:array|list)(?: (case insensitively|ignoring case))?",
        raw,
        re.I,
    )
    if not m:
        return
    name = m[1] or "countMatches"
    if name in JS_RESERVED or name.startswith("__"):
        return Answer(
            "Choose a JavaScript function name that isn't a reserved word.",
            "clarify",
            0.25,
        )
    literal = next((x for x in (m[2], m[3]) if x is not None), None)
    parameter = literal is None and m[4] is None
    target = (
        "target"
        if parameter
        else (
            str(int(m[4]))
            if m[4] is not None
            else json.dumps(literal).replace("`", "\\u0060")
        )
    )
    args = "items, target" if parameter else "items"
    equality = f"item === {target}"
    if m[5]:
        if m[4] is not None:
            return Answer(
                "Case matching applies to text. Should I count numbers or strings?",
                "clarify",
                0.28,
            )
        equality = f'typeof item === "string" && typeof {target} === "string" && item.toLowerCase() === {target}.toLowerCase()'
    src = f"function {name}({args}) {{\n  let count = 0;\n  for (const item of items) {{\n    if ({equality}) count++;\n  }}\n  return count;\n}}"
    snippet = f"```javascript\n{src}\n```"
    turn.charge(3)
    detail = "One pass through the array. The original items stay in order. I haven't run this JavaScript."
    return Answer(snippet + "\n\n" + detail, "how_to_code", 0.9, (detail,), snippet)


def aggregate_request(message, turn):
    if len(message) > 390 or "\n" in message:
        return
    raw = " ".join(message.strip(" .!?").split())
    if re.search(r"\b(?:sqlite|sql)\b", raw, re.I):
        return grouped(raw, turn)
    if re.search(r"\b(?:javascript|js)\b", raw, re.I):
        return array_count(raw, turn)
