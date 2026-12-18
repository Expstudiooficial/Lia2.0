"""Non-destructive edits and navigation over user-selected snapshots."""
import ast
from dataclasses import dataclass
import difflib
import hashlib
from pathlib import Path
import re
import tempfile


@dataclass(frozen=True)
class Change:
    source: Path
    digest: str
    replacement: str
    token: str
    diff: str


class Workbench:
    def __init__(self):
        self.pending = None

    def preview(self, items, arg):
        self.pending = None
        fields = arg.split(" :: ", 2)
        if len(fields) != 3 or not fields[1]:
            return "Use /patch filename :: existing text :: replacement"
        name, old, new = fields
        matches = [item for item in items if item["name"] == name]
        if len(matches) != 1:
            return "Attach exactly one file with that name."
        item = matches[0]
        path = Path(item["path"]).absolute()
        if path.is_symlink() or item["truncated"]:
            return "Choose a complete regular file."
        if path.suffix.lower() not in {".py", ".txt", ".md", ".csv", ".json"}:
            return "Choose a Python, text, Markdown, CSV or JSON file."
        text = item["text"]
        count = text.count(old)
        if not count or new == old:
            return "No change. Check the exact text to replace."
        if len(text) + count * (len(new) - len(old)) > 1_048_576:
            return "Result would exceed the editor size limit."
        changed = text.replace(old, new)
        if path.suffix.lower() == ".py":
            try:
                ast.parse(changed)
            except SyntaxError as exc:
                return f"Python syntax error on line {exc.lineno}: {exc.msg}. No file written."
        digest = hashlib.sha256(changed.encode()).hexdigest()
        token = hashlib.sha256((str(path) + item["sha256"] + digest).encode()).hexdigest()[:12]
        diff = "\n".join(difflib.unified_diff(text.splitlines(), changed.splitlines(),
                                             fromfile=name, tofile="proposal", lineterm=""))
        if len(diff) > 16000:
            return "The diff is too large to review here. Narrow the replacement."
        self.pending = Change(path, item["sha256"], changed, token, diff)
        return (f"{count} replacement(s) in {name}. No files written.\n\n"
                f"```diff\n{diff}\n```\n\n/savecopy {token} creates a new UTF-8 file "
                "beside the original. /discard cancels.")

    def save(self, items, token):
        change = self.pending
        if not change or token != change.token:
            return "Preview a change first and use its exact confirmation code."
        path = change.source
        if not any(Path(i["path"]).absolute() == path and i["sha256"] == change.digest for i in items):
            return "Attachment changed. Preview again."
        if path.is_symlink() or not path.is_file():
            return "Source unavailable. Preview again."
        with path.open("rb") as handle:
            current = handle.read(1_048_577)
        if hashlib.sha256(current).hexdigest() != change.digest:
            return "File changed on disk. Reattach and preview again."
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=path.parent, prefix=path.stem + "-cofriend-",
                                         suffix=path.suffix, delete=False) as copy:
            copy.write(change.replacement)
        self.pending = None
        return f"Saved a copy at {copy.name}. Original unchanged."


def navigate(items, query):
    """Match literal text or list symbol declarations with source lines."""
    from .app_features import file_outline
    hits = []
    for item in items:
        if query:
            lines = ((n, line.strip()[:190]) for n, line in enumerate(item["text"].splitlines(), 1)
                     if query.casefold() in line.casefold())
        else:
            lines = ((entry['line'], entry['title']) for entry in file_outline(item["text"], item["name"]))
        for number, line in lines:
            hits.append(f"{item['name']}:{number}  {line}")
            if len(hits) == 40:
                return "\n".join(hits) + "\nShowing the first 40 hits."
    return "\n".join(hits) or "No matches in the attached snapshots."


def file_request(store, prompt):
    """Interpret only the user's message. Attachment contents remain inert."""
    if not len(store) or len(prompt) > 400:
        return None
    from .app_features import summarize_text
    q = prompt.strip().rstrip(".!?")
    q = re.sub(r"^(?:(?:can|could|would) you |please )+", "", q, flags=re.I)
    search = re.fullmatch(r"(?:find|look for|search for|where is|where do we use) "
                          r"(.+?)(?: in (?:my |the |these )?(?:files?|code|attachments?))?", q, re.I)
    if search:
        return navigate(store._items, search[1].strip("'\"`"))
    if re.fullmatch(r"(?:list|show)(?: me)?(?: the| all)? (?:classes|functions|symbols|headings)(?: in .+)?", q, re.I):
        return navigate(store._items, "")
    if re.fullmatch(r"(?:review|check|inspect)(?: .+)?", q, re.I) and re.search(
            r"\b(files?|attachments?|code|bugs?|python|errors?)\b", q, re.I):
        return store.review_python()
    replace = re.fullmatch(r"replace ['\"](.+?)['\"] with ['\"](.+?)['\"] in (.+)", q, re.I)
    if replace:
        return store.workbench.preview(store._items, " :: ".join((replace[3], replace[1], replace[2])))
    if re.fullmatch(r"(?:summarize|summarise|outline|explain) (?:these |my |the |attached |this )*(?:files?|attachments?|code|project|documents?)", q, re.I):
        reports = []
        for item in store._items:
            report = summarize_text(item["text"], max_sentences=3)
            body = (navigate([item], "") if item["kind"] == "code" else
                    report["summary"] or item["text"][:400])
            label = "partial" if item["truncated"] else "snapshot"
            reports.append(f"{item['name']} · {label} · {item['lines']} lines\n"
                           f"{body[:1500]}\nOpen TODO/FIXME markers: {len(report['todos'])}")
        return "\n\n".join(reports)
    if prompt.strip().endswith("?") or re.search(r"\b(file|code|files|document|attachment)\b", q, re.I):
        from .language import keywords
        terms = set(keywords(q)) - {"file", "files", "attached", "document", "attachment",
                                    "code", "say", "what", "about", "does", "which", "where"}
        ranked = []
        for item in store._items:
            for number, line in enumerate(item["text"].splitlines(), 1):
                matches = {term for term in terms if len(term) >= 3 and term in line.casefold()}
                if matches:
                    ranked.append((len(matches), item["name"], number, line.strip()[:300]))
        if ranked:
            ranked.sort(key=lambda hit: -hit[0])
            return "Relevant lines from the attachments\n" + "\n".join(
                f"{name}:{number}  {line}" for _, name, number, line in ranked[:5])
    return None
