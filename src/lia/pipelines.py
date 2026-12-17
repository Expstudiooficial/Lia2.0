"""Typed Python list operations. Only emit literals and closed operations."""
from dataclasses import dataclass, replace
import operator
import re

from .programming import run_python_safely

OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt,
       "<": operator.lt, "==": operator.eq, "!=": operator.ne}
WORDS = {"at least": ">=", "at most": "<=", "above": ">", "over": ">",
         "greater than": ">", "under": "<", "below": "<", "less than": "<"}
FIELD = r"[a-zA-Z_]\w{0,47}"


@dataclass(frozen=True)
class Pipeline:
    records: bool = False
    field: str = ""
    comparison: str = ""
    threshold: int = 0
    parity: str = ""
    transform: str = ""
    order: str = ""
    key: str = ""
    limit: int | None = None
    projection: str = ""
    tests: bool = False
    additional_filters: tuple = ()

    def example(self):
        """Reference output computed without evaluating generated source."""
        values = [self.threshold + i for i in (3, -1, 0, 1, 2, -2)]
        if self.records:
            numeric_fields = {self.field, self.key} | {f for f, _, _ in self.additional_filters}
            values = [{k: (n if k in numeric_fields else f"item{i}")
                       for k in sorted(numeric_fields | {self.projection} - {""}) if k}
                      for i, n in enumerate(values)]
        result = []
        for value in values:
            number = value[self.field] if self.field else value
            if self.comparison and not OPS[self.comparison](number, self.threshold):
                continue
            if any(not OPS[op](value[field] if field else value, threshold)
                   for field, op, threshold in self.additional_filters):
                continue
            if self.parity and (number % 2 == 0) != (self.parity == "even"):
                continue
            result.append(number ** 2 if self.transform == "square" else
                          number ** 3 if self.transform == "cube" else value)
        if self.order:
            result = sorted(result, key=operator.itemgetter(self.key) if self.key else None,
                            reverse=self.order == "desc")
        result = result[:self.limit]
        if self.projection:
            result = [row[self.projection] for row in result]
        return values, result

    def render(self):
        lines = ["def select_items(items):", "    result = []", "    for item in items:"]
        if self.comparison:
            lhs = f"item[{self.field!r}]" if self.field else "item"
            lines += [f"        if not ({lhs} {self.comparison} {self.threshold}):",
                      "            continue"]
        for field, op, threshold in self.additional_filters:
            lhs = f"item[{field!r}]" if field else "item"
            lines += [f"        if not ({lhs} {op} {threshold}):", "            continue"]
        if self.parity:
            lines += [f"        if item % 2 != {int(self.parity == 'odd')}:",
                      "            continue"]
        expr = {"square": "item * item", "cube": "item * item * item", "": "item"}[self.transform]
        lines.append(f"        result.append({expr})")
        if self.order:
            key = f"key=lambda row: row[{self.key!r}], " if self.key else ""
            lines.append(f"    result.sort({key}reverse={self.order == 'desc'})")
        if self.limit is not None:
            lines.append(f"    result = result[:{self.limit}]")
        lines.append(f"    return [row[{self.projection!r}] for row in result]"
                     if self.projection else "    return result")
        values, expected = self.example()
        checks = ["assert select_items([]) == []",
                  f"assert select_items({values!r}) == {expected!r}"]
        source = "\n".join(lines)
        suite = source + "\n\n" + "\n".join(checks)
        try:
            run = run_python_safely(suite)
        except (OSError, RuntimeError):
            status = "Checks unavailable on this device."
        else:
            if not run.ok:
                return "The example failed verification. What input and output should I target?"
            status = "Two example checks passed."
        note = ("Rows must contain the requested keys." if self.records
                else "Use numeric inputs.") + " The original list is preserved."
        return f"```python\n{suite if self.tests else source}\n```\n\n{note} {status}"


def pipeline_turn(raw, previous):
    raw = raw.strip(" .!?")
    small = "zero one two three four five six seven eight nine ten".split()
    raw = re.sub(r"\b(first|top|limit to) (" + "|".join(small) + r")\b",
                 lambda m: f"{m[1]} {small.index(m[2].lower())}", raw, flags=re.I)
    q = raw.lower()
    fresh = re.search(r"\b(python|function|script|code)\b", q)
    # Preserve the existing standalone sort and unique-list generators.
    if fresh and not re.search(r"\b(filter(?:s|ed|ing)?|where|above|below|under|over|odd|even|records?|rows?|dicts?|top|limit|descending|largest|smallest|highest|lowest|cube|square)\b", q):
        return None
    if fresh and re.search(r"\b(filter(?:s|ed|ing)?|sort(?:s|ed|ing)?|keep|select|extract|(?:even|odd) (?:numbers|integers|values)|top|largest|smallest|highest|lowest)\b", q):
        spec = Pipeline(records=bool(re.search(r"\b(records?|rows?|dicts?|dictionaries|objects?)\b", q)))
    elif isinstance(previous, Pipeline) and re.fullmatch(rf"(?:(?:and|also|by) )?{FIELD}\s*(?:>=|<=|==|!=|>|<)\s*-?\d{{1,12}}", q):
        spec = previous
    elif isinstance(previous, Pipeline) and re.fullmatch(rf"by {FIELD}", q):
        spec = previous
        raw = "sort " + raw
        if spec.limit is not None and not spec.order:
            raw += " descending"
    elif isinstance(previous, Pipeline) and re.search(
            r"\b(sort|order|ascending|descending|top|first|only|return|tests?|instead|square|cube|odd|even|limit|filter)\b", q):
        spec = previous
    else:
        return None
    if re.search(r"\b(or|not|don't|without|except)\b", q):
        return "I can combine positive conditions with 'and'. How should I handle the alternatives or exclusions?", previous
    comparisons = list(re.finditer(
        rf"(?:(\b{FIELD})\s*)?(>=|<=|!=|==|>|<|\b(?:{'|'.join(WORDS)})\b)\s*(-?\d{{1,12}})(?![\d.])",
        raw, re.I))
    if comparisons:
        filters = []
        for match in comparisons:
            key, op, n = match.groups()
            if spec.records and (not key or key.lower() in {"where", "with", "and", "records", "rows"}):
                return "Which field contains the number to compare?", previous
            filters.append((key if spec.records else "", WORDS.get(op.lower(), op), int(n)))
        if not fresh and re.match(r"\s*(?:and|also)\b", raw, re.I) and spec.comparison:
            spec = replace(spec, additional_filters=spec.additional_filters + tuple(filters))
        else:
            field, op, threshold = filters[0]
            spec = replace(spec, field=field, comparison=op, threshold=threshold,
                           additional_filters=tuple(filters[1:]))
    parity = re.search(r"\b(odd|even)\b", q)
    transform = re.search(r"\b(square|cube)d?\b", q)
    if spec.records and (parity or transform):
        return "Should I transform one field or return the entire row?", previous
    if parity:
        spec = replace(spec, parity=parity[1])
    if transform:
        spec = replace(spec, transform=transform[1])
    sort = re.search(rf"\b(?:sort(?:s|ed|ing)?|order(?:s|ed|ing)?) (?:them |it |the result )?by ({FIELD})", raw, re.I)
    if spec.records and not sort:
        sort = re.search(rf"\b(?:using |with )?(?:the )?({FIELD}) (?:key|field)\b", raw, re.I)
    if sort or re.search(r"\b(sort|sorted|ascending|descending|smallest|largest|highest|lowest|reverse order)\b", q):
        key = sort[1] if sort and spec.records else spec.key
        if spec.records and not key:
            return "Which field should I sort by?", spec
        spec = replace(spec, key=key, order="desc" if re.search(
            r"\b(descending|largest|highest|reverse)\b", q) else "asc")
    limit = re.search(r"\b(top|first|limit to|limit) (\d{1,5})\b", q)
    if limit:
        spec = replace(spec, limit=int(limit[2]))
        if limit[1] == "top" and not spec.order:
            if spec.records:
                return "Which numeric field should determine the top results?", spec
            spec = replace(spec, order="desc")
    projection = re.search(rf"\breturn (?:only |just )?(?:the )?({FIELD})$", raw.strip(" .!?"), re.I)
    if projection and spec.records and projection[1].lower() not in {"it", "them", "result", "results", "records", "rows"}:
        field = projection[1]
        spec = replace(spec, projection={"names": "name", "ids": "id", "emails": "email"}.get(field, field))
    if re.search(r"\btests?\b", q):
        spec = replace(spec, tests=True)
    if ("filter" in q or "where" in q) and not (spec.comparison or spec.parity):
        return "Which numeric filter should I use? For example, age >= 18.", spec
    if re.search(r"\b(largest|smallest|highest|lowest)\b", q) and not limit:
        count = re.search(r"\b(\d{1,5}) (?:largest|smallest|highest|lowest)\b", q)
        spec = replace(spec, limit=int(count[1]) if count else (spec.limit or 1))
    if spec.records and spec.key and re.search(rf"\b(?:highest|lowest|smallest|largest) {re.escape(spec.key)}s\b", raw, re.I):
        spec = replace(spec, projection=spec.key)
    if not any((spec.comparison, spec.order, spec.parity, spec.limit, spec.projection, spec.transform)):
        return None
    return spec.render(), spec
