"""App-level features for the Windows/Android GUI, UI-independent.

MCC cell: CELL-011 (GUI support)
Everything here is pure logic over the engine/memory so it is unit
tested without Flet; gui.py only renders these results. Features:
knowledge explorer, library statistics, conversation Markdown
export, prompt suggestions, answer inspector, persistent settings,
conversation search, message actions (regenerate / edit / branch),
template+NCI dashboard, themes, keyboard shortcuts, language choice.
No placeholders: each function works on the real engine state.
"""
from __future__ import annotations

import ast
import base64
import colorsys
import csv
import difflib
import hashlib
import io
import json
import math
import os
import re
import textwrap
import threading
import time
import unicodedata
import urllib.parse
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

_SETTINGS_LOCK = threading.Lock()

# ---------------------------------------------------------------- settings
# Mega run 12: validated settings schema. Every key has a type, a safe
# default, a UI section and (for choices/numbers) its allowed range.
# Opt-in roadmap toggles (voice/cofriend/screen) default OFF and only
# record consent; no watching/takeover is implemented anywhere.
THEMES = ("system", "light", "dark", "contrast", "ocean", "forest",
          "sunset", "midnight")
_VALID_THEMES = set(THEMES)
_VALID_EFFORTS = {"auto", "low", "medium", "high", "extra_high", "ultra_high"}
_VALID_HINTS = {"sk", "cs", "de", "es", "fr", "it", "pl", "pt", "nl",
                "ru", "uk", "hu", "ro", "bg", "hr", "sr", "en"}


def _choice(default, choices, section, label):
    return {"type": "choice", "default": default,
            "choices": tuple(choices), "section": section,
            "label": label}


def _bool(default, section, label):
    return {"type": "bool", "default": bool(default),
            "section": section, "label": label}


def _int(default, low, high, section, label):
    return {"type": "int", "default": int(default), "min": low,
            "max": high, "section": section, "label": label}


SETTINGS_SCHEMA = {
    # appearance
    "theme": _choice("system", THEMES, "appearance", "Theme"),
    "font_size": _int(14, 10, 28, "appearance", "Font size"),
    "bubble_width": _int(640, 320, 1100, "appearance", "Bubble width"),
    "compact_mode": _bool(False, "appearance", "Compact bubbles"),
    "animations": _bool(True, "appearance", "Animations"),
    "animation_ms": _int(220, 0, 1000, "appearance", "Animation ms"),
    "show_timestamps": _bool(True, "appearance", "Show timestamps"),
    "show_suggestions": _bool(True, "appearance", "Prompt suggestions"),
    "show_reactions": _bool(True, "appearance", "Reaction row"),
    "auto_scroll": _bool(True, "appearance", "Auto-scroll chat"),
    # intelligence (PI)
    "effort": _choice("auto", ("auto", "low", "medium", "high", "extra_high", "ultra_high"),
                      "intelligence", "Reasoning effort"),
    "language_hint": _choice("sk", tuple(sorted(_VALID_HINTS)),
                             "intelligence", "Language hint"),
    "sticky_language": _bool(True, "intelligence", "Sticky language"),
    "typo_correction": _bool(True, "intelligence", "Typo correction"),
    "show_trace": _bool(False, "intelligence", "Show reasoning trace"),
    "show_confidence": _bool(True, "intelligence", "Show confidence"),
    "answer_style": _choice(
        "balanced", ("balanced", "concise", "detailed", "playful"),
        "intelligence", "Answer style"),
    "composition_variety": _int(5, 0, 10, "intelligence",
                                "Composition variety"),
    "retrieval_limit": _int(8, 1, 50, "intelligence", "Retrieval limit"),
    "max_reasoning_steps": _int(24, 1, 100, "intelligence",
                                "Max reasoning steps"),
    "code_verify_auto": _bool(True, "intelligence",
                              "Auto-verify code answers"),
    # Takes effect at engine start (restart); env LIA_LOW_MEMORY=1
    # forces it on regardless of this setting.
    "low_memory_mode": _bool(False, "intelligence",
                             "Low-memory mode (slower, less RAM)"),
    # subagents
    "subagents_mode": _choice("auto", ("auto", "ask", "off"),
                              "subagents", "Subagents mode"),
    "subagents_max_agents": _int(3, 1, 5, "subagents", "Max subagents"),
    "subagents_budget_ops": _int(400, 50, 2000, "subagents",
                                 "Subagent budget (ops)"),
    "subagents_show_status": _bool(True, "subagents",
                                   "Show subagent status"),
    # files & project context
    "file_max_kb": _int(1024, 16, 16384, "files", "Max file size (KB)"),
    "file_context_chars": _int(20000, 1000, 100000, "files",
                               "File context chars"),
    "project_max_files": _int(500, 10, 5000, "files",
                              "Project scan max files"),
    "project_include_hidden": _bool(False, "files",
                                    "Scan hidden files"),
    "attach_auto_summarize": _bool(True, "files",
                                   "Summarize attachments"),
    # memory & privacy
    "memory_enabled": _bool(True, "memory", "Long-term memory"),
    "remember_facts": _bool(True, "memory", "Remember taught facts"),
    "conversation_archive": _bool(True, "memory", "Archive chats"),
    "autosave_drafts": _bool(True, "memory", "Autosave drafts"),
    "confirm_delete": _bool(True, "memory", "Confirm deletions"),
    # opt-in roadmap foundations (default off, consent only)
    "roast_mode": _bool(False, "opt_in", "Roast mode (playful)"),
    "voice_input": _bool(False, "opt_in", "Voice input (opt-in)"),
    "voice_output": _bool(False, "opt_in", "Voice output (opt-in)"),
    "cofriend_mode": _bool(False, "opt_in", "Cofriend mode (opt-in)"),
    "screen_awareness": _bool(False, "opt_in",
                              "Screen awareness (opt-in)"),
    "notifications": _bool(False, "opt_in", "Notifications"),
    "sound_effects": _bool(False, "opt_in", "Sound effects"),
    # input
    "enter_to_send": _bool(True, "input", "Enter sends message"),
    "dashboard_on_start": _bool(False, "input", "Dashboard on start"),
}
_DEFAULT_SETTINGS = {key: spec["default"]
                     for key, spec in SETTINGS_SCHEMA.items()}


def default_settings() -> dict:
    """Fresh copy of all default settings."""
    return dict(_DEFAULT_SETTINGS)


def settings_schema() -> dict:
    """Deep-enough copy of the schema (callers may not mutate ours)."""
    return {key: dict(spec) for key, spec in SETTINGS_SCHEMA.items()}


def settings_sections() -> dict:
    """Section name -> ordered setting keys in that section."""
    sections: dict[str, list] = {}
    for key, spec in SETTINGS_SCHEMA.items():
        sections.setdefault(spec["section"], []).append(key)
    return sections


def _coerce_setting(key: str, value):
    """Validate/coerce one value; raise ValueError when invalid."""
    spec = SETTINGS_SCHEMA.get(key)
    if spec is None:
        raise ValueError(f"unknown setting: {key}")
    kind = spec["type"]
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in (
                "true", "yes", "on", "1", "false", "no", "off", "0"):
            return value.lower() in ("true", "yes", "on", "1")
        raise ValueError(f"{key} must be true/false")
    if kind == "int":
        if isinstance(value, bool):
            raise ValueError(f"{key} must be an integer")
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be an integer") from None
        if not spec["min"] <= number <= spec["max"]:
            raise ValueError(
                f"{key} must be {spec['min']}..{spec['max']}")
        return number
    # choice
    text = str(value).strip().lower()
    if text not in spec["choices"]:
        raise ValueError(
            f"{key} must be one of: {', '.join(spec['choices'])}")
    return text


def validate_settings(data) -> dict:
    """Full settings dict: valid values kept, the rest defaulted."""
    clean = default_settings()
    if isinstance(data, dict):
        for key, value in data.items():
            if key in SETTINGS_SCHEMA:
                try:
                    clean[key] = _coerce_setting(key, value)
                except ValueError:
                    pass  # invalid persisted value -> safe default
    return clean


def get_setting(settings: dict, key: str):
    """One validated setting value (default when missing/invalid)."""
    if key not in SETTINGS_SCHEMA:
        raise ValueError(f"unknown setting: {key}")
    try:
        return _coerce_setting(key, (settings or {}).get(key))
    except ValueError:
        return SETTINGS_SCHEMA[key]["default"]


def set_setting_value(settings: dict, key: str, value) -> dict:
    """Return a new validated settings dict with key=value applied."""
    clean = validate_settings(settings)
    clean[key] = _coerce_setting(key, value)  # raises on bad input
    return clean
LANGUAGE_NAMES = {"sk": "Slovenčina", "cs": "Čeština", "de": "Deutsch",
                  "es": "Español", "fr": "Français", "it": "Italiano",
                  "pl": "Polski", "pt": "Português", "nl": "Nederlands",
                  "ru": "Русский", "uk": "Українська",
                  "hu": "Magyar", "ro": "Română",
                  "bg": "Български", "hr": "Hrvatski", "sr": "Srpski",
                  "en": "English"}
LANGUAGES = tuple(LANGUAGE_NAMES)


def load_settings(path: str | Path) -> dict:
    """Load persisted app settings; invalid values fall back safely."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default_settings()
    return validate_settings(data)


def save_settings(path: str | Path, settings: dict) -> dict:
    """Persist only validated settings; returns what was saved."""
    clean = validate_settings(settings)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # Atomic write (bug hunt): UI and background threads both save
    # settings; a torn write used to corrupt the JSON silently.
    import os as _os
    import tempfile as _tempfile
    with _SETTINGS_LOCK:
        fd, tmp = _tempfile.mkstemp(dir=str(Path(path).parent),
                                    suffix=".tmp")
        try:
            with _os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(clean, indent=2))
            _os.replace(tmp, path)
        except BaseException:
            try:
                _os.unlink(tmp)
            except OSError:
                pass
            raise
    return clean


def reset_settings(path: str | Path) -> dict:
    """Persist factory defaults and return them."""
    return save_settings(path, default_settings())


def export_settings(settings: dict) -> str:
    """Validated settings as pretty JSON text (for sharing/backup)."""
    return json.dumps(validate_settings(settings), indent=2,
                      ensure_ascii=False, sort_keys=True)


def import_settings(path: str | Path, data) -> dict:
    """Import settings from a dict or JSON text; persist + return."""
    if isinstance(data, str):
        data = json.loads(data)  # ValueError propagates to caller
    if not isinstance(data, dict):
        raise ValueError("settings import must be a JSON object")
    return save_settings(path, data)


def format_settings(settings: dict, section: str | None = None) -> str:
    """Human-readable settings list grouped by section."""
    clean = validate_settings(settings)
    lines = ["LIA settings"]
    for name, keys in settings_sections().items():
        if section and name != section:
            continue
        lines.append(f"\n[{name}]")
        for key in keys:
            spec = SETTINGS_SCHEMA[key]
            hint = ""
            if spec["type"] == "choice":
                hint = " (" + "|".join(spec["choices"]) + ")"
            elif spec["type"] == "int":
                hint = f" ({spec['min']}..{spec['max']})"
            lines.append(f"- {key} = {clean[key]}{hint}")
    return "\n".join(lines)


def apply_answer_style(text: str, settings: dict) -> str:
    """Apply answer_style / roast_mode presentation to an answer.

    Roast mode is an opt-in playful style wrapper only: it adds a
    light, deterministic roast line and never changes facts.
    """
    clean = validate_settings(settings)
    body = (text or "").strip()
    if not body:
        return body
    if clean["roast_mode"]:
        return ("Okay, roast mode on — that question had big "
                "'I skipped the docs' energy. 😄\n\n" + body)
    if clean["answer_style"] == "playful":
        return "✨ " + body
    return body


# ------------------------------------------------------- library statistics
def library_stats(engine) -> dict:
    """Exact template/fact counts for the stats view (from storage)."""
    stats = engine.templates.stats()
    predicates = Counter(f.predicate for f in engine.kb.facts)
    return {
        "templates": stats["total"],
        "languages": dict(sorted(stats["languages"].items(),
                                 key=lambda kv: -kv[1])),
        "domains": dict(sorted(stats["domains"].items(),
                               key=lambda kv: -kv[1])),
        "facts": len(engine.kb),
        "predicates": dict(predicates.most_common()),
        "conversations": len(engine.memory.list_conversations(
            include_archived=True)),
        "messages": engine.memory.message_count(),
        "long_term": len(engine.memory.all_long_term()),
    }


def format_library_stats(engine) -> str:
    stats = library_stats(engine)
    lines = [f"Templates: {stats['templates']:,} · "
             f"knowledge facts: {stats['facts']:,} · "
             f"conversations: {stats['conversations']} · "
             f"messages: {stats['messages']}",
             "", "Templates by language:"]
    lines += [f"- {lang}: {count:,}"
              for lang, count in stats["languages"].items()]
    lines += ["", "Top domains:"]
    lines += [f"- {domain}: {count:,}"
              for domain, count in list(stats["domains"].items())[:12]]
    lines += ["", "Facts by relation:"]
    lines += [f"- {pred}: {count}"
              for pred, count in list(stats["predicates"].items())[:10]]
    return "\n".join(lines)


# --------------------------------------------------------- knowledge explorer
def explore(engine, query: str, limit: int = 8) -> dict:
    """Search facts and templates for a topic (explorer view)."""
    query = (query or "").strip()
    if not query:
        return {"query": query, "facts": [], "templates": []}
    from .engine import translate_concept
    concept = translate_concept(query)
    facts = engine.kb.describe_concept(concept)
    if not facts:
        facts = [f for f in engine.kb.facts
                 if query.lower() in f.subject.replace("_", " ")
                 or query.lower() in f.object.replace("_", " ")][:limit]
    results = engine.templates.search(query, limit=limit)
    return {
        "query": query,
        "concept": concept,
        "facts": [{"subject": f.subject, "predicate": f.predicate,
                   "object": f.object, "confidence": f.confidence,
                   "provenance": f.provenance} for f in facts[:limit]],
        "templates": [{"id": r.template.id, "domain": r.template.domain,
                       "intent": r.template.intent,
                       "language": r.template.language,
                       "purpose": r.template.purpose,
                       "text": r.template.text,
                       "score": round(r.score, 3)}
                      for r in results],
    }


def format_explore(engine, query: str, limit: int = 8) -> str:
    found = explore(engine, query, limit=limit)
    if not found["facts"] and not found["templates"]:
        return (f"Nothing in the knowledge graph or template library "
                f"matches '{query}' yet. Teach me a fact about it.")
    lines = [f"Explorer: {query} (concept: {found.get('concept', query)})"]
    if found["facts"]:
        lines.append("\nFacts:")
        lines += [f"- {f['subject']} {f['predicate']} {f['object']} "
                  f"({f['confidence']:.0%}, {f['provenance']})"
                  for f in found["facts"]]
    if found["templates"]:
        lines.append("\nTemplates:")
        lines += [f"- [{t['id']} · {t['domain']}/{t['intent']} · "
                  f"{t['language']}] {t['text'][:160]}"
                  for t in found["templates"]]
    return "\n".join(lines)


# ------------------------------------------------------------ export/import
def export_conversation_markdown(engine, conversation_id: str) -> str:
    """Render one conversation as Markdown for sharing/archiving."""
    titles = {c["id"]: c["title"] for c in
              engine.memory.list_conversations(include_archived=True)}
    title = titles.get(conversation_id, "Conversation")
    lines = [f"# {title}", "",
             f"_Exported from LIA 2.0 on "
             f"{datetime.now().strftime('%Y-%m-%d %H:%M')}_", ""]
    for msg in engine.memory.history(conversation_id, limit=10000):
        when = datetime.fromtimestamp(msg.created_at).strftime(
            "%Y-%m-%d %H:%M")
        who = "You" if msg.role == "user" else "LIA"
        lines += [f"**{who}** ({when}):", "", msg.text, ""]
    return "\n".join(lines)


def import_archive(engine, path: str | Path) -> dict:
    """Import a previously exported JSON archive; returns counts."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"archive not found: {path}")
    return engine.memory.import_json(path)


# --------------------------------------------------------- prompt suggestions
_SUGGESTIONS = {
    "sk": ["Aké je hlavné mesto Francúzska?", "Koľko je pätnásť percent z dvesto?",
           "Vysvetli fotosyntézu", "Je tučniak vták?",
           "Napíš funkciu, ktorá sčíta dve čísla",
           "Zapamätaj si, že zorblax je tučniak"],
    "cs": ["Jaké je hlavní město Francie?", "Kolik je patnáct procent z dvou set?",
           "Vysvětli fotosyntézu", "Je tučňák pták?"],
    "de": ["Was ist die Hauptstadt von Frankreich?",
           "Wie viel ist fünfzehn Prozent von zweihundert?",
           "Erkläre die Photosynthese", "Ist ein Pinguin ein Vogel?"],
    "es": ["¿Cuál es la capital de Francia?",
           "¿Cuánto es quince por ocho?", "Explica la fotosíntesis",
           "¿Es el pingüino un pájaro?"],
    "fr": ["Quelle est la capitale de la France ?",
           "Combien font quinze fois huit ?", "Explique la photosynthèse",
           "Le pingouin est-il un oiseau ?",
           "Comment dit-on chien en anglais ?"],
    "it": ["Qual è la capitale della Francia?",
           "Quanto fa quindici per otto?", "Spiega la fotosintesi",
           "Il pinguino è un uccello?"],
    "pl": ["Jaka jest stolica Francji?",
           "Ile to piętnaście razy osiem?", "Wyjaśnij fotosyntezę",
           "Czy pingwin to ptak?",
           "Napisz funkcję, która dodaje liczby",
           "/subagents run sprawdź, czy pingwin to ptak"],
    "pt": ["Qual é a capital de França?",
           "Quanto é quinze vezes oito?", "Explica a fotossíntese",
           "O pinguim é uma ave?",
           "Escreve uma função que soma dois números"],
    "nl": ["Wat is de hoofdstad van Frankrijk?",
           "Hoeveel is vijftien keer acht?", "Leg fotosynthese uit",
           "Is een pinguïn een vogel?",
           "Schrijf een functie die twee getallen optelt"],
    "ru": ["Какая столица Франции?",
           "Сколько будет пятнадцать умножить на восемь?",
           "Объясни фотосинтез", "Пингвин — это птица?",
           "Напиши функцию, которая складывает два числа"],
    "uk": ["Яка столиця Франції?",
           "Скільки буде п'ятнадцять помножити на вісім?",
           "Поясни фотосинтез", "Пінгвін — це пташка?",
           "Напиши функцію, яка додає два числа"],
    "bg": ["Коя е столицата на Франция?", "Колко е петнадесет по осем?",
           "Обясни фотосинтезата", "Пингвинът птица ли е?"],
    "hr": ["Koji je glavni grad Francuske?", "Koliko je petnaest puta osam?",
           "Objasni fotosintezu", "Je li pingvin ptica?"],
    "sr": ["Koji je glavni grad Francuske?",
           "Koliko je petnaest puta osam?", "Objasni fotosintezu",
           "Da li je pingvin ptica?",
           "Napiši funkciju koja sabira dva broja"],
    "en": ["What is the capital of France?", "What is 15% of 200?",
           "Explain photosynthesis", "Is a penguin a bird?",
           "Write a function that adds two numbers"],
}
_FOLLOWUP_SUGGESTIONS = {
    "what_is": ["Why?", "Give me an example", "Compare it with something similar"],
    "capital": ["Is it in Europe?", "What language is spoken there?"],
    "math": ["Show the steps", "What is 10% more?"],
    "ask_is": ["Why?", "What else is it?"],
    "how_to_code": ["Explain the code", "Write a function that multiplies"],
}


def suggest_prompts(language: str = "sk", last_intent: str = "",
                    limit: int = 4) -> list[str]:
    """Starter/follow-up prompt chips for the chat view."""
    followups = _FOLLOWUP_SUGGESTIONS.get(last_intent, [])
    starters = _SUGGESTIONS.get(language, _SUGGESTIONS["en"])
    seen: list[str] = []
    for prompt in followups + starters:
        if prompt not in seen:
            seen.append(prompt)
    return seen[:limit]


# ----------------------------------------------------------- answer inspector
def inspect_response(response, message: str = "") -> str:
    """Explain how the last answer was produced (no black box)."""
    if response is None:
        return "No answer yet in this session. Ask something first."
    lines = ["Answer inspector"]
    if message:
        lines.append(f"Question: {message}")
    lines += [f"Intent: {response.intent}",
              f"Reasoning effort: {response.effort.value}",
              f"Confidence: {response.confidence:.0%}"]
    if response.template_ids:
        lines.append("Templates used: " + ", ".join(response.template_ids))
    else:
        lines.append("Templates used: none (knowledge/rules/computation)")
    if response.corrections:
        lines.append("Typo corrections: " + ", ".join(
            f"{k} → {v}" for k, v in response.corrections.items()))
    if response.trace:
        lines.append("Recorded steps:\n" + "\n".join(f"{i}. {step}" for i, step in enumerate(response.trace, 1)))
    return "\n".join(lines)


def encode_message_details(label: str, text: str) -> str:
    return json.dumps([label, text[:7_000]], ensure_ascii=False)


def decode_message_details(details: str) -> tuple[str, str] | None:
    if not details:
        return None
    try:
        label, text = json.loads(details)
    except (ValueError, TypeError):
        return None
    if label in ("Reasoning", "Sources") and isinstance(text, str):
        return label, text
    return None


# ------------------------------------------------------- themes & shortcuts
# Palette values are plain data; gui.py maps "mode" to ft.ThemeMode and
# uses the hex colours directly (Flet accepts hex colour strings).
_PALETTES = {
    "system": {"mode": "system", "page_bg": None, "user_bg": None,
               "lia_bg": None, "bubble_border": None},
    "light": {"mode": "light", "page_bg": None, "user_bg": None,
              "lia_bg": None, "bubble_border": None},
    "dark": {"mode": "dark", "page_bg": None, "user_bg": None,
             "lia_bg": None, "bubble_border": None},
    # High contrast: pure black page, black bubbles with bright borders
    # (text stays the theme's light foreground, so it stays readable).
    "contrast": {"mode": "dark", "page_bg": "#000000",
                 "user_bg": "#000000", "lia_bg": "#000000",
                 "bubble_border": "#FFFF00"},
    "ocean": {"mode": "dark", "page_bg": "#06283D",
              "user_bg": "#1363DF", "lia_bg": "#0B3C5D",
              "bubble_border": "#47B5FF"},
    "forest": {"mode": "dark", "page_bg": "#12261A",
               "user_bg": "#2E7D32", "lia_bg": "#1B3A24",
               "bubble_border": "#81C784"},
    "sunset": {"mode": "dark", "page_bg": "#2B1635",
               "user_bg": "#C75146", "lia_bg": "#40224A",
               "bubble_border": "#FFB26B"},
    "midnight": {"mode": "dark", "page_bg": "#0B0B18",
                 "user_bg": "#2B2D5C", "lia_bg": "#17172E",
                 "bubble_border": "#7C7CE0"},
}


def theme_palette(theme: str) -> dict:
    """Render palette for a theme name; unknown names fall back safely."""
    return dict(_PALETTES.get(theme, _PALETTES["system"]))


# (key, needs_ctrl) -> action name understood by gui.py. Keys are the
# lower-cased names Flet reports in KeyboardEvent.key.
_SHORTCUTS = {
    ("k", True): "search",        # Ctrl+K conversation search
    ("n", True): "new",           # Ctrl+N new conversation
    ("d", True): "dashboard",     # Ctrl+D template/NCI dashboard
    ("r", True): "regenerate",    # Ctrl+R regenerate last answer
    ("e", True): "edit_last",     # Ctrl+E edit last user message
    ("b", True): "branch",        # Ctrl+B branch conversation
    (",", True): "settings",      # Ctrl+, settings
    ("/", True): "help",          # Ctrl+/ shortcut help
    ("u", True): "subagents",     # Ctrl+U subagent team
    ("p", True): "pins",          # Ctrl+P pinned messages
    ("o", True): "open_file",     # Ctrl+O attach/open a file
    ("f", True): "files",         # Ctrl+F file/project panel
    ("t", True): "tools",         # Ctrl+T text tools
    ("g", True): "grep",          # Ctrl+G search in project
}


def shortcut_action(key: str, ctrl: bool = False, meta: bool = False,
                    alt: bool = False, shift: bool = False) -> str | None:
    """Map a keyboard event to an app action, or None if unbound.

    Ctrl and Cmd (meta) are interchangeable; Alt/Shift combos are left
    alone so text editing shortcuts keep working in the input field.
    """
    if alt or shift or not (ctrl or meta):
        return None
    return _SHORTCUTS.get(((key or "").lower(), True))


def format_shortcuts() -> str:
    lines = ["Keyboard shortcuts (Ctrl or Cmd):"]
    labels = {"search": "search conversations", "new": "new conversation",
              "dashboard": "template/NCI dashboard",
              "regenerate": "regenerate last answer",
              "edit_last": "edit last message", "branch": "branch chat",
              "settings": "settings", "help": "this help",
              "subagents": "subagent team (/subagents)",
              "pins": "pinned messages", "open_file": "attach a file",
              "files": "files / project panel", "tools": "text tools",
              "grep": "search in project"}
    for (key, _), action in sorted(_SHORTCUTS.items()):
        lines.append(f"- Ctrl+{key.upper()}: {labels[action]}")
    return "\n".join(lines)


_INPUT_HINTS = {
    "sk": "Napíš správu pre LIA…  (/help, Ctrl+K hľadanie)",
    "cs": "Napiš zprávu pro LIA…  (/help, Ctrl+K hledání)",
    "de": "Nachricht an LIA…  (/help, Ctrl+K Suche)",
    "es": "Mensaje para LIA…  (/help, Ctrl+K buscar)",
    "fr": "Message pour LIA…  (/help, Ctrl+K recherche)",
    "it": "Messaggio per LIA…  (/help, Ctrl+K cerca)",
    "pl": "Wiadomość do LIA…  (/help, Ctrl+K szukaj, /subagents)",
    "pt": "Mensagem para a LIA…  (/help, Ctrl+K pesquisar, /subagents)",
    "nl": "Bericht voor LIA…  (/help, Ctrl+K zoeken, /subagents)",
    "ru": "Сообщение для LIA…  (/help, Ctrl+K поиск, /subagents)",
    "uk": "Повідомлення для LIA…  (/help, Ctrl+K пошук, /subagents)",
    "bg": "Съобщение до LIA…  (/help, Ctrl+K търсене)",
    "hr": "Poruka za LIA…  (/help, Ctrl+K pretraga)",
    "sr": "Poruka za LIA…  (/help, Ctrl+K pretraga)",
    "en": "Message LIA…  (/help, Ctrl+K search)",
}


def input_hint(language: str) -> str:
    """Localized composer hint for the chosen language."""
    return _INPUT_HINTS.get(language, _INPUT_HINTS["en"])


def responsive_bubble_width(page_width, setting_width=640) -> int:
    """Bubble width that always fits the screen (run 15 Android fix).

    A fixed 640px bubble was cut off on phones (~360-412dp wide).
    Cap at the user's setting on desktop, never exceed page width
    minus chat padding (12+12) and a small margin.
    """
    try:
        cap = int(setting_width)
    except (TypeError, ValueError):
        cap = 640
    if not page_width:
        return cap
    return max(200, min(cap, int(page_width) - 32))


_EFFORT_LABELS = {"auto": "AUTO", "low": "LOW",
                  "medium": "MED", "high": "HIGH", "extra_high": "EXTRA HIGH", "ultra_high": "ULTRA HIGH"}


def effort_label(value: str) -> str:
    """Short reasoning-selector label; MEDIUM wrapped as MEDIU/M."""
    return _EFFORT_LABELS.get(str(value).lower(), str(value).upper())


# ------------------------------------------------- run 16 layout / keyboard
_MOBILE_PLATFORMS = {"android", "android_tv", "ios"}


def is_mobile_platform(platform) -> bool:
    """True for phone/tablet platforms (Flet PagePlatform or string)."""
    name = getattr(platform, "value", platform)
    return str(name or "").strip().lower() in _MOBILE_PLATFORMS


def input_behavior(platform) -> dict:
    """Composer keyboard behavior per platform (run 16).

    Desktop: Enter sends, Shift+Enter inserts a newline.
    Mobile: Enter inserts a newline (soft keyboards have no Shift+Enter
    habit and accidental sends were the keyboard complaint); the send
    button sends. Autofocus is off everywhere so the soft keyboard does
    not cover the chat on launch.
    """
    mobile = is_mobile_platform(platform)
    return {
        "mobile": mobile,
        "shift_enter": not mobile,
        "autofocus": False,
        "max_lines": 4 if mobile else 6,
        "text_input_action": "newline" if mobile else "send",
    }


def layout_plan(page_width=None, platform=None,
                setting_bubble_width=640) -> dict:
    """One clean layout plan for phone and desktop (run 16).

    Mobile when the platform is mobile or the window is narrow.
    The bottom bar is a single block: suggestions, attachments (only
    when present), one toolbar row (effort + icon actions), one status
    line, one input row pinned at the bottom. Chat takes the rest.
    """
    try:
        width = int(page_width) if page_width else None
    except (TypeError, ValueError):
        width = None
    mobile = is_mobile_platform(platform) or (width is not None
                                              and width < 600)
    return {
        "mobile": mobile,
        "bubble_width": responsive_bubble_width(
            width, setting_bubble_width),
        "chat_padding": 8 if mobile else 12,
        "toolbar_icon_size": 18 if mobile else 20,
        "action_labels": not mobile,
        "appbar_extra_actions": not mobile,
        "bottom_rows": ["suggestions", "attachments", "toolbar",
                        "status", "input"],
    }


def format_relative_time(timestamp: float, now: float | None = None) -> str:
    """Human 'x min ago' label for conversation lists (Slovak UI)."""
    delta = max(0.0, (now if now is not None else time.time()) - timestamp)
    if delta < 60:
        return "práve teraz"
    if delta < 3600:
        return f"pred {int(delta // 60)} min"
    if delta < 86400:
        hours = int(delta // 3600)
        return f"pred {hours} h"
    if delta < 7 * 86400:
        return f"pred {int(delta // 86400)} d"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")


# ---------------------------------------------------- conversation search
def _snippet(text: str, needle_norm: str, width: int = 90) -> str:
    """Excerpt of *text* around the (normalized) match, with markers."""
    from .language import normalize
    pos = normalize(text).find(needle_norm)
    if pos < 0:
        flat = " ".join(text.split())
        return flat[:width] + ("…" if len(flat) > width else "")
    start = max(0, pos - width // 3)
    end = min(len(text), pos + len(needle_norm) + 2 * width // 3)
    excerpt = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + excerpt + \
        ("…" if end < len(text) else "")


def search_conversations(engine, query: str, limit: int = 20) -> list[dict]:
    """Search conversation titles and messages, diacritics-insensitive.

    Returns ranked hits: title matches first, then by how many query
    terms a message contains, newest first within ties. Each hit has a
    snippet so the UI can show context without opening the chat.
    """
    from .language import normalize
    query = (query or "").strip()
    if not query:
        return []
    terms = [t for t in normalize(query).split() if t]
    if not terms:
        return []
    hits: list[dict] = []
    for conv in engine.memory.list_conversations(include_archived=True):
        title_norm = normalize(conv["title"])
        title_terms = sum(1 for t in terms if t in title_norm)
        if title_terms:
            hits.append({
                "conversation_id": conv["id"], "title": conv["title"],
                "message_id": None, "role": None, "matched_in": "title",
                "snippet": conv["title"], "created_at": conv["created_at"],
                "score": 100 + title_terms})
        for msg in engine.memory.history(conv["id"], limit=10000):
            text_norm = normalize(msg.text)
            matched = sum(1 for t in terms if t in text_norm)
            if not matched:
                continue
            first = next(t for t in terms if t in text_norm)
            hits.append({
                "conversation_id": conv["id"], "title": conv["title"],
                "message_id": msg.id, "role": msg.role,
                "matched_in": "message",
                "snippet": _snippet(msg.text, first),
                "created_at": msg.created_at,
                "score": matched * 10 + (1 if msg.role == "user" else 0)})
    hits.sort(key=lambda h: (h["score"], h["created_at"]), reverse=True)
    return hits[:limit]


def format_search_results(engine, query: str, limit: int = 20) -> str:
    hits = search_conversations(engine, query, limit=limit)
    if not hits:
        return f"No conversation or message matches '{query}'."
    lines = [f"Search '{query}': {len(hits)} hit(s)"]
    for hit in hits:
        when = datetime.fromtimestamp(hit["created_at"]).strftime(
            "%Y-%m-%d %H:%M")
        where = "title" if hit["matched_in"] == "title" else hit["role"]
        lines.append(f"- [{hit['title']} · {where} · {when}] "
                     f"{hit['snippet']}")
    return "\n".join(lines)


# -------------------------------------------------------- message actions
def conversation_summary(engine, conversation_id: str) -> dict:
    """Counts and last activity for one conversation (drawer/status)."""
    messages = engine.memory.history(conversation_id, limit=10000)
    return {
        "messages": len(messages),
        "user_messages": sum(1 for m in messages if m.role == "user"),
        "lia_messages": sum(1 for m in messages if m.role != "user"),
        "last_at": messages[-1].created_at if messages else None,
        "last_role": messages[-1].role if messages else None,
    }


def last_user_message(engine, conversation_id: str):
    """The most recent user Message in a conversation, or None."""
    for msg in reversed(engine.memory.history(conversation_id,
                                              limit=10000)):
        if msg.role == "user":
            return msg
    return None


def _title_of(engine, conversation_id: str) -> str:
    for conv in engine.memory.list_conversations(include_archived=True):
        if conv["id"] == conversation_id:
            return conv["title"]
    return "Conversation"


def branch_conversation(engine, conversation_id: str,
                        upto_message_id: int | None = None,
                        title: str | None = None) -> str:
    """Copy a conversation (optionally only up to a message) to a new one.

    The original is untouched. Returns the new conversation id.
    """
    messages = engine.memory.history(conversation_id, limit=10000)
    if upto_message_id is not None:
        messages = [m for m in messages if m.id <= upto_message_id]
    new_id = engine.memory.create_conversation(
        title or f"{_title_of(engine, conversation_id)} (branch)")
    for msg in messages:
        engine.memory.add_message(new_id, msg.role, msg.text, details=msg.details)
    return new_id


def _branch_before_last_user(engine, conversation_id: str,
                             title_prefix: str) -> tuple[str, object]:
    """Branch with everything before the last user message.

    Returns (new_conversation_id, last_user_message). Raises ValueError
    when the conversation has no user message to act on.
    """
    last = last_user_message(engine, conversation_id)
    if last is None:
        raise ValueError("no user message in this conversation yet")
    messages = engine.memory.history(conversation_id, limit=10000)
    before = [m for m in messages if m.id < last.id]
    new_id = engine.memory.create_conversation(
        f"{title_prefix} {_title_of(engine, conversation_id)}")
    for msg in before:
        engine.memory.add_message(new_id, msg.role, msg.text, details=msg.details)
    return new_id, last


def regenerate_last(engine, conversation_id: str, effort=None) -> dict:
    """Regenerate the answer to the last user message.

    Memory has no delete-message API, so regeneration happens in a
    branched conversation (history before the last question + a fresh
    answer); the original conversation keeps its answer untouched.
    """
    from .reasoning import Effort
    new_id, last = _branch_before_last_user(engine, conversation_id, "↻")
    response = engine.respond(last.text, effort=effort or Effort.AUTO,
                              conversation_id=new_id)
    return {"conversation_id": new_id, "question": last.text,
            "response": response}


def edit_last_user_message(engine, conversation_id: str, new_text: str,
                           effort=None) -> dict:
    """Edit the last user message and resend it (in a branch, see above)."""
    from .reasoning import Effort
    new_text = (new_text or "").strip()
    if not new_text:
        raise ValueError("edited message must not be empty")
    new_id, last = _branch_before_last_user(engine, conversation_id, "✎")
    response = engine.respond(new_text, effort=effort or Effort.AUTO,
                              conversation_id=new_id)
    return {"conversation_id": new_id, "question": new_text,
            "previous_question": last.text, "response": response}


# ----------------------------------------------------- template/NCI board
TEMPLATE_GOAL = 7_000_000


def bar(value: float, maximum: float, width: int = 20) -> str:
    """Proportional text bar, e.g. '██████░░░░' (dashboard rendering)."""
    if maximum <= 0:
        return "░" * width
    filled = max(0, min(width, round(width * value / maximum)))
    return "█" * filled + "░" * (width - filled)


def context_window_data(engine, conversation_id=None) -> dict:
    """Measured context window for dashboard/GUI (run 19)."""
    from .measure import measure_context_window
    return measure_context_window(
        engine, conversation_id=conversation_id).as_dict()


def format_context_window(engine, conversation_id=None) -> str:
    from .measure import (format_context_report,
                          measure_context_window)
    return format_context_report(measure_context_window(
        engine, conversation_id=conversation_id))


def dashboard_data(engine) -> dict:
    """Everything the dashboard shows: counts, shares, NCI profile."""
    from .nci import profile_for_engine
    stats = library_stats(engine)
    profile = profile_for_engine(engine)
    total = stats["templates"] or 1
    return {
        "stats": stats,
        "nci": {"knowledge": profile.knowledge,
                "relationships": profile.relationships,
                "algorithms": profile.algorithms,
                "inference": profile.inference,
                "language": profile.language,
                "composite": profile.composite},
        "goal": TEMPLATE_GOAL,
        "goal_percent": 100.0 * stats["templates"] / TEMPLATE_GOAL,
        "language_shares": {lang: 100.0 * count / total
                            for lang, count in stats["languages"].items()},
        "domain_shares": {domain: 100.0 * count / total
                          for domain, count in stats["domains"].items()},
        "context": context_window_data(engine),
    }


def format_dashboard(engine) -> str:
    """Template/NCI dashboard as text with proportional bars."""
    data = dashboard_data(engine)
    stats, nci = data["stats"], data["nci"]
    lines = [
        "LIA 2.0 dashboard",
        f"Templates: {stats['templates']:,} / {data['goal']:,} "
        f"({data['goal_percent']:.2f}% of goal) "
        f"{bar(stats['templates'], data['goal'])}",
        f"Knowledge facts: {stats['facts']:,} · conversations: "
        f"{stats['conversations']} · messages: {stats['messages']} · "
        f"long-term entries: {stats['long_term']}",
        "",
        f"NCI composite: {nci['composite']:.1f} / 100 "
        f"{bar(nci['composite'], 100)}",
    ]
    for label, key in (("K knowledge", "knowledge"),
                       ("R relationships", "relationships"),
                       ("A algorithms", "algorithms"),
                       ("I inference", "inference"),
                       ("L language", "language")):
        lines.append(f"  {label:<16} {nci[key]:5.1f} "
                     f"{bar(nci[key], 100)}")
    lines += ["", "Templates by language:"]
    top_lang = max(stats["languages"].values(), default=0)
    for lang, count in stats["languages"].items():
        lines.append(f"  {lang:<4} {count:>8,} "
                     f"({data['language_shares'][lang]:4.1f}%) "
                     f"{bar(count, top_lang)}")
    lines += ["", "Top domains:"]
    top_domain = max(stats["domains"].values(), default=0)
    for domain, count in list(stats["domains"].items())[:12]:
        lines.append(f"  {domain:<22} {count:>8,} "
                     f"({data['domain_shares'][domain]:4.1f}%) "
                     f"{bar(count, top_domain)}")
    return "\n".join(lines)


# ============================================================ file inputs
# Mega run 12: real file input system (Claude Code / Codex style).
# Everything is bounded (size, file count, depth, context chars),
# binary-safe, and pure logic so CLI/GUI/tests share it.
_CODE_EXTS = {
    ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".jsx": "JavaScript", ".java": "Java",
    ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".hpp": "C++",
    ".cs": "C#", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
    ".php": "PHP", ".swift": "Swift", ".kt": "Kotlin", ".kts": "Kotlin",
    ".sql": "SQL", ".html": "HTML", ".css": "CSS", ".sh": "Bash",
    ".bash": "Bash", ".lua": "Lua", ".r": "R", ".m": "MATLAB",
    ".hs": "Haskell", ".scala": "Scala", ".pl": "Perl",
    ".asm": "Assembly", ".s": "Assembly", ".dart": "Dart",
    ".vue": "Vue", ".ps1": "PowerShell", ".bat": "Batch",
}
_DATA_EXTS = {".json", ".csv", ".tsv", ".xml", ".yaml", ".yml",
              ".toml", ".ini", ".cfg", ".env.example"}
_SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv",
              ".idea", ".vscode", "dist", "build", ".mypy_cache",
              ".pytest_cache", "target", ".next"}


def classify_file(name: str) -> dict:
    """Classify a filename: kind (code/markdown/data/text/config/
    other), language name and extension."""
    path = Path(str(name))
    ext = path.suffix.lower()
    if ext in _CODE_EXTS:
        kind, language = "code", _CODE_EXTS[ext]
    elif ext in {".md", ".markdown", ".rst"}:
        kind, language = "markdown", "Markdown"
    elif ext in _DATA_EXTS:
        kind, language = "data", ext[1:].upper()
    elif ext in {".txt", ".log", ".text"} or path.name in {
            "LICENSE", "README", "CHANGELOG", "Makefile", "Dockerfile"}:
        kind, language = "text", "Text"
    elif ext in {".gitignore", ".editorconfig"} or \
            path.name.startswith("."):
        kind, language = "config", "Config"
    else:
        kind, language = "other", ext[1:].upper() or "Unknown"
    return {"kind": kind, "language": language, "extension": ext}


def is_probably_binary(data: bytes) -> bool:
    """Heuristic binary detection: NUL bytes or many control chars."""
    if not data:
        return False
    sample = data[:8192]
    if b"\x00" in sample:
        return True
    control = sum(1 for b in sample
                  if b < 9 or 13 < b < 32)
    return control / len(sample) > 0.30


def decode_bytes(data: bytes) -> tuple[str, str]:
    """Decode with encoding fallback; returns (text, encoding)."""
    for encoding in ("utf-8-sig", "utf-8", "cp1250", "latin-1"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace"), "latin-1"


def read_text_file(path: str | Path, max_bytes: int = 1_048_576) -> dict:
    """Safely read a text/code file with a hard size bound.

    Raises FileNotFoundError / IsADirectoryError / ValueError
    (binary). Oversized files are truncated, never loaded whole.
    """
    target = Path(path).expanduser()
    # Secret-file policy (run 14 checker): file inputs must never
    # read credentials into the conversation/archive.
    _name = target.name.lower()
    _parts = {p.lower() for p in target.parts}
    if (_name in {".env", "id_rsa", "id_ed25519", "id_ecdsa",
                  ".netrc", "credentials", "credentials.json"}
            or _name.startswith(".env.")
            or _name.endswith((".pem", ".key", ".p12", ".pfx"))
            or ".ssh" in _parts or ".aws" in _parts
            or ".gnupg" in _parts):
        raise ValueError(
            f"refusing to read a secret/credential file: {target.name}")
    if not target.exists():
        raise FileNotFoundError(f"file not found: {target}")
    if target.is_dir():
        raise IsADirectoryError(f"is a directory: {target}")
    size = target.stat().st_size
    with target.open("rb") as handle:
        data = handle.read(max(1, int(max_bytes)) + 1)
    truncated = len(data) > max_bytes or size > max_bytes
    data = data[:max_bytes]
    if is_probably_binary(data):
        raise ValueError(f"binary file not supported as text: "
                         f"{target.name}")
    text, encoding = decode_bytes(data)
    info = classify_file(target.name)
    lines = text.splitlines()
    return {
        "path": str(target), "name": target.name,
        "kind": info["kind"], "language": info["language"],
        "extension": info["extension"], "size_bytes": size,
        "encoding": encoding, "text": text, "truncated": truncated,
        "lines": len(lines), "chars": len(text),
        "words": len(text.split()),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def file_outline(text: str, name: str = "") -> list[dict]:
    """Outline of a document/code file: headings, defs, classes."""
    outline = []
    info = classify_file(name or "file.txt")
    for number, line in enumerate((text or "").splitlines(), 1):
        stripped = line.strip()
        match = re.match(r"(#{1,6})\s+(.+)", stripped)
        if match:
            outline.append({"line": number, "kind": "heading",
                            "level": len(match.group(1)),
                            "title": match.group(2).strip()})
            continue
        match = re.match(
            r"(?:async\s+)?def\s+(\w+)|class\s+(\w+)|"
            r"function\s+(\w+)|(?:public|private|protected|static|"
            r"final|\s)+[\w<>\[\]]+\s+(\w+)\s*\(", stripped)
        if match and info["kind"] == "code":
            title = next(g for g in match.groups() if g)
            outline.append({"line": number, "kind": "symbol",
                            "level": 1, "title": title})
    return outline


def summarize_text(text: str, max_sentences: int = 5) -> dict:
    """Extractive summary: headings, key sentences, key lines, stats.

    Sentences are scored by content-word frequency (classic
    extractive summarization, fully deterministic). Code files get
    their outline + TODOs as key lines instead of prose sentences.
    """
    text = text or ""
    headings = [item["title"] for item in file_outline(text, "doc.md")
                if item["kind"] == "heading"]
    sentences = [s.strip() for s in re.split(
        r"(?<=[.!?])\s+|\n{2,}", text) if len(s.strip()) > 25]
    freq = Counter(w for w in re.findall(r"[^\W\d_]{3,}",
                                          text.lower(), re.UNICODE))
    def score(sentence: str) -> float:
        words = re.findall(r"[^\W\d_]{3,}", sentence.lower(),
                           re.UNICODE)
        return (sum(freq[w] for w in words) / max(1, len(words))
                if words else 0.0)
    ranked = sorted(range(len(sentences)),
                    key=lambda i: -score(sentences[i]))
    chosen = sorted(ranked[:max(1, max_sentences)])
    summary = " ".join(" ".join(sentences[i].split())
                       for i in chosen)[:2000]
    todos = extract_todos(text)
    key_lines = [line.strip()[:160] for line in text.splitlines()
                 if line.strip() and (
                     line.strip().startswith(("#", "- ", "* "))
                     or "TODO" in line or "FIXME" in line)][:12]
    return {"summary": summary, "headings": headings[:20],
            "key_lines": key_lines, "todos": todos,
            "stats": text_stats(text)}


def summarize_file(path: str | Path,
                   max_bytes: int = 1_048_576) -> dict:
    """Read + summarize one file (see read_text_file bounds)."""
    loaded = read_text_file(path, max_bytes=max_bytes)
    result = summarize_text(loaded["text"])
    result.update({key: loaded[key] for key in (
        "path", "name", "kind", "language", "size_bytes", "lines",
        "words", "truncated", "encoding")})
    result["outline"] = file_outline(loaded["text"], loaded["name"])
    return result


def analyze_code_text(text: str, name: str = "code.py") -> dict:
    """Static code analysis. Python via ast (never executed);
    other languages via explicit pattern counts."""
    info = classify_file(name)
    lines = (text or "").splitlines()
    result = {
        "language": info["language"], "lines": len(lines),
        "blank_lines": sum(1 for line in lines if not line.strip()),
        "comment_lines": sum(1 for line in lines
                             if line.strip().startswith(
                                 ("#", "//", "--", "/*", "*"))),
        "functions": [], "classes": [], "imports": [],
        "todos": extract_todos(text), "syntax_ok": None,
        "syntax_error": None, "branch_count": 0,
    }
    if info["language"] == "Python":
        try:
            tree = ast.parse(text)
            result["syntax_ok"] = True
        except SyntaxError as exc:
            result["syntax_ok"] = False
            result["syntax_error"] = f"line {exc.lineno}: {exc.msg}"
            return result
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
                result["functions"].append({
                    "name": node.name, "line": node.lineno,
                    "args": [a.arg for a in node.args.args],
                    "async": isinstance(node, ast.AsyncFunctionDef),
                    "decorators": len(node.decorator_list)})
            elif isinstance(node, ast.ClassDef):
                result["classes"].append({
                    "name": node.name, "line": node.lineno,
                    "methods": sum(
                        1 for item in node.body
                        if isinstance(item, (ast.FunctionDef,
                                             ast.AsyncFunctionDef))),
                    "bases": len(node.bases)})
            elif isinstance(node, ast.Import):
                result["imports"] += [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                result["imports"].append(
                    ("." * node.level) + (node.module or ""))
            elif isinstance(node, (ast.If, ast.For, ast.While,
                                   ast.Try, ast.BoolOp,
                                   ast.IfExp, ast.comprehension)):
                result["branch_count"] += 1
        result["docstring"] = bool(ast.get_docstring(tree))
    else:
        result["functions"] = [
            {"name": m.group(1), "line": text[:m.start()].count("\n") + 1,
             "args": [], "async": False, "decorators": 0}
            for m in re.finditer(
                r"(?:function|func|fn|def)\s+(\w+)\s*\(", text)]
        result["classes"] = [
            {"name": m.group(1), "line": text[:m.start()].count("\n") + 1,
             "methods": 0, "bases": 0}
            for m in re.finditer(r"\bclass\s+(\w+)", text)]
        result["imports"] = re.findall(
            r"^\s*(?:import|#include|using|require)\s+<?([\w./-]+)",
            text, re.MULTILINE)
        result["branch_count"] = len(re.findall(
            r"\b(if|for|while|switch|case|catch)\b", text))
    result["imports"] = sorted(set(result["imports"]))
    return result


def analyze_file(path: str | Path,
                 max_bytes: int = 1_048_576) -> dict:
    """Kind-aware file analysis: code / JSON / CSV / Markdown / text."""
    loaded = read_text_file(path, max_bytes=max_bytes)
    text, kind = loaded["text"], loaded["kind"]
    result = {key: loaded[key] for key in (
        "path", "name", "kind", "language", "size_bytes", "lines",
        "words", "chars", "truncated", "encoding", "sha256")}
    if kind == "code":
        result["code"] = analyze_code_text(text, loaded["name"])
    elif loaded["extension"] == ".json":
        checked = json_validate(text)
        result["json"] = checked
        if checked["ok"] and isinstance(checked.get("value"), dict):
            result["json"]["top_keys"] = list(
                checked["value"])[:30]
        elif checked["ok"] and isinstance(checked.get("value"), list):
            result["json"]["items"] = len(checked["value"])
        result["json"].pop("value", None)
    elif loaded["extension"] in {".csv", ".tsv"}:
        delimiter = "\t" if loaded["extension"] == ".tsv" else ","
        rows = list(csv.reader(io.StringIO(text),
                               delimiter=delimiter))
        result["table"] = {
            "rows": max(0, len(rows) - 1),
            "columns": len(rows[0]) if rows else 0,
            "header": rows[0] if rows else []}
    elif kind == "markdown":
        result["markdown"] = {
            "headings": [item["title"] for item in
                         file_outline(text, loaded["name"])],
            "links": extract_links(text),
            "code_blocks": len(extract_code_blocks(text)),
            "todos": extract_todos(text)}
    result["summary"] = summarize_text(text)["summary"]
    return result


def format_file_analysis(analysis: dict) -> str:
    """Render analyze_file/summarize_file output as readable text."""
    lines = [f"File: {analysis['name']} "
             f"({analysis.get('language', '?')}, "
             f"{analysis.get('kind', '?')})",
             f"Size: {analysis.get('size_bytes', 0):,} B · "
             f"{analysis.get('lines', 0)} lines · "
             f"{analysis.get('words', 0)} words"
             + (" · TRUNCATED" if analysis.get("truncated") else "")]
    code = analysis.get("code")
    if code:
        if code["syntax_ok"] is False:
            lines.append(f"Syntax error: {code['syntax_error']}")
        elif code["syntax_ok"]:
            lines.append("Syntax: OK (parsed, not executed)")
        lines.append(f"Functions: {len(code['functions'])} · "
                     f"classes: {len(code['classes'])} · "
                     f"imports: {', '.join(code['imports']) or 'none'}"
                     f" · branches: {code['branch_count']}")
        for func in code["functions"][:15]:
            lines.append(f"  def {func['name']}"
                         f"({', '.join(func['args'])}) "
                         f"@line {func['line']}")
        for cls in code["classes"][:10]:
            lines.append(f"  class {cls['name']} @line {cls['line']} "
                         f"({cls['methods']} methods)")
    if analysis.get("json"):
        info = analysis["json"]
        lines.append("JSON: " + ("valid" if info["ok"]
                                 else f"invalid ({info['error']})"))
        if info.get("top_keys"):
            lines.append("Top keys: " + ", ".join(info["top_keys"]))
        if "items" in info:
            lines.append(f"Items: {info['items']}")
    if analysis.get("table"):
        table = analysis["table"]
        lines.append(f"Table: {table['rows']} rows × "
                     f"{table['columns']} columns; header: "
                     + ", ".join(table["header"]))
    if analysis.get("markdown"):
        md = analysis["markdown"]
        lines.append("Headings: " + ("; ".join(md["headings"][:10])
                                     or "none"))
        lines.append(f"Links: {len(md['links'])} · code blocks: "
                     f"{md['code_blocks']} · TODOs: {len(md['todos'])}")
    if analysis.get("summary"):
        lines += ["", "Summary:", analysis["summary"]]
    return "\n".join(lines)


def scan_project(root: str | Path, max_files: int = 500,
                 max_depth: int = 6,
                 include_hidden: bool = False) -> dict:
    """Bounded project folder scan (tree, languages, entry points)."""
    base = Path(root).expanduser()
    if not base.exists():
        raise FileNotFoundError(f"folder not found: {base}")
    if not base.is_dir():
        raise NotADirectoryError(f"not a folder: {base}")
    files, total_bytes, truncated = [], 0, False
    for dirpath, dirnames, filenames in os.walk(base):
        depth = len(Path(dirpath).relative_to(base).parts)
        dirnames[:] = sorted(
            d for d in dirnames if d not in _SKIP_DIRS
            and (include_hidden or not d.startswith("."))
            and depth < max_depth)
        for filename in sorted(filenames):
            if not include_hidden and filename.startswith("."):
                continue
            if len(files) >= max_files:
                truncated = True
                break
            full = Path(dirpath) / filename
            try:
                size = full.stat().st_size
            except OSError:
                continue
            info = classify_file(filename)
            files.append({
                "path": str(full.relative_to(base)),
                "size_bytes": size, "kind": info["kind"],
                "language": info["language"]})
            total_bytes += size
        if truncated:
            break
    languages = Counter(f["language"] for f in files)
    kinds = Counter(f["kind"] for f in files)
    entry_names = {"main.py", "app.py", "index.js", "index.html",
                   "main.rs", "main.go", "Program.cs", "README.md",
                   "pyproject.toml", "package.json", "Cargo.toml"}
    return {
        "root": str(base), "files": files, "file_count": len(files),
        "total_bytes": total_bytes, "truncated": truncated,
        "languages": dict(languages.most_common()),
        "kinds": dict(kinds.most_common()),
        "largest": sorted(files, key=lambda f: -f["size_bytes"])[:5],
        "entry_points": [f["path"] for f in files
                         if Path(f["path"]).name in entry_names],
    }


def format_project_scan(scan: dict, max_tree: int = 60) -> str:
    lines = [f"Project: {scan['root']}",
             f"Files: {scan['file_count']}"
             + (" (scan truncated)" if scan["truncated"] else "")
             + f" · total {scan['total_bytes']:,} B",
             "Languages: " + ", ".join(
                 f"{name} {count}"
                 for name, count in scan["languages"].items()),
             "Entry points: " + (", ".join(scan["entry_points"])
                                  or "none found"),
             "", "Tree:"]
    lines += [f"- {item['path']} ({item['size_bytes']:,} B)"
              for item in scan["files"][:max_tree]]
    if scan["file_count"] > max_tree:
        lines.append(f"… and {scan['file_count'] - max_tree} more")
    return "\n".join(lines)


def project_context(root: str | Path, max_chars: int = 20000,
                    max_files: int = 500) -> str:
    """Project context block for a prompt: scan + key file excerpts."""
    scan = scan_project(root, max_files=max_files)
    parts = [format_project_scan(scan, max_tree=80)]
    base = Path(root).expanduser()
    for relative in scan["entry_points"][:4]:
        try:
            loaded = read_text_file(base / relative,
                                    max_bytes=65536)
        except (OSError, ValueError):
            continue
        excerpt = loaded["text"][:3000]
        parts.append(f"\n--- {relative} ---\n{excerpt}")
    context = "\n".join(parts)
    if len(context) > max_chars:
        context = context[:max_chars] + "\n[project context truncated]"
    return context


def attach_file_context(prompt: str, attachments: list,
                        max_chars: int = 20000) -> str:
    """Build a prompt with bounded attached-file context blocks.

    ``attachments`` items are read_text_file dicts or plain paths.
    """
    blocks, used = [], 0
    for item in attachments or []:
        loaded = item if isinstance(item, dict) else \
            read_text_file(item)
        header = (f"[Attached file: {loaded['name']} "
                  f"({loaded.get('language', 'Text')}, "
                  f"{loaded.get('lines', 0)} lines)]")
        body = loaded["text"]
        room = max_chars - used - len(header) - 2
        if room <= 0:
            blocks.append(header + "\n[omitted: context budget full]")
            continue
        if len(body) > room:
            body = body[:room] + "\n[file truncated to context budget]"
        blocks.append(header + "\n```\n" + body + "\n```")
        used += len(header) + len(body) + 8
    if not blocks:
        return prompt
    return "\n\n".join(blocks) + "\n\nUser request:\n" + prompt


class AttachmentStore:
    """Stateful attachment list for GUI/CLI (bounded, deduped)."""

    def __init__(self, max_files: int = 10,
                 max_bytes_each: int = 1_048_576) -> None:
        self.max_files = max(1, int(max_files))
        self.max_bytes_each = max(1024, int(max_bytes_each))
        from .workbench import Workbench
        self.workbench = Workbench()
        self._items: list[dict] = []

    def add(self, path: str | Path) -> dict:
        loaded = read_text_file(path, max_bytes=self.max_bytes_each)
        self.workbench.pending = None
        self._items = [item for item in self._items
                       if item["path"] != loaded["path"]]
        if len(self._items) >= self.max_files:
            raise ValueError(
                f"attachment limit reached ({self.max_files})")
        self._items.append(loaded)
        return loaded

    def remove(self, name_or_path: str) -> bool:
        before = len(self._items)
        self.workbench.pending = None
        self._items = [item for item in self._items
                       if item["name"] != name_or_path
                       and item["path"] != name_or_path]
        return len(self._items) != before

    def clear(self) -> int:
        count = len(self._items)
        self._items = []
        self.workbench.pending = None
        return count

    def list(self) -> list[dict]:
        return [{key: item[key] for key in (
            "path", "name", "kind", "language", "size_bytes", "lines",
            "truncated")} for item in self._items]

    def __len__(self) -> int:
        return len(self._items)

    def context_prompt(self, prompt: str,
                       max_chars: int = 20000) -> str:
        return attach_file_context(prompt, self._items,
                                   max_chars=max_chars)

    def review_python(self) -> str:
        """Review the attached snapshots without executing or rereading files."""
        reports = []
        for item in self._items:
            if not item["name"].lower().endswith((".py", ".pyw")):
                continue
            reports.append(f"**{item['name']}**")
            if item["truncated"]:
                reports.append("Skipped partial file. Attach a smaller complete module.")
                continue
            try:
                tree = ast.parse(item["text"])
            except (SyntaxError, ValueError, RecursionError) as exc:
                reports.append(f"Parse error: {exc}")
                continue
            findings = []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for default in node.args.defaults + node.args.kw_defaults:
                        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                            findings.append(f"L{default.lineno} {node.name}: mutable default shared between calls. Use None and initialize inside.")
                elif isinstance(node, ast.ExceptHandler) and node.type is None:
                    findings.append(f"L{node.lineno}: bare except also catches interrupts. Catch specific exceptions.")
                elif isinstance(node, ast.Compare) and any(
                        isinstance(op, (ast.Eq, ast.NotEq)) and
                        any(isinstance(v, ast.Constant) and v.value is None for v in (a, b))
                        for a, op, b in zip([node.left] + node.comparators, node.ops, node.comparators)):
                    findings.append(f"L{node.lineno}: use is None or is not None for identity.")
            reports.extend(findings[:30] or ["No mutable literal defaults, bare excepts or None equality checks found."])
            if len(findings) > 30:
                reports.append(f"{len(findings)-30} more findings omitted.")
        return ("Static Python review · no code executed\n\n" + "\n\n".join(reports)
                if reports else "Attach a Python file (.py) and run /review.")

    def format_list(self) -> str:
        if not self._items:
            return "No files attached. Use /attach <path>."
        lines = [f"Attached files ({len(self._items)}):"]
        lines += [f"- {item['name']} ({item['language']}, "
                  f"{item['lines']} lines, {item['size_bytes']:,} B)"
                  for item in self._items]
        return "\n".join(lines)


def make_edit_proposal(path: str | Path, new_text: str) -> dict:
    """Unified-diff edit proposal for a file (does not write)."""
    loaded = read_text_file(path, max_bytes=4_194_304)
    diff = "\n".join(difflib.unified_diff(
        loaded["text"].splitlines(), (new_text or "").splitlines(),
        fromfile=loaded["name"], tofile=loaded["name"] + " (proposed)",
        lineterm=""))
    added = sum(1 for line in diff.splitlines()
                if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff.splitlines()
                  if line.startswith("-")
                  and not line.startswith("---"))
    return {"path": loaded["path"], "diff": diff, "added": added,
            "removed": removed, "changed": bool(diff)}


def replace_in_file_proposal(path: str | Path, old: str, new: str,
                             count: int = 0) -> dict:
    """Proposal replacing exact text occurrences (does not write)."""
    if not old:
        raise ValueError("search text must not be empty")
    loaded = read_text_file(path, max_bytes=4_194_304)
    occurrences = loaded["text"].count(old)
    if occurrences == 0:
        raise ValueError(f"text not found in {loaded['name']}: {old!r}")
    proposed = loaded["text"].replace(
        old, new, count if count > 0 else -1)
    result = make_edit_proposal(path, proposed)
    result["occurrences"] = occurrences
    result["new_text"] = proposed
    return result


def write_text_file_atomic(path: str | Path, text: str,
                           backup: bool = True) -> dict:
    """Atomically write a text file, keeping a .bak backup."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    backup_path = None
    if backup and target.exists():
        backup_path = target.with_suffix(target.suffix + ".bak")
        backup_path.write_bytes(target.read_bytes())
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, target)
    return {"path": str(target), "bytes": len(text.encode("utf-8")),
            "backup": str(backup_path) if backup_path else None}


def grep_files(root: str | Path, pattern: str, max_hits: int = 50,
               max_files: int = 500, regex: bool = False) -> list[dict]:
    """Bounded literal/regex search across a project folder."""
    if not pattern:
        raise ValueError("search pattern must not be empty")
    matcher = re.compile(pattern if regex else re.escape(pattern),
                         re.IGNORECASE)
    scan = scan_project(root, max_files=max_files)
    hits = []
    base = Path(root).expanduser()
    for item in scan["files"]:
        if item["kind"] == "other":
            continue
        try:
            loaded = read_text_file(base / item["path"],
                                    max_bytes=524288)
        except (OSError, ValueError):
            continue
        for number, line in enumerate(
                loaded["text"].splitlines(), 1):
            if matcher.search(line):
                hits.append({"path": item["path"], "line": number,
                             "text": line.strip()[:200]})
                if len(hits) >= max_hits:
                    return hits
    return hits


def format_grep_hits(hits: list[dict], pattern: str) -> str:
    if not hits:
        return f"No matches for '{pattern}'."
    lines = [f"{len(hits)} match(es) for '{pattern}':"]
    lines += [f"- {hit['path']}:{hit['line']}: {hit['text']}"
              for hit in hits]
    return "\n".join(lines)


# ============================================================ text tools
# Mega run 12 small real features: each is pure, deterministic and
# unit-tested (see tests/test_mega12_app.py). No placeholders.
def text_stats(text: str) -> dict:
    text = text or ""
    words = text.split()
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    return {"chars": len(text), "chars_no_spaces":
            len(text.replace(" ", "").replace("\n", "")),
            "words": len(words), "lines": len(text.splitlines()),
            "sentences": len(sentences),
            "paragraphs": len([p for p in text.split("\n\n")
                               if p.strip()]),
            "avg_word_length": round(
                sum(len(w) for w in words) / len(words), 2)
            if words else 0.0,
            "reading_minutes": round(len(words) / 200, 2)}


def word_frequency(text: str, limit: int = 20,
                   min_length: int = 3) -> list[tuple]:
    words = [w.lower() for w in re.findall(r"[^\W\d_]+", text or "",
                                           re.UNICODE)
             if len(w) >= min_length]
    return Counter(words).most_common(limit)


def count_syllables(word: str) -> int:
    word = re.sub(r"[^a-zà-ž]", "",
                  unicodedata.normalize("NFKD", (word or "").lower()))
    word = "".join(c for c in word if not unicodedata.combining(c))
    if not word:
        return 0
    groups = re.findall(r"[aeiouy]+", word)
    count = len(groups)
    if word.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def readability_score(text: str) -> dict:
    """Flesch reading-ease approximation + grade estimate."""
    words = re.findall(r"[^\W\d_]+", text or "", re.UNICODE)
    sentences = max(1, len([s for s in re.split(r"[.!?]+", text or "")
                            if s.strip()]))
    if not words:
        return {"flesch": 0.0, "grade": 0.0, "label": "empty"}
    syllables = sum(count_syllables(w) for w in words)
    flesch = 206.835 - 1.015 * (len(words) / sentences) \
        - 84.6 * (syllables / len(words))
    grade = 0.39 * (len(words) / sentences) \
        + 11.8 * (syllables / len(words)) - 15.59
    label = ("very easy" if flesch >= 80 else "easy" if flesch >= 60
             else "medium" if flesch >= 40 else "hard")
    return {"flesch": round(flesch, 1), "grade": round(max(0.0, grade), 1),
            "label": label, "words": len(words),
            "sentences": sentences}


def extract_links(text: str) -> list[str]:
    return re.findall(r"https?://[^\s)\]\"'<>]+", text or "")


def extract_emails(text: str) -> list[str]:
    return sorted(set(re.findall(
        r"[\w.+-]+@[\w-]+\.[\w.-]+", text or "")))


def extract_dates(text: str) -> list[str]:
    return re.findall(
        r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\.\s?\d{1,2}\.\s?\d{4}|"
        r"\d{1,2}/\d{1,2}/\d{4})\b", text or "")


def extract_todos(text: str) -> list[dict]:
    found = []
    for number, line in enumerate((text or "").splitlines(), 1):
        match = re.search(r"\b(TODO|FIXME|XXX|HACK)\b[:\s]*(.*)",
                          line)
        if match:
            found.append({"line": number, "tag": match.group(1),
                          "text": match.group(2).strip()[:160]})
    return found


def extract_hashtags(text: str) -> list[str]:
    return re.findall(r"#(\w+)", text or "", re.UNICODE)


def extract_mentions(text: str) -> list[str]:
    return re.findall(r"(?<!\w)@(\w+)", text or "", re.UNICODE)


def extract_numbers(text: str) -> list[float]:
    values = []
    for raw in re.findall(r"-?\d+(?:[.,]\d+)?", text or ""):
        try:
            values.append(float(raw.replace(",", ".")))
        except ValueError:
            pass
    return values


def extract_code_blocks(text: str) -> list[dict]:
    return [{"language": lang or "text", "code": code}
            for lang, code in re.findall(
                r"```(\w*)\n(.*?)```", text or "", re.DOTALL)]


def keyword_extract(text: str, limit: int = 10) -> list[str]:
    stop = {"the", "and", "for", "with", "that", "this", "from",
            "je", "su", "ako", "pre", "pri", "ale", "alebo", "nie"}
    return [word for word, _ in word_frequency(text, limit * 3)
            if word not in stop][:limit]


def markdown_table(rows: list, headers: list | None = None) -> str:
    rows = [[str(cell).replace("|", "\\|") for cell in row]
            for row in rows]
    if headers is None:
        if not rows:
            return ""
        headers, rows = rows[0], rows[1:]
    headers = [str(h).replace("|", "\\|") for h in headers]
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        padded = (row + [""] * len(headers))[:len(headers)]
        lines.append("| " + " | ".join(padded) + " |")
    return "\n".join(lines)


def csv_to_markdown(csv_text: str, delimiter: str = ",") -> str:
    rows = list(csv.reader(io.StringIO(csv_text or ""),
                           delimiter=delimiter))
    return markdown_table(rows) if rows else ""


def json_validate(text: str) -> dict:
    try:
        value = json.loads(text)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc), "value": None}
    return {"ok": True, "error": None, "value": value,
            "type": type(value).__name__}


def json_format(text: str, indent: int = 2, sort_keys: bool = False) -> str:
    checked = json_validate(text)
    if not checked["ok"]:
        raise ValueError(f"invalid JSON: {checked['error']}")
    return json.dumps(checked["value"], indent=indent,
                      sort_keys=sort_keys, ensure_ascii=False)


def slugify(text: str) -> str:
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", text or "")
        if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def case_convert(text: str, style: str) -> str:
    text = text or ""
    words = re.findall(r"[^\W_]+", text, re.UNICODE)
    style = style.lower()
    if style == "upper":
        return text.upper()
    if style == "lower":
        return text.lower()
    if style == "title":
        return text.title()
    if style == "sentence":
        return text[:1].upper() + text[1:].lower() if text else text
    if style == "snake":
        return "_".join(w.lower() for w in words)
    if style == "kebab":
        return "-".join(w.lower() for w in words)
    if style == "camel":
        return (words[0].lower() + "".join(
            w.capitalize() for w in words[1:])) if words else ""
    if style == "pascal":
        return "".join(w.capitalize() for w in words)
    if style == "constant":
        return "_".join(w.upper() for w in words)
    raise ValueError("style must be upper|lower|title|sentence|snake|"
                     "kebab|camel|pascal|constant")


def dedupe_lines(text: str, case_sensitive: bool = False) -> str:
    seen, kept = set(), []
    for line in (text or "").splitlines():
        key = line if case_sensitive else line.lower()
        if key not in seen:
            seen.add(key)
            kept.append(line)
    return "\n".join(kept)


def sort_lines(text: str, reverse: bool = False,
               numeric: bool = False) -> str:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    if numeric:
        def key(line):
            numbers = extract_numbers(line)
            return numbers[0] if numbers else float("inf")
        lines.sort(key=key, reverse=reverse)
    else:
        lines.sort(key=str.lower, reverse=reverse)
    return "\n".join(lines)


def wrap_text(text: str, width: int = 80) -> str:
    return "\n".join(textwrap.fill(paragraph, width=max(10, width))
                     for paragraph in (text or "").split("\n"))


def truncate_text(text: str, max_chars: int = 200,
                  ellipsis: str = "…") -> str:
    text = text or ""
    if len(text) <= max_chars:
        return text
    cut = text[:max(0, max_chars - len(ellipsis))]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut + ellipsis


def diff_texts(old: str, new: str, context: int = 3) -> dict:
    diff = "\n".join(difflib.unified_diff(
        (old or "").splitlines(), (new or "").splitlines(),
        fromfile="before", tofile="after", lineterm="",
        n=max(0, context)))
    return {"diff": diff,
            "added": sum(1 for line in diff.splitlines()
                         if line.startswith("+")
                         and not line.startswith("+++")),
            "removed": sum(1 for line in diff.splitlines()
                           if line.startswith("-")
                           and not line.startswith("---")),
            "similarity": round(difflib.SequenceMatcher(
                None, old or "", new or "").ratio(), 4)}


def similarity_ratio(first: str, second: str) -> float:
    return round(difflib.SequenceMatcher(
        None, first or "", second or "").ratio(), 4)


def strip_markdown(text: str) -> str:
    result = re.sub(r"```\w*\n|```", "", text or "")
    result = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", result)
    result = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", result)
    result = re.sub(r"^#{1,6}\s+", "", result, flags=re.MULTILINE)
    result = re.sub(r"(\*\*|__|\*|_|`)", "", result)
    return result.strip()


def color_convert(value: str) -> dict:
    """Convert #rrggbb / rgb(r,g,b) to hex, rgb and hsl forms."""
    text = (value or "").strip().lower()
    match = re.fullmatch(r"#?([0-9a-f]{6})", text)
    if match:
        raw = match.group(1)
        red, green, blue = (int(raw[i:i + 2], 16) for i in (0, 2, 4))
    else:
        match = re.fullmatch(
            r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", text)
        if not match:
            raise ValueError("use #rrggbb or rgb(r,g,b)")
        red, green, blue = (int(g) for g in match.groups())
        if max(red, green, blue) > 255:
            raise ValueError("rgb values must be 0..255")
    hue, lightness, saturation = colorsys.rgb_to_hls(
        red / 255, green / 255, blue / 255)
    return {"hex": f"#{red:02x}{green:02x}{blue:02x}",
            "rgb": (red, green, blue),
            "hsl": (round(hue * 360), round(saturation * 100),
                    round(lightness * 100))}


def timestamp_convert(value) -> dict:
    """Epoch seconds <-> ISO 8601 (UTC), both directions."""
    if isinstance(value, (int, float)) or str(value).strip().replace(
            ".", "", 1).replace("-", "", 1).isdigit():
        epoch = float(value)
        moment = datetime.fromtimestamp(epoch, tz=timezone.utc)
        return {"epoch": epoch, "iso": moment.isoformat(),
                "utc": moment.strftime("%Y-%m-%d %H:%M:%S UTC")}
    text = str(value).strip().replace("Z", "+00:00")
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return {"epoch": moment.timestamp(), "iso": moment.isoformat(),
            "utc": moment.astimezone(timezone.utc).strftime(
                "%Y-%m-%d %H:%M:%S UTC")}


def password_strength(password: str) -> dict:
    """Heuristic strength score 0..100 with concrete feedback."""
    password = password or ""
    checks = {
        "length>=8": len(password) >= 8,
        "length>=12": len(password) >= 12,
        "lowercase": any(c.islower() for c in password),
        "uppercase": any(c.isupper() for c in password),
        "digit": any(c.isdigit() for c in password),
        "symbol": any(not c.isalnum() for c in password),
        "no_common": password.lower() not in {
            "password", "123456", "qwerty", "heslo", "letmein"},
    }
    score = round(100 * sum(checks.values()) / len(checks))
    label = ("weak" if score < 40 else "medium" if score < 70
             else "strong" if score < 90 else "excellent")
    return {"score": score, "label": label, "checks": checks,
            "missing": [name for name, ok in checks.items() if not ok]}


_UNIT_FACTORS = {  # to base unit per family
    "mm": ("length", 0.001), "cm": ("length", 0.01),
    "m": ("length", 1.0), "km": ("length", 1000.0),
    "in": ("length", 0.0254), "ft": ("length", 0.3048),
    "mi": ("length", 1609.344),
    "g": ("mass", 0.001), "kg": ("mass", 1.0),
    "t": ("mass", 1000.0), "lb": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125),
    "b": ("data", 1.0), "kb": ("data", 1024.0),
    "mb": ("data", 1024.0 ** 2), "gb": ("data", 1024.0 ** 3),
    "tb": ("data", 1024.0 ** 4),
    "s": ("time", 1.0), "min": ("time", 60.0),
    "h": ("time", 3600.0), "day": ("time", 86400.0),
    "ml": ("volume", 0.001), "l": ("volume", 1.0),
}


def unit_convert(value: float, from_unit: str, to_unit: str) -> float:
    """Length/mass/data/time/volume + temperature conversion."""
    source, target = from_unit.lower(), to_unit.lower()
    temps = {"c", "f", "k"}
    if source in temps and target in temps:
        celsius = {"c": value, "f": (value - 32) * 5 / 9,
                   "k": value - 273.15}[source]
        return {"c": celsius, "f": celsius * 9 / 5 + 32,
                "k": celsius + 273.15}[target]
    if source not in _UNIT_FACTORS or target not in _UNIT_FACTORS:
        raise ValueError(f"unknown unit: {from_unit} or {to_unit}")
    fam_a, factor_a = _UNIT_FACTORS[source]
    fam_b, factor_b = _UNIT_FACTORS[target]
    if fam_a != fam_b:
        raise ValueError(f"cannot convert {fam_a} to {fam_b}")
    return value * factor_a / factor_b


def base64_encode(text: str) -> str:
    return base64.b64encode((text or "").encode("utf-8")).decode()


def base64_decode(text: str) -> str:
    return base64.b64decode((text or "").strip(),
                            validate=True).decode("utf-8")


def url_encode(text: str) -> str:
    return urllib.parse.quote(text or "", safe="")


def url_decode(text: str) -> str:
    return urllib.parse.unquote(text or "")


def hash_text(text: str, algorithm: str = "sha256") -> str:
    if algorithm not in {"md5", "sha1", "sha256", "sha512"}:
        raise ValueError("algorithm must be md5|sha1|sha256|sha512")
    return hashlib.new(algorithm, (text or "").encode()).hexdigest()


def generate_uuid() -> str:
    return str(uuid.uuid4())


_ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
          (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
          (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def to_roman(number: int) -> str:
    if not 1 <= int(number) <= 3999:
        raise ValueError("roman numerals support 1..3999")
    number, out = int(number), ""
    for value, symbol in _ROMAN:
        while number >= value:
            out += symbol
            number -= value
    return out


def from_roman(text: str) -> int:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100,
              "D": 500, "M": 1000}
    total, previous = 0, 0
    for char in reversed((text or "").strip().upper()):
        if char not in values:
            raise ValueError(f"invalid roman numeral: {text}")
        value = values[char]
        total += -value if value < previous else value
        previous = max(previous, value)
    if not total or to_roman(total) != (text or "").strip().upper():
        raise ValueError(f"invalid roman numeral: {text}")
    return total


def percentage(part: float, whole: float) -> float:
    if whole == 0:
        raise ValueError("whole must not be zero")
    return round(100.0 * part / whole, 4)


def is_palindrome(text: str) -> bool:
    folded = slugify(text).replace("-", "")
    return bool(folded) and folded == folded[::-1]


def caesar_cipher(text: str, shift: int = 3) -> str:
    out = []
    for char in text or "":
        if char.isalpha() and char.isascii():
            base = ord("A") if char.isupper() else ord("a")
            out.append(chr((ord(char) - base + shift) % 26 + base))
        else:
            out.append(char)
    return "".join(out)


_MORSE = {"a": ".-", "b": "-...", "c": "-.-.", "d": "-..", "e": ".",
          "f": "..-.", "g": "--.", "h": "....", "i": "..", "j": ".---",
          "k": "-.-", "l": ".-..", "m": "--", "n": "-.", "o": "---",
          "p": ".--.", "q": "--.-", "r": ".-.", "s": "...", "t": "-",
          "u": "..-", "v": "...-", "w": ".--", "x": "-..-",
          "y": "-.--", "z": "--..", "0": "-----", "1": ".----",
          "2": "..---", "3": "...--", "4": "....-", "5": ".....",
          "6": "-....", "7": "--...", "8": "---..", "9": "----."}


def morse_encode(text: str) -> str:
    return " / ".join(
        " ".join(_MORSE.get(char, "?") for char in word.lower())
        for word in (text or "").split())


def morse_decode(code: str) -> str:
    reverse = {value: key for key, value in _MORSE.items()}
    return " ".join(
        "".join(reverse.get(part, "?") for part in word.split())
        for word in (code or "").split(" / "))


def initials(name: str) -> str:
    return "".join(word[0].upper() for word in (name or "").split()
                   if word)


def format_bytes(size: float) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024 or unit == "TB":
            return f"{value:.1f} {unit}" if unit != "B" \
                else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"  # pragma: no cover


def format_duration(seconds: float) -> str:
    seconds = int(max(0, seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


TOOLS = {
    "count": "word/char/sentence stats: /count <text>",
    "slug": "URL slug: /slug <text>",
    "case": "case convert: /case snake|camel|... <text>",
    "json": "validate + pretty-print JSON: /json <text>",
    "hash": "SHA-256 hash: /hash <text>",
    "b64": "Base64 encode: /b64 <text> · /unb64 <text>",
    "color": "color convert: /color #rrggbb",
    "ts": "timestamp convert: /ts <epoch|ISO>",
    "unit": "unit convert: /unit 5 km mi",
    "password": "password strength: /password <text>",
    "roman": "roman numerals: /roman 2026 or /roman MMXXVI",
    "uuid": "generate a UUID: /uuid",
    "links": "extract links/emails/dates: /links <text>",
    "todo": "extract TODO/FIXME: /todo <text>",
    "readability": "readability score: /readability <text>",
}


def format_tools() -> str:
    lines = ["LIA text tools (also /review /file /files /project /attach "
             "/grep /settings /set):"]
    lines += [f"- /{name}: {desc}" for name, desc in TOOLS.items()]
    return "\n".join(lines)


# ------------------------------------------------- shared slash commands
APP_COMMANDS = ("patch", "savecopy", "discard", "symbols", "findtext", "review", "file", "files", "project", "attach", "attachments",
                "detach", "grep", "outline", "summarize", "analyze",
                "tools", "settings", "set") + tuple(TOOLS) + ("unb64",)


def parse_app_command(text: str) -> dict | None:
    """Parse an app slash command, or None if it is not one."""
    stripped = (text or "").strip()
    if not stripped.startswith("/"):
        return None
    command, _, rest = stripped[1:].partition(" ")
    command = command.lower()
    if command not in APP_COMMANDS:
        return None
    return {"command": command, "argument": rest.strip()}


def handle_app_command(text: str, settings: dict | None = None,
                       attachments: AttachmentStore | None = None,
                       settings_path: str | Path | None = None):
    """Execute an app slash command; return (reply, settings) or None.

    Shared by CLI and GUI so both expose identical file/tool/settings
    behaviour. ``settings`` is returned (possibly updated by /set).
    File paths may contain spaces: the whole argument is the path.
    """
    parsed = parse_app_command(text)
    if parsed is None:
        return None
    command, arg = parsed["command"], parsed["argument"]
    clean = validate_settings(settings or {})
    store = attachments if attachments is not None else AttachmentStore()
    try:
        if command == "patch":
            return store.workbench.preview(store._items, arg), clean
        if command == "savecopy":
            return store.workbench.save(store._items, arg), clean
        if command == "discard":
            store.workbench.pending = None
            return "Proposal discarded.", clean
        if command in {"symbols", "findtext"}:
            from .workbench import navigate
            if command == "findtext" and not arg:
                return "Use /findtext search terms", clean
            return navigate(store._items, arg if command == "findtext" else ""), clean
        if command == "review":
            return store.review_python(), clean
        if command == "tools":
            return format_tools(), clean
        if command == "file":
            if not arg:
                return "Use /file <path> to analyze a file.", clean
            return format_file_analysis(analyze_file(
                arg, max_bytes=clean["file_max_kb"] * 1024)), clean
        if command in {"summarize", "analyze"}:
            if not arg:
                return f"Use /{command} <path>.", clean
            if command == "summarize":
                found = summarize_file(
                    arg, max_bytes=clean["file_max_kb"] * 1024)
                headings = "; ".join(found["headings"][:8]) or "none"
                return (f"{found['name']}: {found['lines']} lines, "
                        f"{found['words']} words\nHeadings: {headings}"
                        f"\nSummary: {found['summary'] or '(no prose)'}"
                        ), clean
            return format_file_analysis(analyze_file(
                arg, max_bytes=clean["file_max_kb"] * 1024)), clean
        if command == "outline":
            if not arg:
                return "Use /outline <path>.", clean
            loaded = read_text_file(
                arg, max_bytes=clean["file_max_kb"] * 1024)
            items = file_outline(loaded["text"], loaded["name"])
            if not items:
                return f"No outline items in {loaded['name']}.", clean
            return "\n".join(
                f"{'  ' * (item['level'] - 1)}- {item['title']} "
                f"(line {item['line']})" for item in items), clean
        if command in {"files", "project"}:
            root = arg or "."
            scan = scan_project(
                root, max_files=clean["project_max_files"],
                include_hidden=clean["project_include_hidden"])
            return format_project_scan(scan), clean
        if command == "attach":
            if not arg:
                return "Use /attach <path>.", clean
            store.max_bytes_each = clean["file_max_kb"] * 1024
            loaded = store.add(arg)
            note = (f"Attached {loaded['name']} "
                    f"({loaded['language']}, {loaded['lines']} lines). "
                    f"It will be included as context in your next "
                    f"messages.")
            if clean["attach_auto_summarize"]:
                summary = summarize_text(loaded["text"])["summary"]
                if summary:
                    note += f"\nSummary: {summary[:500]}"
            return note, clean
        if command == "attachments":
            return store.format_list(), clean
        if command == "detach":
            if not arg or arg == "all":
                return f"Detached {store.clear()} file(s).", clean
            return (f"Detached {arg}." if store.remove(arg)
                    else f"No attachment named {arg}."), clean
        if command == "grep":
            if not arg:
                return ("Use /grep <pattern> or "
                        "/grep <pattern> :: <folder>."), clean
            pattern, sep, folder = arg.partition("::")
            hits = grep_files(folder.strip() if sep else ".",
                              pattern.strip(),
                              max_files=clean["project_max_files"])
            return format_grep_hits(hits, pattern.strip()), clean
        if command == "settings":
            return format_settings(clean, section=arg or None), clean
        if command == "set":
            key, sep, value = arg.partition(" ")
            if not sep or not value.strip():
                return ("Use /set <key> <value>. See /settings.",
                        clean)
            clean = set_setting_value(clean, key.strip(),
                                      value.strip())
            if settings_path is not None:
                save_settings(settings_path, clean)
            return f"{key.strip()} = {clean[key.strip()]}", clean
        # --- text tools ---
        if command == "count":
            stats = text_stats(arg)
            return (f"{stats['words']} words · {stats['chars']} chars "
                    f"· {stats['sentences']} sentences · "
                    f"{stats['lines']} lines · reading "
                    f"~{stats['reading_minutes']} min"), clean
        if command == "slug":
            return slugify(arg), clean
        if command == "case":
            style, _, rest = arg.partition(" ")
            return case_convert(rest, style), clean
        if command == "json":
            return json_format(arg), clean
        if command == "hash":
            return hash_text(arg), clean
        if command == "b64":
            return base64_encode(arg), clean
        if command == "unb64":
            return base64_decode(arg), clean
        if command == "color":
            found = color_convert(arg)
            return (f"{found['hex']} · rgb{found['rgb']} · "
                    f"hsl{found['hsl']}"), clean
        if command == "ts":
            found = timestamp_convert(arg)
            return f"epoch {found['epoch']} · {found['utc']}", clean
        if command == "unit":
            parts = arg.split()
            if len(parts) != 3:
                return "Use /unit <value> <from> <to>, e.g. /unit 5 km mi", clean
            value = unit_convert(float(parts[0]), parts[1], parts[2])
            return f"{parts[0]} {parts[1]} = {value:.6g} {parts[2]}", clean
        if command == "password":
            found = password_strength(arg)
            return (f"Strength: {found['score']}/100 "
                    f"({found['label']}); missing: "
                    f"{', '.join(found['missing']) or 'nothing'}"), clean
        if command == "roman":
            if arg.strip().isdigit():
                return to_roman(int(arg)), clean
            return str(from_roman(arg)), clean
        if command == "uuid":
            return generate_uuid(), clean
        if command == "links":
            return (f"Links: {extract_links(arg)}\n"
                    f"Emails: {extract_emails(arg)}\n"
                    f"Dates: {extract_dates(arg)}"), clean
        if command == "todo":
            todos = extract_todos(arg)
            return ("\n".join(f"line {t['line']}: {t['tag']} "
                              f"{t['text']}" for t in todos)
                    or "No TODO/FIXME found."), clean
        if command == "readability":
            found = readability_score(arg)
            return (f"Flesch {found['flesch']} ({found['label']}), "
                    f"grade ~{found['grade']}"), clean
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        return f"Error: {exc}", clean
    return None  # pragma: no cover - APP_COMMANDS is exhaustive
