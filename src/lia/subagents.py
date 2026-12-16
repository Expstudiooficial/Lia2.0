"""NTOC-native helper sub-agents for LIA 2.0.

MCC cell: CELL-014 (Subagents)

Five small, explicit, deterministic helpers assist the main engine:

- ``retrieval_scout``   keyword extraction + template/knowledge lookup
- ``reasoning_checker`` claim/number extraction, arithmetic verification,
                        explicit contradiction markers
- ``code_verifier``     Python extraction + ``ast`` parse/compile only
                        (code is NEVER executed)
- ``language_helper``   language detection, diacritics/typo notes
- ``planner``           task decomposition into ordered steps with
                        dependencies, suggested agent and op budgets

Everything here is plain algorithms over the input text (NTOC: No
Training, Only Code). No external LLM, no network, no randomness.

The engine is optional and duck-typed. When present, the team may use
``engine.templates.search(query, limit=...)``, ``engine.kb`` /
``engine.knowledge`` (``describe_concept`` / ``facts``) and
``engine.reasoner`` / ``engine.reasoning`` (``find_contradictions()``),
always through ``getattr`` so a partial engine never breaks a helper.
``engine.respond(text)`` is used only when the team is constructed with
``use_engine_response=True`` (default off: calling ``respond`` from
inside a ``/subagents`` command handled by ``respond`` itself could
recurse and mutate conversation context).

Budgets are explicit work units ("ops"): tokens/keywords examined,
templates inspected, AST nodes visited, claims checked, steps emitted.
Each agent has ``budget_ops``; a team run also has a total budget.
Exceeding a budget stops that agent with status ``budget_exceeded``
and keeps the partial findings collected so far. ``ops_used`` never
exceeds the effective budget.
"""
from __future__ import annotations

import ast
import re
import time
import unicodedata
from dataclasses import dataclass, field

try:  # normal package import (lia.subagents)
    from . import language as _lang
except Exception:  # pragma: no cover - direct file load fallback
    try:
        from lia import language as _lang  # type: ignore
    except Exception:
        _lang = None  # type: ignore

__all__ = [
    "SubagentSpec", "SubagentResult", "TeamReport", "SubagentTeam",
    "DEFAULT_SPECS", "AGENT_ALIASES", "STATUSES",
    "parse_subagents_command", "format_report", "format_agents",
    "decide_auto_subagents", "format_auto_decision",
]

STATUSES = ("done", "skipped", "budget_exceeded", "failed")

AGENT_ALIASES = {
    "retrieval": "retrieval_scout",
    "scout": "retrieval_scout",
    "search": "retrieval_scout",
    "reasoning": "reasoning_checker",
    "checker": "reasoning_checker",
    "check": "reasoning_checker",
    "code": "code_verifier",
    "verifier": "code_verifier",
    "language": "language_helper",
    "helper": "language_helper",
    "lang": "language_helper",
    "plan": "planner",
}


@dataclass
class SubagentSpec:
    """Static description of one helper sub-agent."""

    name: str
    role: str
    description: str
    budget_ops: int = 100


@dataclass
class SubagentResult:
    """Outcome of one helper run. ``data`` holds structured extras."""

    name: str
    status: str  # one of STATUSES
    summary: str = ""
    findings: list = field(default_factory=list)
    ops_used: int = 0
    elapsed_ms: float = 0.0
    data: dict = field(default_factory=dict)


@dataclass
class TeamReport:
    """Outcome of a whole team run.

    ``summary`` and ``combined_summary`` are the same text; both names
    are accepted on construction and kept in sync, so callers may use
    either.
    """

    task: str
    results: list = field(default_factory=list)
    summary: str = ""
    total_ops: int = 0
    combined_summary: str = ""

    def __post_init__(self) -> None:
        if self.combined_summary and not self.summary:
            self.summary = self.combined_summary
        elif self.summary and not self.combined_summary:
            self.combined_summary = self.summary
        if not self.total_ops and self.results:
            self.total_ops = sum(r.ops_used for r in self.results)

    def result(self, name: str):
        """Return the SubagentResult for ``name`` (aliases ok) or None."""
        canonical = AGENT_ALIASES.get(name, name)
        for item in self.results:
            if item.name == canonical:
                return item
        return None


DEFAULT_SPECS = (
    SubagentSpec(
        "retrieval_scout", "retrieval",
        "Extracts keywords and searches templates/knowledge for matches.",
        budget_ops=120),
    SubagentSpec(
        "reasoning_checker", "reasoning",
        "Extracts claims/numbers, verifies arithmetic, flags contradictions.",
        budget_ops=120),
    SubagentSpec(
        "code_verifier", "code",
        "Parses and compiles Python code blocks (never executes them).",
        budget_ops=160),
    SubagentSpec(
        "language_helper", "language",
        "Detects language and notes diacritics/typo issues.",
        budget_ops=80),
    SubagentSpec(
        "planner", "planning",
        "Decomposes a task into ordered steps with dependencies/budgets.",
        budget_ops=100),
)

_LANGUAGE_NAMES = {
    "en": "English", "sk": "Slovak", "cs": "Czech", "de": "German",
    "es": "Spanish", "fr": "French", "it": "Italian", "pl": "Polish",
    "pt": "Portuguese",
    "pt": "Portuguese", "nl": "Dutch", "ru": "Russian",
    "uk": "Ukrainian", "hu": "Hungarian", "ro": "Romanian",
}

_FALLBACK_STOPWORDS = {
    "the", "a", "an", "is", "are", "to", "of", "in", "on", "for",
    "with", "and", "or", "what", "how", "why", "when", "where", "who",
    "please", "tell", "about", "explain",
    "je", "su", "a", "aj", "ale", "alebo", "co", "preco", "ako",
    "kedy", "kde", "kto", "ja", "ty", "mi", "to", "prosim", "povedz",
    "vysvetli", "o", "v", "na", "do", "z", "s", "pre", "pri", "po",
    "sa", "si", "nie", "ano",
}


class _BudgetExceeded(Exception):
    pass


class _Ops:
    """Deterministic work counter; charging past the limit raises."""

    def __init__(self, limit: int) -> None:
        self.limit = max(0, int(limit))
        self.used = 0

    def charge(self, amount: int = 1) -> None:
        if amount <= 0:
            return
        if self.used + amount > self.limit:
            self.used = self.limit
            raise _BudgetExceeded()
        self.used += amount


# ----------------------------------------------------------------------
# Small shared text helpers (explicit, deterministic)
# ----------------------------------------------------------------------

def _strip_accents(text: str) -> str:
    if _lang is not None:
        try:
            return _lang.strip_accents(text)
        except Exception:
            pass
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def _normalize(text: str) -> str:
    if _lang is not None:
        try:
            return _lang.normalize(text)
        except Exception:
            pass
    return " ".join(_strip_accents(text).lower().strip().split())


def _words(text: str) -> list:
    if _lang is not None:
        try:
            return _lang.words(text)
        except Exception:
            pass
    return re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)


def _keywords(text: str) -> list:
    if _lang is not None:
        try:
            return list(_lang.keywords(text))
        except Exception:
            pass
    seen = []
    for word in _words(_normalize(text)):
        if word not in _FALLBACK_STOPWORDS and len(word) > 2 \
                and word not in seen:
            seen.append(word)
    return seen


def _detect_language(text: str) -> str:
    if _lang is not None:
        try:
            return str(_lang.detect_language(text))
        except Exception:
            pass
    tokens = set(_words(_normalize(text)))
    markers = {
        "sk": {"prosim", "dakujem", "preco", "vysvetli", "napis", "ahoj"},
        "cs": {"prosim", "dekuji", "proc", "vysvetli", "napis"},
        "de": {"bitte", "danke", "warum", "erklaere", "hauptstadt"},
        "es": {"gracias", "porque", "explica", "hola"},
        "fr": {"merci", "pourquoi", "explique", "bonjour"},
        "it": {"grazie", "perche", "spiega", "ciao"},
        "en": {"please", "thanks", "why", "explain", "hello", "the"},
    }
    best, best_hits = "en", 0
    for code in sorted(markers):
        hits = len(tokens & markers[code])
        if hits > best_hits:
            best, best_hits = code, hits
    return best


def _sentences(text: str) -> list:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p and p.strip()]


def _truncate(text: str, limit: int = 160) -> str:
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit - 1] + "…"


def _fmt_number(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.6g}"


# ----------------------------------------------------------------------
# Command parsing / formatting (module level, GUI/CLI friendly)
# ----------------------------------------------------------------------

def _canonical_agent(name: str):
    key = (name or "").strip().lower().replace("-", "_")
    known = {spec.name for spec in DEFAULT_SPECS}
    if key in known:
        return key
    return AGENT_ALIASES.get(key)


def parse_subagents_command(text) -> dict | None:
    """Parse a ``/subagents`` command, or return None if it is not one.

    Returns a dict ``{"action": ..., "agent": ..., "task": ...}`` where
    action is one of ``list``, ``help``, ``run``, ``agent``, ``unknown``:

    - ``/subagents`` / ``/subagents list`` -> action ``list``
    - ``/subagents help``                 -> action ``help``
    - ``/subagents run <task>``           -> action ``run``
    - ``/subagents <agent> <task>``       -> action ``agent`` (aliases ok)
    - ``/subagents <anything else>``      -> action ``unknown``
    """
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    match = re.match(r"/subagents(?=$|\s)(.*)$", stripped,
                     flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    rest = match.group(1).strip()
    if not rest:
        return {"action": "list", "agent": None, "task": ""}
    parts = rest.split(None, 1)
    head = parts[0].lower()
    tail = parts[1].strip() if len(parts) > 1 else ""
    if head == "list":
        return {"action": "list", "agent": None, "task": tail}
    if head == "help":
        return {"action": "help", "agent": None, "task": tail}
    if head == "run":
        return {"action": "run", "agent": None, "task": tail}
    agent = _canonical_agent(head)
    if agent is not None:
        return {"action": "agent", "agent": agent, "task": tail}
    return {"action": "unknown", "agent": head, "task": tail}


_LABELS = {
    "en": {
        "title": "Sub-agent team report", "task": "Task",
        "summary": "Summary", "total_ops": "Total ops",
        "agents": "Available sub-agents", "budget": "budget",
        "ops": "ops", "usage": (
            "Usage: /subagents list | /subagents run <task> | "
            "/subagents <agent> <task>"),
        "status": {"done": "done", "skipped": "skipped",
                   "budget_exceeded": "budget exceeded",
                   "failed": "failed"},
    },
    "sk": {
        "title": "Správa tímu subagentov", "task": "Úloha",
        "summary": "Súhrn", "total_ops": "Celkom operácií",
        "agents": "Dostupní subagenti", "budget": "rozpočet",
        "ops": "operácií", "usage": (
            "Použitie: /subagents list | /subagents run <úloha> | "
            "/subagents <agent> <úloha>"),
        "status": {"done": "hotovo", "skipped": "preskočené",
                   "budget_exceeded": "prekročený rozpočet",
                   "failed": "zlyhalo"},
    },
}


def _labels(language: str) -> dict:
    return _LABELS.get((language or "en").lower()[:2], _LABELS["en"])


def format_agents(specs=None, language: str = "en") -> str:
    """Human-readable agent list (visible status for GUI/CLI)."""
    labels = _labels(language)
    lines = [labels["agents"] + ":"]
    for spec in (specs if specs is not None else DEFAULT_SPECS):
        lines.append(
            f"- {spec.name} ({spec.role}, {labels['budget']} "
            f"{spec.budget_ops} {labels['ops']}): {spec.description}")
    lines.append(labels["usage"])
    return "\n".join(lines)


def format_report(report: TeamReport, language: str = "en") -> str:
    """Render a TeamReport as plain text (``en`` or ``sk`` labels)."""
    labels = _labels(language)
    lines = [labels["title"],
             f"{labels['task']}: {report.task}",
             f"{labels['summary']}: {report.summary}",
             f"{labels['total_ops']}: {report.total_ops}"]
    for result in report.results:
        status = labels["status"].get(result.status, result.status)
        lines.append(
            f"- {result.name} [{status}] {labels['ops']}="
            f"{result.ops_used} elapsed={result.elapsed_ms:.1f} ms"
            + (f" — {result.summary}" if result.summary else ""))
        for finding in result.findings:
            lines.append(f"  • {finding}")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# The team
# ----------------------------------------------------------------------

class SubagentTeam:
    """Bounded team of NTOC-native helper sub-agents.

    ``engine`` is optional/duck-typed (see module docstring).
    ``total_budget_ops`` caps a whole :meth:`run` (default: sum of the
    agent budgets). ``specs`` may override agent budgets/descriptions.
    """

    def __init__(self, engine=None, total_budget_ops: int | None = None,
                 specs=None, use_engine_response: bool = False) -> None:
        self.engine = engine
        self.use_engine_response = bool(use_engine_response)
        source = specs if specs is not None else DEFAULT_SPECS
        self._specs = [SubagentSpec(s.name, s.role, s.description,
                                     int(s.budget_ops)) for s in source]
        self.total_budget_ops = (
            int(total_budget_ops) if total_budget_ops is not None
            else sum(s.budget_ops for s in self._specs))

    # -- introspection -------------------------------------------------
    def list_agents(self) -> list:
        """Return copies of the agent specs, in team order."""
        return [SubagentSpec(s.name, s.role, s.description, s.budget_ops)
                for s in self._specs]

    def get_agent(self, name: str):
        canonical = _canonical_agent(name)
        for spec in self._specs:
            if spec.name == canonical:
                return SubagentSpec(spec.name, spec.role, spec.description,
                                    spec.budget_ops)
        return None

    def format_agents(self, language: str = "en") -> str:
        return format_agents(self._specs, language=language)

    @staticmethod
    def parse_command(text):
        return parse_subagents_command(text)

    def format_report(self, report: TeamReport,
                      language: str = "en") -> str:
        return format_report(report, language=language)

    def decide_auto(self, task: str, mode: str = "auto",
                    max_agents: int = 3,
                    total_budget_ops: int = 400) -> list:
        """Auto-activation decision for this team (see module fn)."""
        return decide_auto_subagents(
            task, mode=mode, max_agents=max_agents,
            total_budget_ops=total_budget_ops)

    def auto_run(self, task: str, mode: str = "auto",
                 max_agents: int = 3,
                 total_budget_ops: int = 400,
                 run_task: str | None = None) -> dict:
        """Decide + run auto helpers; returns decision + report.

        ``report`` is None when no helper was needed, so callers can
        stay silent for ordinary chat. Budgets are hard caps.
        ``run_task`` lets callers decide on the user message but run
        helpers on message+answer (so code_verifier sees the code
        LIA actually produced).
        """
        decisions = self.decide_auto(
            task, mode=mode, max_agents=max_agents,
            total_budget_ops=total_budget_ops)
        work = task if run_task is None else run_task
        if run_task is not None and not (self._FENCE_RE.search(work) or self._CODE_LINE_RE.search(work)):
            decisions = [item for item in decisions if item["agent"] != "code_verifier"]
        if not decisions:
            return {"decisions": [], "report": None,
                    "status": format_auto_decision([])}
        report = self.run(
            work,
            agents=[item["agent"] for item in decisions],
            total_budget_ops=total_budget_ops,
            budgets={item["agent"]: item["budget_ops"]
                     for item in decisions})
        return {"decisions": decisions, "report": report,
                "status": format_auto_decision(decisions)}

    # -- running -------------------------------------------------------
    def run(self, task: str, agents=None, total_budget_ops=None,
            budgets: dict | None = None) -> TeamReport:
        """Run the selected agents (default: all) under a total budget.

        Agents run sequentially in team order (deterministic). When the
        total budget is exhausted, remaining agents are ``skipped``.
        """
        task = "" if task is None else str(task)
        if agents is None:
            names = [s.name for s in self._specs]
        elif isinstance(agents, str):
            names = [agents]
        else:
            names = list(agents)
        total = (self.total_budget_ops if total_budget_ops is None
                 else int(total_budget_ops))
        results, spent = [], 0
        for name in names:
            canonical = _canonical_agent(str(name))
            if canonical is None or self.get_agent(canonical) is None:
                results.append(SubagentResult(
                    str(name), "failed",
                    f"unknown sub-agent: {name}", [], 0, 0.0, {}))
                continue
            remaining = total - spent
            if remaining <= 0:
                results.append(SubagentResult(
                    canonical, "skipped",
                    "total team budget exhausted before this agent ran",
                    [], 0, 0.0, {}))
                continue
            spec = self.get_agent(canonical)
            budget = spec.budget_ops
            if budgets and canonical in budgets:
                budget = int(budgets[canonical])
            result = self.run_agent(canonical, task,
                                    budget_ops=min(budget, remaining))
            results.append(result)
            spent += result.ops_used
        summary = self._combined_summary(results, spent)
        return TeamReport(task=task, results=results, summary=summary,
                          total_ops=spent)

    def run_agent(self, name: str, task: str,
                  budget_ops: int | None = None) -> SubagentResult:
        """Run one agent by name/alias; never raises for helper errors."""
        canonical = _canonical_agent(str(name))
        task = "" if task is None else str(task)
        if canonical is None or self.get_agent(canonical) is None:
            return SubagentResult(str(name), "failed",
                                  f"unknown sub-agent: {name}",
                                  [], 0, 0.0, {})
        spec = self.get_agent(canonical)
        budget = spec.budget_ops if budget_ops is None else int(budget_ops)
        handler = getattr(self, "_" + canonical)
        ops = _Ops(budget)
        findings: list = []
        data: dict = {}
        started = time.perf_counter()
        try:
            if budget <= 0:
                raise _BudgetExceeded()
            status, summary = handler(task, ops, findings, data)
        except _BudgetExceeded:
            status = "budget_exceeded"
            summary = (f"stopped at budget of {budget} ops; "
                       f"partial findings kept")
        except Exception as exc:  # helper/engine failure stays visible
            status = "failed"
            summary = f"{canonical} failed: {type(exc).__name__}: {exc}"
        elapsed = (time.perf_counter() - started) * 1000.0
        return SubagentResult(canonical, status, summary, findings,
                              ops.used, round(elapsed, 3), data)

    # Named convenience wrappers (same as run_agent with that name).
    def retrieval_scout(self, task, budget_ops=None):
        return self.run_agent("retrieval_scout", task, budget_ops)

    def reasoning_checker(self, task, budget_ops=None):
        return self.run_agent("reasoning_checker", task, budget_ops)

    def code_verifier(self, task, budget_ops=None):
        return self.run_agent("code_verifier", task, budget_ops)

    def language_helper(self, task, budget_ops=None):
        return self.run_agent("language_helper", task, budget_ops)

    def planner(self, task, budget_ops=None):
        return self.run_agent("planner", task, budget_ops)

    def handle_command(self, text: str, language: str = "en"):
        """Execute a /subagents command; return text or None if not one."""
        parsed = parse_subagents_command(text)
        if parsed is None:
            return None
        labels = _labels(language)
        if parsed["action"] in ("list", "help"):
            return self.format_agents(language=language)
        if parsed["action"] == "unknown":
            unknown = ("Neznámy subagent" if language[:2] == "sk"
                       else "Unknown sub-agent")
            return (f"{unknown}: {parsed['agent']}\n"
                    + self.format_agents(language=language))
        if not parsed["task"]:
            return labels["usage"] + "\n" + self.format_agents(
                language=language)
        if parsed["action"] == "agent":
            result = self.run_agent(parsed["agent"], parsed["task"])
            report = TeamReport(task=parsed["task"], results=[result],
                                summary=result.summary,
                                total_ops=result.ops_used)
        else:
            report = self.run(parsed["task"])
        return format_report(report, language=language)

    # -- combined summary ----------------------------------------------
    @staticmethod
    def _combined_summary(results, total_ops: int) -> str:
        counts = {status: 0 for status in STATUSES}
        for result in results:
            counts[result.status] = counts.get(result.status, 0) + 1
        parts = [f"{len(results)} sub-agent(s): "
                 + ", ".join(f"{counts[s]} {s}" for s in STATUSES
                             if counts[s])
                 + f"; {total_ops} ops used"]
        highlights = []
        for result in results:
            data = result.data or {}
            if result.name == "language_helper" and data.get("language"):
                highlights.append(f"language={data['language']}")
            elif result.name == "planner" and data.get("steps"):
                highlights.append(f"plan={len(data['steps'])} steps")
            elif result.name == "reasoning_checker" \
                    and data.get("contradictions"):
                highlights.append(
                    f"contradictions={len(data['contradictions'])}")
            elif result.name == "code_verifier" \
                    and data.get("valid") is not None:
                highlights.append(
                    "code=" + ("valid" if data["valid"] else "invalid"))
            elif result.name == "retrieval_scout" and data.get("matches"):
                highlights.append(
                    f"top template={data['matches'][0].get('id', '?')}")
        if highlights:
            parts.append("Highlights: " + "; ".join(highlights))
        return ". ".join(parts) + "."

    # -- engine access (defensive, duck-typed) --------------------------
    def _knowledge_base(self):
        if self.engine is None:
            return None
        for attr in ("kb", "knowledge", "knowledge_base"):
            value = getattr(self.engine, attr, None)
            if value is not None:
                return value
        return None

    def _engine_response_text(self, task: str):
        if not self.use_engine_response or self.engine is None:
            return None
        respond = getattr(self.engine, "respond", None)
        if not callable(respond):
            return None
        response = respond(task)
        text = getattr(response, "text", None)
        return str(text) if text else (str(response) if response else None)

    # ==================================================================
    # retrieval_scout
    # ==================================================================
    def _retrieval_scout(self, task, ops, findings, data):
        if not task.strip():
            return "skipped", "empty task; nothing to retrieve"
        tokens = _words(task)
        for _ in tokens:
            ops.charge()
        keywords = _keywords(task)
        for _ in keywords:
            ops.charge()
        data["keywords"] = keywords
        data["matches"] = []
        findings.append(
            "keywords: " + (", ".join(keywords[:12]) if keywords
                            else "(none)"))
        if keywords:
            longest = max(keywords, key=len)
            findings.append(
                f"{len(keywords)} keyword(s) from {len(tokens)} token(s); "
                f"longest: {longest}")
        numbers = re.findall(r"-?\d+(?:[.,]\d+)?", task)
        if numbers:
            data["numbers"] = numbers
            findings.append("numbers in task: " + ", ".join(numbers[:10]))

        matches = self._search_templates(task, ops)
        if matches is None:
            findings.append(
                "no template store available; keyword analysis only")
            summary = (f"keyword analysis only ({len(keywords)} "
                       f"keywords); no template store")
        else:
            data["matches"] = matches
            data["template_ids"] = [m["id"] for m in matches]
            if matches:
                for match in matches:
                    ops.charge()
                    findings.append(
                        f"template {match['id']} "
                        f"[{match['domain']}/{match['intent']}/"
                        f"{match['language']}] score={match['score']} "
                        f"matched={','.join(match['matched_keywords'])}: "
                        f"{match['text']}")
                summary = (f"{len(matches)} template match(es); top: "
                           f"{matches[0]['id']}")
            else:
                findings.append("no matching templates found")
                summary = "no matching templates found"

        self._knowledge_findings(keywords, ops, findings, data)
        if not data["matches"]:
            text = self._engine_response_text(task)
            if text:
                ops.charge(5)
                data["engine_response"] = _truncate(text, 300)
                findings.append("engine response: " + _truncate(text, 200))
        return "done", summary

    def _search_templates(self, task, ops):
        """Return list of match dicts, or None when no store is usable."""
        if self.engine is None:
            return None
        store = getattr(self.engine, "templates", None)
        search = getattr(store, "search", None)
        if not callable(search):
            return None
        ops.charge(5)
        try:
            raw = search(task, limit=5)
        except TypeError:
            raw = search(task)
        matches = []
        for item in list(raw or [])[:5]:
            ops.charge()
            template = getattr(item, "template", item)
            if isinstance(template, dict):
                get = template.get
            else:
                get = lambda key, default="": getattr(  # noqa: E731
                    template, key, default)
            matched = getattr(item, "matched_keywords", None)
            if matched is None and isinstance(item, dict):
                matched = item.get("matched_keywords", [])
            score = getattr(item, "score", None)
            if score is None and isinstance(item, dict):
                score = item.get("score", 0)
            matches.append({
                "id": str(get("id", "?")),
                "domain": str(get("domain", "?")),
                "intent": str(get("intent", "?")),
                "language": str(get("language", "?")),
                "score": round(float(score or 0), 3),
                "matched_keywords": [str(k) for k in (matched or [])],
                "text": _truncate(get("text", ""), 160),
            })
        return matches

    def _knowledge_findings(self, keywords, ops, findings, data):
        kb = self._knowledge_base()
        describe = getattr(kb, "describe_concept", None)
        if not callable(describe):
            return
        facts_out = []
        for keyword in keywords[:3]:
            ops.charge(2)
            try:
                facts = describe(keyword) or []
            except Exception:
                return
            for fact in list(facts)[:2]:
                ops.charge()
                describe_fact = getattr(fact, "describe", None)
                if callable(describe_fact):
                    text = str(describe_fact())
                elif all(hasattr(fact, a)
                         for a in ("subject", "predicate", "object")):
                    text = (f"{fact.subject} {fact.predicate} "
                            f"{fact.object}")
                else:
                    text = str(fact)
                facts_out.append(text)
                findings.append(f"knowledge[{keyword}]: {_truncate(text)}")
        if facts_out:
            data["knowledge_facts"] = facts_out

    # ==================================================================
    # reasoning_checker
    # ==================================================================
    _ARITHMETIC_RE = re.compile(
        r"(-?\d+(?:[.,]\d+)?(?:\s*[-+*/x×÷]\s*-?\d+(?:[.,]\d+)?)+)"
        r"\s*(?:=|equals|rovná sa|rovna sa|je|is)\s*"
        r"(-?\d+(?:[.,]\d+)?)")
    _COMPARISON_RE = re.compile(
        r"(-?\d+(?:[.,]\d+)?)\s*(>=|<=|==|!=|>|<)\s*(-?\d+(?:[.,]\d+)?)")
    _UNIVERSAL_PAIRS = (
        ("always", "never"), ("all", "none"), ("everyone", "no one"),
        ("must", "must not"), ("possible", "impossible"),
        ("vzdy", "nikdy"), ("vsetci", "nikto"), ("musi", "nesmie"),
        ("mozne", "nemozne"), ("vzdy", "ani raz"),
    )

    def _reasoning_checker(self, task, ops, findings, data):
        if not task.strip():
            return "skipped", "empty task; nothing to check"
        sentences = _sentences(task)
        claims = []
        for sentence in sentences:
            ops.charge()
            if len(_words(sentence)) >= 3:
                claims.append(sentence)
        numbers = re.findall(r"-?\d+(?:[.,]\d+)?", task)
        data["claims"] = claims[:10]
        data["numbers"] = numbers
        data["contradictions"] = []
        findings.append(f"claims extracted: {len(claims)}")
        if numbers:
            findings.append("numbers found: " + ", ".join(numbers[:12]))

        checked = 0
        for match in self._ARITHMETIC_RE.finditer(task):
            ops.charge(3)
            checked += 1
            expression, claimed = match.group(1), match.group(2)
            try:
                value = self._eval_arithmetic(expression, ops)
            except (ValueError, ZeroDivisionError, SyntaxError):
                findings.append(
                    f"arithmetic not evaluable: {expression.strip()}")
                continue
            claimed_value = float(claimed.replace(",", "."))
            if abs(value - claimed_value) < 1e-9:
                findings.append(
                    f"arithmetic OK: {expression.strip()} = "
                    f"{_fmt_number(value)}")
            else:
                note = (f"CONTRADICTION: {expression.strip()} = "
                        f"{claimed} is wrong (correct: "
                        f"{_fmt_number(value)})")
                findings.append(note)
                data["contradictions"].append(note)

        for match in self._COMPARISON_RE.finditer(task):
            ops.charge(2)
            checked += 1
            left = float(match.group(1).replace(",", "."))
            right = float(match.group(3).replace(",", "."))
            op = match.group(2)
            holds = {">": left > right, "<": left < right,
                     ">=": left >= right, "<=": left <= right,
                     "==": left == right, "!=": left != right}[op]
            if holds:
                findings.append(
                    f"comparison OK: {match.group(0).strip()}")
            else:
                note = (f"CONTRADICTION: comparison "
                        f"{match.group(0).strip()} is false")
                findings.append(note)
                data["contradictions"].append(note)

        for note in self._negation_contradictions(sentences, ops):
            findings.append(note)
            data["contradictions"].append(note)
        for note in self._universal_contradictions(task, ops):
            findings.append(note)
            data["contradictions"].append(note)
        self._engine_contradictions(ops, findings, data)

        data["arithmetic_checked"] = checked
        if data["contradictions"]:
            summary = (f"{len(data['contradictions'])} contradiction(s) "
                       f"found; {checked} numeric claim(s) checked")
        else:
            findings.append(
                "no contradictions detected by explicit checks "
                "(arithmetic, comparisons, negation, universal markers)")
            summary = (f"no contradictions detected; {len(claims)} "
                       f"claim(s), {checked} numeric check(s)")
        return "done", summary

    @staticmethod
    def _eval_arithmetic(expression: str, ops) -> float:
        cleaned = (expression.replace("×", "*").replace("÷", "/")
                   .replace("x", "*"))
        cleaned = re.sub(r"(\d),(\d)", r"\1.\2", cleaned)
        tree = ast.parse(cleaned, mode="eval")

        def evaluate(node):
            ops.charge()
            if isinstance(node, ast.Expression):
                return evaluate(node.body)
            if isinstance(node, ast.Constant) \
                    and isinstance(node.value, (int, float)):
                return float(node.value)
            if isinstance(node, ast.UnaryOp) \
                    and isinstance(node.op, (ast.UAdd, ast.USub)):
                value = evaluate(node.operand)
                return value if isinstance(node.op, ast.UAdd) else -value
            if isinstance(node, ast.BinOp) and isinstance(
                    node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div,
                              ast.FloorDiv, ast.Mod, ast.Pow)):
                left, right = evaluate(node.left), evaluate(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
                if isinstance(node.op, ast.FloorDiv):
                    return left // right
                if isinstance(node.op, ast.Mod):
                    return left % right
                if abs(right) > 10 or abs(left) > 1000:
                    raise ValueError("power too large to verify safely")
                return left ** right
            raise ValueError(f"unsupported arithmetic node: "
                             f"{type(node).__name__}")

        return evaluate(tree)

    @staticmethod
    def _negation_contradictions(sentences, ops) -> list:
        """'X is Y' together with 'X is not Y' (also Slovak je/nie je)."""
        seen = {}
        notes = []
        patterns = ((" is not ", True), (" nie je ", True),
                    (" is ", False), (" je ", False))
        for sentence in sentences:
            ops.charge()
            lowered = " " + _normalize(sentence) + " "
            for marker, negated in patterns:
                if marker not in lowered:
                    continue
                before, after = lowered.split(marker, 1)
                subject = " ".join(_words(before)[-3:])
                obj_words = [w for w in _words(after)
                             if w not in ("a", "an", "the")]
                obj = " ".join(obj_words[:3])
                if not subject or not obj:
                    break
                key = (subject, obj)
                if key in seen and seen[key] != negated:
                    notes.append(
                        f"CONTRADICTION: '{subject}' both is and is not "
                        f"'{obj}'")
                seen.setdefault(key, negated)
                break
        return notes

    def _universal_contradictions(self, task, ops) -> list:
        normalized = _normalize(task)
        notes = []
        for positive, negative in self._UNIVERSAL_PAIRS:
            ops.charge()
            if re.search(rf"\b{re.escape(positive)}\b", normalized) \
                    and re.search(rf"\b{re.escape(negative)}\b",
                                  normalized):
                # 'impossible' contains 'possible'; word bounds above
                # already prevent that false positive.
                notes.append(
                    f"CONTRADICTION marker: both '{positive}' and "
                    f"'{negative}' appear")
        if re.search(r"\b(both|zaroven)\b", normalized) and (
                (re.search(r"\btrue\b", normalized)
                 and re.search(r"\bfalse\b", normalized))
                or (re.search(r"\bpravda\b", normalized)
                    and re.search(r"\bnepravda\b", normalized))):
            notes.append(
                "CONTRADICTION marker: claimed both true and false")
        return notes

    def _engine_contradictions(self, ops, findings, data):
        if self.engine is None:
            return
        reasoner = None
        for attr in ("reasoner", "reasoning"):
            value = getattr(self.engine, attr, None)
            if value is not None:
                reasoner = value
                break
        check = getattr(reasoner, "find_contradictions", None)
        if not callable(check):
            return
        kb = self._knowledge_base()
        try:
            size = len(kb) if kb is not None else None
        except Exception:
            size = None
        if size is not None and size > 2000:
            findings.append(
                f"engine knowledge graph has {size} facts; full "
                f"contradiction scan skipped to stay in budget")
            return
        ops.charge(10)
        try:
            found = check() or []
        except TypeError:
            return  # needs an argument; not a whole-graph check
        for item in list(found)[:5]:
            ops.charge()
            detail = item.get("detail") if isinstance(item, dict) \
                else str(item)
            note = f"knowledge contradiction: {_truncate(detail)}"
            findings.append(note)
            data["contradictions"].append(note)

    # ==================================================================
    # code_verifier (ast + compile only, NEVER exec)
    # ==================================================================
    _FENCE_RE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```",
                           flags=re.DOTALL | re.IGNORECASE)
    _CODE_LINE_RE = re.compile(
        r"^\s*(def |class |import |from \w+ import|print\(|for .+:|"
        r"while .+:|if .+:|return\b|@\w+)", flags=re.MULTILINE)
    _RISKY_CALLS = {"eval", "exec", "__import__", "open", "input",
                    "compile", "globals", "locals", "vars", "getattr",
                    "setattr"}
    _RISKY_IMPORTS = {"os", "sys", "subprocess", "socket", "shutil",
                      "pathlib", "requests", "urllib"}

    def _code_verifier(self, task, ops, findings, data):
        blocks = [b.strip("\n") for b in self._FENCE_RE.findall(task)
                  if b.strip()]
        if not blocks and self._CODE_LINE_RE.search(task):
            blocks = [task.strip()]
        data.update({"valid": None, "blocks": len(blocks),
                     "functions": [], "classes": [], "imports": [],
                     "has_print": False, "has_hello": False,
                     "risky": [], "errors": []})
        if not blocks:
            normalized = _normalize(task)
            if "print" in normalized or "hello" in normalized:
                findings.append(
                    "task mentions print/hello but contains no Python "
                    "code block to verify")
            else:
                findings.append("no Python code found in task")
            return "skipped", "no Python code to verify"

        findings.append(
            "code was parsed/compiled only, not executed")
        for index, block in enumerate(blocks[:3], 1):
            ops.charge(3)
            try:
                tree = ast.parse(block)
                compile(tree, f"<subagent-block-{index}>", "exec")
            except SyntaxError as exc:
                note = (f"block {index}: SyntaxError at line "
                        f"{exc.lineno}: {exc.msg}")
                findings.append(note)
                data["errors"].append(note)
                continue
            for node in ast.walk(tree):
                ops.charge()
                if isinstance(node, (ast.FunctionDef,
                                     ast.AsyncFunctionDef)):
                    data["functions"].append(node.name)
                elif isinstance(node, ast.ClassDef):
                    data["classes"].append(node.name)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        data["imports"].append(alias.name)
                        if alias.name.split(".")[0] in self._RISKY_IMPORTS:
                            data["risky"].append(f"import {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    data["imports"].append(module)
                    if module.split(".")[0] in self._RISKY_IMPORTS:
                        data["risky"].append(f"from {module} import ...")
                elif isinstance(node, ast.Call):
                    func = node.func
                    name = func.id if isinstance(func, ast.Name) else (
                        func.attr if isinstance(func, ast.Attribute)
                        else "")
                    if name == "print":
                        data["has_print"] = True
                    elif name in self._RISKY_CALLS or name in (
                            "system", "popen", "run", "remove", "unlink"):
                        data["risky"].append(f"call to {name}()")
                elif isinstance(node, ast.Constant) \
                        and isinstance(node.value, str):
                    lowered = node.value.lower()
                    if "hello" in lowered or "ahoj" in lowered:
                        data["has_hello"] = True
            findings.append(f"block {index}: valid Python syntax")
        for key in ("functions", "classes", "imports", "risky"):
            data[key] = sorted(set(data[key]))
        if data["functions"]:
            findings.append("functions: " + ", ".join(data["functions"]))
        if data["classes"]:
            findings.append("classes: " + ", ".join(data["classes"]))
        if data["imports"]:
            findings.append("imports: " + ", ".join(data["imports"]))
        findings.append("print() call: "
                        + ("yes" if data["has_print"] else "no"))
        findings.append("hello/ahoj string: "
                        + ("yes" if data["has_hello"] else "no"))
        if data["has_print"] and data["has_hello"]:
            findings.append("looks like a hello-world program")
        for risky in data["risky"]:
            findings.append(
                f"warning: risky construct not executed: {risky}")
        data["valid"] = not data["errors"]
        if data["errors"]:
            return "failed", ("Python code is invalid: "
                              + data["errors"][0])
        summary = "Python code is syntactically valid"
        if data["has_print"] and data["has_hello"]:
            summary += " and prints a hello greeting"
        if data["risky"]:
            summary += f"; {len(data['risky'])} risky construct(s) noted"
        return "done", summary

    # ==================================================================
    # language_helper
    # ==================================================================
    _COMMON_TYPOS = {
        "teh": "the", "recieve": "receive", "adress": "address",
        "seperate": "separate", "occured": "occurred",
        "enviroment": "environment", "goverment": "government",
        "langauge": "language", "pyhton": "python", "funtion": "function",
        "retrival": "retrieval", "temlpate": "template",
    }

    def _language_helper(self, task, ops, findings, data):
        if not task.strip():
            return "skipped", "empty task; no language to detect"
        words = _words(task)
        for _ in words:
            ops.charge()
        code = _detect_language(task)
        name = _LANGUAGE_NAMES.get(code, code)
        data["language"] = code
        data["language_name"] = name
        data["normalized"] = _truncate(_normalize(task), 200)
        data["corrections"] = {}
        findings.append(f"detected language: {code} ({name})")

        diacritics = sorted({c for c in task
                             if ord(c) > 127 and c.isalpha()})
        data["diacritics"] = diacritics
        if diacritics:
            findings.append(
                "diacritics present: " + " ".join(diacritics[:16]))
        elif code in ("sk", "cs", "de", "es", "fr", "it"):
            findings.append(
                f"text looks like {name} written without diacritics; "
                f"normalized form used for matching")
        findings.append("normalized: " + data["normalized"])

        lowered = [w.lower() for w in words]
        for word in lowered:
            if word in self._COMMON_TYPOS \
                    and word not in data["corrections"]:
                data["corrections"][word] = self._COMMON_TYPOS[word]
        for previous, current in zip(lowered, lowered[1:]):
            ops.charge()
            if previous == current and len(previous) > 1:
                findings.append(f"repeated word: '{current} {current}'")
        for word in lowered:
            if re.search(r"(.)\1\1", word):
                findings.append(
                    f"possible typo (triple letter): '{word}'")
            elif len(word) >= 7 and not re.search(
                    r"[aeiouyáéíóúýäô]", word):
                findings.append(
                    f"possible typo (no vowel): '{word}'")
        if "  " in task:
            findings.append("double spaces present")
        if re.search(r"[.!?][A-ZÁ-Ž]", task):
            findings.append("missing space after sentence punctuation")

        self._engine_corrections(task, ops, findings, data)
        if data["corrections"]:
            findings.append(
                "suggested corrections: " + ", ".join(
                    f"{wrong} -> {right}" for wrong, right
                    in list(data["corrections"].items())[:10]))
        summary = f"language {code} ({name})"
        if data["corrections"]:
            summary += (f"; {len(data['corrections'])} correction(s) "
                        f"suggested")
        return "done", summary

    def _engine_corrections(self, task, ops, findings, data):
        if self.engine is None:
            return
        processor = None
        for attr in ("language", "language_processor"):
            value = getattr(self.engine, attr, None)
            if value is not None and hasattr(value, "correct_text"):
                processor = value
                break
        if processor is None:
            return
        ops.charge(5)
        try:
            _corrected, corrections = processor.correct_text(task)
        except Exception:
            return
        if isinstance(corrections, dict):
            for wrong, right in list(corrections.items())[:10]:
                ops.charge()
                data["corrections"].setdefault(str(wrong), str(right))

    # ==================================================================
    # planner
    # ==================================================================
    _STEP_AGENT_HINTS = (
        ("code_verifier", ("code", "python", "funkci", "program",
                           "print", "kod", "script", "skript")),
        ("retrieval_scout", ("search", "find", "najdi", "vyhladaj",
                             "zdroj", "source", "template")),
        ("reasoning_checker", ("check", "over", "skontroluj", "verify",
                               "contradiction", "rovnic", "vypocit")),
        ("language_helper", ("translate", "preloz", "language",
                             "jazyk", "gramat", "diakritik")),
    )

    def _planner(self, task, ops, findings, data):
        if not task.strip():
            return "skipped", "empty task; nothing to plan"
        language = _detect_language(task)
        steps = self._explicit_steps(task, ops)
        if len(steps) < 2:
            steps = self._template_steps(task, language)
        budgets = self._allocate_budgets(len(steps), ops.limit)
        plan = []
        for index, title in enumerate(steps):
            ops.charge(2)
            step = {
                "id": f"step-{index + 1}",
                "title": title,
                "depends_on": [f"step-{index}"] if index else [],
                "agent": self._suggest_agent(title),
                "budget_ops": budgets[index],
            }
            plan.append(step)
            findings.append(
                f"{index + 1}. [{step['id']}] {title} "
                f"(depends_on: "
                f"{', '.join(step['depends_on']) or '-'}; "
                f"agent: {step['agent']}; "
                f"budget_ops: {step['budget_ops']})")
        data["steps"] = plan
        data["language"] = language
        return "done", (f"{len(plan)} step(s) planned; total step "
                        f"budget {sum(budgets)} ops")

    @staticmethod
    def _explicit_steps(task, ops) -> list:
        lines = [line.strip() for line in task.splitlines() if line.strip()]
        listed = []
        for line in lines:
            ops.charge()
            match = re.match(r"(?:[-*•]|\d+[.)])\s+(.+)", line)
            if match:
                listed.append(match.group(1).strip())
        if len(listed) >= 2:
            return listed[:10]
        parts = re.split(
            r";|\b(?:and then|then|potom|a potom|následne|nasledne|"
            r"finally|nakoniec)\b", task, flags=re.IGNORECASE)
        cleaned = []
        for part in parts:
            ops.charge()
            part = part.strip(" .")
            if len(_words(part)) >= 2:
                cleaned.append(part[0].upper() + part[1:])
        return cleaned[:10] if len(cleaned) >= 2 else []

    @staticmethod
    def _template_steps(task, language) -> list:
        normalized = _normalize(task)
        goal = _truncate(task.strip(), 80)
        slovak = language in ("sk", "cs")
        if any(k in normalized for k in (
                "code", "python", "funkci", "program", "print", "kod",
                "script", "skript", "napis")):
            titles = (["Porozumieť požiadavke na kód",
                       "Navrhnúť riešenie a rozhranie",
                       "Implementovať kód",
                       "Skontrolovať syntax a okrajové prípady",
                       "Overiť výsledok voči požiadavke"]
                      if slovak else
                      ["Understand the code request",
                       "Design the solution and interface",
                       "Implement the code",
                       "Check syntax and edge cases",
                       "Verify the result against the request"])
        elif any(k in normalized for k in (
                "explain", "vysvetli", "what", "preco", "why", "ako",
                "how", "porovnaj", "compare", "rozdiel")):
            titles = (["Ujasniť otázku a kľúčové pojmy",
                       "Nájsť relevantné templaty a fakty",
                       "Skontrolovať tvrdenia a protirečenia",
                       "Zložiť odpoveď z komponentov",
                       "Overiť relevanciu odpovede"]
                      if slovak else
                      ["Clarify the question and key concepts",
                       "Find relevant templates and facts",
                       "Check claims and contradictions",
                       "Compose the answer from components",
                       "Verify the answer is relevant"])
        else:
            titles = ([f"Ujasniť cieľ: {goal}",
                       "Získať potrebné informácie a zdroje",
                       "Rozdeliť prácu na konkrétne úlohy",
                       "Vykonať úlohy v poradí závislostí",
                       "Overiť výsledok voči cieľu"]
                      if slovak else
                      [f"Clarify the goal: {goal}",
                       "Gather needed information and resources",
                       "Break the work into concrete tasks",
                       "Execute the tasks in dependency order",
                       "Verify the result against the goal"])
        return titles

    def _suggest_agent(self, title: str) -> str:
        normalized = _normalize(title)
        for agent, hints in self._STEP_AGENT_HINTS:
            if any(hint in normalized for hint in hints):
                return agent
        return "planner"

    @staticmethod
    def _allocate_budgets(count: int, total: int) -> list:
        if count <= 0:
            return []
        base, remainder = divmod(max(total, 0), count)
        return [base + (1 if i < remainder else 0) for i in range(count)]


# ----------------------------------------------------------------------
# Mega run 12: auto-activation. LIA decides itself (bounded) when a
# helper is worth running: explicit user request, or explicit
# heuristics over the task text. Deterministic, multilingual hints,
# hard caps on agent count and total ops; "no subagents" always wins.
# ----------------------------------------------------------------------
_AUTO_HINTS = (
    ("code_verifier", "code request or code block", (
        "code", "python", "function", "script", "bug", "debug",
        "program", "kod", "funkcia", "funkciu", "skript", "chyba v",
        "napis funkciu", "write a function", "def ", "class ",
        "```", "compile", "syntax", "algorithm", "algoritmus")),
    ("reasoning_checker", "complex reasoning / numbers", (
        "why", "prove", "compare", "calculate", "percent", "logic",
        "if ", "then", "because", "preco", "porovnaj", "vypocitaj",
        "percent", "dokaz", "logika", "kolko je", "how many",
        "contradiction", "protiro", "reason", "uvazuj")),
    ("language_helper", "language / translation uncertainty", (
        "translate", "preloz", "what does", "co znamena", "meaning",
        "slang", "grammar", "gramatika", "how do you say",
        "ako sa povie", "spelling", "pravopis")),
    ("planner", "multi-step plan requested", (
        "plan", "steps", "roadmap", "build an app", "project plan",
        "postup", "kroky", "naplanuj", "ako postavit", "how to build",
        "strategy", "strategia")),
    ("retrieval_scout", "knowledge question", (
        "what is", "explain", "capital", "who is", "when did",
        "co je", "vysvetli", "hlavne mesto", "kto je", "kedy",
        "tell me about", "povedz mi o")),
)
_EXPLICIT_AUTO = ("use subagents", "run subagents", "subagents please",
                  "ask your helpers", "check with helpers",
                  "spusti subagentov", "pouzi subagentov",
                  "zapni subagentov", "subagenti prosim")
_NO_AUTO = ("no subagents", "without subagents", "bez subagentov",
            "ziadni subagenti", "turn off subagents",
            "vypni subagentov")


def _contains_auto_hint(text: str, hint: str) -> bool:
    hint = hint.strip()
    suffix = "" if hint in {"funkci", "protiro", "uvazuj"} else r"(?!\w)"
    return re.search(r"(?<!\w)" + re.escape(hint) + suffix, text) is not None


def decide_auto_subagents(task: str, mode: str = "auto",
                          max_agents: int = 3,
                          total_budget_ops: int = 400) -> list:
    """Decide which helpers to auto-run for *task* (bounded).

    Returns [{agent, reason, budget_ops}] in priority order.
    mode: "auto" (heuristics), "ask" (only explicit requests),
    "off" (never). Explicit refusal in the task always wins.
    Budgets split the total cap; each agent also stays within its
    spec budget. Simple greetings/small talk run nothing.
    """
    mode = (mode or "auto").lower()
    if mode == "off":
        return []
    text = _normalize(task or "")
    if not text or any(phrase in text for phrase in _NO_AUTO):
        return []
    explicit = any(phrase in text for phrase in _EXPLICIT_AUTO) \
        or text.startswith("/subagents")
    if mode == "ask" and not explicit:
        return []
    specs = {spec.name: spec for spec in DEFAULT_SPECS}
    chosen: list[tuple[str, str]] = []
    for agent, reason, hints in _AUTO_HINTS:
        if any(_contains_auto_hint(text, hint) for hint in hints):
            chosen.append((agent, reason))
    if explicit and not chosen:
        chosen = [(spec.name, "explicitly requested by user")
                  for spec in DEFAULT_SPECS]
    elif explicit:
        chosen = [(agent, "explicitly requested by user")
                  if index == 0 else (agent, reason)
                  for index, (agent, reason) in enumerate(chosen)]
    # A bare greeting / very short chat needs no helpers.
    if not explicit and len(text.split()) <= 3 and not any(
            agent == "code_verifier" for agent, _ in chosen):
        return []
    chosen = chosen[:max(1, int(max_agents))]
    if not chosen:
        return []
    total = max(1, int(total_budget_ops))
    shares = SubagentTeam._allocate_budgets(len(chosen), total)
    return [{"agent": agent, "reason": reason,
             "budget_ops": max(1, min(shares[index],
                                      specs[agent].budget_ops))}
            for index, (agent, reason) in enumerate(chosen)]


def format_auto_decision(decisions: list, language: str = "en") -> str:
    """Visible status line for auto-activated subagents."""
    if not decisions:
        return ("Subagenti: žiadni (nebolo treba)."
                if language[:2] == "sk" else
                "Subagents: none needed.")
    label = "Subagenti zapnutí" if language[:2] == "sk" \
        else "Subagents auto-on"
    parts = [f"{item['agent']} ({item['reason']}, "
             f"budget {item['budget_ops']} ops)"
             for item in decisions]
    return f"{label}: " + "; ".join(parts)
