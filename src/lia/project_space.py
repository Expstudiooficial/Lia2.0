"""Scoped local project inspection, reviewable edits and opt-in verification.

An opened folder is a read boundary for the editor. Running a project's test
suite is a separate capability: executed project code has the user's OS rights.
No project path, terminal output or file body is sent to any network service.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
import difflib
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import stat
import tempfile
import threading
import time
import tokenize

from . import diagnostics

LIMIT = 512 * 1024
MAX_FILES = 3000
MAX_INDEX = 16 * 1024 * 1024
EXTENSIONS = set(
    ".py .pyi .js .jsx .ts .tsx .css .html .md .txt .json .toml .ini .yaml .yml .java .kt .rs .go .c .cpp .hpp .h .sh .sql .rb .dart .cs .swift .xml .gradle .lua .vue .svelte .scss .php .rst .bat .ps1 .csv .cfg".split()
)
OMIT = set(
    "node_modules __pycache__ venv env dist build target vendor coverage pods bin obj generated".split()
)
PRIVATE = re.compile(
    r"(?i)(?:^|[_.-])(?:id_rsa|id_ed25519|credentials?|secrets?|passwords?|private[-_]?key|tokens?)(?:[_.-]|$)"
)
SENSITIVE = re.compile(r"""(?ix)
    -----BEGIN\s+(?:[A-Z]+\s+)*PRIVATE\sKEY----- |
    (?:\b(?:gh[pousr]_|github_pat_|sk-[A-Za-z0-9_-]{4}|AKIA|xox[baprs]-)[\w-]{12,}) |
    (?:\b(?:api[_-]?key|password|access[_-]?token|client[_-]?secret|secret|private[_-]?key)['"]?\s*[:=]\s*['"]?[^\s'"]{5,}) |
    (?:\b(?:basic|bearer)\s+[A-Za-z0-9._+/=-]{8,}) |
    (?:https?://[^/\s:]+:[^/\s]+@)
""")


def redact(text):
    return "\n".join(
        "[sensitive line withheld]" if SENSITIVE.search(line) else line
        for line in text.splitlines()
    )


def private_name(name):
    return (
        name.startswith(".") or name.lower() in OMIT or PRIVATE.search(name) is not None
    )


def unsafe_link(path):
    s = path.lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else "absent"


@dataclass(frozen=True)
class Document:
    name: str
    body: str
    encoding: str
    newline: str
    revision: str

    def encode(self, text):
        return (
            text.replace("\r\n", "\n").replace("\n", self.newline).encode(self.encoding)
        )


@dataclass(frozen=True)
class FileSummary:
    name: str
    lines: int
    symbols: tuple
    imports: tuple
    tests: tuple
    problems: tuple


@dataclass(frozen=True)
class Change:
    name: str
    before: bytes | None
    after: bytes | None
    diff: str
    note: str


@dataclass(frozen=True)
class Proposal:
    token: str
    edits: tuple[Change, ...]
    reverse: bool = False

    @property
    def report(self):
        return "\n\n".join(x.note + "\n" + x.diff for x in self.edits)


def inspect_file(doc):
    symbols = []
    imports = []
    tests = []
    errors = []
    text = doc.body
    suffix = Path(doc.name).suffix.lower()
    if suffix in (".py", ".pyi"):
        tree, problem = diagnostics.syntax(text, doc.name)
        if tree:
            for n in ast.walk(tree):
                if isinstance(n, (ast.ClassDef, *diagnostics.FUNCTIONS)):
                    symbols.append((n.name, n.lineno, n.end_lineno or n.lineno))
                    if n.name.startswith("test_"):
                        tests.append(n.name)
                elif isinstance(n, ast.Import):
                    imports.extend(a.name for a in n.names)
                elif isinstance(n, ast.ImportFrom):
                    imports.append("." * n.level + (n.module or ""))
            errors = [f.render() for f in diagnostics.inspect(text, doc.name)]
        elif problem:
            errors.append(problem.render())
    elif suffix == ".json":
        try:
            json.loads(text)
        except (ValueError, RecursionError) as e:
            errors.append(str(e))
    else:
        for i, line in enumerate(text.splitlines(), 1):
            m = re.match(
                r"\s*(?:(?:export|pub|async|public|private|static|default)\s+)*(?:function|class|type|def|fn|func|interface|enum|struct|fun|const|let)\s+([\w$]+)",
                line,
            )
            if m:
                symbols.append((m[1], i, i))
            m = re.search(
                r"""(?:import\s+.*?\s+from\s+|require\s*\(\s*|import\s+)['"]([^'"]+)['"]""",
                line,
            )
            if m:
                imports.append(m[1])
    return FileSummary(
        doc.name,
        len(text.splitlines()),
        tuple(sorted(symbols, key=lambda s: s[1])[:500]),
        tuple(sorted(set(imports))[:200]),
        tuple(tests[:300]),
        tuple(errors),
    )


def _read_bytes(path):
    # Recheck the opened descriptor as well as the preflight metadata.
    fd = os.open(
        path,
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0),
    )
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Only ordinary files without links are supported.")
        data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("File exceeds the 512 KiB editor limit.")
        return data


def decode(name, data):
    if data is None:
        return Document(name, "", "utf-8", "\n", "absent")
    codec = "utf-8"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        codec = "utf-16-le" if data.startswith(b"\xff\xfe") else "utf-16-be"
    elif data.startswith(b"\xef\xbb\xbf"):
        codec = "utf-8-sig"
    elif name.endswith((".py", ".pyi")):
        try:
            codec = tokenize.detect_encoding(io.BytesIO(data).readline)[0]
        except (SyntaxError, LookupError):
            raise ValueError("Unrecognised source encoding.") from None
        if codec not in (
            "utf-8",
            "utf-8-sig",
            "iso-8859-1",
            "latin-1",
            "ascii",
            "cp1252",
        ):
            raise ValueError("Unsupported Python source encoding.")
    try:
        text = data.decode(codec)
    except UnicodeError:
        raise ValueError(
            "Use UTF-8, UTF-16 or a declared Python text encoding."
        ) from None
    if "\0" in text:
        raise ValueError("Binary files cannot be edited.")
    if SENSITIVE.search(text):
        raise ValueError("A possible credential was detected. File withheld.")
    return Document(
        name,
        text.replace("\r\n", "\n"),
        codec,
        "\r\n" if "\r\n" in text else "\n",
        digest(data),
    )


class ProjectSpace:
    """The owner chooses one existing folder. Nothing is written when opening it."""

    def __init__(self, root, audit_dir=None):
        root = Path(root).expanduser()
        if not root.is_dir() or unsafe_link(root):
            raise ValueError("Choose a local project directory.")
        self.root = root.resolve(strict=True)
        if self.root.parent == self.root or self.root == Path.home().resolve():
            raise ValueError(
                "Choose a project folder below the home directory or drive root."
            )
        self.identity = self.root.stat()
        self.pending = None
        self.undo = []
        self.entries = []
        self.truncated = False
        self.files = []
        self.index = {}
        self.skip_count = 0
        self.audit_dir = Path(audit_dir) if audit_dir else None
        self.lock = threading.RLock()
        self.trusted = False
        self.log("Opened project")

    def log(self, task, detail=""):
        record = {"at": time.time(), "task": task, "detail": redact(detail)[:220]}
        self.entries = (self.entries + [record])[-120:]
        if self.audit_dir:
            try:
                self.audit_dir.mkdir(parents=True, exist_ok=True)
                name = digest(os.fsencode(self.root))[:24] + ".jsonl"
                loc = self.audit_dir / name
                if loc.is_symlink():
                    return
                if loc.exists() and loc.stat().st_size > 500_000:
                    loc.replace(loc.with_suffix(".old"))
                with loc.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            except OSError:
                pass

    def path(self, name, *, new=False):
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 540
            or re.search(r"[\\:\x00-\x1f]", name)
            or PureWindowsPath(name).drive
        ):
            raise ValueError("Use a relative project path with forward slashes.")
        units = name.split("/")
        if any(
            not t
            or t in (".", "..")
            or t.endswith((" ", "."))
            or private_name(t)
            or PureWindowsPath(t).is_reserved()
            for t in units
        ):
            raise ValueError("That name is outside the editable project set.")
        if len(units) > 24 or (
            Path(name).suffix.lower() not in EXTENSIONS
            and units[-1] not in ("Makefile", "Dockerfile", "LICENSE", "README")
        ):
            raise ValueError("Choose a supported source, configuration or text file.")
        if SENSITIVE.search(name):
            raise ValueError("Sensitive file name withheld.")
        if not os.path.samestat(self.root.stat(), self.identity) or unsafe_link(
            self.root
        ):
            raise ValueError("Project directory changed. Reopen it.")
        current = self.root
        for i, part in enumerate(units):
            current = current / part
            if new and i == len(units) - 1 and not os.path.lexists(current):
                break
            if unsafe_link(current):
                raise ValueError("Linked paths are excluded.")
            info = current.stat()
            if i < len(units) - 1:
                if not stat.S_ISDIR(info.st_mode):
                    raise ValueError("Select an existing folder.")
            elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("Choose a regular file.")
        if not current.resolve().is_relative_to(self.root):
            raise ValueError("Path leaves the project.")
        return current

    def read(self, name, new=False):
        path = self.path(name, new=new)
        return decode(name, None if new and not path.exists() else _read_bytes(path))

    def scan(self, cancel=None, progress=None):
        self.log("Scanning files")
        found = []
        cache = {}
        skipped = 0
        bounded = False
        used = 0
        stack = [self.root]
        while stack and len(found) < MAX_FILES:
            folder = stack.pop()
            if unsafe_link(folder) or not folder.resolve().is_relative_to(self.root):
                continue
            try:
                with os.scandir(folder) as listing:
                    for e in listing:
                        if cancel and cancel.is_set():
                            raise InterruptedError("Scan cancelled")
                        if len(found) >= MAX_FILES:
                            bounded = True
                            break
                        if private_name(e.name) or e.is_symlink():
                            continue
                        f = Path(e.path)
                        name = f.relative_to(self.root).as_posix()
                        if e.is_dir(follow_symlinks=False):
                            if (
                                len(stack) < 4000
                                and name.count("/") < 20
                                and not unsafe_link(f)
                            ):
                                stack.append(f)
                            else:
                                bounded = True
                            continue
                        if not e.is_file(follow_symlinks=False):
                            continue
                        try:
                            size = e.stat(follow_symlinks=False).st_size
                            if size > LIMIT or used + size > MAX_INDEX:
                                skipped += 1
                                bounded = True
                                continue
                            doc = self.read(name)
                            used += size
                            found.append(name)
                            cache[name] = inspect_file(doc)
                        except (ValueError, OSError, RecursionError, OverflowError):
                            skipped += 1
                            continue
                        if progress and len(found) % 80 == 0:
                            progress(len(found))
            except InterruptedError:
                self.log("Scan cancelled")
                raise
            except OSError:
                skipped += 1
        self.truncated = bounded or bool(stack)
        self.files = sorted(found)
        self.index = cache
        self.skip_count = skipped
        self.log("Indexed files", f"{len(found)} indexed, {skipped} excluded")
        return self.files

    def summary(self):
        groups = Counter(Path(f).suffix or "text" for f in self.files)
        deps = sorted(
            {
                n.split(".")[0]
                for x in self.index.values()
                for n in x.imports
                if n and not n.startswith(".")
            }
        )
        return (
            f"{len(self.files)} files · {sum(len(s.symbols) for s in self.index.values())} symbols · {sum(len(s.tests) for s in self.index.values())} Python tests\n"
            + "   ".join(f"{ext} {count}" for ext, count in groups.most_common(10))
            + "\nImports  "
            + (", ".join(deps[:32]) or "none detected")
            + f"\n{self.skip_count} excluded"
            + (" · scan limit reached" if self.truncated else "")
        )

    def search(self, term, *, symbols=False, limit=80, cancel=None):
        term = term.strip().casefold()
        if not term and not symbols:
            return []
        hits = []
        for name in self.files:
            if cancel and cancel.is_set():
                raise InterruptedError("Search cancelled")
            try:
                if symbols:
                    lines = ((line, word) for word, line, _ in self.index[name].symbols)
                else:
                    lines = enumerate(self.read(name).body.splitlines(), 1)
                for i, text in lines:
                    if term in text.casefold():
                        hits.append((name, i, text.strip()[:160]))
                        if len(hits) >= limit:
                            return hits
            except (ValueError, OSError, KeyError):
                continue
        return hits

    def _change(self, name, before, after, note):
        a, b = decode(name, before), decode(name, after)
        if before == after:
            raise ValueError("No changes to review.")
        if after is not None and len(after) > LIMIT:
            raise ValueError("File too large.")
        if max(len(a.body.splitlines()), len(b.body.splitlines())) > 12000:
            raise ValueError("Split large changes into smaller edits.")
        diff = "\n".join(
            difflib.unified_diff(
                a.body.splitlines(),
                b.body.splitlines(),
                fromfile=name if before is not None else "/dev/null",
                tofile=name if after is not None else "/dev/null",
                lineterm="",
            )
        )
        if a.body.endswith("\n") != b.body.endswith("\n"):
            diff += "\nFinal newline " + (
                "added" if b.body.endswith("\n") else "removed"
            )
        if not diff:
            diff = f"{name} · {len(before or b'')} to {len(after or b'')} bytes"
        return Change(name, before, after, diff, note)

    def propose(self, edits):
        """edits is a sequence of (Document, new buffer, explanation) from one explicit action."""
        with self.lock:
            self.pending = None
            prepared = []
            seen = set()
            for doc, text, note in edits:
                if doc.name.casefold() in seen:
                    raise ValueError("A file may appear only once.")
                seen.add(doc.name.casefold())
                path = self.path(doc.name, new=True)
                before = _read_bytes(path) if path.exists() else None
                if digest(before) != doc.revision:
                    raise ValueError("File changed on disk. Reload before editing.")
                if not isinstance(text, str) or len(text) > LIMIT:
                    raise ValueError("Use a smaller text change.")
                data = doc.encode(text)
                if doc.name.endswith((".py", ".pyi")):
                    _, err = diagnostics.syntax(text.lstrip("\ufeff"), doc.name)
                    if err:
                        raise ValueError(err.render())
                if doc.name.endswith(".json"):
                    json.loads(text.lstrip("\ufeff"))
                prepared.append(self._change(doc.name, before, data, note))
            return self._offer(prepared, False)

    def _offer(self, prepared, reverse):
        if (
            not 1 <= len(prepared) <= 24
            or sum(len(c.diff) for c in prepared) > 90000
            or sum(len(c.before or b"") + len(c.after or b"") for c in prepared)
            > 2 * 1024 * 1024
        ):
            raise ValueError("Select a smaller change for review.")
        self.pending = Proposal(secrets.token_hex(12), tuple(prepared), reverse)
        self.log(
            "Review rollback" if reverse else "Review changes",
            ", ".join(e.name for e in prepared),
        )
        return self.pending

    def rollback(self):
        with self.lock:
            self.pending = None
            if not self.undo:
                raise ValueError("No changes from this session to restore.")
            return self._offer(
                [
                    self._change(
                        e.name,
                        e.after,
                        e.before,
                        (
                            "Remove the newly created file."
                            if e.before is None
                            else "Restore the previous copy."
                        ),
                    )
                    for e in self.undo[-1].edits
                ],
                True,
            )

    def _matches(self, name, expected):
        path = self.path(name, new=True)
        data = _read_bytes(path) if path.exists() else None
        if data != expected:
            raise ValueError("The reviewed file changed. Reload and preview again.")
        return path

    def _write(self, name, expected, data):
        path = self._matches(name, expected)
        if data is None:
            path.unlink()
            return
        with tempfile.NamedTemporaryFile(
            dir=path.parent, delete=False, prefix=".cofriend-"
        ) as tmp:
            stage = Path(tmp.name)
            try:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            except BaseException:
                tmp.close()
                stage.unlink(missing_ok=True)
                raise
        try:
            if expected is not None:
                stage.chmod(stat.S_IMODE(path.stat().st_mode) & 0o777)
                self._matches(name, expected)
                stage.replace(path)
            else:
                # A hard link creates a new entry without overwriting an intervening edit.
                self._matches(name, None)
                os.link(stage, path)
        finally:
            stage.unlink(missing_ok=True)

    def apply(self, token):
        with self.lock:
            p = self.pending
            if not p or not secrets.compare_digest(p.token, token):
                raise ValueError("Review this change first.")
            self.pending = None
            for c in p.edits:
                self._matches(c.name, c.before)
            done = []
            try:
                for c in p.edits:
                    self._write(c.name, c.before, c.after)
                    done.append(c)
            except Exception:
                unresolved = []
                for c in reversed(done):
                    try:
                        self._write(c.name, c.after, c.before)
                    except (OSError, ValueError):
                        unresolved.append(c.name)
                self.log(
                    "Apply failed", f"{len(unresolved)} files could not be restored"
                )
                if unresolved:
                    raise RuntimeError(
                        "Review files after an interrupted edit: "
                        + ", ".join(unresolved)
                    )
                raise
            if p.reverse:
                self.undo.pop()
            else:
                self.undo = (self.undo + [p])[-12:]
            self.log(
                "Restored" if p.reverse else "Applied", ", ".join(c.name for c in done)
            )
            return [c.name for c in done]
