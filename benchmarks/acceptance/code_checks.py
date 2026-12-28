"""Independent checks for *synthetic fixtures only*. Never give these helpers user files."""

from __future__ import annotations

import ast
import builtins
from copy import deepcopy
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess

from scenarios import verdict

_js = None


def close():
    if _js is not None:
        _js.stdin.close()
        _js.wait(timeout=10)


def block(reply, lang):
    m = re.search(r"```(?:" + lang + r")\s*\n([\s\S]*?)\n```", reply, re.I)
    if not m:
        raise ValueError(f"No {lang} block")
    return m[1]


def python_function(src, name, pairs):
    # Validate that this is a single pure function from the numeric/list exercise set.
    # No imports, calls to system services, decorators, dynamic attribute lookups or stdin.
    tree = ast.parse(src)
    if (
        len(tree.body) != 1
        or not isinstance(tree.body[0], ast.FunctionDef)
        or tree.body[0].name != name
    ):
        return False
    if tree.body[0].decorator_list or tree.body[0].args.defaults:
        return False
    safe = {
        k: getattr(builtins, k)
        for k in (
            "abs",
            "all",
            "any",
            "bool",
            "dict",
            "enumerate",
            "float",
            "int",
            "len",
            "list",
            "map",
            "max",
            "min",
            "range",
            "reversed",
            "round",
            "set",
            "sorted",
            "str",
            "sum",
            "tuple",
            "zip",
            "ValueError",
        )
    }
    safe["math"] = math
    allowed = set(
        "sort strip upper lower casefold reverse fromkeys append add sqrt isqrt pi factorial prod".split()
    )
    for node in ast.walk(tree):
        if isinstance(
            node,
            (
                ast.Import,
                ast.ImportFrom,
                ast.Global,
                ast.Nonlocal,
                ast.ClassDef,
                ast.While,
                ast.AsyncFunctionDef,
                ast.With,
                ast.Try,
            ),
        ):
            return False
        if isinstance(node, ast.Attribute) and node.attr not in allowed:
            return False
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            return False
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name)
            and node.func.id in safe
            or isinstance(node.func, ast.Attribute)
            and node.func.attr in allowed
        ):
            return False
    ns = {"__builtins__": safe}
    exec(compile(tree, "<synthetic exercise>", "exec", dont_inherit=True), ns)
    for args, expected in pairs:
        actual = ns[name](*deepcopy(args))
        if (
            type(expected) is float
            and isinstance(actual, (int, float))
            and math.isclose(expected, actual, abs_tol=1e-8)
        ):
            continue
        if actual != expected or isinstance(expected, bool) != isinstance(actual, bool):
            return False
    return True


def js_function(src, name, pairs):
    global _js
    if _js is None:
        _js = subprocess.Popen(
            [
                "node",
                "--max-old-space-size=96",
                str(Path(__file__).with_name("check_functions.js")),
            ],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
    _js.stdin.write(json.dumps([src, name, pairs]) + "\n")
    _js.stdin.flush()
    result = _js.stdout.readline().strip()
    if result != "pass":
        raise ValueError(result or "Node process ended unexpectedly")
    return True


def query(code, fixture, ordered):
    if not re.match(r"^\s*SELECT\b", code, re.I) or ";" in code.strip().rstrip(";"):
        return False
    table, g, v, data, expected = fixture
    db = sqlite3.connect(":memory:")
    try:
        db.execute(f'CREATE TABLE "{table}" ("{g}" TEXT, "{v}" INTEGER)')
        db.executemany(
            f'INSERT INTO "{table}" VALUES (?,?)',
            [(k, n) for k, row in data.items() for n in row],
        )
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(lambda: 1, 10000)
        actual = db.execute(code).fetchmany(len(expected) + 1)
        return (actual if ordered else sorted(actual)) == expected
    finally:
        db.close()


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.ids = set()
        self.words = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.ids.add(dict(attrs).get("id", "").lower())
        if tag in ("style", "script"):
            self.hidden = True

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.words.append(data)


def site(reply, spec):
    tech = spec["tech"]
    if tech == "HTML":
        html = block(reply, "html")
    else:
        src = block(reply, "python|py")
        tree = ast.parse(src)
        if (
            "127.0.0.1" not in src
            or "0.0.0.0" in src
            or "SimpleHTTPRequestHandler" in src
        ):
            return False
        if ("flask" in src.casefold()) != (tech == "Flask"):
            return False
        if tech == "Python" and "http.server" not in src:
            return False
        html = next(
            n.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and "<!doctype html" in n.value.lower()
        )
    page = Page()
    page.feed(html)
    page.close()
    visible = " ".join(page.words)
    if (
        not all(t in page.tags for t in ("title", "style", "main", "h1", "body"))
        or "viewport" not in html
    ):
        return False
    if spec["title"] not in visible or not re.search(spec["subject"], visible, re.I):
        return False
    if (
        spec["feature"] not in page.ids
        or spec["feature"] in ("todo", "counter", "theme")
        and ("button" not in page.tags or "script" not in page.tags)
    ):
        return False
    # Compare the declared accent by its hue, not by a marker or CSS class name.
    import colorsys

    match = re.search(r"--(?:accent|brand|primary)\s*:\s*#([0-9a-f]{6})\b", html, re.I)
    if not match or "var(--" not in html:
        return False
    rgb = bytes.fromhex(match[1])
    h, s, v = colorsys.rgb_to_hsv(*(b / 255 for b in rgb))
    target = dict(
        red=0, teal=175, pink=330, blue=220, purple=270, orange=27, green=135, gold=46
    )[spec["color"]]
    return s > 0.28 and abs((h * 360 - target + 180) % 360 - 180) <= 22


def validate(case, replies):
    text = replies[-1]
    if case.check == "site":
        return site(text, case.expected)
    if case.check == "function":
        lang, name, pairs = case.expected
        if lang == "Python":
            return python_function(block(text, "python|py"), name, pairs)
        return js_function(block(text, "javascript|js"), name, pairs)
    if case.check in ("sql", "ordered_sql"):
        return query(
            block(text, "sql|sqlite"), case.expected, case.check == "ordered_sql"
        )
    return verdict(case, replies)
