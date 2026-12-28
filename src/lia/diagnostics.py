"""Static Python assistance shared by chat and Cofriend Code.

Never import a project or run a pasted snippet. Repair previews reparse and compile;
they do not execute. Line numbers refer to the unmodified source.
"""

from __future__ import annotations

import ast
import builtins
import re
import textwrap
from dataclasses import dataclass

from .deliberation import Answer

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
MAX = 64000
BLOCK = re.compile(r"```(?:python3?|py)?[ \t]*\n(.*?)\n?[ \t]*```", re.S | re.I)
BUILTINS = frozenset(dir(builtins)) | {
    "__file__",
    "__name__",
    "__package__",
    "__spec__",
    "__builtins__",
    "__cached__",
    "__loader__",
}


@dataclass(frozen=True, order=True)
class Finding:
    line: int
    code: str
    message: str
    name: str = ""

    def render(self):
        return f"Line {self.line} · {self.code} — {self.message}"


def syntax(text, path="<snippet>"):
    if len(text) > MAX:
        return None, Finding(1, "Size", "Select a section under 64,000 characters.")
    try:
        tree = ast.parse(text, filename=path)
        # also catches context errors such as 'return' outside a function.
        compile(tree, path, "exec", dont_inherit=True)
        return tree, None
    except SyntaxError as exc:
        return None, Finding(
            exc.lineno or 1, "SyntaxError", f"{exc.msg} (column {exc.offset or 1})."
        )
    except (ValueError, TypeError, OverflowError, RecursionError, MemoryError):
        return None, Finding(
            1, "Parse", "The source is malformed or too deeply nested."
        )


def mutable_defaults(fn):
    args = fn.args
    positional = args.posonlyargs + args.args
    pairs = [
        *zip(positional[len(positional) - len(args.defaults) :], args.defaults),
        *zip(args.kwonlyargs, args.kw_defaults),
    ]
    return [
        (arg.arg, value)
        for arg, value in pairs
        if isinstance(value, (ast.List, ast.Dict, ast.Set))
        or (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id in ("list", "set", "dict")
            and not value.args
            and not value.keywords
        )
    ]


def symbol_issues(src, tree, path):
    """Use Python's binding analysis so comprehensions and closures retain their scope."""
    try:
        import symtable

        root = symtable.symtable(src, path, "exec")
    except (ImportError, ValueError, SyntaxError, RecursionError):
        return []
    globals_known = BUILTINS | {
        s.get_name()
        for s in root.get_symbols()
        if s.is_assigned() or s.is_imported() or s.is_namespace()
    }
    if any(
        isinstance(n, ast.ImportFrom) and any(x.name == "*" for x in n.names)
        for n in ast.walk(tree)
    ):
        return []
    found = []
    todo = [root]
    nodes = list(ast.walk(tree))
    loads = {}
    for n in nodes:
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            loads.setdefault(n.id, []).append(n.lineno)
    seen = set()
    while todo:
        t = todo.pop()
        todo.extend(t.get_children())
        for s in t.get_symbols():
            k = s.get_name()
            if (
                s.is_global()
                and s.is_referenced()
                and k not in globals_known
                and k not in seen
                and not k.startswith(".")
            ):
                lines = [line for line in loads.get(k, []) if line >= t.get_lineno()]
                if not lines:
                    continue
                seen.add(k)
                found.append(
                    Finding(
                        min(lines),
                        "NameError",
                        f"`{k}` is not defined in this snippet. Pass it as a parameter or define it before use.",
                        k,
                    )
                )
    return found


def inspect(src, path="<snippet>", turn=None):
    tree, err = syntax(src, path)
    if err:
        return [err]
    found = symbol_issues(src, tree, path)
    for i, n in enumerate(ast.walk(tree)):
        if turn and not i % 64:
            turn.charge()
        if isinstance(n, FUNCTIONS):
            for name, default in mutable_defaults(n):
                found.append(
                    Finding(
                        default.lineno,
                        "Shared default",
                        f"`{name}` is created once and shared by every call that omits it. Default to None and initialize it inside `{n.name}`.",
                        name,
                    )
                )
            returns = [s for s in n.body if isinstance(s, ast.Return)]
            if returns and returns[0] != n.body[-1]:
                next_stmt = n.body[n.body.index(returns[0]) + 1]
                found.append(
                    Finding(
                        next_stmt.lineno,
                        "Unreachable",
                        "A preceding return exits this function. Check the indentation.",
                    )
                )
            assigned = {
                a.arg for a in n.args.args + n.args.posonlyargs + n.args.kwonlyargs
            }
            for statement in n.body:
                if isinstance(statement, ast.AugAssign) and isinstance(
                    statement.target, ast.Name
                ):
                    key = statement.target.id
                    if key not in assigned and any(
                        isinstance(x, ast.Assign)
                        and any(
                            isinstance(t, ast.Name) and t.id == key for t in x.targets
                        )
                        for x in tree.body
                    ):
                        found.append(
                            Finding(
                                statement.lineno,
                                "Scope",
                                f"`{key}` is read before a local assignment. Check its binding or pass it in and return the updated value.",
                                key,
                            )
                        )
                if isinstance(statement, ast.Assign):
                    assigned.update(
                        x.id for x in statement.targets if isinstance(x, ast.Name)
                    )
                if isinstance(statement, (ast.Global, ast.Nonlocal)):
                    assigned.update(statement.names)
        elif (
            isinstance(n, ast.BinOp)
            and isinstance(n.op, (ast.Mod, ast.Div, ast.FloorDiv))
            and isinstance(n.right, ast.Constant)
            and n.right.value == 0
        ):
            found.append(
                Finding(
                    n.lineno,
                    "ZeroDivisionError",
                    "The divisor is zero. Validate the denominator or handle that case first.",
                )
            )
        elif (
            isinstance(n, ast.BinOp)
            and isinstance(n.op, ast.Mult)
            and isinstance(n.left, ast.List)
            and len(n.left.elts) == 1
            and isinstance(n.left.elts[0], (ast.List, ast.Dict, ast.Set))
        ):
            found.append(
                Finding(
                    n.lineno,
                    "Aliasing",
                    "Multiplication shares one inner object. A comprehension can create independent entries.",
                )
            )
        elif isinstance(n, ast.Compare) and any(
            isinstance(op, (ast.Is, ast.IsNot))
            and isinstance(other, ast.Constant)
            and type(other.value) in (str, int, float)
            for op, other in zip(n.ops, n.comparators)
        ):
            found.append(
                Finding(
                    n.lineno,
                    "Identity",
                    "Use == or != to compare literal values. The is operator checks object identity.",
                )
            )
        elif isinstance(n, ast.ExceptHandler) and n.type is None:
            found.append(
                Finding(
                    n.lineno,
                    "Broad exception",
                    "A bare except also catches interruptions. Catch the expected exception type explicitly.",
                )
            )
        elif (
            isinstance(n, ast.Assign)
            and isinstance(n.value, ast.Call)
            and isinstance(n.value.func, ast.Attribute)
            and n.value.func.attr in {"sort", "append", "extend", "reverse"}
            and isinstance(n.value.func.value, ast.Name)
            and any(
                isinstance(target, ast.Name) and target.id == n.value.func.value.id
                for target in n.targets
            )
        ):
            found.append(
                Finding(
                    n.lineno,
                    "Mutation",
                    f"For a list, `{n.value.func.attr}()` modifies the list and returns None. Drop the assignment to keep the list.",
                )
            )
        elif isinstance(n, ast.For) and isinstance(n.iter, ast.Name):
            # A mutation in a conditional branch affects the enclosing iterator.
            stack = list(n.body)
            while stack:
                stmt = stack.pop()
                if isinstance(stmt, (ast.If, ast.Try, ast.With)):
                    stack.extend(stmt.body)
                    stack.extend(getattr(stmt, "orelse", ()))
                    stack.extend(getattr(stmt, "finalbody", ()))
                    continue
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                    f = stmt.value.func
                    if (
                        isinstance(f, ast.Attribute)
                        and isinstance(f.value, ast.Name)
                        and f.value.id == n.iter.id
                        and f.attr in ("pop", "remove", "append", "extend", "clear")
                    ):
                        found.append(
                            Finding(
                                stmt.lineno,
                                "Iteration",
                                f"`{n.iter.id}` is modified during iteration. Removing entries may skip the next item as indices shift. Appending can keep the loop running. Visit a copy or collect a new result.",
                            )
                        )
    return sorted(set(found))[:40]


def preview_fix(src, findings):
    """Return one narrowly scoped proposal, never silently change a call site."""
    tree, err = syntax(src)
    if err:
        lines = src.splitlines()
        if "expected ':'" in err.message and 0 < err.line <= len(lines):
            lines[err.line - 1] = lines[err.line - 1].rstrip() + ":"
            proposal = "\n".join(lines)
            if syntax(proposal)[0]:
                return proposal, "Added the missing colon."
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], FUNCTIONS):
        return None
    fn = tree.body[0]
    if fn.decorator_list or any(
        isinstance(n, (ast.ClassDef, *FUNCTIONS, ast.Lambda)) and n != fn
        for n in ast.walk(fn)
    ):
        return None
    changes = []
    if any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == fn.name
        for n in ast.walk(fn)
    ):
        return None
    for issue in findings:
        if (
            issue.code == "NameError"
            and issue.name
            and not issue.name.startswith("__")
            and issue.line > fn.lineno
        ):
            fn.args.kwonlyargs.append(ast.arg(arg=issue.name))
            fn.args.kw_defaults.append(None)
            changes.append(
                f"Pass `{issue.name}` as a required keyword argument at each call."
            )
    init = []
    for name, value in mutable_defaults(fn):
        for defaults in (fn.args.defaults, fn.args.kw_defaults):
            if value in defaults:
                defaults[defaults.index(value)] = ast.Constant(None)
        init.append(
            ast.If(
                test=ast.Compare(
                    left=ast.Name(name, ast.Load()),
                    ops=[ast.Is()],
                    comparators=[ast.Constant(None)],
                ),
                body=[ast.Assign(targets=[ast.Name(name, ast.Store())], value=value)],
                orelse=[],
            )
        )
        changes.append(f"Create a fresh `{name}` when the argument is omitted or None.")
    skip = 1 if ast.get_docstring(fn) is not None else 0
    fn.body[skip:skip] = init
    if not changes:
        return
    proposal = ast.unparse(ast.fix_missing_locations(tree))
    if inspect(proposal):
        return
    return (
        proposal,
        " ".join(changes) + " This preview reformats the function and omits comments.",
    )


def overview(src):
    tree, err = syntax(src)
    if err:
        return err.render()
    lines = []
    for node in tree.body:
        if isinstance(node, FUNCTIONS):
            signature = f"{node.name}({ast.unparse(node.args)})"
            body = [node]
            children = []
            while body:
                n = body.pop()
                if n is not node and isinstance(
                    n, (*FUNCTIONS, ast.Lambda, ast.ClassDef)
                ):
                    continue
                children.append(n)
                body.extend(reversed(list(ast.iter_child_nodes(n))))
            returns = [
                ast.unparse(n.value)[:140] if n.value else "None"
                for n in children
                if isinstance(n, ast.Return)
            ]
            loops = sum(
                isinstance(n, (ast.For, ast.AsyncFor, ast.While, ast.comprehension))
                for n in children
            )
            conditions = [
                ast.unparse(n.test)[:70] for n in children if isinstance(n, ast.If)
            ]
            parts = [f"`{signature}` starts on line {node.lineno}."]
            if loops:
                parts.append(f"It has {loops} loop" + ("s." if loops != 1 else "."))
            if conditions:
                parts.append(
                    "It branches on "
                    + " and ".join(f"`{v}`" for v in conditions[:3])
                    + "."
                )
            if returns:
                parts.append(
                    "Its explicit return expressions are "
                    + ", ".join(f"`{v}`" for v in returns[:4])
                    + "."
                )
            elif any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in children):
                parts.append("It yields values as a generator.")
            else:
                parts.append(
                    "There is no explicit return, so reaching the end returns None."
                )
            lines.append(" ".join(parts))
        elif isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body if isinstance(n, FUNCTIONS)]
            lines.append(
                f"Class `{node.name}` defines {len(methods)} methods"
                + (" including " + ", ".join(methods[:5]) if methods else "")
                + "."
            )
    return (
        "\n".join(lines[:10])
        or f"This snippet contains {len(tree.body)} top-level statements."
    )


def review(raw, prior, state, turn):
    m = BLOCK.search(raw)
    if m:
        if BLOCK.search(raw, m.end()):
            return Answer("Which Python block should I inspect first?", "clarify", 0.2)
        q = (raw[: m.start()] + raw[m.end() :]).lower().strip(" ?!.")
        source = textwrap.dedent(m[1]).strip("\n")
    elif (
        raw.strip().startswith(("def ", "async def ", "class ", "from ", "import "))
        and "\n" in raw
    ):
        source = raw.strip()
        q = ""
    elif prior.get("snippet") and re.fullmatch(
        r"(?:(?:please|now|can you|and|ok|yes) )*(?:fix|correct|repair|explain|check|review|refactor|debug|show)(?: (?:it|that|this|the code|the fix|the error|your changes|again|please|in detail|why))*[?.!]*",
        raw.strip(),
        re.I,
    ):
        q = raw.lower()
        source = prior["snippet"]
    else:
        return
    if not source:
        return Answer("Please paste the Python snippet to inspect.", "clarify", 0.2)
    if len(source) > MAX:
        return Answer(
            "Please select a smaller function or file for review.", "clarify", 0.25
        )
    turn.select(2 + len(source) // 200)
    turn.event("parse", "Reading the Python syntax tree and name bindings")
    findings = inspect(source, turn=turn)
    state["snippet"] = source
    if not findings and re.search(
        r"\b(?:print(?:s|ed)?|outputs?|display(?:s|ed)?|result)\b", q
    ):
        from .literal_trace import predict

        output = predict(source, turn)
        if output is not None:
            return Answer(
                f"Expected output\n\n```text\n{output}\n```\n\nI traced the literal values without running the code.",
                "code_result",
                0.97,
                (
                    "Read literal assignments and resolved the print arguments using bounded indexing and slicing.",
                ),
                output,
            )
    preview = (
        preview_fix(source, findings)
        if findings and not re.search(r"don.t|do not|no code|only explain", q)
        else None
    )
    explanation = overview(source) if not findings or "explain" in q else ""
    lines = [x for x in [explanation, *[f.render() for f in findings[:10]]] if x]
    if preview:
        after, note = preview
        turn.event(
            "verify", "Recompiled the proposed changes without executing the snippet"
        )
        if re.search(r"\b(fix|repair|refactor|correct)\b", q):
            state["snippet"] = after
        lines.append(note + "\n\n```python\n" + after + "\n```")
    elif not findings:
        lines.append(
            "The static checks found no issues. What input and output should I test?"
        )
    lines.append("Static review only. The snippet wasn't run.")
    return Answer(
        "\n\n".join(lines),
        "code_review",
        0.87,
        tuple(f.render() for f in findings[:10])
        or ("Parsed and compiled Python syntax. No runtime test was performed.",),
    )
