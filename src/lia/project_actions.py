"""Static Cofriend Code proposals and explicit, bounded local command execution."""

from __future__ import annotations

import ast
import difflib
import io
import json
import keyword
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import tokenize
from dataclasses import dataclass

from . import diagnostics
from .project_space import inspect_file, redact, SENSITIVE


def checked_identifier(s):
    if not s.isidentifier() or keyword.iskeyword(s) or s.startswith("__"):
        raise ValueError("Use a non-reserved Python name.")
    return s


def rename_symbol(source, old, new):
    checked_identifier(old)
    checked_identifier(new)
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    if any(t.type == tokenize.NAME and t.string == new for t in tokens):
        raise ValueError("The destination name already occurs. Choose a distinct name.")
    changes = [t for t in tokens if t.type == tokenize.NAME and t.string == old]
    if not changes:
        return source
    lines = source.splitlines(keepends=True)
    for t in reversed(changes):
        n, j = t.start
        line = lines[n - 1]
        lines[n - 1] = line[:j] + new + line[t.end[1] :]
    return "".join(lines)


def fix(text, path):
    """Offer one conservative repair. Runtime assumptions remain reviewable."""
    found = diagnostics.inspect(text, path)
    if not found:
        raise ValueError(
            "No supported Python issue found. Paste the failing assertion or edit manually."
        )
    lines = text.splitlines(keepends=True)
    for f in found:
        if f.code == "SyntaxError" and "expected ':'" in f.message:
            i = f.line - 1
            if not 0 <= i < len(lines):
                continue
            line = lines[i]
            body, _, comment = line.partition("#")
            lines[i] = (
                body.rstrip()
                + ":"
                + body[len(body.rstrip()) :]
                + ("#" + comment if _ else "")
            )
            if diagnostics.syntax("".join(lines))[0]:
                return (
                    "".join(lines),
                    "Close the block header at line " + str(f.line) + ".",
                )
        if f.code == "NameError":
            tree = ast.parse(text)
            for fn in ast.walk(tree):
                if not isinstance(
                    fn, diagnostics.FUNCTIONS
                ) or not fn.lineno <= f.line <= (fn.end_lineno or fn.lineno):
                    continue
                names = {
                    arg.arg
                    for arg in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
                }
                names.update(
                    n.id
                    for n in ast.walk(fn)
                    if isinstance(n, ast.Name)
                    and isinstance(n.ctx, ast.Store)
                    and n.lineno < f.line
                )
                candidates = difflib.get_close_matches(
                    f.name, sorted(names), n=2, cutoff=0.72
                )
                if len(candidates) != 1:
                    continue
                proposed = rename_symbol_in_scope(text, fn, f.name, candidates[0])
                if proposed != text and len(diagnostics.inspect(proposed, path)) < len(
                    found
                ):
                    return (
                        proposed,
                        f"Line {f.line} · possible misspelling of {candidates[0]} in {fn.name}. Confirm this binding.",
                    )
        if f.code == "Mutation":
            i = f.line - 1
            m = re.match(
                r"^(\s*)(\w+)\s*=\s*(\2\.(?:append|extend|sort|reverse)\()", lines[i]
            )
            if m:
                lines[i] = m[1] + lines[i][m.start(3) :]
                return "".join(lines), "Retain the list after its in-place mutation."
        if f.code == "Identity":
            i = f.line - 1
            tokens = list(
                tokenize.generate_tokens(io.StringIO(lines[i].lstrip()).readline)
            )
            for j, t in enumerate(tokens):
                if t.type != tokenize.NAME or t.string != "is":
                    continue
                neg = tokens[j + 1].string == "not"
                other = tokens[j + 1 + int(neg)]
                if other.type not in (tokenize.STRING, tokenize.NUMBER):
                    continue
                offset = len(lines[i]) - len(lines[i].lstrip())
                lines[i] = (
                    lines[i][: offset + t.start[1]]
                    + ("!= " if neg else "== ")
                    + lines[i][offset + other.start[1] :]
                )
                return "".join(lines), "Use equality to compare literal values."
    result = diagnostics.preview_fix(text, found)
    if result and not any(
        t.type == tokenize.COMMENT
        for t in tokenize.generate_tokens(io.StringIO(text).readline)
    ):
        return (
            result[0]
            + ("\n" if text.endswith("\n") and not result[0].endswith("\n") else ""),
            result[1],
        )
    raise ValueError(
        found[0].render()
        + " No conservative automatic repair. Inspect the location in the editor."
    )


def rename_symbol_in_scope(text, fn, old, new):
    # Replace bare name loads only. AST column offsets count UTF-8 bytes.
    lines = text.encode("utf8").splitlines(keepends=True)
    uses = [
        node
        for node in ast.walk(fn)
        if isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Load)
        and node.id == old
    ]
    for node in sorted(uses, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        line = lines[node.lineno - 1]
        lines[node.lineno - 1] = (
            line[: node.col_offset] + new.encode() + line[node.end_col_offset :]
        )
    return b"".join(lines).decode()


def regression(space, doc, example):
    """Turn a user-specified literal input and expected output into a reviewed test."""
    name = Path(doc.name)
    if (
        name.suffix != ".py"
        or name.stem == "__init__"
        or not all(
            p.isidentifier() and not keyword.iskeyword(p)
            for p in name.with_suffix("").parts
        )
    ):
        raise ValueError("Select an importable Python module.")
    message = "Use a literal example, such as total([2, 5]) == 7."
    if len(example) > 1000:
        raise ValueError(message)
    try:
        expr = ast.parse(example.strip().removeprefix("assert "), mode="eval").body
    except SyntaxError:
        raise ValueError(message) from None
    if not (
        isinstance(expr, ast.Compare)
        and len(expr.ops) == 1
        and isinstance(expr.ops[0], ast.Eq)
        and isinstance(expr.left, ast.Call)
        and isinstance(expr.left.func, ast.Name)
    ):
        raise ValueError(message)
    call = expr.left
    func = checked_identifier(call.func.id)
    if not any(n == func for n, _, _ in inspect_file(doc).symbols):
        raise ValueError("The selected module has no matching definition.")
    try:
        for node in [
            *call.args,
            *[kw.value for kw in call.keywords],
            expr.comparators[0],
        ]:
            ast.literal_eval(node)
        if any(kw.arg is None for kw in call.keywords):
            raise ValueError
    except (TypeError, ValueError, RecursionError):
        raise ValueError(message) from None
    mod = ".".join(name.with_suffix("").parts)
    if mod.startswith("src."):
        mod = mod[4:]
    test = space.read("test_" + name.stem + "_" + func + ".py", new=True)
    if test.revision != "absent":
        raise ValueError(
            "A regression file already exists. Edit it manually to add another case."
        )
    code = (
        "import unittest\n\n"
        + f"from {mod} import {func}\n\n\nclass Regression(unittest.TestCase):\n"
        + f"    def test_{func}(self):\n        self.assertEqual({ast.unparse(call)}, {ast.unparse(expr.comparators[0])})\n"
    )
    return test, code, "Run the supplied example as a unittest."


def plan(space, doc, request):
    """Return a review token, never run project code from a prompt."""
    q = request.strip()
    if not q or len(q) > 1500:
        raise ValueError("Describe one change in under 1,500 characters.")
    m = re.fullmatch(
        r"(?:rename|refactor) (\w+) (?:as|to) (\w+)(?: (across (?:the )?project|in project))?",
        q,
        re.I,
    )
    edits = []
    if m:
        names = space.files if m[3] else [doc.name]
        for name in names:
            if not name.endswith(".py"):
                continue
            d = doc if name == doc.name else space.read(name)
            if not re.search(r"\b" + re.escape(m[1]) + r"\b", d.body):
                continue
            text = rename_symbol(d.body, m[1], m[2])
            if text != d.body:
                edits.append(
                    (
                        d,
                        text,
                        "Rename exact Python identifier tokens. Check shadowed names in the diff.",
                    )
                )
        if not edits:
            raise ValueError("No Python identifier matched.")
    elif re.fullmatch(
        r"(?:add|update|write) (?:api )?(?:docs|documentation)(?: for (?:this )?file)?",
        q,
        re.I,
    ):
        summary = inspect_file(doc)
        names = [(n, i) for n, i, _ in summary.symbols if not n.startswith("_")]
        if not names:
            raise ValueError("No public declarations found.")
        target = space.read(doc.name + ".md", new=True)
        a, b = "<!-- cofriend:api -->", "<!-- /cofriend:api -->"
        block = "\n".join(
            [
                a,
                "## " + doc.name,
                "",
                *(f"- `{n}` at line {line}" for n, line in names),
                b,
            ]
        )
        body = target.body
        if a in body and b in body:
            body = body.split(a, 1)[0] + block + body.split(b, 1)[1]
        else:
            body = (body.rstrip() + "\n\n" if body else "") + block + "\n"
        edits.append(
            (target, body, "List the module's public symbols in a Markdown companion.")
        )
    elif doc.name.endswith(".py"):
        m = re.fullmatch(
            r"(?:(?:fix|repair)(?: (?:the )?(?:bug|crash|error))?(?: and|,)?\s*)?(?:add |write |generate )?(?:a )?(?:regression )?test(?: for)?[: ]+(.+)",
            q,
            re.I,
        )
        if re.match(r"(fix|repair)\b", q, re.I):
            body, note = fix(doc.body, doc.name)
            edits.append((doc, body, note))
        if m:
            edits.append(regression(space, doc, m[1]))
        if not edits:
            raise ValueError(
                "Try fix, test fn(2) == 4, rename old to new, or write docs."
            )
    else:
        raise ValueError("Use search and replace in this language, or try write docs.")
    return space.propose(edits)


@dataclass(frozen=True)
class Command:
    token: str
    action: str
    args: tuple[str, ...]
    timeout: int

    @property
    def display(self):
        return subprocess.list2cmdline(self.args)


@dataclass(frozen=True)
class Result:
    action: str
    code: int | None
    seconds: float
    output: str
    status: str


def _program(root, names):
    if any(n in ("python", "python3") for n in names) and sys.executable:
        exe = Path(sys.executable).resolve()
        if exe.is_file() and not exe.is_relative_to(root):
            return str(exe)
    for name in names:
        path = shutil.which(name)
        if not path:
            continue
        path = Path(path).resolve()
        if path.is_file() and not path.is_relative_to(root):
            return str(path)
    raise ValueError(
        "Install a system copy of "
        + names[0]
        + " outside the project to use this action."
    )


ACTIONS = (
    "Git status",
    "Git diff",
    "Git checkpoint",
    "Python tests",
    "Pytest",
    "Python build",
    "Node tests",
    "Node build",
    "Rust check",
    "Rust tests",
    "Go tests",
)


class Runner:
    """One-use command permissions. Session trust applies only to identical reviewed commands."""

    def __init__(self, space):
        self.space = space
        self.pending = None
        self.busy = threading.Lock()
        self.approved = set()

    def prepare(self, action, timeout=60):
        self.pending = None
        if type(timeout) is not int or not 1 <= timeout <= 600:
            raise ValueError("Choose a timeout from 1 to 600 seconds.")
        base = self.space.root
        if action.startswith("Git "):
            if not (base / ".git").exists() or (base / ".git").is_symlink():
                raise ValueError("Select a Git working tree root.")
            tool = _program(base, ["git"])
            args = [
                tool,
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=" + os.devnull,
                "--no-pager",
            ]
            if action == "Git status":
                args += ["status", "--short", "--branch"]
            elif action == "Git diff":
                args += ["diff", "--no-ext-diff", "--no-textconv", "--stat", "--patch"]
            elif action == "Git checkpoint":
                args += [
                    "branch",
                    "cofriend/checkpoint-"
                    + time.strftime("%Y%m%d-%H%M%S")
                    + "-"
                    + secrets.token_hex(2),
                    "HEAD",
                ]
            else:
                raise ValueError("Unknown Git action.")
        elif action in ("Python tests", "Pytest", "Python build"):
            tool = _program(
                base,
                ["python3", "python"] if os.name != "nt" else ["python", "python3"],
            )
            args = [tool, "-I", "-B"]
            if action == "Python tests":
                # Discover both root-level regressions and non-package tests/ directories.
                code = (
                    "import sys,unittest,pathlib;root=pathlib.Path.cwd();sys.path[:0]=[str(root),str(root/'src')];"
                    "suite=unittest.defaultTestLoader.discover('.');"
                    "extra=root/'tests';"
                    "suite.addTests(unittest.TestLoader().discover('tests')) if extra.is_dir() and not (extra/'__init__.py').is_file() else None;"
                    "n=suite.countTestCases();r=unittest.TextTestRunner(verbosity=2).run(suite);"
                    "sys.exit(0 if n and r.wasSuccessful() else 1 if n else 5)"
                )
                args += ["-c", code]
            elif action == "Pytest":
                args += ["-m", "pytest", "-q"]
            else:
                args += ["-m", "build", "--no-isolation"]
        elif action in ("Node build", "Node tests"):
            args = [
                _program(base, ["npm"]),
                "run",
                "build" if action == "Node build" else "test",
            ]
        elif action in ("Rust tests", "Rust check"):
            args = [
                _program(base, ["cargo"]),
                "test" if action == "Rust tests" else "check",
                "--offline",
            ]
        elif action == "Go tests":
            args = [_program(base, ["go"]), "test", "./..."]
        else:
            raise ValueError("Choose a listed build or test command.")
        self.pending = Command(secrets.token_hex(18), action, tuple(args), timeout)
        return self.pending

    def terminal(self, line, timeout=60):
        """Parse a single developer command, with no shell or file redirection."""
        import shlex

        self.pending = None
        if type(timeout) is not int or not 1 <= timeout <= 600:
            raise ValueError("Choose 1 to 600 seconds.")
        if (
            len(line) > 1024
            or any(c in line for c in "\n\r\x00|;&<>")
            or SENSITIVE.search(line)
        ):
            raise ValueError(
                "Use one short command without secrets or shell operators."
            )
        words = shlex.split(line)
        aliases = {
            "git status": "Git status",
            "git diff": "Git diff",
            "python -m unittest": "Python tests",
            "pytest": "Pytest",
            "npm test": "Node tests",
            "npm run build": "Node build",
            "cargo check": "Rust check",
            "cargo test": "Rust tests",
            "go test ./...": "Go tests",
            "python -m build": "Python build",
        }
        if " ".join(words) in aliases:
            return self.prepare(aliases[" ".join(words)], timeout)
        if len(words) < 2 or words[0] not in ("python", "python3", "node"):
            raise ValueError(
                "Run a project Python or Node file, or choose a listed test, build or Git action."
            )
        entry = words[1]
        if entry.startswith("-") or not entry.endswith(
            ".js" if words[0] == "node" else ".py"
        ):
            raise ValueError("Choose a local .py or .js entry point.")
        self.space.read(entry)
        names = (
            ["node"]
            if words[0] == "node"
            else ["python3", "python"] if os.name != "nt" else ["python", "python3"]
        )
        args = [_program(self.space.root, names)]
        if words[0] != "node":
            args += ["-B"]
        args += [str(self.space.path(entry)), *words[2:]]
        self.pending = Command(
            secrets.token_hex(18), "Run project file", tuple(args), timeout
        )
        return self.pending

    def revoke(self):
        self.approved.clear()
        self.pending = None
        self.space.trusted = False
        self.space.log("Revoked command permissions")

    def trusted(self, cmd):
        return (
            self.space.trusted
            and (cmd.args, cmd.timeout) in self.approved
            and cmd.action not in ("Git checkpoint", "Run project file")
        )

    def run(self, token, cancel=None, trust=False):
        if not self.busy.acquire(False):
            raise ValueError("A command is already running.")
        try:
            cmd = self.pending
            self.pending = None
            if not cmd or not secrets.compare_digest(cmd.token, token):
                raise ValueError("Approve this command first.")
            if not os.path.samestat(self.space.root.stat(), self.space.identity):
                raise ValueError("Reopen the project.")
            if trust and cmd.action not in ("Git checkpoint", "Run project file"):
                self.space.trusted = True
                self.approved.add((cmd.args, cmd.timeout))
            return self.execute(cmd, cancel)
        finally:
            self.busy.release()

    def execute(self, cmd, cancel):
        if cancel and cancel.is_set():
            raise InterruptedError("Cancelled")
        self.space.log("Started", cmd.action)
        env = {
            k: os.environ[k]
            for k in (
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "COMSPEC",
                "PATHEXT",
                "HOME",
                "TMP",
                "TEMP",
                "USERPROFILE",
                "LOCALAPPDATA",
                "APPDATA",
                "LANG",
                "LC_ALL",
            )
            if k in os.environ
        }
        env.update(
            GIT_TERMINAL_PROMPT="0",
            GIT_OPTIONAL_LOCKS="0",
            NO_COLOR="1",
            PYTHONDONTWRITEBYTECODE="1",
        )
        root = self.space.root
        env["PATH"] = os.pathsep.join(
            p
            for p in env.get("PATH", "").split(os.pathsep)
            if os.path.isabs(p) and not Path(p).resolve().is_relative_to(root)
        )
        start = time.monotonic()
        extra = (
            {
                "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP
                | subprocess.CREATE_NO_WINDOW
            }
            if os.name == "nt"
            else {"start_new_session": True}
        )
        proc = subprocess.Popen(
            cmd.args,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
            stdout=subprocess.PIPE,
            cwd=root,
            env=env,
            **extra,
        )
        out = bytearray()
        overflow = threading.Event()

        def pump():
            with proc.stdout as pipe:
                while True:
                    data = pipe.read1(8192)
                    if not data:
                        break
                    out.extend(data)
                    if len(out) > 256 * 1024:
                        overflow.set()
                        break

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        status = "finished"

        def terminate():
            if os.name != "nt":
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                exe = (
                    Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
                    / "System32"
                    / "taskkill.exe"
                )
                try:
                    subprocess.run(
                        [str(exe), "/PID", str(proc.pid), "/T", "/F"],
                        timeout=3,
                        capture_output=True,
                        creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    pass
                if proc.poll() is None:
                    proc.kill()

        try:
            while proc.poll() is None:
                if cancel and cancel.is_set():
                    status = "cancelled"
                elif overflow.is_set():
                    status = "output limit"
                elif time.monotonic() - start > cmd.timeout:
                    status = "timed out"
                if status != "finished":
                    terminate()
                    break
                try:
                    proc.wait(0.08)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if proc.poll() is None:
                terminate()
            proc.wait(timeout=4)
            reader.join(1)
            if reader.is_alive() and os.name != "nt":
                terminate()
                reader.join(0.5)
        if overflow.is_set():
            status = "output limit"
        if status == "finished" and proc.returncode:
            status = (
                "no tests discovered"
                if cmd.action in ("Python tests", "Pytest") and proc.returncode == 5
                else "failed"
            )
        seconds = time.monotonic() - start
        self.space.log(cmd.action, f"{status}, exit {proc.returncode}, {seconds:.3f}s")
        text = bytes(out[: 256 * 1024]).decode("utf8", "replace")
        text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
        return Result(cmd.action, proc.returncode, seconds, redact(text), status)
