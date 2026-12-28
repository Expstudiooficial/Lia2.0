"""Compositional NTOC code synthesizer for arbitrary names, schemas, and pipelines.

Generates real, runnable Python (AST-verified) and JavaScript code dynamically
from user-specified identifiers, fields, state lists, chained data-pipeline
operations, and safe mathematical expressions — with zero pretrained models
and zero hardcoded entity tables.
"""

from __future__ import annotations

import ast
import keyword
import re

from .deliberation import Answer

_JS_RESERVED = frozenset({
    "break", "case", "catch", "class", "const", "continue", "debugger",
    "default", "delete", "do", "else", "enum", "export", "extends", "false",
    "finally", "for", "function", "if", "import", "in", "instanceof", "let",
    "new", "null", "return", "super", "switch", "this", "throw", "true",
    "try", "typeof", "var", "void", "while", "with", "yield", "await", "async",
})

_SAFE_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_SAFE_UNARYOPS = (ast.UAdd, ast.USub)


def _clean_ident(raw: str, fallback: str = "item", *, pascal: bool = False) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", raw or "")
    if not tokens:
        return fallback.title() if pascal else fallback
    if pascal:
        out = "".join(t[0].upper() + t[1:] for t in tokens if t)
    else:
        out = "_".join(t.lower() for t in tokens if t)
    if not out or out[0].isdigit():
        out = ("_" if not pascal else "X") + out
    if keyword.iskeyword(out) or out in _JS_RESERVED:
        out += "_val"
    return out


def _split_list(text: str) -> list[str]:
    cleaned = re.sub(r"\band\s+(?:a\s+)?(?:store|manager|crud|repository)\b.*$", "", text, flags=re.I)
    cleaned = re.sub(r"\band\b", ",", cleaned, flags=re.I)
    parts = [p.strip(" .;:[]()") for p in cleaned.split(",")]
    out: list[str] = []
    for p in parts:
        if not p:
            continue
        ident = _clean_ident(p, "")
        if ident and ident not in out:
            out.append(ident)
    return out


def _verify_py(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


# ---------------------------------------------------------------------------
# 1. Arbitrary Class / Data-Model / CRUD Store
# ---------------------------------------------------------------------------

def _synth_class(raw: str, lang: str) -> tuple[str, str, str] | None:
    m = re.search(
        r"\b(?:class|dataclass|model|struct)\s+(?:called\s+|named\s+)?([A-Za-z_][A-Za-z0-9_]*)\s+(?:with|having|containing)\s+(?:fields?\s+|properties\s+|attributes\s+)?([^\n.?!]+)",
        raw,
        re.I,
    )
    if not m:
        return None
    name = _clean_ident(m.group(1), "Item", pascal=True)
    fields_raw = m.group(2)
    want_store = bool(re.search(r"\b(?:store|manager|crud|repository|repo|collection)\b", raw, re.I))
    fields = _split_list(fields_raw)[:16]
    if not fields:
        return None
    first = fields[0]

    if lang == "python":
        field_lines = "\n".join(f"    {f}: object = None" for f in fields)
        checks = ", ".join(repr(f) for f in fields)
        to_dict_lines = ", ".join(f"{f!r}: self.{f}" for f in fields)
        from_dict_args = ", ".join(f"{f}=data.get({f!r})" for f in fields)
        code = (
            "from dataclasses import dataclass\n\n\n"
            f"@dataclass\nclass {name}:\n{field_lines}\n\n"
            "    def validate(self) -> list[str]:\n"
            f"        missing = [k for k in ({checks},) if getattr(self, k) in (None, '')]\n"
            "        return missing\n\n"
            "    def to_dict(self) -> dict:\n"
            f"        return {{{to_dict_lines}}}\n\n"
            "    @classmethod\n"
            f"    def from_dict(cls, data: dict) -> '{name}':\n"
            f"        return cls({from_dict_args})\n"
        )
        if want_store:
            store_name = f"{name}Store"
            code += (
                f"\n\nclass {store_name}:\n"
                "    def __init__(self) -> None:\n"
                "        self._items: dict[int, " + name + "] = {}\n"
                "        self._next_id = 1\n\n"
                f"    def add(self, item: {name}) -> int:\n"
                "        if missing := item.validate():\n"
                '            raise ValueError(f"Missing required field(s): {\', \'.join(missing)}")\n'
                "        item_id = self._next_id\n"
                "        self._next_id += 1\n"
                "        self._items[item_id] = item\n"
                "        return item_id\n\n"
                f"    def get(self, item_id: int) -> {name} | None:\n"
                "        return self._items.get(item_id)\n\n"
                "    def remove(self, item_id: int) -> bool:\n"
                "        return self._items.pop(item_id, None) is not None\n\n"
                f"    def list_all(self) -> list[{name}]:\n"
                "        return list(self._items.values())\n\n"
                f"    def find_by_{first}(self, value) -> list[{name}]:\n"
                f"        return [it for it in self._items.values() if it.{first} == value]\n"
            )
        if not _verify_py(code):
            return None
        note = (
            f"Synthesized Python `{name}` dataclass"
            + (f" + `{name}Store` CRUD manager" if want_store else "")
            + f" with fields: {', '.join(fields)}."
        )
        return name, code, note

    # JavaScript
    ctor_params = ", ".join(fields)
    assigns = "\n".join(f"    this.{f} = {f};" for f in fields)
    keys_arr = ", ".join(f'"{f}"' for f in fields)
    obj_props = ", ".join(f"{f}: this.{f}" for f in fields)
    from_props = ", ".join(f"data.{f}" for f in fields)
    code = (
        f"class {name} {{\n"
        f"  constructor({{ {ctor_params} }} = {{}}) {{\n{assigns}\n  }}\n"
        f"  validate() {{\n    return [{keys_arr}].filter(k => this[k] === undefined || this[k] === null || this[k] === \"\");\n  }}\n"
        f"  toJSON() {{\n    return {{ {obj_props} }};\n  }}\n"
        f"  static fromJSON(data = {{}}) {{\n    return new {name}({{ {ctor_params} }} = data);\n  }}\n"
        "}\n"
    )
    # Fix clean destructuring in fromJSON
    code = code.replace(
        f"return new {name}({{ {ctor_params} }} = data);",
        f"return new {name}({{ {', '.join(f'{f}: data.{f}' for f in fields)} }});",
    )
    if want_store:
        pascal_first = first[0].upper() + first[1:]
        code += (
            f"\nclass {name}Store {{\n"
            "  constructor() { this._items = new Map(); this._nextId = 1; }\n"
            "  add(item) {\n"
            "    const missing = item.validate();\n"
            '    if (missing.length) throw new Error("Missing field(s): " + missing.join(", "));\n'
            "    const id = this._nextId++; this._items.set(id, item); return id;\n"
            "  }\n"
            "  get(id) { return this._items.get(id) ?? null; }\n"
            "  remove(id) { return this._items.delete(id); }\n"
            "  listAll() { return Array.from(this._items.values()); }\n"
            f"  findBy{pascal_first}(value) {{ return this.listAll().filter(it => it.{first} === value); }}\n"
            "}\n"
        )
    note = (
        f"Synthesized JavaScript `{name}` class"
        + (f" + `{name}Store` CRUD manager" if want_store else "")
        + f" with fields: {', '.join(fields)}."
    )
    return name, code, note


# ---------------------------------------------------------------------------
# 2. Arbitrary Finite State Machine
# ---------------------------------------------------------------------------

def _synth_state_machine(raw: str, lang: str) -> tuple[str, str, str] | None:
    m = re.search(
        r"\bstate\s+machine\s+(?:(?:called|named)\s+([A-Za-z_][A-Za-z0-9_]*)\s+|([A-Za-z_][A-Za-z0-9_]*)\s+)?with\s+states?\s+([^\n.?!]+)",
        raw,
        re.I,
    )
    if not m:
        return None
    name = _clean_ident(m.group(1) or m.group(2) or "StateMachine", "StateMachine", pascal=True)
    states = _split_list(m.group(3))[:20]
    if len(states) < 2:
        return None
    transitions = {
        states[i]: [states[i + 1]] if i + 1 < len(states) else []
        for i in range(len(states))
    }

    if lang == "python":
        trans_repr = "{\n" + "\n".join(
            f"        {s!r}: {nxt!r}," for s, nxt in transitions.items()
        ) + "\n    }"
        code = (
            f"class {name}:\n"
            f"    TRANSITIONS: dict[str, list[str]] = {trans_repr}\n\n"
            f"    def __init__(self, initial: str = {states[0]!r}) -> None:\n"
            "        if initial not in self.TRANSITIONS:\n"
            '            raise ValueError(f"Unknown initial state: {initial!r}")\n'
            "        self.initial = initial\n"
            "        self.state = initial\n"
            "        self.history: list[str] = [initial]\n\n"
            "    def can_transition(self, target: str) -> bool:\n"
            "        return target in self.TRANSITIONS.get(self.state, [])\n\n"
            "    def transition(self, target: str) -> str:\n"
            "        if not self.can_transition(target):\n"
            '            raise ValueError(f"Invalid transition: {self.state!r} -> {target!r}")\n'
            "        self.state = target\n"
            "        self.history.append(target)\n"
            "        return self.state\n\n"
            "    def reset(self) -> str:\n"
            "        self.state = self.initial\n"
            "        self.history = [self.initial]\n"
            "        return self.state\n"
        )
        if not _verify_py(code):
            return None
        return name, code, f"Synthesized Python finite state machine `{name}` with states: {' → '.join(states)}."

    trans_js = "{\n" + "\n".join(
        f'    "{s}": [{", ".join(repr(x).replace(chr(39), chr(34)) for x in nxt)}],'
        for s, nxt in transitions.items()
    ) + "\n  }"
    code = (
        f"class {name} {{\n"
        f'  constructor(initial = "{states[0]}") {{\n'
        f"    this.transitions = {trans_js};\n"
        '    if (!(initial in this.transitions)) throw new Error("Unknown initial state: " + initial);\n'
        "    this.initial = initial;\n"
        "    this.state = initial;\n"
        "    this.history = [initial];\n"
        "  }\n"
        "  canTransition(target) { return (this.transitions[this.state] || []).includes(target); }\n"
        "  transition(target) {\n"
        '    if (!this.canTransition(target)) throw new Error(`Invalid transition: ${this.state} -> ${target}`);\n'
        "    this.state = target;\n"
        "    this.history.push(target);\n"
        "    return this.state;\n"
        "  }\n"
        "  reset() { this.state = this.initial; this.history = [this.initial]; return this.state; }\n"
        "}\n"
    )
    return name, code, f"Synthesized JavaScript finite state machine `{name}` with states: {' → '.join(states)}."


# ---------------------------------------------------------------------------
# 3. Safe Arbitrary Formula / Expression Function
# ---------------------------------------------------------------------------

def _safe_expr(expr_text: str, params: set[str]) -> ast.Expression | None:
    try:
        tree = ast.parse(expr_text.strip(), mode="eval")
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Expression):
            continue
        if isinstance(node, ast.BinOp) and isinstance(node.op, _SAFE_BINOPS):
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, _SAFE_UNARYOPS):
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            continue
        if isinstance(node, ast.Name) and node.id in params and isinstance(node.ctx, ast.Load):
            continue
        if isinstance(node, (ast.Load, *_SAFE_BINOPS, *_SAFE_UNARYOPS)):
            continue
        return None
    return tree


def _expr_to_js(node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
        return repr(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.UnaryOp):
        op = "-" if isinstance(node.op, ast.USub) else "+"
        return f"({op}{_expr_to_js(node.operand)})"
    if isinstance(node, ast.BinOp):
        l, r = _expr_to_js(node.left), _expr_to_js(node.right)
        if isinstance(node.op, ast.FloorDiv):
            return f"Math.floor(({l}) / ({r}))"
        op_map = {
            ast.Add: "+", ast.Sub: "-", ast.Mult: "*",
            ast.Div: "/", ast.Mod: "%", ast.Pow: "**",
        }
        return f"({l} {op_map[type(node.op)]} {r})"
    raise ValueError("Unsupported AST node")


def _synth_formula(raw: str, lang: str) -> tuple[str, str, str] | None:
    m = re.search(
        r"\bfunction\s+(?:called\s+|named\s+)?([A-Za-z_][A-Za-z0-9_]*)\s+taking\s+([A-Za-z0-9_,\s]+?)\s+that\s+returns?\s+([^\n;]+)",
        raw.strip().rstrip(".?!"),
        re.I,
    )
    if not m:
        return None
    name = m.group(1) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", m.group(1)) else _clean_ident(m.group(1), "compute")
    if keyword.iskeyword(name) or name in _JS_RESERVED:
        name += "_fn"
    params = _split_list(m.group(2))
    if not params:
        return None
    expr_str = m.group(3).strip()
    parsed = _safe_expr(expr_str, set(params))
    if not parsed:
        return None
    if lang == "python":
        code = f"def {name}({', '.join(params)}):\n    return {ast.unparse(parsed.body)}\n"
        if not _verify_py(code):
            return None
        return name, code, f"Synthesized Python formula function `{name}({', '.join(params)})`."
    js_expr = _expr_to_js(parsed.body)
    code = f"function {name}({', '.join(params)}) {{\n  return {js_expr};\n}}\n"
    return name, code, f"Synthesized JavaScript formula function `{name}({', '.join(params)})`."


# ---------------------------------------------------------------------------
# 4. Arbitrary Chained Data-Pipeline Function
# ---------------------------------------------------------------------------

def _parse_pipeline_steps(spec: str) -> list[tuple[str, object]]:
    # Split on commas or " then " / " and "
    raw_steps = re.split(r"\s*,\s*|\s+\bthen\b\s+|\s+\band\b\s+", spec.strip().rstrip(".?!"), flags=re.I)
    steps: list[tuple[str, object]] = []
    for chunk in raw_steps:
        s = chunk.strip().lower()
        s = re.sub(r"^(?:returns?|return|gives?|outputs?)\s+", "", s)
        if not s:
            continue
        if m := re.search(r"(?:filter(?:s|ing)?|keep(?:s|ing)?|above|greater than|>)\s*(>=|<=|>|<)?\s*(-?\d+(?:\.\d+)?)", s):
            op = m.group(1) or (">" if ("above" in s or "greater" in s or ">" in s) else ">")
            if "below" in s or "less than" in s:
                op = "<"
            steps.append(("filter_cmp", (op, float(m.group(2)) if "." in m.group(2) else int(m.group(2)))))
        elif re.search(r"\b(?:below|less than)\b\s*(-?\d+(?:\.\d+)?)", s):
            m2 = re.search(r"(-?\d+(?:\.\d+)?)", s)
            val = float(m2.group(1)) if "." in m2.group(1) else int(m2.group(1))
            steps.append(("filter_cmp", ("<", val)))
        elif re.search(r"\bev(?:e|a)n\b", s):
            steps.append(("filter_even", None))
        elif re.search(r"\bodd\b", s):
            steps.append(("filter_odd", None))
        elif re.search(r"\bpositive\b", s):
            steps.append(("filter_cmp", (">", 0)))
        elif re.search(r"\bnegative\b", s):
            steps.append(("filter_cmp", ("<", 0)))
        elif re.search(r"\bnon[- ]?empty\b", s):
            steps.append(("filter_nonempty", None))
        elif re.search(r"\bdouble(?:s|d|ing)?\b", s):
            steps.append(("mul", 2))
        elif re.search(r"\btriple(?:s|d|ing)?\b", s):
            steps.append(("mul", 3))
        elif m := re.search(r"\bmultiply(?:ing|ies)?\s+(?:each\s+)?by\s*(-?\d+(?:\.\d+)?)", s):
            steps.append(("mul", float(m.group(1)) if "." in m.group(1) else int(m.group(1))))
        elif re.search(r"\bsquare(?:s|d|ing)?\b", s):
            steps.append(("square", None))
        elif m := re.search(r"\badd(?:s|ing)?\s+(-?\d+(?:\.\d+)?)", s):
            steps.append(("add", float(m.group(1)) if "." in m.group(1) else int(m.group(1))))
        elif m := re.search(r"\bsubtract(?:s|ing)?\s+(-?\d+(?:\.\d+)?)", s):
            steps.append(("sub", float(m.group(1)) if "." in m.group(1) else int(m.group(1))))
        elif re.search(r"\b(?:abs|absolute)\b", s):
            steps.append(("abs", None))
        elif re.search(r"\b(?:lower(?:case)?)\b", s):
            steps.append(("lower", None))
        elif re.search(r"\b(?:upper(?:case)?)\b", s):
            steps.append(("upper", None))
        elif re.search(r"\b(?:trim|strip)\b", s):
            steps.append(("trim", None))
        elif re.search(r"\b(?:dedup(?:licates?)?|unique|distinct)\b", s):
            steps.append(("unique", None))
        elif re.search(r"\b(?:sort(?:s|ed|ing)?\s+desc(?:ending)?|reverse\s+sort)\b", s):
            steps.append(("sort_desc", None))
        elif re.search(r"\bsort(?:s|ed|ing)?(?:\s+asc(?:ending)?)?\b", s):
            steps.append(("sort_asc", None))
        elif re.search(r"\breverse(?:s|d|ing)?\b", s):
            steps.append(("reverse", None))
        elif m := re.search(r"\b(?:top|first)\s+(\d+)\b", s):
            steps.append(("top", int(m.group(1))))
        elif m := re.search(r"\blast\s+(\d+)\b", s):
            steps.append(("last", int(m.group(1))))
        elif re.search(r"\b(?:sum(?:s|med|ming)?|total)\b", s):
            steps.append(("sum", None))
        elif re.search(r"\b(?:averages?|mean|avg)\b", s):
            steps.append(("avg", None))
        elif re.search(r"\bcount\b", s):
            steps.append(("count", None))
        elif re.search(r"\bmax(?:imum)?\b", s):
            steps.append(("max", None))
        elif re.search(r"\bmin(?:imum)?\b", s):
            steps.append(("min", None))
        elif re.search(r"\bjoin\b", s):
            steps.append(("join", None))
    return steps


def _synth_pipeline(raw: str, lang: str) -> tuple[str, str, str] | None:
    m = re.search(
        r"\bfunction\s+(?:called\s+|named\s+)?([A-Za-z_][A-Za-z0-9_]*)(?:\s+taking\s+([A-Za-z_][A-Za-z0-9_]*))?\s+(?:that|to)\s+(.+)",
        raw.strip().rstrip(".?!"),
        re.I,
    )
    if not m:
        return None
    name = m.group(1)
    if name.lower() in {"to", "that", "for", "which", "in", "of", "the", "a", "an", "with", "on", "is", "it", "my"}:
        return None
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or keyword.iskeyword(name) or name in _JS_RESERVED:
        name = _clean_ident(name, "pipeline")
    param = m.group(2) or "items"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", param) or keyword.iskeyword(param) or param in _JS_RESERVED:
        param = "items"
    steps = _parse_pipeline_steps(m.group(3))
    if not steps or (not m.group(2) and len(steps) < 2):
        return None

    if lang == "python":
        lines = [f"def {name}({param}):", f"    result = list({param})"]
        for kind, arg in steps:
            if kind == "filter_cmp":
                op, val = arg
                lines.append(f"    result = [x for x in result if x {op} {val!r}]")
            elif kind == "filter_even":
                lines.append("    result = [x for x in result if x % 2 == 0]")
            elif kind == "filter_odd":
                lines.append("    result = [x for x in result if x % 2 != 0]")
            elif kind == "filter_nonempty":
                lines.append("    result = [x for x in result if x]")
            elif kind == "mul":
                lines.append(f"    result = [x * {arg!r} for x in result]")
            elif kind == "square":
                lines.append("    result = [x * x for x in result]")
            elif kind == "add":
                lines.append(f"    result = [x + {arg!r} for x in result]")
            elif kind == "sub":
                lines.append(f"    result = [x - {arg!r} for x in result]")
            elif kind == "abs":
                lines.append("    result = [abs(x) for x in result]")
            elif kind == "lower":
                lines.append("    result = [str(x).lower() for x in result]")
            elif kind == "upper":
                lines.append("    result = [str(x).upper() for x in result]")
            elif kind == "trim":
                lines.append("    result = [str(x).strip() for x in result]")
            elif kind == "unique":
                lines.append("    result = list(dict.fromkeys(result))")
            elif kind == "sort_asc":
                lines.append("    result = sorted(result)")
            elif kind == "sort_desc":
                lines.append("    result = sorted(result, reverse=True)")
            elif kind == "reverse":
                lines.append("    result = list(reversed(result))")
            elif kind == "top":
                lines.append(f"    result = result[:{arg}]")
            elif kind == "last":
                lines.append(f"    result = result[-{arg}:]" if arg else "    result = []")
            elif kind == "sum":
                lines.append("    return sum(result)")
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
            elif kind == "avg":
                lines.append("    return sum(result) / len(result) if result else 0")
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
            elif kind == "count":
                lines.append("    return len(result)")
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
            elif kind == "max":
                lines.append("    return max(result) if result else None")
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
            elif kind == "min":
                lines.append("    return min(result) if result else None")
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
            elif kind == "join":
                lines.append('    return ", ".join(str(x) for x in result)')
                code = "\n".join(lines) + "\n"
                return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None
        lines.append("    return result")
        code = "\n".join(lines) + "\n"
        return (name, code, f"Synthesized Python pipeline `{name}` ({len(steps)} steps).") if _verify_py(code) else None

    # JavaScript
    lines = [f"function {name}({param}) {{", f"  let result = Array.from({param});"]
    for kind, arg in steps:
        if kind == "filter_cmp":
            op, val = arg
            lines.append(f"  result = result.filter(x => x {op} {val!r});")
        elif kind == "filter_even":
            lines.append("  result = result.filter(x => x % 2 === 0);")
        elif kind == "filter_odd":
            lines.append("  result = result.filter(x => x % 2 !== 0);")
        elif kind == "filter_nonempty":
            lines.append("  result = result.filter(Boolean);")
        elif kind == "mul":
            lines.append(f"  result = result.map(x => x * {arg!r});")
        elif kind == "square":
            lines.append("  result = result.map(x => x * x);")
        elif kind == "add":
            lines.append(f"  result = result.map(x => x + {arg!r});")
        elif kind == "sub":
            lines.append(f"  result = result.map(x => x - {arg!r});")
        elif kind == "abs":
            lines.append("  result = result.map(x => Math.abs(x));")
        elif kind == "lower":
            lines.append("  result = result.map(x => String(x).toLowerCase());")
        elif kind == "upper":
            lines.append("  result = result.map(x => String(x).toUpperCase());")
        elif kind == "trim":
            lines.append("  result = result.map(x => String(x).trim());")
        elif kind == "unique":
            lines.append("  result = Array.from(new Set(result));")
        elif kind == "sort_asc":
            lines.append("  result = result.slice().sort((a, b) => (typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b))));")
        elif kind == "sort_desc":
            lines.append("  result = result.slice().sort((a, b) => (typeof a === 'number' && typeof b === 'number' ? b - a : String(b).localeCompare(String(a))));")
        elif kind == "reverse":
            lines.append("  result = result.slice().reverse();")
        elif kind == "top":
            lines.append(f"  result = result.slice(0, {arg});")
        elif kind == "last":
            lines.append(f"  result = result.slice(-{arg});" if arg else "  result = [];")
        elif kind == "sum":
            lines.append("  return result.reduce((a, b) => a + b, 0);")
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
        elif kind == "avg":
            lines.append("  return result.length ? result.reduce((a, b) => a + b, 0) / result.length : 0;")
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
        elif kind == "count":
            lines.append("  return result.length;")
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
        elif kind == "max":
            lines.append("  return result.length ? Math.max(...result) : null;")
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
        elif kind == "min":
            lines.append("  return result.length ? Math.min(...result) : null;")
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
        elif kind == "join":
            lines.append('  return result.map(String).join(", ");')
            return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."
    lines.append("  return result;")
    return name, "\n".join(lines) + "\n}\n", f"Synthesized JavaScript pipeline `{name}` ({len(steps)} steps)."


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def synthesize_code(raw: str, lang: str = "python") -> tuple[str, str, str] | None:
    """Return (symbol_name, code, summary) synthesized dynamically from raw prompt."""
    norm_lang = "javascript" if lang in ("js", "javascript") else "python"
    for fn in (_synth_state_machine, _synth_class, _synth_formula, _synth_pipeline):
        res = fn(raw, norm_lang)
        if res is not None:
            return res
    return None


def synthesize_answer(raw: str, q: str, lang: str, state: dict, turn) -> Answer | None:
    """Build a chat Answer using the compositional synthesizer."""
    res = synthesize_code(raw, lang)
    if res is None:
        return None
    name, code, note = res
    norm_lang = "javascript" if lang in ("js", "javascript") else "python"
    turn.event("synthesize", f"Compositional {norm_lang} synthesis for {name}")
    state["program"] = {"op": name, "lang": norm_lang, "name": name, "units": None}
    block = f"```{norm_lang}\n{code.rstrip()}\n```"
    return Answer(block + "\n\n" + note, "how_to_code", 0.92, (note,), block)
