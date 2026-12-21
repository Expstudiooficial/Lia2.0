"""Small exact expression language, polynomial identities and elimination over Q.

The AST is only a parser. No Python evaluation, implicit names, calls or attributes.
A monomial is the sorted product of its one-letter variables, e.g. 'xyy'.
"""

from __future__ import annotations

import ast
import math
import re
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction as F

from .deliberation import Answer
from .language import replace_english_number_words

NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)"
DIGITS = re.compile(r"\d{70,}")
VARIABLES = "abcdefghijklmnopqrstuvwxyz"


class Invalid(ValueError):
    pass


def checked(n):
    if n.numerator.bit_length() + n.denominator.bit_length() > 2048:
        raise Invalid("The exact result is too large to display safely.")
    return n


def fmt(x, decimal=False):
    """Use a finite decimal only when it represents the result exactly."""
    x = F(x)
    if x.denominator == 1:
        return str(x.numerator)
    d = x.denominator
    for p in (2, 5):
        while d % p == 0:
            d //= p
    if not decimal and (d != 1 or x.denominator > 10**14):
        return str(x)
    with localcontext() as ctx:
        ctx.prec = 14 if decimal else max(30, len(str(abs(x.numerator))) + 64)
        return (
            format(Decimal(x.numerator) / Decimal(x.denominator), "f")
            .rstrip("0")
            .rstrip(".")
        )


def plus(a, b, scale=1):
    out = dict(a)
    for k, v in b.items():
        out[k] = checked(out.get(k, 0) + v * scale)
        if not out[k]:
            del out[k]
    return out


def product(a, b, turn):
    out = {}
    for i, x in a.items():
        for j, y in b.items():
            turn.charge()
            if len(i) + len(j) > 8 or len(out) > 128:
                raise Invalid(
                    "That expansion is too large. Can you simplify the expression first?"
                )
            k = "".join(sorted(i + j))
            out[k] = checked(out.get(k, 0) + x * y)
    return {k: v for k, v in out.items() if v}


def constant(poly):
    if set(poly) - {""}:
        raise Invalid(
            "This step needs a constant. I can't discard a variable or a possible zero divisor."
        )
    return poly.get("", F(0))


def compile_expr(source, turn):
    """Return coefficients and a verifier using the unexpanded expression."""
    source = source.strip()
    if (
        not source
        or len(source) > 800
        or DIGITS.search(source)
        or source.count("(") > 48
    ):
        raise Invalid("Please use a shorter expression with numbers under 70 digits.")
    source = re.sub(
        r"(?<=\d)(?=[a-z(])|(?<=\))(?=[a-z\d(])|(?<=[a-z])(?=\()", "*", source
    )
    source = source.replace("^", "**")
    try:
        tree = ast.parse(source, mode="eval").body
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise Invalid(
            "I can't parse those operators or parentheses. Could you check the expression?"
        ) from exc
    if sum(1 for _ in ast.walk(tree)) > 360:
        raise Invalid("Please split this expression into shorter steps.")
    literals = {}

    def visit(node):
        turn.charge()
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            n = F(ast.get_source_segment(source, node))
            literals[node] = n
            return {"": n} if n else {}
        if isinstance(node, ast.Name) and len(node.id) == 1 and node.id in VARIABLES:
            return {node.id: F(1)}
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return plus(
                {}, visit(node.operand), -1 if isinstance(node.op, ast.USub) else 1
            )
        if not isinstance(node, ast.BinOp):
            raise Invalid(
                "Use numbers, one-letter variables, parentheses and arithmetic operators."
            )
        l, r = visit(node.left), visit(node.right)
        op = node.op
        if isinstance(op, ast.Add):
            return plus(l, r)
        if isinstance(op, ast.Sub):
            return plus(l, r, -1)
        if isinstance(op, ast.Mult):
            return product(l, r, turn)
        if isinstance(op, ast.Div):
            return plus({}, l, F(1) / constant(r))
        if isinstance(op, ast.Mod):
            return {"": constant(l) % constant(r)}
        if isinstance(op, ast.FloorDiv):
            return {"": F(constant(l) // constant(r))}
        if isinstance(op, ast.Pow):
            n = constant(r)
            if n.denominator != 1 or abs(n) > 64:
                raise Invalid("Use a whole exponent between −64 and 64.")
            if not set(l) - {""}:
                if n == 0 and not constant(l):
                    raise Invalid(
                        "Zero to the zeroth power depends on the convention. Which one should I use?"
                    )
                return {"": checked(constant(l) ** int(n))}
            if not 0 <= n <= 8:
                raise Invalid("I can expand polynomial powers from zero through eight.")
            acc = {"": F(1)}
            for _ in range(int(n)):
                acc = product(acc, l, turn)
            return acc
        raise Invalid("That operator isn't supported in this expression.")

    terms = visit(tree)

    def evaluate(n, values):
        # Replay original AST independently of the polynomial arithmetic.
        turn.charge()
        if n in literals:
            return literals[n]
        if isinstance(n, ast.Name):
            return values[n.id]
        if isinstance(n, ast.UnaryOp):
            return (-1 if isinstance(n.op, ast.USub) else 1) * evaluate(
                n.operand, values
            )
        x, y = evaluate(n.left, values), evaluate(n.right, values)
        if isinstance(n.op, ast.Add):
            return x + y
        if isinstance(n.op, ast.Sub):
            return x - y
        if isinstance(n.op, ast.Mult):
            return x * y
        if isinstance(n.op, ast.Div):
            return x / y
        if isinstance(n.op, ast.FloorDiv):
            return F(x // y)
        if isinstance(n.op, ast.Mod):
            return x % y
        return x ** int(y)

    return {k: v for k, v in terms.items() if v}, lambda values: evaluate(tree, values)


def eliminate(terms, variables, turn):
    """RREF with row pivoting. The final column is the negative constant."""
    rows = [
        [poly.get(v, F(0)) for v in variables] + [-poly.get("", F(0))] for poly in terms
    ]
    pivots = []
    for col in range(len(variables)):
        p = len(pivots)
        candidate = next((i for i in range(p, len(rows)) if rows[i][col]), None)
        if candidate is None:
            continue
        rows[p], rows[candidate] = rows[candidate], rows[p]
        divisor = rows[p][col]
        rows[p] = [checked(v / divisor) for v in rows[p]]
        for i, row in enumerate(rows):
            if i == p or not row[col]:
                continue
            turn.charge(len(row))
            rows[i] = [checked(x - row[col] * y) for x, y in zip(row, rows[p])]
        pivots.append(col)
    if any(not any(r[:-1]) and r[-1] for r in rows):
        return "There is no solution. Eliminating the variables gives a contradiction."
    if len(pivots) < len(variables):
        free = ", ".join(v for i, v in enumerate(variables) if i not in pivots)
        return f"Infinitely many solutions. The free variables are {free}."
    if not variables:
        return "Both sides are equal for all values."
    return [{v: row[-1] for v, row in zip(variables, rows)}]


def solve(parts, state, turn):
    variables = sorted(set("".join(re.findall(r"[a-z]", " ".join(parts)))))
    if len(parts) > 12 or len(variables) > 10:
        raise Invalid("Use up to 12 equations with at most 10 unknowns.")
    terms, checks = [], []
    for part in parts:
        if part.count("=") != 1:
            raise Invalid("Each equation needs one equals sign.")
        a, b = part.split("=")
        left, lcheck = compile_expr(a, turn)
        right, rcheck = compile_expr(b, turn)
        terms.append(plus(left, right, -1))
        checks.append((lcheck, rcheck))
    degree = max((len(k) for poly in terms for k in poly), default=0)
    if degree == 0 and not variables:
        truth = not any(terms)
        return Answer(
            "Yes, the two sides are equal." if truth else "No, those values differ.",
            "math",
            1.0,
            value="Yes" if truth else "No",
        )
    if degree <= 1:
        turn.event(
            "solve",
            f"Exact elimination for {len(parts)} row(s) and {len(variables)} unknown(s)",
        )
        roots = eliminate(terms, variables, turn)
        proof = "I collected the coefficients and eliminated one variable at a time."
    elif degree == 2 and len(variables) == len(parts) == 1:
        turn.event("solve", "Quadratic discriminant over the rationals")
        v = variables[0]
        a, b, c = (terms[0].get(k, F(0)) for k in (v * 2, v, ""))
        d = checked(b * b - 4 * a * c)
        proof = f"The discriminant is {fmt(d)}."
        if d < 0:
            roots = f"No real solutions. {proof}"
        else:
            t = F(math.isqrt(d.numerator), math.isqrt(d.denominator))
            if t * t != d:
                result = f"{v} = ({fmt(-b)} ± √({fmt(d)})) / ({fmt(2*a)})"
                return Answer(f"{result}. {proof}", "equation", 0.98, (proof,), result)
            roots = [{v: n} for n in sorted({(-b + t) / (2 * a), (-b - t) / (2 * a)})]
    else:
        raise Invalid(
            "I can solve linear systems or one quadratic equation here. This expression has higher or mixed powers."
        )
    if isinstance(roots, str):
        return Answer(roots, "equation", 0.98, (proof,), roots)
    for values in roots:
        for left, right in checks:
            if left(values) != right(values):
                raise Invalid(
                    "A candidate failed substitution, so I discarded it. Could you check the equation?"
                )
    turn.event(
        "verify",
        f"Substituted {len(roots)} solution(s) into {len(parts)} original equation(s)",
    )
    result = " or ".join(
        ", ".join(f"{v} = {fmt(n)}" for v, n in values.items()) for values in roots
    )
    if len(variables) == len(roots) == 1:
        state["scalar"] = str(roots[0][variables[0]])
    return Answer(
        result + ". Verified by substitution.",
        "equation",
        1.0,
        (proof, "Substituting the result makes the original sides equal."),
        result,
    )


def scalar(n, state, turn, explanation, kind="math", unit="", leading=""):
    n = F(n)
    value = fmt(n)
    state.update(scalar=str(n), unit=unit)
    return Answer(
        leading + value + (" " + unit if unit else "") + ".",
        kind,
        1.0,
        (explanation,),
        value,
    )


def statistics(q, state, turn):
    stat = re.fullmatch(
        r"(?:(?:find|compute|what is|give me|tell me|calculate|work out) )?(?:the )?(average|arithmetic mean|mean|mode|median|sum|total|product|range|difference|minimum|maximum|gcd|lcm|greatest common divisor|least common multiple|population variance|variance)(?: of| for| between)?[ :]+(.+)",
        q,
    )
    order = re.fullmatch(r"(?:sort|arrange|order|rank)\b(.*?)([-+.\d].*)", q)
    if not (stat or order):
        return
    values = (stat or order)[2].strip("[] ")
    flags = order[1] if order else ""
    if order:
        match = re.search(
            r" (?:in |from )?(?:ascending|descending|largest|highest|smallest|lowest|biggest|decreasing|increasing)\b.*",
            values,
        )
        if match:
            flags += match.group()
            values = values[: match.start()].strip(", ")
        if re.search(
            r"\b(?:absolute|alphabetical|even|odd|positive|negative|without|unique|remove|exclude)\b",
            flags,
        ):
            return
    if not re.fullmatch(r"[-+\d.,\s]+(?:and [-+\d.,\s]+)?", values):
        return
    words = re.split(r"(?:\s*[,]\s*|\s+)(?:and\s+)?", values)
    if not all(re.fullmatch(NUMBER, w) for w in words):
        return
    if len(words) > 256 or DIGITS.search(values):
        raise Invalid("Use a list of up to 256 short numbers.")
    nums = list(map(F, words))
    turn.charge(len(nums))
    if order:
        reverse = bool(
            re.search(
                "descend|decreas|largest (?:to |first)|highest (?:to |first)|biggest (?:to |first)",
                flags,
            )
        )
        ranked = sorted(nums, reverse=reverse)
        result = ", ".join(map(fmt, ranked))
        return Answer(
            result,
            "sort",
            1.0,
            (
                f"Sorted {len(nums)} numbers in {'descending' if reverse else 'ascending'} order.",
            ),
            result,
        )
    key = stat[1]
    total = sum(nums, F(0))
    n = len(nums)
    if key in ("mean", "average", "arithmetic mean"):
        return scalar(
            total / n,
            state,
            turn,
            f"Divide the sum {fmt(total)} by the count {n}.",
            leading="The mean is ",
        )
    if key == "mode":
        counts = Counter(nums)
        high = max(counts.values())
        modes = ", ".join(fmt(x) for x in sorted(counts) if counts[x] == high)
        return Answer(
            f"{modes} (frequency {high}).",
            "statistics",
            1.0,
            (f"Counted {n} observations.",),
            modes,
        )
    if key == "difference" and n != 2:
        return
    if key in ("gcd", "lcm", "greatest common divisor", "least common multiple"):
        if any(x.denominator != 1 for x in nums):
            raise Invalid("Please use whole numbers for this operation.")
        op = math.gcd if key in ("gcd", "greatest common divisor") else math.lcm
        result = checked(F(op(*map(int, nums))))
    elif key == "median":
        ranked = sorted(nums)
        result = (ranked[(n - 1) // 2] + ranked[n // 2]) / 2
    elif key == "product":
        result = F(1)
        for x in nums:
            result = checked(result * x)
    elif key in ("range", "difference"):
        result = max(nums) - min(nums)
    elif key == "minimum":
        result = min(nums)
    elif key == "maximum":
        result = max(nums)
    elif key in ("variance", "population variance"):
        key = "population variance"
        result = sum((x - total / n) ** 2 for x in nums) / n
    else:
        result = total
    return scalar(
        result,
        state,
        turn,
        f"Computed the {key} of {n} observations.",
        leading=f"The {key} is ",
    )


def math_query(q, previous, state, turn):
    if len(q) > 1800:
        return
    try:
        q = re.sub(
            r"^(?:calculate |find |compute )?(?:the )?(average|mean|sum|median|mode|product|range|minimum|maximum)(?: of)? (?:these|the following|the) (?:values|numbers|observations|measurements)(?: for me)?[ :]+",
            r"\1 of ",
            q,
        )
        if m := re.fullmatch(
            r"(?:find|solve for|calculate|determine) (?:the )?(?:value of )?([a-z])(?: in| where| if| such that| given)?[: ]+(.+=.+)",
            q,
        ):
            if m[1] in m[2] and not m[2].startswith(("+", "*", "/", "=")):
                q = m[2]
        if m := re.fullmatch(
            rf"(add|subtract|multiply|divide|raise) ({NUMBER}) (to|from|and|by|to the power of) ({NUMBER})",
            q,
        ):
            a, b = m[2], m[4]
            if m[1] == "subtract" and m[3] == "from":
                a, b = b, a
            if (m[1], m[3]) in {
                ("add", "to"),
                ("add", "and"),
                ("subtract", "from"),
                ("multiply", "by"),
                ("multiply", "and"),
                ("divide", "by"),
                ("raise", "to the power of"),
            }:
                q = (
                    f"({a})"
                    + {
                        "add": "+",
                        "subtract": "-",
                        "multiply": "*",
                        "divide": "/",
                        "raise": "^",
                    }[m[1]]
                    + f"({b})"
                )
        if m := re.fullmatch(
            rf"(?:what is |what's )?({NUMBER}) (doubled|tripled|halved)", q
        ):
            q = m[1] + {"doubled": "*2", "tripled": "*3", "halved": "/2"}[m[2]]
        result = statistics(q, state, turn)
        if result:
            return result
        q = re.sub(
            r"^(?:(?:what(?:'s| is| are)|how much is|calculate|compute|solve(?: for [a-z])?|evaluate|work out|find|simplify|is|kolko je|vypocitaj)[: ]+)",
            "",
            q,
        )
        more = None
        if "scalar" in previous:
            val = previous["scalar"]
            more = re.fullmatch(
                r"(?:now |then |and )?(?:add|subtract|multiply|divide|double|triple|halve|square|cube|take|raise)\b.*",
                q,
            )
            if more or re.search(r"\b(?:that|it|the result|your answer)\b", q):
                q = re.sub(r"^(?:now |then |and )", "", q)
                q = re.sub(
                    r"\b(?:that(?: number| answer)?|it|the result|your answer)\b",
                    f"({val})",
                    q,
                )
                if re.fullmatch(
                    r"(?:double|triple|halve|square|cube)(?: \([\d/+-]+\))?", q
                ):
                    q = (
                        f"({val})"
                        + dict(
                            double="*2", triple="*3", halve="/2", square="^2", cube="^3"
                        )[q.split()[0]]
                    )
                elif m := re.fullmatch(
                    r"(add|subtract|multiply|divide|raise) (.+?) (?:to(?: the power of)?|from|by|and) (.+)",
                    q,
                ):
                    a, b = m[2], m[3]
                    if m[1] == "subtract":
                        a, b = b, a
                    q = (
                        a
                        + {
                            "add": "+",
                            "subtract": "-",
                            "multiply": "*",
                            "divide": "/",
                            "raise": "^",
                        }[m[1]]
                        + b
                    )
                elif m := re.fullmatch(r"(add|subtract|multiply by|divide by) (.+)", q):
                    q = (
                        f"({val})"
                        + {
                            "add": "+",
                            "subtract": "-",
                            "multiply by": "*",
                            "divide by": "/",
                        }[m[1]]
                        + m[2]
                    )
        q = (
            q.replace("−", "-")
            .replace("×", "*")
            .replace("÷", "/")
            .replace("²", "^2")
            .replace("³", "^3")
        )
        q = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "*", q) if "=" not in q else q
        q = re.sub(r"(?<=\d)\s*(?:%|percent) (?:of|z) ", "/100*", q)
        for phrase, op in (
            ("multiplied by", "*"),
            ("times", "*"),
            ("divided by", "/"),
            ("over", "/"),
            ("plus", "+"),
            ("minus", "-"),
            ("to the power of", "^"),
            ("squared", "^2"),
            ("cubed", "^3"),
            ("equals", "="),
            ("negative", "-"),
            ("modulo", "%"),
            ("mod", "%"),
            ("krat", "*"),
            ("delene", "/"),
        ):
            q = re.sub(rf"\b{phrase}\b", f" {op} ", q)
        q = replace_english_number_words(q).strip()
        if "=" in q:
            parts = re.split(r"\s*(?:, ?(?:and )?|;|\band\b)\s*", q)
            if any(
                not re.fullmatch(r"[a-z\d */%.+^=()-]+", p) or re.search(r"[a-z]{2}", p)
                for p in parts
            ):
                return
            return solve(parts, state, turn)
        if not re.fullmatch(r"[\d */%.+^()-]+", q) or not re.search(r"\d", q):
            return
        if not re.search(r"\d\s*[-+*/^%)]", q):
            return
        if q.endswith("%"):
            return
        turn.event("calculate", "Evaluating a rational expression")
        poly, verify = compile_expr(q, turn)
        value = constant(poly)
        if turn.verification:
            if verify({}) != value:
                raise Invalid(
                    "The two calculations disagree. Could you check the expression?"
                )
            turn.event("verify", "Replayed the original operators")
        pretty = re.sub(r"(?<=[0-9)])\s*(\*\*|//|[-+*/^%])\s*", r" \1 ", q)
        unit = (
            previous.get("unit", "")
            if previous.get("scalar")
            and more
            and not re.search("square|cube|raise", more.string)
            else ""
        )
        return scalar(
            value,
            state,
            turn,
            f"{pretty} = {fmt(value)}",
            unit=unit,
            leading=f"{pretty} = ",
        )
    except ZeroDivisionError:
        return Answer(
            "Division by zero is undefined. Which nonzero divisor should I use?",
            "math_error",
            0.0,
        )
    except (ValueError, RecursionError, OverflowError) as exc:
        return Answer(
            (
                str(exc)
                if isinstance(exc, Invalid)
                else "I couldn't read that expression safely. Could you check the numbers and operators?"
            ),
            "math_error",
            0.0,
        )
