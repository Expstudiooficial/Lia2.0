"""Small program synthesis over ordered list operations and example pairs.

The search interprets closed operations on plain values, memoising equivalent
observations. Only the trusted compiler's own code is ever run by the verifier.
"""

from __future__ import annotations
import ast
import builtins
from collections import deque
import operator
import re

from .deliberation import Answer, LimitReached
from . import code_targets

COMPARE = {
    ">": operator.gt,
    "<": operator.lt,
    ">=": operator.ge,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}
OPS = (
    "unique",
    "sort",
    "descending",
    "reverse",
    "positive",
    "negative",
    "even",
    "odd",
    "square",
    "double",
    "absolute",
    "negate",
    "differences",
    "running_sum",
    "strip",
    "lower",
    "upper",
    "casefold",
    "nonempty",
    "lengths",
    "alphabetical",
    "by_length",
    "cube",
    "sum",
    "count",
    "min",
    "max",
    "mean",
    "product",
)
NUMERIC = set(
    "positive negative even odd square double absolute negate cube sum mean product differences running_sum".split()
)
TEXT = set("strip lower upper casefold nonempty lengths alphabetical by_length".split())
PARAMS = set(
    (
        "take",
        "tail",
        "drop",
        "scale",
        "offset",
        "chunk",
        "window",
        "divisible",
        *COMPARE,
    )
)
TERMINAL = {"sum", "count", "min", "max", "mean", "product"}
# Every emitted identifier or instruction is chosen from this module's grammar.
SAFE = {
    k: getattr(builtins, k)
    for k in (
        "len",
        "sorted",
        "list",
        "dict",
        "abs",
        "min",
        "max",
        "sum",
        "range",
        "zip",
        "str",
    )
}
NUMBER = r"-?\d{1,8}(?![.\d])"


def apply(values, step):
    op, x = step
    if op == "divisible":
        return [v for v in values if v % x == 0]
    if op in COMPARE:
        return [v for v in values if COMPARE[op](v, x)]
    if op == "unique":
        return list(dict.fromkeys(values))
    if op == "sort":
        return sorted(values)
    if op == "descending":
        return sorted(values, reverse=True)
    if op == "reverse":
        return list(reversed(values))
    if op == "take":
        return values[:x]
    if op == "tail":
        return values[-x:] if x else []
    if op == "drop":
        return values[x:]
    if op == "chunk":
        return [values[i : i + x] for i in range(0, len(values), x)]
    if op == "window":
        return [values[i - x : i] for i in range(x, len(values) + 1)]
    if op == "even":
        return [v for v in values if v % 2 == 0]
    if op == "odd":
        return [v for v in values if v % 2]
    if op == "positive":
        return [v for v in values if v > 0]
    if op == "negative":
        return [v for v in values if v < 0]
    if op == "nonempty":
        return list(filter(bool, values))
    if op == "alphabetical":
        return sorted(values, key=str.casefold)
    if op == "by_length":
        return sorted(values, key=len)
    if op == "lengths":
        return list(map(len, values))
    if op == "running_sum":
        total = 0
        out = []
        for v in values:
            total += v
            out.append(total)
        return out
    if op == "differences":
        return [values[i] - values[i - 1] for i in range(1, len(values))]
    if op == "count":
        return len(values)
    if op == "min":
        return min(values, default=None)
    if op == "max":
        return max(values, default=None)
    if op == "sum":
        return sum(values)
    if op == "mean":
        return sum(values) / len(values) if values else None
    if op == "product":
        total = 1
        for v in values:
            total *= v
        return total
    function = {
        "strip": str.strip,
        "upper": str.upper,
        "lower": str.lower,
        "casefold": str.casefold,
        "scale": lambda v: v * x,
        "offset": lambda v: v + x,
        "square": lambda v: v * v,
        "cube": lambda v: v * v * v,
        "double": lambda v: v + v,
        "absolute": abs,
        "negate": operator.neg,
    }
    return list(map(function[op], values))


def compile_program(steps):
    """Emit only closed expressions. Parameters are bounded plain integers."""
    if len(steps) > 18:
        raise ValueError("Too many operations")
    lines = ["def select_items(items):", "    values = list(items)"]
    for i, (op, k) in enumerate(steps):
        if op not in (*OPS, *PARAMS) or type(k) != int or abs(k) > 10**8:
            raise ValueError("Unsupported operation")
        if op in ("take", "tail", "drop", "window", "chunk") and (
            k < 0 or (not k and op in ("window", "chunk"))
        ):
            raise ValueError("Invalid size")
        if op in TERMINAL | {"window", "chunk"} and i != len(steps) - 1:
            raise ValueError("Apply reductions last")
        if op == "running_sum":
            lines += [
                "    total = 0",
                "    for index in range(len(values)):",
                "        total += values[index]",
                "        values[index] = total",
            ]
            continue
        if op == "product":
            lines += [
                "    total = 1",
                "    for value in values:",
                "        total *= value",
                "    return total",
            ]
            break
        predicates = {
            "even": "v % 2 == 0",
            "odd": "v % 2 != 0",
            "positive": "v > 0",
            "negative": "v < 0",
            "nonempty": "v",
        }
        transforms = {
            "strip": "v.strip()",
            "lower": "v.lower()",
            "upper": "v.upper()",
            "casefold": "v.casefold()",
            "lengths": "len(v)",
            "absolute": "abs(v)",
            "negate": "-v",
            "scale": f"v * {k}",
            "offset": f"v + ({k})",
            "double": "v * 2",
            "square": "v ** 2",
            "cube": "v ** 3",
        }
        expr = {
            "unique": "list(dict.fromkeys(values))",
            "sort": "sorted(values)",
            "descending": "sorted(values, reverse=True)",
            "reverse": "values[::-1]",
            "alphabetical": "sorted(values, key=str.casefold)",
            "by_length": "sorted(values, key=len)",
            "take": f"values[:{k}]",
            "drop": f"values[{k}:]",
            "tail": f"values[-{k}:]" if k else "[]",
            "window": f"[values[i:i + {k}] for i in range(len(values) - {k} + 1)]",
            "chunk": f"[values[i:i + {k}] for i in range(0, len(values), {k})]",
            "differences": "[b - a for a, b in zip(values, values[1:])]",
            "min": "min(values, default=None)",
            "max": "max(values, default=None)",
            "count": "len(values)",
            "sum": "sum(values)",
            "mean": "sum(values) / len(values) if values else None",
        }.get(op)
        if op in transforms:
            expr = f"[{transforms[op]} for v in values]"
        if op == "divisible":
            if k == 0:
                raise ValueError("Nonzero divisor required")
            expr = f"[v for v in values if v % {k} == 0]"
        if op in COMPARE or op in predicates:
            condition = predicates.get(op, f"v {op} {k}")
            expr = f"[v for v in values if {condition}]"
        if not expr:
            raise ValueError("Unrecognised expression")
        lines.append("    values = " + expr)
    else:
        lines.append("    return values")
    return "\n".join(lines)


def bounded(values):
    data = values if type(values) == list else [values]
    return len(data) <= 128 and all(
        x is None
        or type(x) in (str, int, float)
        and (len(x) <= 300 if type(x) == str else abs(x) < 10**64)
        for x in data
    )


def evaluate(steps, data):
    if not bounded(data):
        raise ValueError("Input too large")
    result = list(data)
    for op, k in steps:
        result = apply(result, (op, k))
        if op not in ("chunk", "window") and not bounded(result):
            raise ValueError("Example result too large")
    return result


def examples(steps, kind, pairs=()):
    if kind == "text":
        cases = [
            [],
            [""],
            [" Zebra ", "cat", "Cat", "ß", "ss", "", " dog", "cat"],
            ["apple", "a", "lime", "pea"],
        ]
    else:
        thresholds = [k + d for op, k in steps if op in COMPARE for d in (-1, 0, 1)]
        cases = [
            [],
            [0],
            [5, 5, -4, 3, 8, 2, 2, 11, -7, 8, 12, 4, 0],
            [-8, -7, 9, 13, 6, 6] + thresholds,
            list(range(35, 0, -1)),
        ]
    return list(pairs) + [(data, evaluate(steps, data)) for data in cases]


def verify(steps, kind, pairs, turn):
    """Interpret a plan and run its separately compiled implementation on plain data.

    No source text, identifiers, examples, object instances or callable values from
    the user enter compile_program. This isn't a sandbox for running pasted code.
    """
    src = compile_program(steps)
    scope = {"__builtins__": SAFE}
    tests = examples(steps, kind, pairs)
    exec(compile(src, "<closed list compiler>", "exec", dont_inherit=True), scope)
    for data, target in tests:
        turn.charge()
        actual = scope["select_items"](list(data))
        if actual != target:
            raise ValueError("Generated program failed a check")
    turn.event(
        "verify", f"Ran {len(tests)} compiled Python checks including empty input"
    )
    return src, tests


def propose(pairs, kind, turn):
    """Breadth-first search with observational equivalence, restricted to short programs."""
    starts = tuple(tuple(a) for a, b in pairs)
    targets = tuple(tuple(b) if type(b) == list else b for a, b in pairs)
    cap = min((2, 3, 4, 5)[turn.verification], turn.budget.max_depth)
    queue = deque([(starts, (), kind)])
    visited = {starts}
    matches = []
    constants = sorted(
        {
            abs(n)
            for a, b in pairs
            for n in (len(a), len(b) if type(b) == list else 1)
            if 0 < n < 12
        }
    )
    primitives = [
        (op, 0) for op in OPS if (op in TERMINAL) == (type(targets[0]) != tuple)
    ]
    if type(targets[0]) != tuple:
        primitives += [(op, 0) for op in OPS if op not in TERMINAL]
    primitives.extend((op, n) for n in constants for op in ("take", "tail", "drop"))
    turn.event("synthesize", "Comparing list programs on supplied examples")
    while queue:
        signature, prefix, typ = queue.popleft()
        if len(prefix) >= cap or matches and len(prefix) >= len(matches[0]):
            break
        for candidate in primitives:
            op, k = candidate
            if (typ == "text" and op in NUMERIC) or (typ == "numeric" and op in TEXT):
                continue
            turn.charge(
                depth=len(prefix) + 1,
                bytes_used=len(visited) * (320 + 20 * sum(len(a) for a, _ in pairs)),
            )
            obs = []
            for a in signature:
                value = apply(list(a), candidate)
                if not bounded(value):
                    break
                obs.append(tuple(value) if type(value) == list else value)
            if len(obs) != len(pairs):
                continue
            key = tuple(obs)
            steps = prefix + (candidate,)
            if key == targets:
                matches.append(steps)
                if len(matches) == 3:
                    return matches
            elif op not in TERMINAL and key not in visited:
                visited.add(key)
                queue.append((key, steps, "numeric" if op == "lengths" else typ))
    return matches


def parse_pairs(raw):
    pairs = []
    for m in re.finditer(
        r"(\[[^\[\]\n]{0,300}\])\s*(?:->|=>|→|becomes|maps to)\s*(\[[^\[\]\n]{0,300}\]|-?\d+(?:\.\d+)?)",
        raw,
    ):
        try:
            a, b = map(ast.literal_eval, m.groups())
        except (ValueError, SyntaxError, RecursionError):
            return []
        if not bounded(a) or not bounded(b) or len(a) > 32:
            return []
        pairs.append((a, b))
    return pairs if len(pairs) <= 8 else []


def description(steps):
    return " → ".join(
        op.replace("_", " ") + (f" {x}" if op in PARAMS else "") for op, x in steps
    )


def respond(
    steps,
    kind,
    state,
    turn,
    pairs=(),
    tests=False,
    hypothesis=False,
    extra="",
    *,
    lang="python",
    name="select_items",
):
    try:
        src, cases = verify(steps, kind, pairs, turn)
        code_targets.checked_name(name)
        if lang == "javascript":
            src = code_targets.javascript(steps, name, kind)
        else:
            src = src.replace("def select_items(", f"def {name}(", 1)
            ast.parse(src)
    except (ValueError, TypeError, OverflowError):
        return Answer(
            "The proposed operations didn't pass my checks. Can you give one representative input and its expected output?",
            "clarify",
            0.2,
        )
    state["sequence"] = {
        "steps": steps,
        "kind": kind,
        "lang": lang,
        "name": name,
        "pairs": list(pairs),
        "guess": hypothesis,
    }
    code = src + ("\n\n" + code_targets.code_checks(lang, name, cases) if tests else "")
    target = " Python plan" if lang == "javascript" else ""
    if target:
        turn.event(
            "compile",
            "Emitted JavaScript from the checked list plan. JavaScript was not run.",
        )
    note = (
        ("One possible rule is " if hypothesis else "Operations in order · ")
        + description(steps)
        + "."
    )
    block = f"```{lang}\n{code}\n```"
    verification = f"{len(cases)}{target} checks passed."
    if target:
        verification += " I haven't run the JavaScript."
    return Answer(
        f"{block}\n\n{note} {verification}" + extra,
        "how_to_code",
        0.63 if hypothesis else (0.87 if target else 0.94),
        (note, f"Executed {len(cases)} checks on closed generated Python source."),
        block,
    )


def sequence_request(raw, q, prior, state, turn):
    if len(q) > 2000:
        return
    plan = prior.get("sequence")
    request = re.search(
        r"\b(?:python|javascript|js|code|function|algorithm|program|implement|infer|pattern)\b",
        q,
    )
    if not (request or plan):
        return
    lang = code_targets.language(q, plan.get("lang", "python") if plan else "python")
    if not lang:
        return
    try:
        default = "selectItems" if lang == "javascript" else "select_items"
        name = code_targets.identifier(raw, default)
    except ValueError as exc:
        return Answer(str(exc), "clarify", 0.24)
    # Protect literal identifiers from the operation grammar. A function
    # called 'take' must not become an extra slicing instruction.
    q = re.sub(
        r"\b(function|method|func|routine) (?:named|called|with (?:the )?name) \w+",
        r"\1",
        q,
    )
    if plan and re.fullmatch(
        r"(?:now |actually |please |can you |do (?:it|that) |convert (?:it|that) |show (?:it|me) |rewrite (?:it|that) |in |to |with |use |the same (?:thing )?){0,6}(?:python|javascript|js)(?: instead| too| please)?|(?:show |just |the |only )*(?:code|source)(?: only)?",
        q,
    ):
        return respond(
            plan["steps"],
            plan["kind"],
            state,
            turn,
            plan["pairs"],
            False,
            plan["guess"],
            lang=lang,
            name=plan.get("name", default),
        )
    tests = bool(re.search(r"\b(?:tests?|asserts?|assertions?|examples?)\b", q))
    pairs = parse_pairs(raw) if re.search("→|->|=>|maps to|becomes", raw) else []
    if pairs and (request or plan):
        if plan and plan["guess"] and not request:
            pairs = plan["pairs"] + pairs
        kinds = {type(v) for a, b in pairs for v in a}
        if (
            len(pairs) > 8
            or not (kinds == {int} or kinds == {str})
            or len({type(b) == list for _, b in pairs}) != 1
        ):
            return Answer(
                "Use up to eight pairs of integer lists or text lists with one consistent output type.",
                "clarify",
                0.2,
            )
        if any(a == c and b != d for a, b in pairs for c, d in pairs):
            return Answer(
                "The same input has different outputs. Which example should I use?",
                "contradiction",
                0.98,
            )
        kind = "text" if str in kinds else "numeric"
        turn.select(max(5, len(pairs) * 3))
        candidates = propose(pairs, kind, turn)
        if not candidates:
            return Answer(
                "No short program in my list operations fits every example. Can you describe a missing operation?",
                "uncertain",
                0.2,
            )
        extra = " Other rules can fit finite examples."
        if len(candidates) > 1:
            extra += f" Another match is {description(candidates[1])}."
        return respond(
            candidates[0],
            kind,
            state,
            turn,
            pairs,
            tests,
            True,
            extra,
            lang=lang,
            name=name,
        )
    if plan and re.fullmatch(
        r"(?:please |now |can you )?(?:add|include|show|give me|write|generate|explain) (?:me )?(?:some |the |your )?(?:tests?|assertions?|examples?|code|solution|it)(?: for (?:it|that|this))?",
        q,
    ):
        return respond(
            plan["steps"],
            plan["kind"],
            state,
            turn,
            plan["pairs"],
            tests,
            plan["guess"],
            lang=lang,
            name=plan.get("name", default),
        )
    if plan and (
        m := re.fullmatch(
            r"(?:now )?(?:try|apply (?:it|that) to|what (?:about|if)|what (?:does|would) (?:it|that) (?:return|give) (?:for|on|with)) (\[.{0,400}\])",
            q,
        )
    ):
        try:
            values = ast.literal_eval(m[1])
            if not isinstance(values, list) or not all(
                type(v) == (int if plan["kind"] == "numeric" else str) for v in values
            ):
                raise ValueError()
            value = evaluate(plan["steps"], values)
        except (ValueError, SyntaxError, TypeError, OverflowError, RecursionError):
            return Answer(
                "Use a short list with the same element type as the original examples.",
                "clarify",
                0.25,
            )
        state["sequence"] = plan
        return Answer(
            f"`{value!r}`",
            "code_result",
            0.98,
            (description(plan["steps"]),),
            repr(value),
        )
    if not request and not plan:
        return
    small = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
    q = re.sub(r"\b(" + "|".join(small) + r")\b", lambda m: str(small.index(m[1])), q)
    q = re.sub(r"\b(?:divisible by|multiples? of) (\d+)\b", r"divisible by \1", q)
    if re.search(
        r"\b(?:dictionary|dictionaries|object|record|dict|key|rows?|csv|file|json|pandas|typescript|group|database|dataframe|sql|words? frequency)\b",
        q,
    ):
        return
    if re.search(r"\b(?:without|except|don't|do not|not|or|unless)\b", q):
        return
    # Leave existing simple generators and record-specific operations in place.
    numeric = re.search(
        r"\b(?:largest|highest|lowest|smallest|biggest|top|bottom|even|odd|positive|negative|squares?|cube|absolute|running sum|cumulative sum|differences|pairwise|chunk|chunks|window|windows|nonzero|multiple|divisible|greater than|less than|at least|at most|above|below|under|over)\b",
        q,
    )
    text = re.search(r"\b(?:strings?|text|words?|whitespace)\b", q) and re.search(
        r"\b(?:strip|trim|lowercase|uppercase|casefold|alphabetically|lengths|empty|case insensitive|unique|distinct|deduplicate|remove duplicates)\b",
        q,
    )
    if re.search(
        r"\b(?:list|array|sequence|items|numbers|values|integers)\b", q
    ) and re.search(
        r"\b(?:sort(?:ed)?|deduplicate|reverse|ascending|descending|sum|average|mean|unique|distinct|first|last|remove duplicates|skip|multiply|add|count|length|take|drop)\b",
        q,
    ):
        if re.search(r"\b(?:strings|words|text)\b", q):
            text = True
        elif not text:
            numeric = True
    if re.search(
        r"\b(?:count|find|search for) (?:occurrences|matching|how many times)\b", q
    ):
        return
    fresh = bool(request and (text or numeric))
    if not fresh and (
        not plan
        or not re.match(
            r"^(?:(?:now|please|and|also|actually|instead|then) )*(?:make|use|only|return|sort|take|keep|remove|reverse|drop|ignore|square|cube|double|filter|limit|add|the |[0-9])",
            q,
        )
    ):
        return
    if re.search(
        r"\b(?:fibonacci|prime|matrix|polynomial|factorial|equation|binary|game|tree|file|clock|unit test|positive integer n)\b",
        q,
    ):
        return
    if (
        not plan
        and numeric
        and not re.search(
            r"\b(numbers|list|items|integers|array|sequence|values|even|odd|chunks?|windows?|unique|running sum)\b",
            q,
        )
    ):
        return
    if re.search(r"\b(?:product of|sum of|sum|average|mean|count)\b", q) and re.search(
        "running sum|cumulative sum", q
    ):
        reduction = ""
    else:
        reduce = re.search(r"\b(sum|average|mean|product|count|minimum|maximum)\b", q)
        reduction = (
            {"average": "mean", "minimum": "min", "maximum": "max"}.get(
                reduce[1], reduce[1]
            )
            if reduce
            else ""
        )
    kind = ("text" if text else "numeric") if fresh else plan["kind"]
    steps = [] if fresh else list(plan["steps"])

    def put(op, k=0, group=()):
        conflicts = set(group) | {op}
        conflict = next((i for i, (s, _) in enumerate(steps) if s in conflicts), None)
        if conflict is not None:
            steps[conflict] = (op, k)
        else:
            pos = next(
                (
                    i
                    for i, (s, _) in enumerate(steps)
                    if s in TERMINAL
                    or s in ("chunk", "window")
                    or (
                        (
                            op
                            in (
                                "sort",
                                "descending",
                                "unique",
                                "even",
                                "odd",
                                "positive",
                                "negative",
                                "divisible",
                            )
                            or op in COMPARE
                        )
                        and s in ("take", "tail")
                    )
                ),
                len(steps),
            )
            steps.insert(pos, (op, k))

    if kind == "text":
        if re.search(r"trim|strip", q):
            put("strip")
        if "case insensitive" in q or "casefold" in q:
            put("casefold")
        if re.search(r"lower ?case", q):
            put("lower", group=("upper",))
        if re.search(r"upper ?case", q):
            put("upper", group=("lower",))
        if "empty" in q or "blank" in q:
            put("nonempty")
    if kind == "numeric":
        if m := re.search(r"\b(even|odd)\b", q):
            put(m[1], group=("even", "odd"))
        if m := re.search(r"\b(positive|negative)\b", q):
            put(m[1], group=("positive", "negative"))
        if "nonzero" in q:
            put("!=", 0)
        ops = {
            "at least": ">=",
            "at most": "<=",
            "above": ">",
            "greater than": ">",
            "over": ">",
            "below": "<",
            "under": "<",
            "less than": "<",
        }
        for m in re.finditer(
            rf"(>=|<=|==|!=|>|<|\b(?:{'|'.join(ops)}))\s*({NUMBER})", q
        ):
            put(ops.get(m[1], m[1]), int(m[2]))
        if m := re.search(rf"\b(?:between|from) ({NUMBER}) (?:and|to) ({NUMBER})", q):
            put(">=", int(m[1]))
            put("<=", int(m[2]))
        if m := re.search(r"\bdivisible by (-?\d{1,8})\b", q):
            if not int(m[1]):
                return Answer(
                    "A divisor of zero is undefined. Which nonzero divisor should I use?",
                    "clarify",
                    0.2,
                )
            put("divisible", int(m[1]))
        elif re.search(r"\b(?:divisible|multiples?)\b", q):
            return Answer(
                "Which number should divide the values evenly?", "clarify", 0.2
            )
    if re.search(
        r"\b(unique|distinct|deduplicate|dedup(?:e)?|remove duplicates|skip duplicates)\b",
        q,
    ):
        put("unique")
    if re.search(r"\b(?:largest|biggest|highest|top|descending|decreasing)\b", q):
        put("descending", group=("sort",))
    elif re.search(
        r"\b(?:smallest|lowest|bottom|ascending|increasing|sort|sorted)\b", q
    ):
        if "by length" in q:
            put("by_length")
        elif "alphabetic" in q:
            put("alphabetical")
        else:
            put("sort", group=("descending",))
    if "reverse" in q:
        put("reverse")
    if "alphabetically" in q:
        put("alphabetical")
    for m in re.finditer(
        r"\b(first|last|take|top|bottom|largest|highest|biggest|smallest|lowest|drop|skip|limit(?: to)?) (\d{1,6})\b|\b(\d{1,6}) (?:most |unique |distinct )?(?:largest|highest|biggest|smallest|lowest)\b",
        q,
    ):
        op = {"last": "tail", "drop": "drop", "skip": "drop"}.get(m[1], "take")
        put(op, int(m[2] or m[3]), group=("take", "tail") if op != "drop" else ())
    if (
        fresh
        and re.search(r"\b(largest|highest|lowest|smallest|biggest)\b", q)
        and not any(op == "take" for op, k in steps)
    ):
        put("take", 1)
    if kind == "numeric":
        for word, op in (
            ("square", "square"),
            ("cube", "cube"),
            ("double", "double"),
            ("absolute", "absolute"),
            ("running sum", "running_sum"),
            ("cumulative sum", "running_sum"),
            ("differences", "differences"),
        ):
            if re.search(rf"\b{word}(?:s|d)?\b", q):
                put(op, group=("square", "cube") if op in ("square", "cube") else ())
        for word, op in (("multiply", "scale"), ("add", "offset")):
            if m := re.search(rf"\b{word} (?:each |them |by |each by )?({NUMBER})", q):
                put(op, int(m[1]))
    elif "lengths" in q:
        put("lengths")
    if m := re.search(
        r"\b(chunks?|windows?|groups?) (?:of |of size |size )?(\d{1,5})", q
    ):
        put("window" if "window" in m[1] else "chunk", int(m[2]))
    if reduction:
        put(reduction, group=TERMINAL)
    if fresh and re.search(r"\b(?:then|after that|followed by)\b", q):
        # Bind explicit sequence delimiters before final reduction. Defaults
        # inside a clause remain filter → unique → rank → slice → transform.
        clauses = re.split(r"\b(?:then|after that|followed by)\b", q)
        markers = {
            "take": "first|top|take|largest|highest|lowest|smallest|limit|bottom",
            "tail": "last",
            "drop": "drop|skip",
            "unique": "unique|distinct|duplicates|deduplicate",
            "sort": "sort|ascending|lowest|smallest|bottom",
            "descending": "descending|top|highest|largest|biggest",
            "scale": "multiply",
            "offset": "add",
            "double": "double",
            "by_length": "length",
            "alphabetical": "alphabetic|alphabetically",
            "divisible": "divisible",
            "absolute": "absolute",
            "nonempty": "empty|blank",
            "strip": "strip|trim",
            "lower": "lowercase",
            "upper": "uppercase",
            "running_sum": "running sum|cumulative sum",
            ">": "above|greater than|over",
            "<": "below|less than|under",
            ">=": "at least",
            "<=": "at most",
        }

        def stage(step):
            op, k = step
            if op in TERMINAL:
                return len(clauses)
            name = markers.get(op, re.escape(op))
            return next(
                (
                    i
                    for i, c in enumerate(clauses)
                    if re.search(r"\b(?:" + name + r")(?:d|s)?\b", c)
                ),
                0,
            )

        steps.sort(key=stage)
    if not steps or (not fresh and steps == list(plan["steps"])):
        return
    if re.search(r"\b(?:chunks?|windows?)\b", q) and not any(
        op in ("chunk", "window") for op, k in steps
    ):
        return Answer("How many items should each group contain?", "clarify", 0.25)
    if (
        fresh
        and lang == "python"
        and name == default
        and not re.search(r"\b(?:called|named)\b", raw, re.I)
    ):
        name = {("sort",): "sort_list", ("unique",): "unique"}.get(
            tuple(op for op, _ in steps), name
        )
    turn.select(len(steps) + 1)
    return respond(
        steps,
        kind,
        state,
        turn,
        tests=tests,
        lang=lang,
        name=name if fresh else plan.get("name", default),
    )
