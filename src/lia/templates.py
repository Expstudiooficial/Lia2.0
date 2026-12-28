"""Template Intelligence: storage, indexing, ranking, composition.

MCC cell: CELL-008 (Templates)
Templates live in SQLite with keyword/domain/intent indexes, so retrieval
never needs the whole library in RAM — the design target is a library that
can grow toward millions of templates while queries touch only candidates.
Ranking is explicit BM25-style scoring plus intent/domain boosts.
"""
from __future__ import annotations

import collections
import functools
import hashlib
import json
import os
import math
import re
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from .language import apply_synonyms, keywords, normalize, words

REQUIRED_FIELDS = ("id", "domain", "intent", "purpose", "text")

# -- pack-0012 filler frames (run-13 checker fix) ------------------------------
# Pack 0012 wrapped every computed core in a localised lead-in sentence
# ("Adam works through exercise 100 in Bratislava and checks every step.")
# plus a fixed closer, in 13 languages (tools/factory_data12.py LEADS /
# CLOSES). The frames carry no answer content and leak into replies, so
# they are stripped at answer-composition time (render / extract_components)
# instead of rewriting ~283k pack files. Patterns are shape-based: the
# name/place/task slots are generalised, so any name/place/number matches,
# while a genuine sentence that merely resembles a frame in other words
# does not. Stored text and content hashes are untouched (dedup/audit
# counts stay valid); only what the user reads is cleaned.
_FRAME_LEAD_SHAPES = (
    # en
    "{name} works through exercise {task} in {place} and checks every step.",
    "In {place}, {name} solves task {task} on paper before trusting the result.",
    "{name} notes this worked example {task} during a study session in {place}.",
    "For homework {task}, {name} in {place} writes the calculation out in full.",
    # sk
    "{name} rieši úlohu {task} v meste {place} a kontroluje každý krok.",
    "V meste {place} si {name} úlohu {task} najprv spočíta na papier.",
    "{name} si tento vyriešený príklad {task} zapisuje pri učení v meste {place}.",
    "Na domácu úlohu {task} píše {name} v meste {place} celý postup.",
    # cs
    "{name} řeší úlohu {task} ve městě {place} a kontroluje každý krok.",
    "Ve městě {place} si {name} úlohu {task} nejprve spočítá na papír.",
    "{name} si tento vyřešený příklad {task} zapisuje při učení ve městě {place}.",
    "Na domácí úkol {task} píše {name} ve městě {place} celý postup.",
    # de
    "{name} löst Aufgabe {task} in {place} und prüft jeden Schritt.",
    "In {place} rechnet {name} Aufgabe {task} zuerst auf Papier.",
    "{name} notiert dieses Beispiel {task} beim Lernen in {place}.",
    "Für die Hausaufgabe {task} schreibt {name} in {place} den ganzen Weg auf.",
    # es
    "{name} resuelve el ejercicio {task} en {place} y comprueba cada paso.",
    "En {place}, {name} calcula primero el ejercicio {task} en papel.",
    "{name} anota este ejemplo resuelto {task} mientras estudia en {place}.",
    "Para la tarea {task}, {name} escribe todo el procedimiento en {place}.",
    # fr
    "{name} résout l'exercice {task} à {place} et vérifie chaque étape.",
    "À {place}, {name} calcule d'abord l'exercice {task} sur papier.",
    "{name} note cet exemple résolu {task} pendant une séance d'étude à {place}.",
    "Pour le devoir {task}, {name} écrit tout le calcul à {place}.",
    # it
    "{name} risolve l'esercizio {task} a {place} e controlla ogni passaggio.",
    "A {place}, {name} calcola prima l'esercizio {task} su carta.",
    "{name} annota questo esempio svolto {task} mentre studia a {place}.",
    "Per il compito {task}, {name} scrive tutto il procedimento a {place}.",
    # pl
    "{name} rozwiązuje zadanie {task} w mieście {place} i sprawdza każdy krok.",
    "W mieście {place} {name} najpierw liczy zadanie {task} na papierze.",
    "{name} zapisuje ten rozwiązany przykład {task} podczas nauki w mieście {place}.",
    "Na zadanie domowe {task} {name} pisze cały tok obliczeń w mieście {place}.",
    # pt
    "{name} resolve o exercício {task} em {place} e verifica cada passo.",
    "Em {place}, {name} calcula primeiro o exercício {task} no papel.",
    "{name} anota este exemplo resolvido {task} enquanto estuda em {place}.",
    "Para o trabalho de casa {task}, {name} escreve todo o cálculo em {place}.",
    # nl
    "{name} lost oefening {task} op in {place} en controleert elke stap.",
    "In {place} rekent {name} oefening {task} eerst op papier uit.",
    "{name} noteert dit uitgewerkte voorbeeld {task} tijdens het studeren in {place}.",
    "Voor huiswerk {task} schrijft {name} in {place} de hele berekening op.",
    # ru
    "{name} решает задачу {task} в городе {place} и проверяет каждый шаг.",
    "В городе {place} {name} сначала считает задачу {task} на бумаге.",
    "{name} записывает этот разобранный пример {task} во время учёбы в городе {place}.",
    "Для домашнего задания {task} {name} пишет весь ход решения в городе {place}.",
    # uk
    "{name} розв'язує задачу {task} у місті {place} і перевіряє кожен крок.",
    "У місті {place} {name} спочатку рахує задачу {task} на папері.",
    "{name} записує цей розібраний приклад {task} під час навчання у місті {place}.",
    "Для домашнього завдання {task} {name} пише весь хід розв'язання у місті {place}.",
    # hu (note: "{task}." carries its own full stop inside the lead)
    "{name} a {task}. feladatot oldja meg {place} városában, és minden lépést ellenőriz.",
    "{place} városában {name} először papíron számolja ki a {task}. feladatot.",
    "{name} ezt a kidolgozott {task}. példát jegyzi fel tanulás közben {place} városában.",
    "A {task}. házi feladathoz {name} az egész számítást leírja {place} városában.",
)

_FRAME_CLOSES = (
    "Checking the intermediate values against the final result catches arithmetic slips early.",
    "Kontrola medzivýsledkov voči konečnému výsledku odhalí chyby v počítaní skoro.",
    "Kontrola mezivýsledků vůči konečnému výsledku odhalí chyby v počítání brzy.",
    "Der Vergleich der Zwischenschritte mit dem Endergebnis findet Rechenfehler früh.",
    "Comparar los valores intermedios con el resultado final detecta errores de cálculo pronto.",
    "Comparer les valeurs intermédiaires au résultat final repère tôt les erreurs de calcul.",
    "Confrontare i valori intermedi con il risultato finale scopre presto gli errori di calcolo.",
    "Porównanie wyników pośrednich z wynikiem końcowym wcześnie wykrywa błędy rachunkowe.",
    "Comparar os valores intermédios com o resultado final deteta erros de cálculo cedo.",
    "De tussenwaarden vergelijken met het eindresultaat vindt rekenfouten vroeg.",
    "Сравнение промежуточных значений с конечным результатом рано находит ошибки в счёте.",
    "Порівняння проміжних значень із кінцевим результатом рано знаходить помилки в обчисленнях.",
    "A köztes értékek összevetése a végeredménnyel korán kiszűri a számolási hibákat.",
)


def _frame_lead_regex() -> "re.Pattern[str]":
    name = r"[A-ZÀ-ÖØ-ÞĀ-ŽА-ЯЁЄІЇҐ][\w'’-]*"
    parts = []
    for shape in _FRAME_LEAD_SHAPES:
        pattern = re.escape(shape)
        pattern = pattern.replace(r"\{name\}", name)
        pattern = pattern.replace(r"\{place\}", name)
        pattern = pattern.replace(r"\{task\}", r"\d+")
        parts.append(pattern)
    return re.compile(r"^(?:" + "|".join(parts) + r")\s+")


_FRAME_LEAD_RE = _frame_lead_regex()


def repair_arithmetic(text: str) -> str:
    """Repair sign formatting from computed cores: "+ -1" -> "− 1".

    Only unambiguous cases: a binary + or - directly followed by a
    signed number/parenthesis. "× -3" and "= -3" are already correct
    and are left alone.
    """
    text = re.sub(r"\+\s+-\s*(?=\d|\()", "− ", text)
    text = re.sub(r"(?<=[\d\)])\s+-\s+-\s*(?=\d|\()", " + ", text)
    text = re.sub(r"\+\s+\+\s*(?=\d)", "+ ", text)
    return text


def clean_template_text(text: str) -> str:
    """Strip pack-0012 filler frame sentences and repair arithmetic.

    Safe on non-pack text: without a known frame shape or a "+ -"
    sign pair the text is returned unchanged. Never strips so much
    that nothing meaningful remains.
    """
    cleaned = text.strip()
    # Every lead contains a task number early on; skip the 52-shape
    # regex for ordinary templates (the common case at query time).
    if any(ch.isdigit() for ch in cleaned[:140]):
        stripped = _FRAME_LEAD_RE.sub("", cleaned, count=1)
        if len(words(stripped)) >= 3:
            cleaned = stripped
    for close in _FRAME_CLOSES:
        if cleaned.endswith(close):
            stripped = cleaned[: -len(close)].rstrip()
            if len(words(stripped)) >= 3:
                cleaned = stripped
            break
    return repair_arithmetic(cleaned)


def low_memory_enabled(flag: bool | None = None) -> bool:
    """Resolve low-memory mode: explicit flag wins, else LIA_LOW_MEMORY."""
    if flag is not None:
        return bool(flag)
    return os.environ.get("LIA_LOW_MEMORY", "").strip().lower() in {
        "1", "true", "yes", "on"}



def _locked(method):
    """Serialize SQLite access across threads (GUI background engine
    thread vs UI thread reading template stats in Settings)."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


@dataclass
class Template:
    id: str
    domain: str
    intent: str
    purpose: str
    text: str
    keywords: list[str] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    optional_inputs: list[str] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    output_structure: str = "sentence"
    compatibility: list[str] = field(default_factory=list)
    context_requirements: list[str] = field(default_factory=list)
    quality: float = 0.8
    version: int = 1
    language: str = "en"
    source: str = "seed"

    def __post_init__(self) -> None:
        # Only seed templates (no explicit language field, source
        # "seed") infer language from domain. Pack templates carry an
        # explicit language that must be respected even when the
        # domain is a language domain (e.g. an English explanation of
        # a Czech/German word) — otherwise store language counts
        # disagree with the manifest/audit counts.
        if self.source == "seed" and self.language == "en":
            self.language = {"slovak": "sk", "czech": "cs",
                             "german": "de", "spanish": "es"}.get(
                                 self.domain, "en")
        if not self.keywords:
            self.keywords = keywords(self.text + " " + self.purpose)
        if not self.variables:
            self.variables = re.findall(r"\{(\w+)\}", self.text)
        if not self.required_inputs:
            self.required_inputs = list(self.variables)

    def validate(self) -> list[str]:
        problems = []
        for name in REQUIRED_FIELDS:
            if not str(getattr(self, name)).strip():
                problems.append(f"missing {name}")
        if not 0.0 <= self.quality <= 1.0:
            problems.append("quality must be between 0 and 1")
        if len(words(self.text)) < 2:
            problems.append("text too short to be a useful template")
        return problems

    def render(self, values: dict | None = None) -> str:
        values = values or {}
        def replace(match: re.Match) -> str:
            key = match.group(1)
            return str(values.get(key, key.replace("_", " ")))
        return re.sub(r"\{(\w+)\}", replace,
                      clean_template_text(self.text))

    def content_hash(self) -> str:
        return hashlib.sha1(normalize(self.text).encode()).hexdigest()


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class ScoredTemplate:
    template: Template
    score: float
    matched_keywords: list[str] = field(default_factory=list)


class TemplateStore:
    """SQLite-backed template library with multi-index retrieval."""

    def __init__(self, path: str | Path = ":memory:",
                 low_memory: bool | None = None) -> None:
        """Open the store. ``low_memory`` (or env LIA_LOW_MEMORY=1)
        trades speed for RAM: 2 MiB page cache instead of 64 MiB,
        no mmap, temp b-trees on disk, small parse/term/df caches and
        bounded retrieval candidate sets. Answers are unchanged in
        kind -- retrieval still reads the same SQLite indexes from
        disk, it just re-reads pages and scores fewer candidates."""
        self.low_memory = low_memory_enabled(low_memory)
        # Bounded in-RAM caches / candidate sets (low-memory values
        # first). Stage-2 is additionally floored by the caller's
        # requested limit in search(), so a limit=40 caller still
        # gets up to 24 scored candidates in low-memory mode.
        self._cache_limit = 512 if self.low_memory else 8000
        self._df_cache_limit = 2048 if self.low_memory else 32768
        self._stage1_limit = 120 if self.low_memory else 400
        self._stage2_limit = 16 if self.low_memory else 40
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        # File-backed stores (the template snapshot cache at 486k+
        # templates) must not pull the whole library into RAM: bounded
        # page cache, WAL for concurrent readers (GUI + engine).
        try:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA cache_size=%d" % (
                -2048 if self.low_memory else -65536))
            self._db.execute("PRAGMA mmap_size=0")
            self._db.execute("PRAGMA temp_store=%s" % (
                "FILE" if self.low_memory else "MEMORY"))
            self._db.execute("PRAGMA synchronous=NORMAL")
        except Exception:
            pass
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS templates(
                id TEXT PRIMARY KEY, domain TEXT NOT NULL, intent TEXT NOT NULL,
                purpose TEXT NOT NULL, text TEXT NOT NULL, data TEXT NOT NULL,
                content_hash TEXT NOT NULL UNIQUE, quality REAL NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                source TEXT NOT NULL DEFAULT 'seed');
            CREATE INDEX IF NOT EXISTS idx_templates_domain ON templates(domain);
            CREATE INDEX IF NOT EXISTS idx_templates_intent ON templates(intent);
            CREATE INDEX IF NOT EXISTS idx_templates_language ON templates(language);
            CREATE INDEX IF NOT EXISTS idx_templates_lang_intent
                ON templates(language, intent);
            CREATE INDEX IF NOT EXISTS idx_templates_intent_quality
                ON templates(intent, quality DESC);
            CREATE INDEX IF NOT EXISTS idx_templates_lang_intent_quality
                ON templates(language, intent, quality DESC);
            CREATE TABLE IF NOT EXISTS template_keywords(
                keyword TEXT NOT NULL, template_id TEXT NOT NULL,
                PRIMARY KEY(keyword, template_id));
            CREATE INDEX IF NOT EXISTS idx_kw ON template_keywords(keyword);
            """
        )
        cols = {r[1] for r in self._db.execute("PRAGMA table_info(templates)")}
        for col, ddl in (("language", "TEXT NOT NULL DEFAULT 'en'"),
                         ("source", "TEXT NOT NULL DEFAULT 'seed'")):
            if col not in cols:
                self._db.execute(f"ALTER TABLE templates ADD COLUMN {col} {ddl}")
        self._db.execute("CREATE INDEX IF NOT EXISTS idx_templates_language "
                         "ON templates(language)")
        self._db.execute("CREATE INDEX IF NOT EXISTS idx_templates_lang_intent "
                         "ON templates(language, intent)")
        self._db.commit()
        self.reference = None
        self._count_cache: int | None = None
        self._df_cache: dict[str, int] = {}
        # Bounded parse/term caches: search re-scores the same top
        # candidates repeatedly, and JSON parsing + word counting of
        # 40 templates dominated query latency at 116k templates.
        self._template_cache: dict[str, Template] = {}
        self._term_cache: dict[str, tuple[collections.Counter, collections.Counter]] = {}

    @_locked
    def fast_bulk_mode(self) -> None:
        """Relax durability for a throwaway cache-build store.

        The file being built is a rebuildable cache: if the process
        dies mid-build the count check discards it. synchronous=OFF +
        in-memory journal + a larger page cache make the cold build
        several times faster without risking user data.
        """
        try:
            self._db.execute("PRAGMA synchronous=OFF")
            self._db.execute("PRAGMA journal_mode=MEMORY")
            # Low-memory builds keep an 8 MiB cache (slower, leaner);
            # the normal 256 MiB cache alone can OOM a 512 MiB host.
            self._db.execute("PRAGMA cache_size=%d" % (
                -8192 if self.low_memory else -262144))
            if self.low_memory:
                self._db.execute("PRAGMA temp_store=FILE")
            for idx in ("idx_templates_domain", "idx_templates_intent",
                        "idx_templates_language",
                        "idx_templates_lang_intent",
                        "idx_templates_intent_quality",
                        "idx_templates_lang_intent_quality", "idx_kw"):
                self._db.execute(f"DROP INDEX IF EXISTS {idx}")
            self._db.commit()
        except Exception:
            pass

    @_locked
    def finish_bulk_mode(self) -> None:
        """Recreate indexes dropped by fast_bulk_mode()."""
        self._db.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_templates_domain
                ON templates(domain);
            CREATE INDEX IF NOT EXISTS idx_templates_intent
                ON templates(intent);
            CREATE INDEX IF NOT EXISTS idx_templates_language
                ON templates(language);
            CREATE INDEX IF NOT EXISTS idx_templates_lang_intent
                ON templates(language, intent);
            CREATE INDEX IF NOT EXISTS idx_templates_intent_quality
                ON templates(intent, quality DESC);
            CREATE INDEX IF NOT EXISTS idx_templates_lang_intent_quality
                ON templates(language, intent, quality DESC);
            CREATE INDEX IF NOT EXISTS idx_kw
                ON template_keywords(keyword);
            """)
        self._db.commit()

    @_locked
    def close(self) -> None:
        self._db.close()

    @_locked
    def pragma_state(self) -> dict:
        """Effective SQLite memory settings (for tests/diagnostics)."""
        state = {"low_memory": self.low_memory}
        for name in ("cache_size", "mmap_size", "temp_store",
                     "journal_mode"):
            row = self._db.execute(f"PRAGMA {name}").fetchone()
            state[name] = row[0] if row else None
        return state

    @_locked
    def shrink_memory(self) -> None:
        """Release page/parse caches back to the OS (low-RAM hosts)."""
        self._template_cache.clear()
        self._term_cache.clear()
        self._df_cache.clear()
        try:
            self._db.execute("PRAGMA shrink_memory")
        except Exception:
            pass

    @_locked
    def __len__(self) -> int:
        return self.indexed_count() + (self.reference.total if self.reference else 0)

    @_locked
    def indexed_count(self) -> int:
        """Count of templates indexed in SQLite, independent of reference books."""
        if self._count_cache is None:
            self._count_cache = int(self._db.execute(
                "SELECT COUNT(*) c FROM templates").fetchone()["c"])
        return self._count_cache

    # -- writing with deduplication -------------------------------------------
    @_locked
    def add(self, template: Template, *, near_duplicate_threshold: float = 0.92) -> str:
        """Add a template. Returns 'added', 'duplicate' or 'near_duplicate'."""
        problems = template.validate()
        if problems:
            raise ValueError(f"invalid template {template.id}: {problems}")
        exists = self._db.execute(
            "SELECT id FROM templates WHERE content_hash=? OR id=?",
            (template.content_hash(), template.id)).fetchone()
        if exists:
            return "duplicate"
        # Near-duplicate check only against keyword-sharing candidates.
        candidate_ids = self._candidate_ids(template.keywords, limit=200)
        new_words = set(words(template.text))
        for candidate in self._load(candidate_ids):
            candidate_words = set(words(candidate.text))
            # Overlap coefficient catches "same text plus one word" copies
            # that plain Jaccard would miss.
            overlap = len(new_words & candidate_words) / max(
                min(len(new_words), len(candidate_words)), 1)
            similarity = max(jaccard(new_words, candidate_words), overlap)
            if similarity >= near_duplicate_threshold:
                return "near_duplicate"
        self._insert(template)
        return "added"

    @_locked
    def _insert(self, template: Template) -> None:
        self._db.execute(
            "INSERT INTO templates VALUES (?,?,?,?,?,?,?,?,?,?)",
            (template.id, template.domain, template.intent, template.purpose,
             template.text, json.dumps(asdict(template), ensure_ascii=False),
             template.content_hash(), template.quality,
             template.language, template.source))
        self._db.executemany(
            "INSERT OR IGNORE INTO template_keywords VALUES (?,?)",
            [(kw.lower(), template.id) for kw in set(template.keywords)])
        self._db.commit()
        self._count_cache = None
        self._template_cache.pop(template.id, None)
        self._term_cache.pop(template.id, None)
        self._df_cache.clear()

    @_locked
    def load_json_file(self, path: str | Path) -> dict:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        items = data["templates"] if isinstance(data, dict) else data
        # Multiple fresh app windows may share a seed database. Acquire the
        # writer slot before reading dedup indexes, not halfway through insert.
        with self._db:
            if not self._db.in_transaction:
                self._db.execute("BEGIN IMMEDIATE")
            return self.bulk_add(Template(**item) for item in items)

    @_locked
    def load_many(self, templates: Iterable[Template]) -> dict:
        counts = {"added": 0, "duplicate": 0, "near_duplicate": 0}
        for template in templates:
            counts[self.add(template)] += 1
        return counts

    @_locked
    def bulk_add(self, templates: Iterable[Template], *,
                 near_duplicate_threshold: float = 0.92,
                 trusted: bool = False) -> dict:
        """Insert many templates in ONE transaction with incremental dedup.

        Exact dedup via content hash / id sets loaded once; near-duplicate
        detection via a word-shingle inverted index built incrementally
        (existing rows contribute their stored keyword sets), so cost stays
        near-linear instead of the per-template candidate scan in add().
        Similarity is the same overlap-coefficient measure as add().
        ``trusted=True`` is only for manifest packs that already passed
        dedup against the seed at generation time (factory audit); exact
        dedup still applies, near-duplicate re-checking is skipped so the
        loaded count always equals the audited manifest count.
        """
        counts = {"added": 0, "duplicate": 0, "near_duplicate": 0,
                  "invalid": 0}
        # Low-memory mode never materialises the id/hash sets of the
        # whole library (486k+ strings) or the shingle index: exact
        # dedup goes through the PK/UNIQUE indexes per row and
        # near-duplicate checks use the bounded keyword candidates,
        # exactly like add(). Slower per row, O(1) extra RAM.
        # Re-reading every previous ID and hash once per pack is quadratic.
        # Manifest imports can use the existing bounded SQLite path at any RAM setting.
        bounded = self.low_memory or trusted
        seen_hashes: set = set()
        seen_ids: set = set()
        if not bounded:
            seen_hashes = {r[0] for r in self._db.execute(
                "SELECT content_hash FROM templates")}
            seen_ids = {r[0] for r in self._db.execute(
                "SELECT id FROM templates")}
        # Memory-efficient near-duplicate index (mega-run scale): words
        # are interned to small ints and each template's word set is a
        # frozenset of ints; the inverted index maps word id -> list of
        # template indices. The previous dict[str, list[frozenset[str]]]
        # duplicated every word string reference per template and made
        # dedup against 500k+ templates need gigabytes of RAM.
        word_ids: dict[str, int] = {}
        word_sets: list[frozenset] = []
        shingle_index: dict[int, list[int]] = {}

        def intern(word_set_words) -> frozenset:
            out = set()
            for w in word_set_words:
                wid = word_ids.get(w)
                if wid is None:
                    wid = len(word_ids)
                    word_ids[w] = wid
                out.add(wid)
            return frozenset(out)

        def index_set(word_set: frozenset) -> None:
            idx = len(word_sets)
            word_sets.append(word_set)
            for wid in word_set:
                shingle_index.setdefault(wid, []).append(idx)

        if not trusted and not bounded:
            for (text,) in self._db.execute("SELECT text FROM templates"):
                index_set(intern(words(text)))
        rows, kw_rows = [], []
        # Low-memory exact/near dedup against the not-yet-flushed
        # chunk (bounded by the 2000-row flush threshold).
        pending_ids: set = set()
        pending_hashes: set = set()
        pending_word_sets: list = []

        def flush() -> None:
            if rows:
                self._db.executemany(
                    "INSERT INTO templates VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
                kw_rows.sort()
                self._db.executemany(
                    "INSERT OR IGNORE INTO template_keywords VALUES (?,?)",
                    kw_rows)
                rows.clear(); kw_rows.clear()
                pending_ids.clear(); pending_hashes.clear()
                pending_word_sets.clear()

        # Chunked inserts inside ONE transaction: a 400k-template batch
        # must not materialise every row/keyword tuple in RAM at once.
        with self._db:
            for template in templates:
                if template.validate():
                    counts["invalid"] += 1
                    continue
                h = template.content_hash()
                if bounded:
                    if template.id in pending_ids or h in pending_hashes:
                        counts["duplicate"] += 1
                        continue
                    exists = self._db.execute(
                        "SELECT 1 FROM templates WHERE id=? "
                        "OR content_hash=? LIMIT 1",
                        (template.id, h)).fetchone()
                    if exists:
                        counts["duplicate"] += 1
                        continue
                    if not trusted:
                        new_words = set(words(template.text))
                        near_low = False
                        cand_word_sets = [set(words(cand.text))
                                          for cand in self._load(
                                              self._candidate_ids(
                                                  template.keywords,
                                                  limit=200))]
                        cand_word_sets += pending_word_sets
                        for cand_words in cand_word_sets:
                            overlap = len(new_words & cand_words) / max(
                                min(len(new_words), len(cand_words)), 1)
                            if overlap >= near_duplicate_threshold:
                                near_low = True
                                break
                        if near_low:
                            counts["near_duplicate"] += 1
                            continue
                    word_set = frozenset()
                elif h in seen_hashes or template.id in seen_ids:
                    counts["duplicate"] += 1
                    continue
                else:
                    word_set = frozenset() if trusted else intern(
                        words(template.text))
                candidates: set[int] = set()
                for wid in sorted(
                        word_set,
                        key=lambda x: len(shingle_index.get(x, [])))[:4]:
                    candidates.update(shingle_index.get(wid, []))
                near = False
                for other_idx in candidates:
                    other = word_sets[other_idx]
                    overlap = len(word_set & other) / max(
                        min(len(word_set), len(other)), 1)
                    if overlap >= near_duplicate_threshold:
                        near = True
                        break
                if near:
                    counts["near_duplicate"] += 1
                    continue
                if bounded:
                    pending_ids.add(template.id)
                    pending_hashes.add(h)
                    if not trusted:
                        pending_word_sets.append(set(words(template.text)))
                else:
                    seen_hashes.add(h); seen_ids.add(template.id)
                    if not trusted:
                        index_set(word_set)
                rows.append((template.id, template.domain, template.intent,
                             template.purpose, template.text,
                             json.dumps(vars(template),
                                        ensure_ascii=False),
                             h, template.quality, template.language,
                             template.source))
                kw_rows.extend((kw.lower(), template.id)
                               for kw in set(template.keywords))
                counts["added"] += 1
                if len(rows) >= (2000 if bounded else 20000):
                    flush()
            flush()
        self._count_cache = None
        self._df_cache.clear()
        return counts

    @_locked
    def load_jsonl_file(self, path: str | Path) -> dict:
        def stream():
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        yield Template(**json.loads(line))
        return self.bulk_add(stream(), trusted=True)

    @_locked
    def load_pack_dir(self, pack_dir: str | Path) -> dict:
        """Load every *.jsonl pack listed in manifest.json (or all files)."""
        pack_dir = Path(pack_dir)
        totals = {"added": 0, "duplicate": 0, "near_duplicate": 0, "invalid": 0}
        if not pack_dir.is_dir():
            return totals
        manifest_path = pack_dir / "manifest.json"
        files = sorted(pack_dir.glob("*.jsonl"))
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            files = [pack_dir / entry["file"] for entry in manifest["packs"]]
        for path in files:
            result = self.load_jsonl_file(path)
            for key in totals:
                totals[key] += result.get(key, 0)
        return totals

    # -- retrieval ---------------------------------------------------------------
    @_locked
    def _candidate_ids(self, terms: list[str], limit: int = 500) -> list[str]:
        if not terms:
            return []
        placeholders = ",".join("?" for _ in terms)
        rows = self._db.execute(
            f"""SELECT template_id, COUNT(*) hits FROM template_keywords
                WHERE keyword IN ({placeholders})
                GROUP BY template_id ORDER BY hits DESC LIMIT ?""",
            [t.lower() for t in terms] + [limit]).fetchall()
        return [r["template_id"] for r in rows]

    @_locked
    def _load(self, ids: list[str]) -> list[Template]:
        if not ids:
            return []
        missing = [i for i in ids if i not in self._template_cache]
        if missing:
            if len(self._template_cache) > self._cache_limit:
                self._template_cache.clear()
                self._term_cache.clear()
            placeholders = ",".join("?" for _ in missing)
            for row in self._db.execute(
                    f"SELECT data FROM templates WHERE id IN ({placeholders})",
                    missing):
                template = Template(**json.loads(row["data"]))
                self._template_cache[template.id] = template
        return [self._template_cache[i] for i in ids
                if i in self._template_cache]

    @_locked
    def get(self, template_id: str) -> Optional[Template]:
        if self.reference and template_id.startswith("ref:"):
            record = self.reference.get(template_id)
            return record.template() if record else None
        loaded = self._load([template_id])
        return loaded[0] if loaded else None

    @_locked
    def by_intent(self, intent: str, limit: int = 50) -> list[Template]:
        rows = self._db.execute(
            "SELECT id FROM templates WHERE intent=? ORDER BY quality DESC LIMIT ?",
            (intent, limit)).fetchall()
        results = self._load([r["id"] for r in rows])
        if self.reference and len(results) < limit and intent in self.reference.intents:
            results.extend(r.template() for r in self.reference.by_intent(intent, limit - len(results)))
        return results

    @_locked
    def by_purpose(self, term: str, *, intent: Optional[str] = None,
                   language: Optional[str] = None,
                   limit: int = 10) -> list[Template]:
        """Templates whose PURPOSE names the term (aboutness index).

        Keyword search ranks templates that merely mention a concept
        many times (an oak template mentioning photosynthesis) above
        the template that explains it; purpose is the aboutness
        signal, so explain/what-is retrieval merges these first.
        """
        exact = []
        if self.reference and language in (None, "en"):
            exact = self.reference.search(term, intent, None, limit)
            if len(exact) >= limit or (exact and intent and intent in self.reference.intents):
                return exact
        sql = "SELECT id FROM templates WHERE purpose LIKE ?"
        params: list = [f"%{term}%"]
        if intent:
            sql += " AND intent=?"
            params.append(intent)
        if language:
            sql += " AND language=?"
            params.append(language)
        sql += " ORDER BY quality DESC LIMIT ?"
        params.append(limit)
        rows = self._db.execute(sql, params).fetchall()
        return (exact + self._load([r["id"] for r in rows]))[:limit]

    @_locked
    def search(self, query: str, *, intent: Optional[str] = None,
               domain: Optional[str] = None, limit: int = 5,
               language: Optional[str] = None,
               exclude_ids: Iterable[str] = ()) -> list[ScoredTemplate]:
        """BM25-style ranking over keyword-index candidates.

        Score = sum of IDF-weighted term matches (saturated) + intent boost
        + domain boost + quality prior, penalized for recently used ids
        (anti-repetition).
        """
        # Expand the query with canonical synonyms (hauptstadt ->
        # capital, erklare -> vysvetli) so a question in one language
        # can match templates indexed under the canonical term, while
        # keeping the original terms for same-language matches.
        terms = keywords(query)
        for term in keywords(apply_synonyms(normalize(query))):
            if term not in terms:
                terms.append(term)
        total = max(self.indexed_count(), 1)
        excluded = set(exclude_ids)
        exact = []
        if self.reference and language in (None, "en"):
            # Never score a spoken fragment as an instruction to define it.
            exact = [ScoredTemplate(t, 12.0, [t.purpose]) for t in
                     self.reference.search(query, intent, domain, limit + len(excluded))
                     if t.id not in excluded][:limit]
            if len(exact) >= limit or (exact and intent and intent in self.reference.intents):
                return exact
        # Document frequency per query term, from the keyword index
        # (cached). Terms in >15% of the library (digits, "by", "from"
        # polluting keyword lists) have near-zero IDF: excluding them
        # from stage-1 candidate generation avoids GROUP BY scans over
        # tens of thousands of rows without changing ranking materially;
        # they still contribute their tiny IDF in stage-2 scoring.
        df: dict[str, int] = {}
        for term in terms:
            key = term.lower()
            if key not in self._df_cache:
                if len(self._df_cache) > self._df_cache_limit:
                    self._df_cache.clear()
                row = self._db.execute(
                    "SELECT COUNT(*) c FROM template_keywords WHERE keyword=?",
                    (key,)).fetchone()
                self._df_cache[key] = int(row["c"])
            df[term] = self._df_cache[key]
        # Stage-1 uses only discriminative terms (df <= 15% of library);
        # ultra-common terms would GROUP BY tens of thousands of rows
        # for near-zero IDF. Keep at least the 3 rarest terms so a
        # query of only common words still generates candidates.
        discriminative = [t for t in terms if df[t] <= 0.15 * total]
        if len(discriminative) >= 1:
            # Rarest terms carry the ranking signal; capping stage-1
            # to the 10 rarest keeps GROUP BY cost bounded at 486k+
            # templates (long purpose queries were ~290 ms/query).
            stage_terms = sorted(discriminative,
                                 key=lambda t: df[t])[:10]
        else:
            stage_terms = sorted(terms, key=lambda t: df[t])[:3]
        # Stage 1 (cheap, SQL only): keyword hits + intent/language/domain
        # flags pre-rank candidates so stage 2 JSON-loads only the top 40.
        hits: dict[str, int] = {}
        if stage_terms:
            placeholders = ",".join("?" for _ in stage_terms)
            for tid, count in self._db.execute(
                    f"""SELECT template_id, COUNT(*) FROM template_keywords
                        WHERE keyword IN ({placeholders})
                        GROUP BY template_id ORDER BY COUNT(*) DESC
                        LIMIT ?""",
                    [t.lower() for t in stage_terms]
                    + [self._stage1_limit]):
                hits[tid] = count
        candidate_ids = set(hits)
        if intent:
            candidate_ids.update(r[0] for r in self._db.execute(
                "SELECT id FROM templates WHERE intent=? "
                "ORDER BY quality DESC LIMIT ?",
                (intent, self._stage2_limit)))
        if language and intent:
            candidate_ids.update(r[0] for r in self._db.execute(
                "SELECT id FROM templates WHERE language=? AND intent=? "
                "ORDER BY quality DESC LIMIT ?",
                (language, intent, self._stage2_limit)))
        if not candidate_ids:
            return exact
        stage2_cap = max(self._stage2_limit,
                         min(limit, 24 if self.low_memory else 40))
        if len(candidate_ids) > stage2_cap:
            placeholders = ",".join("?" for _ in candidate_ids)
            meta = {r[0]: r[1:] for r in self._db.execute(
                f"SELECT id, intent, domain, language, quality FROM templates "
                f"WHERE id IN ({placeholders})", sorted(candidate_ids))}
            def pre_score(tid: str) -> float:
                t_intent, t_domain, t_lang, quality = meta.get(
                    tid, ("", "", "", 0.0))
                score = hits.get(tid, 0) * 3.0 + quality
                if intent and t_intent == intent:
                    score += 2.0
                if domain and t_domain == domain:
                    score += 1.0
                if language:
                    score += 1.5 if t_lang == language else -1.0
                if tid in excluded:
                    score -= 3.0
                return score
            candidate_ids = set(sorted(candidate_ids,
                                       key=lambda tid: (-pre_score(tid), tid))[:stage2_cap])
        scored: list[ScoredTemplate] = []
        for template in self._load(sorted(candidate_ids)):
            cached = self._term_cache.get(template.id)
            if cached is None:
                cached = (collections.Counter(
                    k.lower() for k in template.keywords),
                    collections.Counter(words(template.text)),
                    frozenset(words(template.purpose)))
                if len(self._term_cache) > self._cache_limit:
                    self._term_cache.clear()
                self._term_cache[template.id] = cached
            kw_counts, text_counts, purpose_words = cached
            score = 0.0
            matched = []
            for term in terms:
                tf = kw_counts.get(term, 0) * 2 + text_counts.get(term, 0)
                if tf:
                    matched.append(term)
                    idf = math.log(1 + (total - df[term] + 0.5) / (df[term] + 0.5))
                    score += idf * (tf * 2.2) / (tf + 1.2)  # BM25 saturation
            if intent and template.intent == intent:
                score += 2.0
            if domain and template.domain == domain:
                score += 1.0
            if language:
                score += 1.5 if template.language == language else -1.0
            score += template.quality * 0.5
            # Aboutness: query terms named in the template PURPOSE are
            # the strongest signal among near-identical code/math
            # templates (purpose says what the template is for, text
            # merely mentions things). Exact numeric/code tokens in
            # purpose+text also break ties between parameter variants.
            purpose_hits = sum(1 for t in terms if t in purpose_words)
            if purpose_hits:
                score += 0.9 * purpose_hits
                if purpose_hits == len(terms):
                    score += 1.5
            for term in terms:
                if any(ch.isdigit() for ch in term) and (
                        term in purpose_words or text_counts.get(term)):
                    score += 1.2
            if template.id in excluded:
                score -= 3.0  # anti-repetition penalty
            if score > 0:
                scored.append(ScoredTemplate(template, round(score, 4), matched))
        scored.sort(key=lambda s: s.score, reverse=True)
        return (exact + scored)[:limit]

    @_locked
    def snapshot_to(self, path: str | Path) -> None:
        """Write a SQLite snapshot of this store (for the pack cache)."""
        target = sqlite3.connect(str(path))
        try:
            self._db.backup(target)
        finally:
            target.close()

    @_locked
    def restore_from(self, path: str | Path) -> None:
        """Replace this store's contents with a snapshot file."""
        source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            source.backup(self._db)
        finally:
            source.close()
        self._count_cache = None
        self._df_cache = {}
        # Run 14 checker: stale per-template/term caches survived
        # restore and served pre-restore text.
        self._template_cache = {}
        self._term_cache = {}

    @_locked
    def stats(self) -> dict:
        domains = {r["domain"]: r["c"] for r in self._db.execute(
            "SELECT domain, COUNT(*) c FROM templates GROUP BY domain")}
        intents = {r["intent"]: r["c"] for r in self._db.execute(
            "SELECT intent, COUNT(*) c FROM templates GROUP BY intent")}
        languages = {r["language"]: r["c"] for r in self._db.execute(
            "SELECT language, COUNT(*) c FROM templates GROUP BY language")}
        if self.reference:
            for mapping, more in ((domains, self.reference.domains),
                                  (intents, self.reference.intents)):
                for key, amount in more.items():
                    mapping[key] = mapping.get(key, 0) + amount
            languages["en"] = languages.get("en", 0) + self.reference.total
        return {"total": len(self), "domains": domains, "intents": intents,
                "languages": languages}


# -- component extraction and compositional generation --------------------------

def extract_components(template: Template) -> list[str]:
    """Split a template into reusable clause components.

    A trailing "?" is preserved so composition can keep questions as
    questions (and move them last) instead of flattening them into
    statements.
    """
    text = clean_template_text(template.text)
    # Split on sentence/semicolon boundaries only: splitting on
    # ", and" cut enumerations mid-phrase ("convert sunlight,
    # water, and carbon dioxide" -> "convert sunlight, water.").
    parts = re.split(r"(?<=[.!?])\s+|;\s*", text)
    components = []
    for part in parts:
        cleaned = part.strip()
        is_question = cleaned.endswith("?")
        cleaned = cleaned.strip(".!?")
        if len(words(cleaned)) >= 3:
            components.append(cleaned + ("?" if is_question else ""))
    return components


_CONNECTORS_BY_LANGUAGE = {
    "en": ["", "Also, ", "In addition, ", "At the same time, "],
    "sk": ["", "Navyše, ", "Okrem toho, ", "Zároveň, "],
    "cs": ["", "Navíc, ", "Kromě toho, ", "Zároveň, "],
    "de": ["", "Außerdem, ", "Darüber hinaus, ", "Zugleich, "],
    "es": ["", "Además, ", "Por otra parte, ", "Al mismo tiempo, "],
    "fr": ["", "De plus, ", "En outre, ", "Par ailleurs, "],
    "it": ["", "Inoltre, ", "Oltre a questo, ", "Allo stesso tempo, "],
    "pl": ["", "Ponadto, ", "Oprócz tego, ", "Jednocześnie, "],
    "pt": ["", "Além disso, ", "Para além disso, ", "Ao mesmo tempo, "],
}


def compose(templates: list[Template], values: dict | None = None,
            max_components: int = 3, language: str = "en",
            query: str = "") -> str:
    """Build a new response from components of several templates.

    Improvements over first-component concatenation:
    - per template, the component most relevant to ``query`` is chosen
      (keyword overlap), not blindly the first clause;
    - near-duplicate components (word-set Jaccard > 0.6) are dropped,
      so the composition does not repeat itself;
    - statements come first and questions last, keeping their "?";
    - connectors match the answer language (no English "Also," inside
      a French or Slovak answer);
    - proper nouns keep their capital after a connector ("Also, the
      Seine..." was lowercased from "The Seine" only when it is not a
      name; names like Paris/Seine are never lowercased).
    The result is a composition, not a verbatim copy of any template.
    """
    query_terms = set(keywords(query)) if query else set()
    candidates: list[tuple[float, int, str]] = []
    for order, template in enumerate(templates):
        components = extract_components(template)
        if not components:
            continue
        def relevance(component: str) -> float:
            if not query_terms:
                return 0.0
            terms = set(keywords(component))
            score = len(query_terms & terms) / max(len(query_terms), 1)
            # A pronoun-initial clause ("It lies on...") needs its
            # antecedent; prefer the naming clause unless the pronoun
            # clause is much more relevant.
            first = words(component)[:1]
            if first and first[0] in {"it", "elle", "il", "to", "esto",
                                      "das", "sie", "er"}:
                score -= 0.34
            return score
        # Most relevant component of this template; ties keep the
        # earliest clause (usually the statement, not the aside).
        best = max(enumerate(components),
                   key=lambda pair: (relevance(pair[1]), -pair[0]))[1]
        candidates.append((relevance(best), order, best))
    chosen: list[str] = []
    seen_word_sets: list[set] = []
    # Keep retrieval order across templates (it already ranks them);
    # relevance only chose the clause inside each template. Reordering
    # by clause relevance broke discourse (pronouns before names).
    for _score, _order, component in sorted(
            candidates, key=lambda item: item[1]):
        word_set = set(words(component))
        if any(jaccard(word_set, seen) > 0.6 for seen in seen_word_sets):
            continue
        chosen.append(component)
        seen_word_sets.append(word_set)
        if len(chosen) >= max_components:
            break
    if not chosen:
        return ""
    # Statements first, questions last (stable within each group).
    chosen.sort(key=lambda c: c.endswith("?"))
    values = values or {}
    connectors = _CONNECTORS_BY_LANGUAGE.get(
        language, _CONNECTORS_BY_LANGUAGE["en"])
    rendered = []
    for i, component in enumerate(chosen):
        text = re.sub(r"\{(\w+)\}",
                      lambda m: str(values.get(m.group(1), m.group(1).replace("_", " "))),
                      component)
        is_question = text.endswith("?")
        if is_question:
            text = text[:-1].strip()
        if i > 0 and not is_question and text[:1].isupper() \
                and not text.startswith(("I ", "LIA")):
            # Lowercase a plain sentence opener after a connector, but
            # never a proper noun: a capitalized second word or a
            # known name shape keeps its capital.
            first, _, rest = text.partition(" ")
            if first.lower() in {
                    "the", "a", "an", "it", "this", "that", "la", "le",
                    "les", "el", "los", "las", "der", "die", "das",
                    "to", "toto", "ten", "ta", "il", "lo", "gli"}:
                text = text[0].lower() + text[1:]
        prefix = connectors[min(i, len(connectors) - 1)] \
            if i > 0 and not is_question else ""
        rendered.append(prefix + text + ("?" if is_question else ""))
    result = ". ".join(
        part if part.endswith("?") else part for part in rendered).strip()
    result = repair_arithmetic(result.replace("?. ", "? "))
    if result and result[-1] not in ".!?":
        result += "."
    return result[0].upper() + result[1:] if result else result


def verify_relevance(request: str, response: str) -> dict:
    """Check that a candidate response actually addresses the request."""
    request_terms = set(keywords(request))
    response_terms = set(words(response))
    if not request_terms:
        return {"score": 1.0, "ok": True, "missing": []}
    covered = request_terms & response_terms
    score = len(covered) / len(request_terms)
    return {"score": round(score, 3), "ok": score >= 0.25,
            "missing": sorted(request_terms - covered)}
