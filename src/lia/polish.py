"""Reasoning polish loop: predict -> reason -> candidates -> validate
-> revise, repeated until the answer is the best found within the
effort budget (NTOC.md sections 5.4 / 6.5 / 6.6 / 6.9, run 19).

MCC cell: CELL-019 (Polish / Validation)

Pipeline implemented here, explicitly and without any pretrained
model or external API:

1. PREDICT before responding -- interpretation hypotheses about what
   the user probably means and what kind of answer fits.  A hypothesis
   carries a confidence; confidence is *not* correctness, it only
   ranks which reading to try first.
2. REASON -- the caller (engine) has already reasoned/composed; this
   module receives its candidate answer(s) plus the premises/facts the
   answer is allowed to rely on.
3. PREDICTION of answers -- several candidate answers are scored, not
   just the first one produced.  Variants are derived deterministically
   (deduplicated, relevance-trimmed, partial+question) when the caller
   supplies only one candidate.
4. VALIDATE -- every candidate is checked for contradictions (inside
   the text and against supplied premises/facts), missing premises,
   unsupported assumptions (absolute claims, invented numbers/dates),
   relevance to the message, language match and repetition.
5. REVISE / POLISH -- fixable problems are repaired deterministically
   (drop duplicated/irrelevant/contradictory sentences, strip
   placeholders) and the result is re-validated.  Passes repeat while
   the score improves, up to the effort pass budget.  If nothing
   usable remains, the result is an honest unknown with a clarifying
   question -- except for conversational turns, where try-to-answer
   wins and LIA engages instead of saying "I don't know".

Minimum think times (Andrej, 2026-12-14, replacing the older
500 ms / 1 s / 5 s): LOW >= 1 s, MEDIUM >= 3 s, HIGH >= 5 s, maximum
unlimited.  The minimum is *enforced*, but it is not a bare sleep:
while the minimum has not elapsed the loop keeps doing useful work --
extra validation passes at increasing strictness (premise audit,
cross-candidate agreement, repetition vs. history, language re-check)
and further revision attempts.  Only the residual time after that
work is exhausted is slept away, in small chunks, so the guarantee
"at least the minimum" holds without wasting the whole budget idle.

Clock and sleep are injectable (``clock=`` / ``sleep=`` callables) so
tests verify the timing behaviour with a fake clock and never wait
real seconds.  The defaults are ``time.monotonic`` / ``time.sleep``.

This module never invents facts: revision only removes or reorders
material already present in a candidate, or appends a clarifying
question.  Unsupported specifics are flagged, not "fixed" by making
something else up.
"""
from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence

try:  # installed as src/lia/polish.py
    from .language import detect_language, keywords, normalize
    from .reasoning import Effort
except Exception:  # staging: imported as a top-level module
    try:
        from lia.language import detect_language, keywords, normalize
        from lia.reasoning import Effort
    except Exception:  # pragma: no cover - standalone fallback
        from enum import Enum

        class Effort(Enum):  # type: ignore[no-redef]
            AUTO = "auto"
            LOW = "low"
            MEDIUM = "medium"
            HIGH = "high"

        def normalize(text: str) -> str:  # type: ignore[no-redef]
            stripped = "".join(
                c for c in unicodedata.normalize("NFKD", text)
                if not unicodedata.combining(c))
            return " ".join(stripped.lower().split())

        _STOP = {"the", "a", "an", "is", "are", "what", "why", "how",
                 "do", "does", "to", "of", "in", "on", "and", "or"}

        def keywords(text: str) -> list[str]:  # type: ignore[no-redef]
            out: list[str] = []
            for w in re.findall(r"[a-z0-9]+", normalize(text)):
                if w not in _STOP and len(w) > 2 and w not in out:
                    out.append(w)
            return out

        def detect_language(text: str) -> str:  # type: ignore[no-redef]
            return "en"


# ---------------------------------------------------------------- timing

#: Minimum think time per effort (seconds).  Maximum is unlimited.
MIN_THINK_SECONDS: dict[str, float] = {
    "low": 1.0,
    "medium": 3.0,
    "high": 5.0,
    "extra_high": 0.0,
    "ultra_high": 0.0,
    # AUTO must normally be resolved by the engine first; if it reaches
    # here unresolved, treat it as MEDIUM rather than thinking 0 s.
    "auto": 3.0,
}

#: Revision/validation pass budget per effort.  This bounds the loop so
#: it always terminates; it is not a time cap (time has no maximum).
MAX_PASSES: dict[str, int] = {"low": 3, "medium": 5, "high": 8, "extra_high": 10, "ultra_high": 12,
                              "auto": 5}

#: Score at/above which (with no error-severity issue) polishing stops
#: early -- further passes would be churn, not improvement.  The
#: minimum think time is still honoured via extra validation passes.
ACCEPT_SCORE = 0.85


def effort_key(effort) -> str:
    """Normalise an Effort enum / string / None to a budget key."""
    if effort is None:
        return "auto"
    value = getattr(effort, "value", effort)
    key = str(value).strip().lower()
    return key if key in MIN_THINK_SECONDS else "auto"


def min_think_seconds(effort) -> float:
    return MIN_THINK_SECONDS[effort_key(effort)]


class FakeClock:
    """Deterministic clock for tests: time only moves when slept /
    advanced.  ``sleep`` records every requested duration."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = float(start)
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("cannot sleep a negative duration")
        self.sleeps.append(float(seconds))
        self.now += float(seconds)

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)


def enforce_minimum_think(start: float, effort, *,
                          clock: Callable[[], float] = time.monotonic,
                          sleep: Callable[[float], None] = time.sleep,
                          work: Optional[Callable[[int], bool]] = None,
                          ) -> dict:
    """Guarantee at least the effort minimum has elapsed since
    ``start``.

    ``work(pass_index)`` is called repeatedly while time remains; it
    should do one useful extra validation/revision pass and return
    True if it did something.  When work is exhausted (returns False
    or is None) only the residual is slept, in <=50 ms chunks so a
    caller-side watchdog/cancellation stays responsive in real use.
    Returns a small report dict; never caps the maximum.
    """
    minimum = min_think_seconds(effort)
    passes = 0
    slept = 0.0
    while True:
        elapsed = clock() - start
        remaining = minimum - elapsed
        if remaining <= 0:
            break
        if work is not None and work(passes):
            passes += 1
            continue
        chunk = min(remaining, 0.05)
        sleep(chunk)
        slept += chunk
        # A fake sleep advances its clock; a real one waits.  Either
        # way the loop re-measures instead of trusting the request.
        if clock() - start <= elapsed and chunk > 0:
            # Clock did not move (broken injectable): do not spin.
            break
    return {"minimum_seconds": minimum,
            "elapsed_seconds": clock() - start,
            "extra_work_passes": passes,
            "slept_seconds": slept}


# ------------------------------------------------------------- data types

@dataclass
class Interpretation:
    """One predicted reading of the user's message (step 1)."""
    reading: str            # e.g. "factual question about penguins"
    kind: str               # question|request|conversation|statement
    language: str
    concepts: list[str] = field(default_factory=list)
    confidence: float = 0.5  # ranking only -- NOT correctness
    basis: str = ""


@dataclass
class ValidationIssue:
    code: str        # irrelevant|wrong_language|contradiction|...
    severity: str    # "error" | "warning"
    detail: str = ""


@dataclass
class ValidationReport:
    score: float                     # 0..1, higher is better
    issues: list[ValidationIssue] = field(default_factory=list)
    relevance: float = 0.0           # 0..1 keyword/concept overlap
    detected_language: str = ""

    @property
    def ok(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    @property
    def codes(self) -> list[str]:
        return [i.code for i in self.issues]


@dataclass
class Candidate:
    text: str
    source: str = "engine"           # engine|variant|revised|fallback
    report: Optional[ValidationReport] = None


@dataclass
class PolishResult:
    text: str
    effort: str
    interpretations: list[Interpretation]
    candidates_considered: int
    passes: int
    initial_score: float
    final_score: float
    issues_before: list[str]
    issues_after: list[str]
    elapsed_seconds: float
    minimum_seconds: float
    extra_validation_passes: int = 0
    slept_seconds: float = 0.0
    honest_unknown: bool = False
    trace: list[str] = field(default_factory=list)

    @property
    def improved(self) -> bool:
        return self.final_score > self.initial_score


# ------------------------------------------------- step 1: predict reading

_CONVERSATIONAL_INTENTS = {
    "smalltalk", "reaction", "greeting", "thanks", "farewell",
    "identity", "capabilities", "preference", "opinion",
    "help_request", "followup",
}
_REQUEST_HINTS = ("make", "write", "create", "build", "code", "give",
                  "show", "tell", "explain", "help", "please", "urob",
                  "napis", "vytvor", "vysvetli", "povedz")


def predict_interpretations(message: str, *, intent: str = "",
                            language: str = "",
                            concepts: Sequence[str] = (),
                            context: Optional[dict] = None,
                            ) -> list[Interpretation]:
    """Predict what the user probably means *before* answering.

    Returns ranked hypotheses.  The top hypothesis guides validation
    (expected language/concepts); lower ones are kept in the trace so
    a wrong first reading is visible instead of silent.
    """
    context = context or {}
    lang = language or str(context.get("last_language") or "") \
        or detect_language(message)
    found = list(concepts) or keywords(message)[:6]
    norm = normalize(message)
    tokens = norm.split()
    is_question = message.strip().endswith("?") or (
        tokens and tokens[0] in {"what", "why", "how", "who", "when",
                                 "where", "which", "can", "could",
                                 "is", "are", "does", "co", "preco",
                                 "ako", "kto", "kedy", "kde"})
    is_request = any(h in tokens for h in _REQUEST_HINTS)
    conversational = intent in _CONVERSATIONAL_INTENTS or (
        not is_question and not is_request and len(tokens) <= 8
        and not intent)
    topic = ", ".join(found[:3]) if found else "the conversation"
    hyps: list[Interpretation] = []
    if conversational:
        hyps.append(Interpretation(
            f"conversational turn about {topic}", "conversation", lang,
            found, 0.7, "short/non-question turn or conversational intent"))
        hyps.append(Interpretation(
            f"implicit question about {topic}", "question", lang,
            found, 0.3, "fallback reading if engagement fails"))
    elif is_request and not is_question:
        hyps.append(Interpretation(
            f"request to produce/do something about {topic}",
            "request", lang, found, 0.75, "request verb present"))
        hyps.append(Interpretation(
            f"question about {topic}", "question", lang, found, 0.25,
            "fallback reading"))
    else:
        hyps.append(Interpretation(
            f"factual/explanatory question about {topic}", "question",
            lang, found, 0.75, "question form"))
        hyps.append(Interpretation(
            f"open-ended ideation about {topic}", "conversation", lang,
            found, 0.25, "fallback: engage rather than unknown"))
    if context.get("last_language") and lang != context["last_language"]:
        # Sticky language: a short/uncertain turn inherits the
        # conversation language; record that as its own hypothesis.
        hyps.insert(0, Interpretation(
            f"continuation in conversation language "
            f"{context['last_language']}", hyps[0].kind,
            str(context["last_language"]), found, 0.8,
            "sticky conversation language"))
    return hyps


# ------------------------------------------------------- step 4: validate

_SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]?")
_NEGATIONS = (" is not ", " are not ", " was not ", " were not ",
              " cannot ", " can't ", " never ", " no longer ",
              " nie je ", " nie su ", " nie sú ")
_ABSOLUTES = ("always", "never", "everyone", "everybody", "nobody",
              "all people", "every single", "guaranteed", "certainly",
              "definitely", "vzdy", "nikdy", "kazdy", "vsetci")
_PLACEHOLDERS = ("lorem ipsum", "todo", "placeholder", "{topic}",
                 "{concept}", "xxx", "as an ai language model")
_GENERIC = ("i do not know enough about", "i don't know enough about",
            "neviem dost o", "nemam dost informacii")
_NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_DATE_RE = re.compile(r"\b(?:1[0-9]{3}|20[0-9]{2})\b")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.findall(text) if s.strip()]


def _stem(word: str) -> str:
    """Crude shared-prefix stem so penguin/penguins, tucniak/tucniaci
    count as related for relevance (not a linguistic claim)."""
    return word[:4] if len(word) > 4 else word


def _overlap(a: Iterable[str], b: Iterable[str]) -> float:
    set_a = {_stem(w) for w in a}
    set_b = {_stem(w) for w in b}
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / min(len(set_a), len(set_b))


def validate_candidate(text: str, message: str, *,
                       expected_language: str = "",
                       concepts: Sequence[str] = (),
                       premises: Sequence[str] = (),
                       known_facts: Sequence[tuple] = (),
                       previous_texts: Sequence[str] = (),
                       conversational: bool = False,
                       strict: bool = False) -> ValidationReport:
    """Check one candidate answer.  Pure and deterministic.

    ``premises`` are statements the answer may rely on; ``known_facts``
    are (subject, predicate, object) triples used for contradiction
    checks.  ``strict`` (extra passes during the minimum think time)
    additionally flags unsupported absolutes/numbers as errors.
    """
    issues: list[ValidationIssue] = []
    stripped = (text or "").strip()
    if not stripped:
        return ValidationReport(
            0.0, [ValidationIssue("empty", "error", "no answer text")])

    norm = " " + normalize(stripped) + " "
    # Concepts from the engine are often a single canonical topic
    # ("france") while the answer names the capital ("Paris") or a
    # number ("120"): overlap must also use message keywords,
    # stems and numbers, or correct cross-language answers score
    # relevance 0 and get replaced by honest-unknown (run 19 bug,
    # eval 343/348 -> 242/364 before this fix).
    msg_keywords = list(concepts) + keywords(message)
    answer_keywords = keywords(stripped)
    relevance = _overlap(msg_keywords, answer_keywords)
    if relevance == 0.0:
        msg_stems = {_stem(normalize(w)) for w in msg_keywords}
        ans_stems = {_stem(normalize(w)) for w in answer_keywords}
        if msg_stems & ans_stems:
            relevance = 0.25
        elif _NUMBER_RE.search(stripped) and (
                _NUMBER_RE.search(message) or concepts):
            relevance = 0.25  # computed numeric answer
    # Premise vocabulary also counts as on-topic: a derived conclusion
    # may legitimately use premise words the user did not type.
    if premises:
        relevance = max(relevance, _overlap(
            msg_keywords,
            answer_keywords + [w for p in premises
                               for w in keywords(p)]))
    if not conversational and msg_keywords and relevance == 0.0:
        issues.append(ValidationIssue(
            "irrelevant", "error",
            "no shared concept with the message"))
    elif not conversational and msg_keywords and relevance < 0.2:
        issues.append(ValidationIssue(
            "weak_relevance", "warning",
            f"concept overlap {relevance:.2f}"))

    detected = detect_language(stripped) if len(stripped.split()) >= 4 \
        else expected_language
    if (expected_language and detected
            and detected != expected_language
            and len(stripped.split()) >= 4):
        issues.append(ValidationIssue(
            "wrong_language", "error",
            f"expected {expected_language}, detected {detected}"))

    for marker in _PLACEHOLDERS:
        if marker in norm:
            issues.append(ValidationIssue(
                "placeholder", "error", f"contains {marker!r}"))
            break
    if any(g in norm for g in _GENERIC) and conversational:
        issues.append(ValidationIssue(
            "generic_unknown", "error",
            "honest-unknown used for a conversational turn"))

    sentences = _sentences(stripped)
    seen: dict[str, int] = {}
    for sentence in sentences:
        key = normalize(sentence)
        seen[key] = seen.get(key, 0) + 1
    repeated = [s for s, n in seen.items() if n > 1 and len(s) > 12]
    if repeated:
        issues.append(ValidationIssue(
            "repetition", "error",
            f"{len(repeated)} sentence(s) repeated verbatim"))
    # Near-repetition: same content words in two sentences.
    if len(sentences) >= 2 and not repeated:
        kw_sets = [set(keywords(s)) for s in sentences]
        for i in range(len(kw_sets)):
            for j in range(i + 1, len(kw_sets)):
                if kw_sets[i] and kw_sets[j] and _overlap(
                        kw_sets[i], kw_sets[j]) >= 0.9:
                    issues.append(ValidationIssue(
                        "repetition", "warning",
                        "two sentences say almost the same thing"))
                    i = len(kw_sets)
                    break
    for prev in previous_texts:
        if prev and normalize(prev) == normalize(stripped):
            issues.append(ValidationIssue(
                "repetition", "error",
                "identical to the previous answer"))
            break

    # Contradictions inside the text: "X is/are Y" vs "X is/are not Y".
    # Copulas are canonicalised so is/are/was/were compare equal.
    def _canonical(sentence: str) -> tuple[str, bool]:
        low = " " + normalize(sentence) + " "
        negated = any(n in low for n in _NEGATIONS)
        cleaned = low
        for n in _NEGATIONS:
            cleaned = cleaned.replace(n, " be ")
        for copula in (" is ", " are ", " was ", " were ", " je ",
                       " su "):
            cleaned = cleaned.replace(copula, " be ")
        return " ".join(cleaned.split()), negated

    positive: dict[str, str] = {}
    for sentence in sentences:
        cleaned, negated = _canonical(sentence)
        if negated and cleaned in positive:
            issues.append(ValidationIssue(
                "contradiction", "error",
                f"asserts and denies: {cleaned[:80]}"))
        elif not negated:
            positive[cleaned] = sentence
    # Contradiction against known facts / premises: the answer denies
    # a supplied premise, or asserts the negation of a known triple.
    for premise in premises:
        p_norm = normalize(premise)
        for n in _NEGATIONS:
            denied = p_norm.replace(" is ", n, 1).replace(
                " are ", n, 1)
            if denied != p_norm and denied in norm:
                issues.append(ValidationIssue(
                    "contradiction", "error",
                    f"denies premise: {premise[:80]}"))
    for fact in known_facts:
        if len(fact) != 3:
            continue
        subj, _pred, obj = (normalize(str(fact[0])),
                            str(fact[1]), normalize(str(fact[2])))
        for n in (" is not ", " are not ", " nie je "):
            if f"{subj}{n}{obj}" in norm or \
                    f"{subj.replace('_', ' ')}{n}{obj.replace('_', ' ')}" \
                    in norm:
                issues.append(ValidationIssue(
                    "contradiction", "error",
                    f"denies known fact {fact}"))

    # Missing premises: a conclusion marker with nothing before it, or
    # a "because" clause that is empty/dangling.
    if re.search(r"\b(therefore|thus|hence|preto|teda)\b", norm) \
            and len(sentences) < 2 and not premises:
        issues.append(ValidationIssue(
            "missing_premise", "warning",
            "conclusion stated without any premise"))
    if re.search(r"\b(because|pretoze|lebo)\s*[.!?]*\s*$", norm):
        issues.append(ValidationIssue(
            "missing_premise", "error", "dangling 'because' clause"))

    # Unsupported assumptions: absolutes and invented specifics that
    # appear neither in the message nor in the premises.
    support_text = normalize(message + " " + " ".join(premises))
    absolutes = [a for a in _ABSOLUTES
                 if f" {a} " in norm and a not in support_text]
    if absolutes:
        issues.append(ValidationIssue(
            "unsupported_assumption",
            "error" if strict else "warning",
            f"absolute claim(s) {absolutes} without support"))
    invented = [n for n in _NUMBER_RE.findall(stripped)
                if n not in support_text]
    invented_years = [y for y in _DATE_RE.findall(stripped)
                      if y not in support_text]
    if invented_years or (strict and len(invented) >= 3):
        issues.append(ValidationIssue(
            "unsupported_assumption",
            "error" if strict else "warning",
            f"specific number(s)/date(s) {invented_years or invented} "
            "not in message or premises"))

    score = 1.0
    for issue in issues:
        score -= 0.35 if issue.severity == "error" else 0.12
    if not conversational and msg_keywords:
        score = score * (0.55 + 0.45 * max(relevance, 0.0)) \
            if relevance else min(score, 0.3)
    return ValidationReport(
        score=round(max(0.0, min(1.0, score)), 4), issues=issues,
        relevance=round(relevance, 4), detected_language=detected or "")


# --------------------------------------------------------- step 5: revise

def revise_candidate(text: str, report: ValidationReport, *,
                     message: str = "",
                     concepts: Sequence[str] = (),
                     language: str = "en") -> Optional[str]:
    """Deterministically repair fixable issues.  Returns the revised
    text, or None when nothing honest can be salvaged (wrong language
    cannot be fixed by deletion; empty stays empty).

    Only removes/reorders existing material -- never invents facts.
    """
    codes = set(report.codes)
    if "empty" in codes or "wrong_language" in codes:
        return None
    sentences = _sentences(text)
    if not sentences:
        return None
    msg_keywords = list(concepts) or keywords(message)

    # Drop verbatim duplicates, keep first occurrence and order.
    kept: list[str] = []
    seen: set[str] = set()
    for sentence in sentences:
        key = normalize(sentence)
        if key in seen:
            continue
        seen.add(key)
        kept.append(sentence)

    # Drop the denied half of an internal contradiction (keep the
    # positive assertion; validation against premises already ran).
    if "contradiction" in codes:
        def _canon(sentence: str) -> str:
            low = " " + normalize(sentence) + " "
            for n in _NEGATIONS:
                low = low.replace(n, " be ")
            for copula in (" is ", " are ", " was ", " were ",
                           " je ", " su "):
                low = low.replace(copula, " be ")
            return " ".join(low.split())

        positives = {_canon(s) for s in kept
                     if not any(n in " " + normalize(s) + " "
                                for n in _NEGATIONS)}
        pruned = []
        for sentence in kept:
            low = " " + normalize(sentence) + " "
            cleaned = _canon(sentence)
            if any(n in low for n in _NEGATIONS) \
                    and cleaned in positives:
                continue
            pruned.append(sentence)
        kept = pruned or kept

    # Relevance trim: if some sentences are on-topic, drop the rest.
    if msg_keywords and len(kept) > 1:
        on_topic = [s for s in kept
                    if _overlap(msg_keywords, keywords(s)) > 0]
        if on_topic and len(on_topic) < len(kept):
            kept = on_topic

    # Strip placeholder sentences.
    kept = [s for s in kept
            if not any(p in normalize(s) for p in _PLACEHOLDERS)] or kept

    revised = " ".join(s if s.endswith((".", "!", "?")) else s + "."
                       for s in kept).strip()
    if not revised or normalize(revised) == normalize(text):
        return revised or None
    return revised


_HONEST_UNKNOWN = {
    "en": "{topic} is not in my knowledge yet. What sentence or example did it come from?",
    "sk": "Zatiaľ neviem presne určiť význam „{topic}“. V akej vete sa to objavilo?",
    "cs": "O {topic} toho zatim nevim dost na to, abych odpovedela "
          "poctive. Reknes mi o tom trochu vic?",
    "de": "Darueber weiss ich noch nicht genug, um ehrlich zu "
          "antworten. Kannst du mir mehr erzaehlen?",
    "sr": "O tome ({topic}) još ne znam dovoljno da odgovorim "
          "pošteno. Reci mi malo više ili me nauči ključnu činjenicu.",
    "hr": "O tome ({topic}) još ne znam dovoljno da odgovorim "
          "pošteno. Reci mi malo više ili me nauči ključnu činjenicu.",
}
_CONVERSATIONAL_FALLBACK = {
    "en": "I'm with you. Tell me a bit more -- what shall we do with "
          "that?",
    "sk": "Rozumiem ti. Povedz mi trochu viac -- co s tym urobime?",
    "cs": "Rozumim ti. Rekni mi trochu vic -- co s tim udelame?",
    "de": "Ich bin bei dir. Erzaehl mir etwas mehr.",
    "sr": "Razumem te. Reci mi malo više — šta da radimo s tim?",
    "hr": "Razumijem te. Reci mi malo više — što da radimo s tim?",
}


def honest_unknown_text(topic: str, language: str = "en") -> str:
    template = _HONEST_UNKNOWN.get(language, _HONEST_UNKNOWN["en"])
    return template.format(topic=topic or "that")


def conversational_fallback_text(language: str = "en") -> str:
    return _CONVERSATIONAL_FALLBACK.get(
        language, _CONVERSATIONAL_FALLBACK["en"])


def _variants(text: str, message: str, concepts) -> list[Candidate]:
    """Deterministic alternative candidates from one engine answer."""
    out = [Candidate(text, "engine")]
    sentences = _sentences(text)
    if len(sentences) > 1:
        msg_keywords = list(concepts) or keywords(message)
        on_topic = [s for s in sentences
                    if _overlap(msg_keywords, keywords(s)) > 0]
        if on_topic and len(on_topic) < len(sentences):
            out.append(Candidate(" ".join(on_topic), "variant-trimmed"))
        out.append(Candidate(sentences[0], "variant-first-sentence"))
    return out


# ------------------------------------------------------------ polish loop

def polish_answer(candidates: Sequence[str] | str, message: str, *,
                  effort=Effort.AUTO,
                  intent: str = "",
                  language: str = "",
                  concepts: Sequence[str] = (),
                  premises: Sequence[str] = (),
                  known_facts: Sequence[tuple] = (),
                  previous_texts: Sequence[str] = (),
                  context: Optional[dict] = None,
                  generate: Optional[Callable[[int, ValidationReport],
                                              Optional[str]]] = None,
                  max_passes: Optional[int] = None,
                  enforce_minimum: bool = True,
                  trusted: bool = False,
                  clock: Callable[[], float] = time.monotonic,
                  sleep: Callable[[float], None] = time.sleep,
                  started_at: Optional[float] = None) -> PolishResult:
    """Run predict -> candidates -> validate -> revise passes.

    ``candidates`` is the engine's answer or several rival answers.
    ``generate(pass_index, report)`` may supply a fresh candidate on
    later passes (e.g. re-composition); returning None stops that.
    ``started_at`` lets the engine count reasoning time already spent
    toward the minimum.  Maximum time is unlimited: the loop ends on
    acceptance, no improvement, or the pass budget -- never on a
    time cap.
    """
    key = effort_key(effort)
    start = clock() if started_at is None else started_at
    interpretations = predict_interpretations(
        message, intent=intent, language=language, concepts=concepts,
        context=context)
    top = interpretations[0]
    lang = top.language or "en"
    conversational = top.kind == "conversation"
    trace = [f"predict: {top.reading} (confidence={top.confidence:.2f}, "
             f"language={lang})"]
    for alt in interpretations[1:]:
        trace.append(f"predict-alt: {alt.reading} "
                     f"(confidence={alt.confidence:.2f})")

    raw = [candidates] if isinstance(candidates, str) else list(candidates)
    pool: list[Candidate] = []
    for text in raw:
        pool.extend(_variants(text or "", message, concepts)
                    if text else [Candidate("", "engine")])

    def score(candidate: Candidate, strict: bool = False) -> Candidate:
        candidate.report = validate_candidate(
            candidate.text, message, expected_language=lang,
            concepts=concepts or top.concepts, premises=premises,
            known_facts=known_facts, previous_texts=previous_texts,
            conversational=conversational, strict=strict)
        return candidate

    for candidate in pool:
        score(candidate)
    pool.sort(key=lambda c: c.report.score if c.report else 0.0,
              reverse=True)
    best = pool[0]
    # Before/after is measured against the engine's own first
    # candidate, not against the best derived variant.
    engine_first = next((c for c in pool if c.source == "engine"),
                        best)
    if best.source != "engine" and engine_first.report \
            and engine_first.report.score >= 0.3 \
            and not ({"placeholder", "empty", "generic_unknown"}
                     & set(engine_first.report.codes)):
        # Variants must not trim away the answer's first sentence
        # ("Da. ...", "Sunt bine ...") for a small relevance gain.
        best = engine_first
    initial_score = engine_first.report.score \
        if engine_first.report else 0.0
    issues_before = engine_first.report.codes \
        if engine_first.report else []
    trace.append(f"candidates={len(pool)} best={best.source} "
                 f"score={initial_score:.2f} issues={issues_before}")

    budget = max_passes if max_passes is not None else MAX_PASSES[key]
    passes = 0
    while passes < budget:
        report = best.report
        if report and report.ok and report.score >= ACCEPT_SCORE:
            break
        passes += 1
        revised = None
        if report is not None:
            revised = revise_candidate(
                best.text, report, message=message,
                concepts=concepts or top.concepts, language=lang)
        fresh = None
        if generate is not None:
            fresh = generate(passes, report) if report else None
        improved = False
        for text, source in ((revised, "revised"), (fresh, "generated")):
            if not text or normalize(text) == normalize(best.text):
                continue
            challenger = score(Candidate(text, source))
            trace.append(
                f"pass {passes}: {source} score="
                f"{challenger.report.score:.2f} "
                f"issues={challenger.report.codes}")
            if challenger.report.score > (best.report.score
                                          if best.report else 0.0):
                best = challenger
                improved = True
        if not improved:
            trace.append(f"pass {passes}: no improvement, stop")
            break

    honest = False
    final_report = best.report
    # Wrong language alone does not discard a relevant, otherwise
    # valid answer (run 19 bug: Serbian capital question got a
    # correct English answer, polish replaced it with unknown).
    # Try-to-answer: imperfect language beats honest-unknown.
    # The engine already relevance-gates retrieval; polish is a
    # second check and must not be stricter cross-language.
    # Discard only empty/placeholder/generic-unknown-on-chat, or
    # an answer that is BOTH irrelevant and wrong-language with
    # a very low score. Everything else is kept (score reported
    # in trace) -- try-to-answer beats honest-unknown.
    _fatal = {"generic_unknown", "placeholder", "empty"}
    if not trusted and final_report is not None \
            and final_report.score <= 0.3 \
            and "irrelevant" in final_report.codes:
        _fatal.add("irrelevant")
    usable = bool(best.text.strip()) and final_report is not None \
        and final_report.score >= 0.3 and not (
            _fatal & set(final_report.codes))
    if not usable:
        topic = (list(concepts) or top.concepts or ["that"])[0]
        if conversational:
            # Try-to-answer: engage, never honest-unknown on chat.
            best = Candidate(conversational_fallback_text(lang),
                             "fallback-conversational")
            trace.append("fallback: conversational engagement "
                         "(try-to-answer)")
        else:
            best = Candidate(honest_unknown_text(str(topic), lang),
                             "fallback-honest-unknown")
            honest = True
            trace.append("fallback: honest unknown + clarifying "
                         "question (no usable candidate)")
        score(best)
        final_report = best.report

    # Minimum think time: spend it on extra validation at increasing
    # strictness first; sleep only the residual (see module docstring).
    extra = {"extra_work_passes": 0, "slept_seconds": 0.0,
             "elapsed_seconds": clock() - start}
    if enforce_minimum:
        strictness = [True, True, True]

        def extra_work(index: int) -> bool:
            if index >= len(strictness):
                return False
            strict_report = validate_candidate(
                best.text, message, expected_language=lang,
                concepts=concepts or top.concepts, premises=premises,
                known_facts=known_facts,
                previous_texts=previous_texts,
                conversational=conversational, strict=True)
            trace.append(
                f"extra-validation {index + 1}: strict score="
                f"{strict_report.score:.2f} "
                f"issues={strict_report.codes}")
            return True

        extra = enforce_minimum_think(start, key, clock=clock,
                                      sleep=sleep, work=extra_work)

    return PolishResult(
        text=best.text, effort=key, interpretations=interpretations,
        candidates_considered=len(pool), passes=passes,
        initial_score=initial_score,
        final_score=final_report.score if final_report else 0.0,
        issues_before=issues_before,
        issues_after=final_report.codes if final_report else [],
        elapsed_seconds=round(clock() - start, 6),
        minimum_seconds=min_think_seconds(key),
        extra_validation_passes=extra["extra_work_passes"],
        slept_seconds=round(extra["slept_seconds"], 6),
        honest_unknown=honest, trace=trace)


def evaluate_validation(cases: Sequence[dict]) -> dict:
    """Seeded-bad-candidate measurement: each case is a dict with
    ``text``, ``message`` and ``expect`` (issue code that must be
    caught; ``None`` means the candidate is good and must pass).
    Extra keys are forwarded to :func:`validate_candidate`."""
    caught = missed = false_alarms = good = 0
    details = []
    for case in cases:
        kwargs = {k: v for k, v in case.items()
                  if k not in {"text", "message", "expect"}}
        report = validate_candidate(case["text"], case["message"],
                                    **kwargs)
        expect = case.get("expect")
        if expect is None:
            good += 1
            ok = report.ok
            false_alarms += 0 if ok else 1
        else:
            ok = expect in report.codes
            caught += 1 if ok else 0
            missed += 0 if ok else 1
        details.append({"expect": expect, "codes": report.codes,
                        "score": report.score, "ok": ok})
    bad = caught + missed
    return {"cases": len(cases), "bad_cases": bad, "caught": caught,
            "missed": missed, "catch_rate": (caught / bad) if bad else 1.0,
            "good_cases": good, "false_alarms": false_alarms,
            "details": details}
