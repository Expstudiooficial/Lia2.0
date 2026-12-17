"""Generate Python dictionary aggregations from a bounded, revisable plan."""
from dataclasses import dataclass, replace
import re

FIELD = r"[A-Za-z_]\w{0,47}"
OP = r"sum|total|average|mean|min|max|minimum|maximum|median|count distinct|count unique|count"


@dataclass(frozen=True)
class Group:
    key: str
    op: str = ""
    field: str = ""
    skip: bool = False

    def render(self):
        if not self.op:
            return "Should I count rows or calculate a sum, average, median, minimum or maximum?"
        if not self.field and self.op != "count":
            return f"Which field should I use for the {self.op}?"
        lines = ["def summarize(rows):", "    result = {}"]
        if self.op == "average":
            lines.append("    counts = {}")
        lines.append("    for row in rows:")
        if self.skip:
            check = f"row.get({self.key!r}) is None"
            if self.op != "count":
                check += f" or row.get({self.field!r}) is None"
            lines.extend([f"        if {check}:", "            continue"])
        lines.append(f"        key = row[{self.key!r}]")
        if self.op == "count":
            lines.append("        result[key] = result.get(key, 0) + 1")
        else:
            lines.append(f"        value = row[{self.field!r}]")
            if self.op == "distinct":
                lines.append("        result.setdefault(key, set()).add(value)")
            elif self.op == "median":
                lines.append("        result.setdefault(key, []).append(value)")
            elif self.op in ("min","max"):
                lines.append(f"        result[key] = {self.op}(result.get(key, value), value)")
            else:
                lines.append("        result[key] = result.get(key, 0) + value")
        if self.op == "distinct":
            lines.append("    return {k: len(v) for k, v in result.items()}")
        elif self.op == "median":
            lines += ["    for key, values in result.items():",
                      "        values.sort()", "        mid = len(values) // 2",
                      "        result[key] = (values[mid] if len(values) % 2 else",
                      "                       (values[mid - 1] + values[mid]) / 2)",
                      "    return result"]
        elif self.op == "average":
            lines += ["        counts[key] = counts.get(key, 0) + 1",
                      "    return {k: total / counts[k] for k, total in result.items()}"]
        else:
            lines.append("    return result")
        return "```" + "python\n" + "\n".join(lines) + "\n```"


def grouping(message, state):
    raw = message.strip().rstrip(".!?")
    fresh = re.fullmatch(
        rf"(?:(?:please |can you |write (?:a )?|make (?:a )?)*)python (?:function to |code to |to )?"
        rf"group(?: (?:the )?{FIELD})? by ({FIELD})(.*)",raw,re.I)
    if fresh:
        plan = Group(fresh[1])
        rest = fresh[2].strip(" ,")
    elif isinstance(state, Group):
        plan = state
        rest = raw
    else:
        return None
    skip = re.search(r"\b(?:skip|ignore) (?:missing|null|incomplete)(?: (?:fields|values|rows|keys))?$",rest,re.I)
    if skip:
        plan = replace(plan,skip=True)
        rest = rest[:skip.start()].rstrip(" ,")
    operation = re.fullmatch(rf"(?:(?:and |then |use |calculate |the )*)({OP})(?: (?:of )?({FIELD}))?",re.sub(" instead$","",rest,flags=re.I),re.I)
    by = re.fullmatch(rf"(?:group )?by ({FIELD})(?: instead)?",rest,re.I)
    if re.fullmatch(r"(?:use )?strict mode", rest, re.I):
        plan = replace(plan,skip=False)
        return "Strict mode expects every required key.\n\n"+plan.render(), plan
    if operation:
        op = operation[1].lower()
        op = {"count distinct":"distinct","count unique":"distinct","total":"sum","mean":"average","maximum":"max","minimum":"min"}.get(op,op)
        if op == "count" and operation[2] and operation[2].lower() not in ("rows","items","records"):
            return "I can count rows in each group. Did you want a distinct count instead?", plan
        plan = replace(plan,op=op,field=plan.field if op=="count" else operation[2] or plan.field)
    elif by:
        plan = replace(plan,key=by[1])
    elif plan.op and not plan.field and plan.op!="count" and re.fullmatch(FIELD,rest):
        plan = replace(plan,field=rest)
    elif rest:
        if not fresh:
            return None
        return "Try one operation such as 'sum amount' or 'count rows'.", plan
    return plan.render(), plan


def diagnose(message):
    """Read the last exception and frame in a pasted Python traceback as text."""
    lines = message.strip().splitlines()
    if not lines or len(message)>16000:
        return None
    match = re.fullmatch(r"(IndexError|ZeroDivisionError|NameError|TypeError|AttributeError|ValueError|ModuleNotFoundError): (.+)",lines[-1])
    if not match:
        return None
    kind,detail = match.groups()
    frames = re.findall(r'File "[^"\n]+", line (\d+)',message)
    hint = f"Check line {frames[-1]}. " if frames else ""
    if kind == "IndexError" and "out of range" in detail:
        return hint+"The index is outside the sequence. Check its length before indexing. In a loop, use enumerate(items) to get valid positions."
    if kind == "ZeroDivisionError":
        return hint+"The divisor is zero. Decide what zero means for this calculation. For an optional ratio, use ratio = total / count if count else None."
    if kind == "NameError":
        name = re.search(r"name '(\w+)' is not defined",detail)
        if name:
            return hint+f"Check the spelling of {name[1]} and whether its assignment or import ran before this line."
    if kind == "ModuleNotFoundError":
        module = re.fullmatch(r"No module named '([\w.]+)'", detail)
        if module:
            return hint+f"The active interpreter couldn't import {module[1]}. Check sys.executable and verify the package or local module is available there."
    if "NoneType" in detail and kind in ("AttributeError","TypeError"):
        return hint+"A value is None where an object was expected. Trace its assignment and check for a missing return or a method like list.sort() that changes data in place."
    if kind == "ValueError" and "invalid literal for int()" in detail:
        return hint+"The input isn't a valid integer in the requested base. Inspect repr(value) and catch ValueError at the input boundary so you can report the bad value."
    if kind == "TypeError" and "'int'" in detail and "'str'" in detail and ("+" in detail or "concatenate" in detail):
        return hint+"You're mixing text and an integer. For addition, validate and convert the text with int(text). For display, use an f-string."
