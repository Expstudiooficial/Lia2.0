"""Measured context window + output speed (run 19, Andrej 2026-12-14).

MCC cell: CELL-020 (Measurement)

Two honest measurements for the app / CLI / README:

1. CONTEXT WINDOW CHECKER -- how much context LIA can actually use.
   LIA is not an LLM: it does not attend over one fixed token window.
   It has (a) a disk archive of every message (SQLite, searchable by
   keyword retrieval) and (b) a per-turn retrieval window: the recent
   messages plus keyword-relevant older ones that
   ``Memory.context()`` actually returns for one answer.  Both are
   measured and reported *separately*.  Only (b) is comparable to an
   LLM context window; (a) is searchable storage, and calling the
   whole archive a "context window" would be a fake equivalence
   (NCI-addendum principle: engine capability vs. resource ceiling are
   different things and are reported separately).

2. OUTPUT SPEED -- characters/second and an estimated tokens/second
   for composing/generating an answer on this device, measured with
   an injectable clock so tests are deterministic.

Token estimation (documented, deliberately simple):
``tokens ~= chars / 4`` for typical English/Slovak prose, with a
reported uncertainty range of chars/4.5 .. chars/3.5.  This is the
usual rough rule of thumb for BPE tokenizers; code, numbers and
diacritic-heavy text tokenize denser, so the estimate can be off by
~25% either way.  Every number derived from it is labelled an
estimate.  There is no exact LIA<->LLM token equivalence because LIA
does not tokenize at all -- the conversion exists only so a human can
compare magnitudes next to LLM figures in the README.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, Sequence

#: Documented conversion assumption (see module docstring).
CHARS_PER_TOKEN = 4.0
CHARS_PER_TOKEN_RANGE = (3.5, 4.5)  # dense .. sparse tokenization


def estimate_tokens(text: str) -> int:
    """Estimated LLM-token count of ``text``: ceil(chars / 4)."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def token_estimate_range(text: str) -> tuple[int, int]:
    """(low, high) token estimate from the chars-per-token range."""
    if not text:
        return (0, 0)
    low = max(1, math.ceil(len(text) / CHARS_PER_TOKEN_RANGE[1]))
    high = max(1, math.ceil(len(text) / CHARS_PER_TOKEN_RANGE[0]))
    return (low, high)


def estimate_tokens_for_chars(chars: int) -> int:
    if chars <= 0:
        return 0
    return max(1, math.ceil(chars / CHARS_PER_TOKEN))


# ---------------------------------------------------------- context window

@dataclass
class ContextReport:
    # Disk archive (searchable storage, NOT one attended window)
    archive_messages: int
    archive_chars: int
    archive_tokens_est: int
    archive_conversations: int = 0
    long_term_entries: int = 0
    disk_bytes: Optional[int] = None
    # Per-turn retrieval window (what one answer actually sees)
    window_messages: int = 0
    window_chars: int = 0
    window_tokens_est: int = 0
    recent_limit: int = 6
    relevant_limit: int = 4
    method: str = ""
    caveats: list[str] = field(default_factory=list)

    @property
    def llm_equivalent_context_tokens_est(self) -> int:
        """The only figure honestly comparable to an LLM context
        window: the per-turn retrieved window, in estimated tokens."""
        return self.window_tokens_est

    def as_dict(self) -> dict:
        return {
            "archive_messages": self.archive_messages,
            "archive_chars": self.archive_chars,
            "archive_tokens_est": self.archive_tokens_est,
            "archive_conversations": self.archive_conversations,
            "long_term_entries": self.long_term_entries,
            "disk_bytes": self.disk_bytes,
            "window_messages": self.window_messages,
            "window_chars": self.window_chars,
            "window_tokens_est": self.window_tokens_est,
            "recent_limit": self.recent_limit,
            "relevant_limit": self.relevant_limit,
            "llm_equivalent_context_tokens_est":
                self.llm_equivalent_context_tokens_est,
            "method": self.method,
            "caveats": list(self.caveats),
        }


_CAVEATS = [
    "Archive tokens are searchable disk storage, not a simultaneously "
    "attended context window; only the per-turn retrieval window is "
    "comparable to an LLM context window.",
    "Token figures are estimates (chars/4, range chars/4.5..chars/3.5); "
    "LIA itself does not tokenize.",
    "Retrieval is keyword-based: relevant older messages outside the "
    "keyword match are not in the window, unlike full attention.",
]


def _stats_from_mapping(stats: dict) -> dict:
    messages = int(stats.get("messages", stats.get("archive_messages", 0)))
    chars = int(stats.get("chars", stats.get("archive_chars", 0)))
    if not chars and stats.get("avg_chars_per_message"):
        chars = int(messages * float(stats["avg_chars_per_message"]))
    return {
        "messages": messages, "chars": chars,
        "conversations": int(stats.get("conversations", 0)),
        "long_term": int(stats.get("long_term",
                                   stats.get("long_term_entries", 0))),
        "disk_bytes": stats.get("disk_bytes"),
        "window_messages": stats.get("window_messages"),
        "window_chars": stats.get("window_chars"),
    }


def _stats_from_memory(memory, conversation_id: Optional[str],
                       query: str, recent: int, relevant: int) -> dict:
    """Read real numbers from a lia.memory.Memory (or an engine with
    a ``.memory`` attribute).  Uses one aggregate SQL query when the
    SQLite handle is available; falls back to the public API."""
    mem = getattr(memory, "memory", memory)
    messages = chars = conversations = long_term = 0
    db = getattr(mem, "_db", None)
    if db is not None:
        row = db.execute(
            "SELECT COUNT(*) c, COALESCE(SUM(LENGTH(text)),0) s "
            "FROM messages").fetchone()
        messages, chars = int(row[0]), int(row[1])
        conversations = int(db.execute(
            "SELECT COUNT(*) FROM conversations").fetchone()[0])
        long_term = int(db.execute(
            "SELECT COUNT(*) FROM long_term").fetchone()[0])
    else:  # public-API fallback (bounded, approximate chars)
        messages = int(mem.message_count())
        history = mem.history(conversation_id, limit=1000) \
            if conversation_id else []
        chars = sum(len(m.text) for m in history)
        conversations = len(mem.list_conversations(
            include_archived=True))
        long_term = len(mem.all_long_term())
    window_messages = window_chars = None
    if conversation_id:
        window = mem.context(conversation_id, query=query,
                             recent=recent, relevant=relevant)
        window_messages = len(window)
        window_chars = sum(len(m.text) for m in window)
    return {"messages": messages, "chars": chars,
            "conversations": conversations, "long_term": long_term,
            "disk_bytes": None, "window_messages": window_messages,
            "window_chars": window_chars}


def measure_context_window(source, *, conversation_id: Optional[str] = None,
                           query: str = "", recent: int = 6,
                           relevant: int = 4) -> ContextReport:
    """Measure the maximum usable context.

    ``source`` is a stats dict (messages/chars/conversations/
    long_term[/disk_bytes/window_messages/window_chars]), a
    ``Memory`` object, or an engine exposing ``.memory``.  When no
    conversation/window is supplied, the window is modelled from the
    archive average message size x (recent + relevant) and the method
    string says so -- modelled numbers are never presented as
    measured ones.
    """
    if isinstance(source, dict):
        stats = _stats_from_mapping(source)
        method = "archive stats supplied by caller"
    else:
        stats = _stats_from_memory(source, conversation_id, query,
                                   recent, relevant)
        method = "SQLite archive aggregate (COUNT/SUM LENGTH)"
    window_messages = stats["window_messages"]
    window_chars = stats["window_chars"]
    if window_messages is None or window_chars is None:
        avg = (stats["chars"] / stats["messages"]
               if stats["messages"] else 0.0)
        window_messages = min(stats["messages"], recent + relevant)
        window_chars = int(round(avg * window_messages))
        method += (f"; window modelled as avg message chars x "
                   f"(recent={recent} + relevant={relevant})")
    else:
        method += (f"; window measured via Memory.context"
                   f"(recent={recent}, relevant={relevant})")
    return ContextReport(
        archive_messages=stats["messages"],
        archive_chars=stats["chars"],
        archive_tokens_est=estimate_tokens_for_chars(stats["chars"]),
        archive_conversations=stats["conversations"],
        long_term_entries=stats["long_term"],
        disk_bytes=stats["disk_bytes"],
        window_messages=int(window_messages),
        window_chars=int(window_chars),
        window_tokens_est=estimate_tokens_for_chars(int(window_chars)),
        recent_limit=recent, relevant_limit=relevant,
        method=method, caveats=list(_CAVEATS))


def format_context_report(report: ContextReport) -> str:
    lines = [
        "Context window checker (measured, run 19)",
        f"  Disk archive (searchable storage): "
        f"{report.archive_messages:,} messages, "
        f"{report.archive_chars:,} chars, "
        f"~{report.archive_tokens_est:,} tokens (estimate, chars/4)",
        f"  Conversations: {report.archive_conversations:,} · "
        f"long-term entries: {report.long_term_entries:,}",
        f"  Per-turn retrieval window (recent={report.recent_limit} + "
        f"relevant={report.relevant_limit}): "
        f"{report.window_messages} messages, "
        f"{report.window_chars:,} chars, "
        f"~{report.window_tokens_est:,} tokens (estimate)",
        f"  LLM-equivalent context window: "
        f"~{report.llm_equivalent_context_tokens_est:,} tokens "
        f"(estimate; the retrieval window only, not the archive)",
        f"  Method: {report.method}",
    ]
    if report.disk_bytes is not None:
        lines.insert(3, f"  Archive on disk: {report.disk_bytes:,} bytes")
    lines += [f"  Caveat: {c}" for c in report.caveats]
    return "\n".join(lines)


# ------------------------------------------------------------ output speed

@dataclass
class SpeedReport:
    chars: int
    words: int
    tokens_est: int
    tokens_range: tuple[int, int]
    elapsed_seconds: float
    chars_per_second: float
    tokens_per_second_est: float
    method: str = ""

    def as_dict(self) -> dict:
        return {"chars": self.chars, "words": self.words,
                "tokens_est": self.tokens_est,
                "tokens_range": list(self.tokens_range),
                "elapsed_seconds": self.elapsed_seconds,
                "chars_per_second": self.chars_per_second,
                "tokens_per_second_est": self.tokens_per_second_est,
                "method": self.method}


def speed_from_text(text: str, elapsed_seconds: float,
                    method: str = "") -> SpeedReport:
    """Speed figures for already-produced text over a known duration.
    A zero/negative duration yields 0.0 rates instead of inf/nan --
    an unmeasurable speed is reported as such, never invented."""
    elapsed = float(elapsed_seconds)
    tokens = estimate_tokens(text)
    return SpeedReport(
        chars=len(text), words=len(text.split()), tokens_est=tokens,
        tokens_range=token_estimate_range(text),
        elapsed_seconds=elapsed,
        chars_per_second=(len(text) / elapsed) if elapsed > 0 else 0.0,
        tokens_per_second_est=(tokens / elapsed) if elapsed > 0 else 0.0,
        method=method or "chars/tokens divided by measured duration; "
                         "tokens estimated as chars/4")


def measure_generation(generate: Callable[[], str], *,
                       clock: Callable[[], float] = time.monotonic,
                       ) -> tuple[str, SpeedReport]:
    """Time one real generation/composition call on this device and
    report its output speed.  Returns (text, report)."""
    start = clock()
    text = generate() or ""
    elapsed = clock() - start
    return text, speed_from_text(
        text, elapsed,
        method="wall-clock (monotonic) around one generation call; "
               "tokens estimated as chars/4")


def benchmark_composition(parts: Sequence[str], *, iterations: int = 50,
                          clock: Callable[[], float] = time.monotonic,
                          ) -> SpeedReport:
    """Benchmark composing an answer from template components (join +
    whitespace normalisation), the operation LIA actually performs
    instead of token-by-token decoding.  Reports speed for ONE
    composed answer (total time / iterations)."""
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    text = ""
    start = clock()
    for _ in range(iterations):
        text = " ".join(" ".join(parts).split())
    per_answer = (clock() - start) / iterations
    return speed_from_text(
        text, per_answer,
        method=f"composition of {len(parts)} components, "
               f"averaged over {iterations} iterations; "
               "tokens estimated as chars/4")


def format_speed_report(report: SpeedReport) -> str:
    return "\n".join([
        "Output speed (measured on this device, run 19)",
        f"  Answer: {report.chars:,} chars · {report.words} words · "
        f"~{report.tokens_est} tokens (estimate, range "
        f"{report.tokens_range[0]}-{report.tokens_range[1]})",
        f"  Time: {report.elapsed_seconds:.4f} s",
        f"  Speed: {report.chars_per_second:,.1f} chars/sec · "
        f"~{report.tokens_per_second_est:,.1f} tokens/sec (estimate)",
        "  LLM comparison: LLM tokens/sec is autoregressive decoding "
        "speed; LIA composes whole answers from components, so the "
        "figures are magnitude comparisons only, not the same "
        "operation.",
        f"  Method: {report.method}",
    ])


def llm_equivalence(context: ContextReport,
                    speed: Optional[SpeedReport] = None) -> dict:
    """Side-by-side NTOC numbers and LLM-equivalent estimates for the
    README, with the conversion math and caveats attached so the
    estimate can never be quoted without them."""
    data = {
        "ntoc_archive_tokens_est": context.archive_tokens_est,
        "ntoc_window_tokens_est": context.window_tokens_est,
        "llm_equivalent_context_tokens_est":
            context.llm_equivalent_context_tokens_est,
        "conversion": "tokens_est = ceil(chars / 4); range "
                      "chars/4.5 .. chars/3.5",
        "caveats": list(context.caveats),
        "is_estimate": True,
    }
    if speed is not None:
        data["ntoc_chars_per_second"] = speed.chars_per_second
        data["llm_equivalent_tokens_per_second_est"] = \
            speed.tokens_per_second_est
        data["caveats"].append(
            "Tokens/sec compares LIA whole-answer composition with "
            "LLM autoregressive decoding; same unit, different "
            "operation -- magnitude comparison only.")
    return data
