"""General multi-project feature-upgrade and modification engine for Cofriend Code.

Inspects the actual files in the open project, chains multiple requested
features cleanly onto an evolving in-memory snapshot, and emits one combined,
idempotent UpgradePlan whose edits always go through ProjectSpace review and
folder permissions. Zero placeholder stubs; every generated JS/Python patch is
real, runnable code.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
import re

from .deliberation import Turn
from .reasoning import Effort
from .small_programs import extra_program


@dataclass(frozen=True)
class UpgradePlan:
    title: str
    summary: str
    tasks: list[tuple[str, str]]
    edits: list[tuple[str, str, str]]  # (rel_path, new_body, note)


_NAMED_COLORS = {
    "red": "#ef4444",
    "crimson": "#dc2626",
    "orange": "#f97316",
    "amber": "#f59e0b",
    "gold": "#eab308",
    "yellow": "#facc15",
    "lime": "#84cc16",
    "green": "#22c55e",
    "emerald": "#10b981",
    "teal": "#14b8a6",
    "cyan": "#06b6d4",
    "sky": "#38bdf8",
    "blue": "#3b82f6",
    "indigo": "#6366f1",
    "purple": "#a855f7",
    "violet": "#8b5cf6",
    "pink": "#ec4899",
    "rose": "#f43f5e",
    "neon": "#39ff14",
    "white": "#f8fafc",
    "black": "#090d16",
    "slate": "#334155",
    "dark": "#0f172a",
}

_AUDIO_HELPER = """  let audioCtx = null;
  function playTone(freq, dur, type) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!audioCtx) audioCtx = new AC();
      const osc = audioCtx.createOscillator(), gain = audioCtx.createGain();
      osc.type = type || "triangle";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.06, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
      osc.connect(gain); gain.connect(audioCtx.destination);
      osc.start(); osc.stop(audioCtx.currentTime + dur);
    } catch (_) {}
  }"""


def _read_text(project, name: str) -> str | None:
    if name not in getattr(project, "files", ()):
        return None
    try:
        return project.read(name).body
    except Exception:
        return None


def _snapshot(project) -> dict[str, str]:
    out: dict[str, str] = {}
    for name in list(getattr(project, "files", ()))[:120]:
        body = _read_text(project, name)
        if body is not None:
            out[name] = body
    return out


def _detect_kind(files: dict[str, str]) -> str:
    html = files.get("index.html", "")
    js = files.get("game.js", "")
    app_js = files.get("app.js", "")
    if "Storm Arena 2D" in html or ("storm" in js and "bots" in js and "bullets" in js):
        return "arena"
    if "Neon Snake 2D" in html or ("placeFood" in js and "nextDir" in js and "snake" in js):
        return "snake"
    if "Raycaster 3D" in html or ("isWall" in js and "MAP" in js and "orbs" in js):
        return "raycaster"
    if "Kanban Board" in html or ("data-kform" in html and "addCard" in app_js):
        return "kanban"
    if "card-grid" in html and "add-form" in html and app_js:
        return "webapp"
    return "generic"


def _resolve_color(raw: str) -> str | None:
    val = raw.strip().lower()
    if re.fullmatch(r"#[0-9a-f]{3}|#[0-9a-f]{6}", val):
        return val
    return _NAMED_COLORS.get(val)


def _clamp(n: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, n))


# ---------------------------------------------------------------------------
# Generic file / text / CSS / function helpers (ANY open project)
# ---------------------------------------------------------------------------

def _starter_for_path(rel_path: str) -> str:
    p = Path(rel_path)
    stem = re.sub(r"[^a-zA-Z0-9_]", "_", p.stem) or "module"
    ext = p.suffix.lower()
    if ext == ".py":
        return (
            f'"""Module {p.name}."""\n\n'
            "from __future__ import annotations\n\n\n"
            f"def {stem}(value: str) -> str:\n"
            '    cleaned = value.strip()\n'
            '    return cleaned if cleaned else "default"\n'
        )
    if ext in (".js", ".mjs"):
        return (
            f"export function {stem}(value) {{\n"
            '  return String(value ?? "").trim();\n'
            "}\n"
        )
    if ext == ".ts":
        return (
            f"export function {stem}(value: string): string {{\n"
            "  return value.trim();\n"
            "}\n"
        )
    if ext == ".html":
        title = p.stem.replace("-", " ").replace("_", " ").title() or "Page"
        return (
            "<!doctype html>\n"
            '<html lang="en">\n'
            "<head>\n"
            '  <meta charset="utf-8">\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"  <title>{title}</title>\n"
            "</head>\n"
            "<body>\n"
            f"  <main><h1>{title}</h1></main>\n"
            "</body>\n"
            "</html>\n"
        )
    if ext == ".css":
        return (
            ":root {\n  --accent: #3b82f6;\n}\n"
            "body {\n  margin: 0;\n  font-family: system-ui, sans-serif;\n}\n"
        )
    if ext == ".json":
        return "{\n}\n"
    if ext == ".md":
        title = p.stem.replace("-", " ").replace("_", " ").title() or "Notes"
        return f"# {title}\n\n"
    if ext == ".rs":
        return (
            f"pub fn {stem}(input: &str) -> &str {{\n"
            "    input.trim()\n"
            "}\n"
        )
    if ext in (".cpp", ".cc", ".cxx"):
        return (
            "#include <string>\n\n"
            f"std::string {stem}(const std::string& input) {{\n"
            "    return input;\n"
            "}\n"
        )
    if ext == ".c":
        return (
            "#include <stddef.h>\n\n"
            f"size_t {stem}(const char* s) {{\n"
            "    size_t n = 0;\n"
            "    if (!s) return 0;\n"
            "    while (s[n]) n++;\n"
            "    return n;\n"
            "}\n"
        )
    if ext == ".go":
        return (
            "package main\n\n"
            'import "strings"\n\n'
            f"func {stem.title().replace('_', '')}(s string) string {{\n"
            "    return strings.TrimSpace(s)\n"
            "}\n"
        )
    return ""


class _PlanBuilder:
    def __init__(self, project, files: dict[str, str]):
        self.project = project
        self.original = dict(files)
        self.files = dict(files)
        self.notes: dict[str, list[str]] = {}
        self.tasks: list[tuple[str, str]] = []
        self.summaries: list[str] = []
        self.created: set[str] = set()

    def set(self, path: str, body: str, note: str, *, create: bool = False) -> None:
        if create and path not in self.original:
            self.created.add(path)
        self.files[path] = body
        self.notes.setdefault(path, [])
        if note not in self.notes[path]:
            self.notes[path].append(note)

    def add_step(self, task: str, summary: str) -> None:
        if task not in [t for _, t in self.tasks]:
            self.tasks.append(("done", task))
        if summary not in self.summaries:
            self.summaries.append(summary)

    def build(self, title: str) -> UpgradePlan | None:
        edits: list[tuple[str, str, str]] = []
        for path, body in self.files.items():
            if path in self.created or body != self.original.get(path):
                note = " ".join(self.notes.get(path, [f"Update {path}."]))
                edits.append((path, body, note))
        if not edits:
            return None
        return UpgradePlan(
            title=title,
            summary="\n".join(self.summaries),
            tasks=self.tasks,
            edits=edits,
        )


def _apply_generic_ops(b: _PlanBuilder, raw: str, q: str, active_file: str | None) -> None:
    # 1. Create file
    m_create = re.search(
        r"\b(?:create|add|new|make)\s+(?:a\s+)?file\s+(?:called\s+|named\s+)?([a-zA-Z0-9_./-]+\.[a-zA-Z0-9]{1,8})\b",
        raw,
        re.I,
    )
    if m_create:
        rel = m_create.group(1).lstrip("/").replace("\\", "/")
        if ".." not in Path(rel).parts and rel not in b.files:
            body = _starter_for_path(rel)
            b.set(rel, body, f"Create {rel}.", create=True)
            b.add_step(f"Create {rel}", f"- Created **`{rel}`** with a clean starter implementation.")

    # 2. Replace literal text (in explicit file, active file, or across matching files)
    m_rep = re.search(
        r"\breplace\s+[\"']?([^\"'\n]+?)[\"']?\s+with\s+[\"']?([^\"'\n]+?)[\"']?(?:\s+in\s+([a-zA-Z0-9_./-]+\.[a-zA-Z0-9]{1,8}))?\s*$",
        raw.strip().rstrip(".!?"),
        re.I,
    )
    if m_rep:
        old, new, target = m_rep.group(1).strip(), m_rep.group(2).strip(), m_rep.group(3)
        if old and old != new:
            candidates = (
                [target]
                if target and target in b.files
                else ([active_file] if active_file in b.files and old in b.files[active_file] else list(b.files))
            )
            changed = []
            for path in candidates:
                if old in b.files[path]:
                    b.set(path, b.files[path].replace(old, new), f"Replace {old!r} with {new!r}.")
                    changed.append(path)
            if changed:
                joined = ", ".join(f"`{c}`" for c in changed[:5])
                b.add_step(
                    f"Replace '{old}' with '{new}'",
                    f"- Replaced **`{old}`** → **`{new}`** in {joined}.",
                )

    # 3. Change HTML title / heading / logo
    m_title = re.search(
        r"\b(?:change|set|rename|update)\s+(?:the\s+)?(?:title|name|game name|game title|heading)\s+(?:to|as)\s+[\"']?([^\"',\n]+?)[\"']?(?:\s+and\b|$)",
        raw.strip().rstrip(".!?"),
        re.I,
    )
    if m_title and "index.html" in b.files:
        new_title = re.sub(r"[<>\"'&]", "", m_title.group(1).strip())[:60]
        if new_title:
            html = b.files["index.html"]
            new_html = re.sub(r"<title>.*?</title>", f"<title>{new_title}</title>", html, count=1, flags=re.S)
            new_html = re.sub(r"<h1>.*?</h1>", f"<h1>{new_title}</h1>", new_html, count=1, flags=re.S)
            new_html = re.sub(
                r'(<a\s+class="logo"[^>]*>).*?(</a>)',
                rf"\1{new_title}\2",
                new_html,
                count=1,
                flags=re.S,
            )
            if new_html != html:
                b.set("index.html", new_html, f"Rename title and header to {new_title}.")
                b.add_step(f"Rename title to {new_title}", f"- Renamed project title & heading to **`{new_title}`**.")

    # 4. Change CSS accent color / background color
    m_accent = re.search(
        r"\b(?:change|set|update|make)\s+(?:the\s+)?(?:accent|primary|theme|brand)?\s*(?:color|colour|accent)\s+(?:to\s+)?(#[0-9a-fA-F]{3,6}|[a-zA-Z]+)\b",
        raw,
        re.I,
    )
    if m_accent and "style.css" in b.files:
        color = _resolve_color(m_accent.group(1))
        if color:
            css = b.files["style.css"]
            if "--accent:" in css:
                new_css = re.sub(r"--accent:\s*[^;}]+", f"--accent: {color}", css, count=1)
            else:
                new_css = f":root {{ --accent: {color} }}\n" + css
            if new_css != css:
                b.set("style.css", new_css, f"Set --accent to {color}.")
                b.add_step(f"Set accent color to {color}", f"- Updated `--accent` to **`{color}`** in `style.css`.")

    m_bg = re.search(
        r"\b(?:change|set|update)\s+(?:the\s+)?background(?:\s+color)?\s+(?:to\s+)?(#[0-9a-fA-F]{3,6}|[a-zA-Z]+)\b",
        raw,
        re.I,
    )
    if m_bg and "style.css" in b.files:
        color = _resolve_color(m_bg.group(1))
        if color:
            css = b.files["style.css"]
            rule = f"body {{ background: {color}; }}"
            if "body { background:" in css:
                new_css = re.sub(r"body\s*\{\s*background:\s*[^;}]+;\s*\}", rule, css, count=1)
            else:
                new_css = css.rstrip() + "\n" + rule + "\n"
            b.set("style.css", new_css, f"Set body background to {color}.")
            b.add_step(f"Set background to {color}", f"- Set page background to **`{color}`** in `style.css`.")

    # 5. Dark mode toggle (when absent)
    if re.search(r"\bdark mode\b|\btheme toggle\b", q) and "index.html" in b.files:
        html = b.files["index.html"]
        if 'id="theme"' not in html and "</nav>" in html:
            new_html = html.replace(
                "</nav>",
                '<button id="theme" type="button" aria-label="Toggle dark mode">Theme ◐</button></nav>',
                1,
            )
            b.set("index.html", new_html, "Add dark-mode toggle button.")
            target_js = "game.js" if "game.js" in b.files else ("app.js" if "app.js" in b.files else None)
            if target_js and 'getElementById("theme")' not in b.files[target_js]:
                snippet = (
                    '\n(() => { const t = document.getElementById("theme"); if (!t) return; '
                    't.onclick = () => document.documentElement.classList.toggle("dark"); })();\n'
                )
                b.set(target_js, b.files[target_js].rstrip() + snippet, "Wire dark-mode toggle.")
            b.add_step("Add dark mode toggle", "- Added a **Theme ◐** dark-mode toggle button and handler.")

    # 6. Add a real Python or JS utility function, class, state machine, or pipeline into active_file
    if active_file and active_file in b.files:
        ext = Path(active_file).suffix.lower()
        lang = "python" if ext == ".py" else ("javascript" if ext in (".js", ".mjs") else None)
        if lang:
            m_fn = re.search(
                r"\b(?:add|write|append|insert)\s+(?:a\s+)?(?:(python|js|javascript)\s+)?function\s+(?:for\s+|to\s+|called\s+)?([a-zA-Z0-9_ ]{2,40})",
                raw.strip().rstrip(".!?"),
                re.I,
            )
            added = False
            if m_fn and "taking" not in q and "that " not in q:
                topic = m_fn.group(2).strip().lower()
                ans = extra_program(topic, lang, {}, Turn(Effort.AUTO))
                if ans:
                    m_code = re.search(rf"```{lang}\s*\n(.*?)```", ans.text, flags=re.S)
                    if m_code:
                        code = m_code.group(1).strip()
                        valid = True
                        if lang == "python":
                            try:
                                ast.parse(code)
                            except SyntaxError:
                                valid = False
                        if valid and code not in b.files[active_file]:
                            b.set(
                                active_file,
                                b.files[active_file].rstrip() + "\n\n" + code + "\n",
                                f"Append {lang} helper for {topic}.",
                            )
                            b.add_step(
                                f"Add {topic} helper to {active_file}",
                                f"- Appended real **{lang}** function for **`{topic}`** into `{active_file}`.",
                            )
                            added = True
            if not added and re.search(r"\b(?:function|class|dataclass|state machine|pipeline)\b", q):
                from .code_synth import synthesize_code

                synth = synthesize_code(raw, lang)
                if synth:
                    sym, code, note = synth
                    if code.strip() not in b.files[active_file]:
                        b.set(
                            active_file,
                            b.files[active_file].rstrip() + "\n\n" + code.strip() + "\n",
                            f"Synthesize {sym} into {active_file}.",
                        )
                        b.add_step(
                            f"Synthesize {sym} in {active_file}",
                            f"- {note} Appended directly to `{active_file}`.",
                        )

    # 7. Arbitrary custom HUD stat counter (any HTML + JS project with .hud)
    m_stat = re.search(
        r"\b(?:add|create|include)\s+(?:a\s+)?([a-zA-Z][a-zA-Z0-9_ ]{1,24}?)\s+(?:counter|stat|meter|bar)(?:\s+(?:starting\s+at|at|=)\s+(-?\d+))?\b",
        raw,
        re.I,
    )
    if m_stat and "index.html" in b.files and 'class="hud"' in b.files["index.html"]:
        label = m_stat.group(1).strip().title()
        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
        init_val = int(m_stat.group(2)) if m_stat.group(2) else 0
        if slug and f"data-stat-{slug}" not in b.files["index.html"]:
            html = b.files["index.html"]
            span = f'<span data-stat-{slug}>{label} {init_val}</span>'
            html = html.replace('<button type="button" data-restart>', span + '\n          <button type="button" data-restart>', 1)
            b.set("index.html", html, f"Add custom HUD stat counter '{label}'.")
            target_js = "game.js" if "game.js" in b.files else ("app.js" if "app.js" in b.files else None)
            if target_js:
                snippet = (
                    f'\n(() => {{ window.__liaStats = window.__liaStats || {{}}; '
                    f'window.__liaStats["{slug}"] = {init_val}; '
                    f'const el = document.querySelector("[data-stat-{slug}]"); '
                    f'window.setStat_{slug} = v => {{ window.__liaStats["{slug}"] = v; if (el) el.textContent = "{label} " + v; }}; }})();\n'
                )
                b.set(target_js, b.files[target_js].rstrip() + snippet, f"Wire HUD stat '{label}'.")
            b.add_step(f"Add '{label}' HUD stat", f"- Added custom HUD stat **`{label}`** (initial `{init_val}`) with `window.setStat_{slug}(v)`.")

    # 8. Arbitrary custom keybind action on Arena game.js
    m_key = re.search(
        r"\bbind\s+key\s+([a-zA-Z])\s+to\s+(heal|restore hp|boost shield|shield|spawn loot|loot|teleport)(?:\s+(\d+))?\b",
        raw,
        re.I,
    )
    if m_key and "game.js" in b.files and "player" in b.files["game.js"]:
        key = m_key.group(1).lower()
        act = m_key.group(2).lower()
        amt = int(m_key.group(3)) if m_key.group(3) else 25
        marker = f"liaKey_{key}"
        js = b.files["game.js"]
        if marker not in js and '    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;' in js:
            if "heal" in act or "hp" in act:
                body = f'if (k === "{key}" && !over) {{ /* {marker} */ player.hp = Math.min(200, player.hp + {amt}); out.value = "Healed +{amt} HP!"; syncHud(); }}'
            elif "shield" in act:
                body = f'if (k === "{key}" && !over) {{ /* {marker} */ player.sh = Math.min(200, player.sh + {amt}); out.value = "+{amt} Shield!"; syncHud(); }}'
            elif "loot" in act:
                body = f'if (k === "{key}" && !over) {{ /* {marker} */ spawnLoot(3); out.value = "Spawned 3 loot crates!"; }}'
            else:
                body = f'if (k === "{key}" && !over) {{ /* {marker} */ player.x = clamp(storm.x + (Math.random()-0.5)*storm.r*0.8, 30, W-30); player.y = clamp(storm.y + (Math.random()-0.5)*storm.r*0.8, 30, H-30); out.value = "Teleported!"; }}'
            js = js.replace(
                '    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;',
                '    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;\n    ' + body,
                1,
            )
            b.set("game.js", js, f"Bind key {key.upper()} to {act}.")
            b.add_step(f"Bind key {key.upper()} → {act}", f"- Bound key **`{key.upper()}`** to **`{act}`**.")

    # 9. Arbitrary custom HTML section or interactive button
    m_sec = re.search(
        r"\b(?:add|create)\s+(?:a\s+)?section\s+(?:called|named|titled)\s+[\"']?([a-zA-Z0-9 _-]{2,40})[\"']?",
        raw,
        re.I,
    )
    if m_sec and "index.html" in b.files and "</main>" in b.files["index.html"]:
        sec_title = m_sec.group(1).strip()
        sec_id = re.sub(r"[^a-z0-9]+", "-", sec_title.lower()).strip("-") or "custom"
        html = b.files["index.html"]
        if f'id="{sec_id}"' not in html:
            section = f'    <section id="{sec_id}" class="widget">\n      <h2>{sec_title}</h2>\n      <p>{sec_title} section.</p>\n    </section>\n  </main>'
            b.set("index.html", html.replace("  </main>", section, 1), f"Add section '{sec_title}'.")
            b.add_step(f"Add '{sec_title}' section", f"- Added semantic HTML `<section id=\"{sec_id}\">` titled **`{sec_title}`**.")

    m_btn = re.search(
        r"\b(?:add|create)\s+(?:a\s+)?button\s+(?:called|named|labeled)\s+[\"']?([a-zA-Z0-9 _-]{2,32})[\"']?",
        raw,
        re.I,
    )
    if m_btn and "index.html" in b.files and "</main>" in b.files["index.html"]:
        btn_label = m_btn.group(1).strip()
        btn_id = "btn-" + (re.sub(r"[^a-z0-9]+", "-", btn_label.lower()).strip("-") or "action")
        html = b.files["index.html"]
        if f'id="{btn_id}"' not in html:
            markup = f'    <button type="button" id="{btn_id}">{btn_label}</button>\n  </main>'
            b.set("index.html", html.replace("  </main>", markup, 1), f"Add button '{btn_label}'.")
            target_js = "game.js" if "game.js" in b.files else ("app.js" if "app.js" in b.files else None)
            if target_js:
                snippet = f'\n(() => {{ const btn = document.getElementById("{btn_id}"); if (btn) btn.onclick = () => {{ const out = document.querySelector(".status, output"); if (out) out.value = "{btn_label} clicked"; }}; }})();\n'
                b.set(target_js, b.files[target_js].rstrip() + snippet, f"Wire click handler for '{btn_label}'.")
            b.add_step(f"Add '{btn_label}' button", f"- Added interactive button **`{btn_label}`** (`#{btn_id}`).")


# ---------------------------------------------------------------------------
# Storm Arena 2D upgrades
# ---------------------------------------------------------------------------

def _arena_abilities(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "shieldSurgeCd" in js:
        return
    anchor_vars = "let player, bots, bullets, loot, storm, elims, over, lastTime, fireCd;"
    anchor_reset = "    fireCd = 0;"
    anchor_hud = '    stEl.textContent = "Storm " + Math.round((storm.r / storm.maxR) * 100) + "%";'
    anchor_fire = """    if ((firing || keys.has(" ")) && fireCd <= 0) {
      shoot(player, mouse.x, mouse.y, "player");
      fireCd = 0.2;
    }"""
    anchor_draw = "    ctx.restore();\n    if (over) {"
    if not all(a in js for a in (anchor_vars, anchor_reset, anchor_hud, anchor_fire, anchor_draw)):
        return
    js = js.replace(
        anchor_vars,
        anchor_vars
        + "\n  let shieldSurgeCd = 0, stormNovaCd = 0, overdriveCd = 0, overdriveTime = 0, novaRing = null;\n"
        + '  const abEl = find("[data-abilities]");',
        1,
    )
    js = js.replace(
        anchor_reset,
        anchor_reset
        + "\n    shieldSurgeCd = 0; stormNovaCd = 0; overdriveCd = 0; overdriveTime = 0; novaRing = null;",
        1,
    )
    js = js.replace(
        anchor_hud,
        anchor_hud
        + '\n    if (abEl) abEl.textContent = "Q:" + (shieldSurgeCd > 0 ? Math.ceil(shieldSurgeCd) + "s" : "RDY")'
        + ' + " E:" + (stormNovaCd > 0 ? Math.ceil(stormNovaCd) + "s" : "RDY")'
        + ' + " R:" + (overdriveTime > 0 ? "ON" : (overdriveCd > 0 ? Math.ceil(overdriveCd) + "s" : "RDY"));',
        1,
    )
    js = js.replace(
        anchor_fire,
        """    shieldSurgeCd = Math.max(0, shieldSurgeCd - dt);
    stormNovaCd = Math.max(0, stormNovaCd - dt);
    overdriveCd = Math.max(0, overdriveCd - dt);
    overdriveTime = Math.max(0, overdriveTime - dt);
    if (novaRing) {
      novaRing.r += 260 * dt;
      novaRing.life -= dt;
      if (novaRing.life <= 0) novaRing = null;
    }
    if (keys.has("q") && shieldSurgeCd <= 0) {
      player.sh = Math.min(100, player.sh + 40);
      shieldSurgeCd = 8;
      out.value = "Shield Surge! +40 shield.";
    }
    if (keys.has("e") && stormNovaCd <= 0) {
      stormNovaCd = 7;
      novaRing = { x: player.x, y: player.y, r: 16, life: 0.45 };
      let hits = 0;
      for (const b of bots) {
        if (dist(player, b) <= 130) { damage(b, 45); hits++; }
      }
      out.value = "Storm Nova hit " + hits + (hits === 1 ? " bot." : " bots.");
    }
    if (keys.has("r") && overdriveCd <= 0) {
      overdriveTime = 4;
      overdriveCd = 12;
      out.value = "Rapid Overdrive! 2.5x fire rate for 4s.";
    }
    if ((firing || keys.has(" ")) && fireCd <= 0) {
      shoot(player, mouse.x, mouse.y, "player");
      fireCd = overdriveTime > 0 ? 0.08 : 0.2;
    }""",
        1,
    )
    js = js.replace(
        anchor_draw,
        """    ctx.restore();
    if (novaRing) {
      ctx.save();
      ctx.strokeStyle = "rgba(56,189,248," + Math.max(0, novaRing.life / 0.45).toFixed(2) + ")";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(novaRing.x, novaRing.y, novaRing.r, 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }
    if (over) {""",
        1,
    )
    b.set("game.js", js, "Add Q Shield Surge, E Storm Nova, and R Rapid Overdrive abilities.")
    html = b.files.get("index.html", "")
    if html and "data-abilities" not in html and "<span data-storm>" in html:
        b.set(
            "index.html",
            html.replace(
                '<span data-storm>Storm 100%</span>',
                '<span data-storm>Storm 100%</span>\n          <span data-abilities>Q:RDY E:RDY R:RDY</span>',
                1,
            ),
            "Add live ability cooldown HUD.",
        )
    b.add_step(
        "Add Q/E/R active abilities",
        "- **Abilities** (`Shift` dash already built in): `Q` Shield Surge (+40 shield, 8s cd), `E` Storm Nova (130px AoE 45 dmg + ring, 7s cd), `R` Rapid Overdrive (2.5× fire rate 4s, 12s cd).",
    )


def _arena_weapons(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "WEAPONS =" in js:
        return
    anchor_clamp = "  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));"
    anchor_shoot = """  function shoot(from, tx, ty, team) {
    const a = Math.atan2(ty - from.y, tx - from.x);
    bullets.push({
      x: from.x + Math.cos(a) * (from.r + 4),
      y: from.y + Math.sin(a) * (from.r + 4),
      vx: Math.cos(a) * 390,
      vy: Math.sin(a) * 390,
      team,
      life: 1.5
    });
  }"""
    anchor_dmg = "if (dist(bl, b) < b.r + 4) { damage(b, 26); hit = true; break; }"
    anchor_hud = '    stEl.textContent = "Storm " + Math.round((storm.r / storm.maxR) * 100) + "%";'
    anchor_key = '    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;'
    if not all(a in js for a in (anchor_clamp, anchor_shoot, anchor_dmg, anchor_hud, anchor_key)):
        return
    js = js.replace(
        anchor_clamp,
        anchor_clamp
        + """
  const WEAPONS = [
    { name: "Rifle", pellets: 1, spread: 0.03, speed: 410, dmg: 26, life: 1.5 },
    { name: "Shotgun", pellets: 5, spread: 0.34, speed: 350, dmg: 14, life: 0.7 },
    { name: "Sniper", pellets: 1, spread: 0.005, speed: 620, dmg: 60, life: 1.8 }
  ];
  let weaponIdx = 0;""",
        1,
    )
    js = js.replace(
        anchor_shoot,
        """  function shoot(from, tx, ty, team) {
    const base = Math.atan2(ty - from.y, tx - from.x);
    if (team === "player") {
      const w = WEAPONS[weaponIdx];
      for (let p = 0; p < w.pellets; p++) {
        const a = base + (Math.random() - 0.5) * w.spread;
        bullets.push({
          x: from.x + Math.cos(a) * (from.r + 4),
          y: from.y + Math.sin(a) * (from.r + 4),
          vx: Math.cos(a) * w.speed,
          vy: Math.sin(a) * w.speed,
          team,
          dmg: w.dmg,
          life: w.life
        });
      }
      return;
    }
    bullets.push({
      x: from.x + Math.cos(base) * (from.r + 4),
      y: from.y + Math.sin(base) * (from.r + 4),
      vx: Math.cos(base) * 390,
      vy: Math.sin(base) * 390,
      team,
      dmg: 11,
      life: 1.5
    });
  }""",
        1,
    )
    js = js.replace(
        anchor_dmg,
        "if (dist(bl, b) < b.r + 4) { damage(b, bl.dmg || 26); hit = true; break; }",
        1,
    )
    js = js.replace(
        anchor_hud,
        anchor_hud + '\n    const wpEl = find("[data-weapon]"); if (wpEl) wpEl.textContent = (weaponIdx + 1) + ":" + WEAPONS[weaponIdx].name;',
        1,
    )
    js = js.replace(
        anchor_key,
        anchor_key + '\n    if (k === "1" || k === "2" || k === "3") { weaponIdx = Number(k) - 1; out.value = "Equipped " + WEAPONS[weaponIdx].name + "."; }',
        1,
    )
    b.set("game.js", js, "Add 3-weapon loadout (1 Rifle, 2 Shotgun, 3 Sniper).")
    html = b.files.get("index.html", "")
    if html and "data-weapon" not in html and "<span data-storm>" in html:
        b.set(
            "index.html",
            html.replace(
                '<span data-storm>Storm 100%</span>',
                '<span data-storm>Storm 100%</span>\n          <span data-weapon>1:Rifle</span>',
                1,
            ),
            "Add weapon HUD readout.",
        )
    b.add_step(
        "Add 3-weapon loadout (1/2/3)",
        "- **Weapons**: `1` Rifle, `2` Shotgun (5-pellet spread), `3` Sniper (60 dmg fast slug) with live HUD readout.",
    )


def _arena_minimap(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "minimap" in js or "mx = W - mw - 12" in js:
        return
    anchor_draw = "    if (over) {"
    if anchor_draw not in js:
        return
    minimap_code = """    const mw = 114, mh = Math.round(mw * (H / W)), mx = W - mw - 12, my = 12;
    ctx.save();
    ctx.fillStyle = "rgba(15,23,42,0.75)"; ctx.fillRect(mx, my, mw, mh);
    ctx.strokeStyle = "rgba(148,163,184,0.6)"; ctx.lineWidth = 1; ctx.strokeRect(mx, my, mw, mh);
    ctx.strokeStyle = "#c4b5fd"; ctx.beginPath();
    ctx.arc(mx + (storm.x / W) * mw, my + (storm.y / H) * mh, (storm.r / W) * mw, 0, Math.PI * 2); ctx.stroke();
    for (const item of loot) {
      ctx.fillStyle = item.kind === "med" ? "#4ade80" : "#38bdf8";
      ctx.fillRect(mx + (item.x / W) * mw - 1, my + (item.y / H) * mh - 1, 2, 2);
    }
    for (const bot of bots) {
      ctx.fillStyle = "#f97316";
      ctx.fillRect(mx + (bot.x / W) * mw - 1.5, my + (bot.y / H) * mh - 1.5, 3, 3);
    }
    if (player.hp > 0) {
      ctx.fillStyle = "#facc15";
      ctx.beginPath(); ctx.arc(mx + (player.x / W) * mw, my + (player.y / H) * mh, 2.5, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
    if (over) {"""
    js = js.replace(anchor_draw, minimap_code, 1)
    b.set("game.js", js, "Add live corner tactical minimap.")
    b.add_step("Add corner tactical minimap", "- **Minimap**: live corner radar showing storm ring, loot crates, bots, and player.")


def _arena_killfeed(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "killFeed" in js:
        return
    anchor_clamp = "  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));"
    anchor_reset = "    elims = 0;"
    anchor_elim = "        elims++;"
    anchor_update = "    storm.r = Math.max(storm.minR, storm.r - 10 * dt);"
    anchor_draw = "    if (over) {"
    if not all(a in js for a in (anchor_clamp, anchor_reset, anchor_elim, anchor_update, anchor_draw)):
        return
    js = js.replace(anchor_clamp, anchor_clamp + "\n  let killFeed = [], streak = 0;", 1)
    js = js.replace(anchor_reset, anchor_reset + "\n    killFeed = []; streak = 0;", 1)
    js = js.replace(
        anchor_update,
        anchor_update + "\n    for (let i = killFeed.length - 1; i >= 0; i--) { killFeed[i].t -= dt; if (killFeed[i].t <= 0) killFeed.splice(i, 1); }",
        1,
    )
    js = js.replace(
        anchor_elim,
        anchor_elim
        + '\n        streak++; killFeed.unshift({ text: "Elim #" + elims + (streak >= 2 ? " (" + streak + "x streak!)" : ""), t: 3.5 }); if (killFeed.length > 4) killFeed.pop();',
        1,
    )
    js = js.replace(
        anchor_draw,
        """    if (killFeed.length) {
      ctx.save(); ctx.font = "bold 12px system-ui,sans-serif"; ctx.textAlign = "left";
      killFeed.forEach((entry, idx) => {
        ctx.fillStyle = "rgba(15,23,42,0.68)"; ctx.fillRect(12, 12 + idx * 22, 190, 18);
        ctx.fillStyle = "#fde047"; ctx.fillText(entry.text, 18, 25 + idx * 22);
      });
      ctx.restore();
    }
    if (over) {""",
        1,
    )
    b.set("game.js", js, "Add timed kill feed and streak banner.")
    b.add_step("Add kill feed & streak counter", "- **Kill Feed**: timed top-left elimination feed with streak callouts.")


def _arena_sound(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "function playTone(" in js:
        return
    anchor_clamp = "  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));"
    anchor_shoot = "  function shoot(from, tx, ty, team) {"
    anchor_elim = "        elims++;"
    anchor_pickup = "        loot.splice(i, 1);"
    anchor_win = '      out.value = "Victory Royale! " + elims + " elims. Click Restart to play again.";'
    if not all(a in js for a in (anchor_clamp, anchor_shoot, anchor_elim, anchor_pickup, anchor_win)):
        return
    js = js.replace(anchor_clamp, anchor_clamp + "\n" + _AUDIO_HELPER, 1)
    js = js.replace(anchor_shoot, anchor_shoot + '\n    if (team === "player") playTone(520, 0.06, "square");', 1)
    js = js.replace(anchor_elim, anchor_elim + '\n        playTone(220, 0.14, "sawtooth");', 1)
    js = js.replace(anchor_pickup, anchor_pickup + '\n        playTone(680, 0.1, "sine");', 1)
    js = js.replace(anchor_win, anchor_win + '\n      playTone(880, 0.28, "triangle");', 1)
    b.set("game.js", js, "Add Web Audio API sound effects.")
    b.add_step("Add Web Audio sound effects", "- **Sound**: zero-dependency Web Audio tones on shoot, pickup, elim, and victory.")


def _arena_pause(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "let paused =" in js:
        return
    anchor_update = "  function update(dt) {\n    if (over) return;"
    anchor_draw = "    if (over) {"
    anchor_key = '    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;'
    if not all(a in js for a in (anchor_update, anchor_draw, anchor_key)):
        return
    js = js.replace(anchor_update, "  let paused = false;\n  function update(dt) {\n    if (over || paused) return;", 1)
    js = js.replace(
        anchor_draw,
        """    if (paused && !over) {
      ctx.fillStyle = "rgba(15,23,42,0.58)"; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#f8fafc"; ctx.font = "bold 26px system-ui,sans-serif"; ctx.textAlign = "center";
      ctx.fillText("PAUSED · Press P to resume", W / 2, H / 2);
    }
    if (over) {""",
        1,
    )
    js = js.replace(anchor_key, anchor_key + '\n    if (k === "p" || e.key === "Escape") { paused = !paused; return; }', 1)
    b.set("game.js", js, "Add pause menu toggle (P / Escape).")
    b.add_step("Add pause menu (P / Escape)", "- **Pause**: toggle with `P` or `Escape` with a canvas overlay.")


def _arena_cover(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "const walls =" in js:
        return
    anchor_clamp = "  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));"
    anchor_bullet = "      let hit = bl.life <= 0 || bl.x < 0 || bl.x > W || bl.y < 0 || bl.y > H;"
    anchor_draw_loot = "    for (const item of loot) {"
    if not all(a in js for a in (anchor_clamp, anchor_bullet, anchor_draw_loot)):
        return
    js = js.replace(
        anchor_clamp,
        anchor_clamp
        + """
  const walls = [
    { x: 185, y: 120, w: 68, h: 20 },
    { x: 505, y: 120, w: 68, h: 20 },
    { x: 185, y: 320, w: 68, h: 20 },
    { x: 505, y: 320, w: 68, h: 20 }
  ];
  const hitWall = (x, y) => walls.some(w => x >= w.x && x <= w.x + w.w && y >= w.y && y <= w.y + w.h);""",
        1,
    )
    js = js.replace(anchor_bullet, anchor_bullet + "\n      if (!hit && hitWall(bl.x, bl.y)) hit = true;", 1)
    js = js.replace(
        anchor_draw_loot,
        """    for (const w of walls) {
      ctx.fillStyle = "#334155"; ctx.fillRect(w.x, w.y, w.w, w.h);
      ctx.strokeStyle = "#64748b"; ctx.lineWidth = 2; ctx.strokeRect(w.x, w.y, w.w, w.h);
    }
    for (const item of loot) {""",
        1,
    )
    b.set("game.js", js, "Add 4 bullet-blocking cover walls.")
    b.add_step("Add tactical cover walls", "- **Cover Walls**: 4 shaded blocks that block incoming bullets.")


def _arena_highscore(b: _PlanBuilder) -> None:
    js = b.files["game.js"]
    if "lia_arena_best" in js:
        return
    anchor_hud = '    alEl.textContent = "Alive " + (bots.length + (player.hp > 0 ? 1 : 0));'
    anchor_reset = "    elims = 0;"
    anchor_elim = "        elims++;"
    if not all(a in js for a in (anchor_hud, anchor_reset, anchor_elim)):
        return
    js = js.replace(
        anchor_reset,
        anchor_reset
        + '\n    let bestElims = 0;\n    try { bestElims = Number(localStorage.getItem("lia_arena_best") || 0); } catch (_) {}\n    window.__liaBest = bestElims;',
        1,
    )
    js = js.replace(
        anchor_elim,
        anchor_elim
        + '\n        if (elims > (window.__liaBest || 0)) { window.__liaBest = elims; try { localStorage.setItem("lia_arena_best", String(elims)); } catch (_) {} }',
        1,
    )
    js = js.replace(
        anchor_hud,
        anchor_hud
        + '\n    const bestEl = find("[data-best]"); if (bestEl) bestEl.textContent = "Best " + (window.__liaBest || 0);',
        1,
    )
    b.set("game.js", js, "Persist best eliminations in localStorage.")
    html = b.files.get("index.html", "")
    if html and "data-best" not in html and '<span data-elims>Elims 0</span>' in html:
        b.set(
            "index.html",
            html.replace(
                '<span data-elims>Elims 0</span>',
                '<span data-elims>Elims 0</span>\n          <span data-best>Best 0</span>',
                1,
            ),
            "Add Best HUD counter.",
        )
    b.add_step("Add localStorage high score", "- **High Score**: persists best eliminations in `localStorage` (`lia_arena_best`).")


def _arena_tune(b: _PlanBuilder, q: str) -> None:
    js = b.files["game.js"]
    html = b.files.get("index.html", "")
    # Bots count
    m_bots = re.search(r"\b(?:set\s+)?bots?\s+(?:to\s+)?(\d+)\b|\b(\d+)\s+bots?\b", q)
    target_bots = None
    if m_bots:
        target_bots = _clamp(int(m_bots.group(1) or m_bots.group(2)), 1, 100)
    elif re.search(r"\b(?:more bots|harder|more enemies|extra bots)\b", q):
        target_bots = 16
    elif re.search(r"\b(?:fewer bots|less bots|easier)\b", q):
        target_bots = 4
    if target_bots is not None:
        new_js = re.sub(r"for \(let i = 0; i < \d+; i\+\+\)", f"for (let i = 0; i < {target_bots}; i++)", js, count=1)
        new_js = re.sub(r"const ang = \(i / \d+\) \* Math\.PI \* 2;", f"const ang = (i / {target_bots}) * Math.PI * 2;", new_js, count=1)
        new_js = re.sub(r'"Survive the storm and outlast \d+ bots\."', f'"Survive the storm and outlast {target_bots} bots."', new_js, count=1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, f"Set AI bot count to {target_bots}.")
            if html:
                new_html = re.sub(r"Alive \d+", f"Alive {target_bots + 1}", html, count=1)
                new_html = re.sub(r"outlast \d+ bots\.", f"outlast {target_bots} bots.", new_html, count=1)
                if new_html != html:
                    html = new_html
                    b.set("index.html", html, f"Update alive counter for {target_bots} bots.")
            b.add_step(f"Set bot count to {target_bots}", f"- Tuned AI bot count to **`{target_bots}`**.")

    # Player HP
    m_hp = re.search(r"\b(?:set\s+)?(?:hp|health)\s+(?:to\s+)?(\d+)\b|\b(\d+)\s*(?:hp|health)\b", q)
    target_hp = _clamp(int(m_hp.group(1) or m_hp.group(2)), 20, 1000) if m_hp else (200 if re.search(r"\bmore (?:hp|health)\b", q) else None)
    if target_hp is not None:
        new_js = re.sub(r"(player = \{[^}]*\bhp:\s*)\d+", rf"\g<1>{target_hp}", js, count=1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, f"Set player HP to {target_hp}.")
            if html:
                b.set("index.html", re.sub(r"HP \d+", f"HP {target_hp}", html, count=1), f"Update initial HP HUD to {target_hp}.")
            b.add_step(f"Set player HP to {target_hp}", f"- Tuned starting player HP to **`{target_hp}`**.")

    # Player Shield
    m_sh = re.search(r"\b(?:set\s+)?shield\s+(?:to\s+)?(\d+)\b|\b(\d+)\s*shield\b", q)
    target_sh = _clamp(int(m_sh.group(1) or m_sh.group(2)), 0, 1000) if m_sh else (100 if re.search(r"\bmore shield\b", q) else None)
    if target_sh is not None:
        new_js = re.sub(r"(player = \{[^}]*\bsh:\s*)\d+", rf"\g<1>{target_sh}", js, count=1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, f"Set player shield to {target_sh}.")
            if html:
                b.set("index.html", re.sub(r"Shield \d+", f"Shield {target_sh}", html, count=1), f"Update initial shield HUD to {target_sh}.")
            b.add_step(f"Set player shield to {target_sh}", f"- Tuned starting player shield to **`{target_sh}`**.")

    # Player Speed
    if re.search(r"\b(?:faster|more speed|speed up)\b", q) and "storm" not in q and "fire" not in q:
        new_js = js.replace("290 : 165", "380 : 230", 1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, "Increase player movement and dash speed.")
            b.add_step("Increase player speed", "- Boosted move/dash speed (`165/290` → `230/380`).")
    elif re.search(r"\bslower\b", q) and "storm" not in q:
        new_js = js.replace("290 : 165", "220 : 120", 1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, "Reduce player movement speed.")
            b.add_step("Reduce player speed", "- Lowered move/dash speed (`165/290` → `120/220`).")

    # Storm speed
    if re.search(r"\bslower storm\b", q):
        new_js = js.replace("storm.r - 10 * dt", "storm.r - 4 * dt", 1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, "Slow down storm shrink rate.")
            b.add_step("Slow down storm", "- Slowed storm shrink rate (`10` → `4` px/s).")
    elif re.search(r"\bfaster storm\b", q):
        new_js = js.replace("storm.r - 10 * dt", "storm.r - 20 * dt", 1)
        if new_js != js:
            js = new_js
            b.set("game.js", js, "Speed up storm shrink rate.")
            b.add_step("Speed up storm", "- Sped up storm shrink rate (`10` → `20` px/s).")


# ---------------------------------------------------------------------------
# Neon Snake 2D upgrades
# ---------------------------------------------------------------------------

def _snake_upgrades(b: _PlanBuilder, q: str) -> None:
    all_up = bool(re.search(r"\b(?:upgrade everything|add everything|full upgrade|make it better)\b", q))
    js = b.files["game.js"]

    if all_up or re.search(r"\b(?:pause|esc)\b", q):
        if "let paused =" not in js and "  function step() {\n    if (!alive) return;" in js:
            js = js.replace("  function step() {\n    if (!alive) return;", "  let paused = false;\n  function step() {\n    if (!alive || paused) return;", 1)
            js = js.replace(
                '    const k = e.key.toLowerCase();',
                '    const k = e.key.toLowerCase();\n    if (k === "p" || e.key === "Escape") { paused = !paused; return; }',
                1,
            )
            b.set("game.js", js, "Add pause toggle (P / Escape).")
            b.add_step("Add pause toggle", "- **Pause**: press `P` or `Escape` to pause/resume.")

    if all_up or re.search(r"\b(?:sound|sfx|audio|music)\b", q):
        if "function playTone(" not in js and "  function placeFood()" in js:
            js = js.replace("  function placeFood()", _AUDIO_HELPER + "\n\n  function placeFood()", 1)
            js = js.replace("score += 1;", 'score += 1;\n      playTone(620, 0.08, "sine");', 1)
            js = js.replace("alive = false;", 'alive = false;\n      playTone(180, 0.22, "sawtooth");', 1)
            b.set("game.js", js, "Add Web Audio eat and game-over sounds.")
            b.add_step("Add sound effects", "- **Sound**: Web Audio chime on eat and buzz on game over.")

    if all_up or re.search(r"\b(?:high ?score|best ?score|localstorage|save|persist)\b", q):
        if "lia_snake_best" not in js and "best = 0" in js:
            js = js.replace(
                "best = 0",
                'best = (() => { try { return Number(localStorage.getItem("lia_snake_best") || 0); } catch (_) { return 0; } })()',
                1,
            )
            js = js.replace(
                "best = Math.max(best, score);",
                'best = Math.max(best, score);\n      try { localStorage.setItem("lia_snake_best", String(best)); } catch (_) {}',
                1,
            )
            b.set("game.js", js, "Persist best Snake score in localStorage.")
            b.add_step("Persist high score", "- **High Score**: saved across reloads via `localStorage` (`lia_snake_best`).")

    if re.search(r"\b(?:wrap|portal|no walls|through walls)\b", q):
        old_head = "const head = { x: snake[0].x + dir.x, y: snake[0].y + dir.y };"
        old_check = "if (head.x < 0 || head.y < 0 || head.x >= COLS || head.y >= ROWS || snake.some(s => s.x === head.x && s.y === head.y)) {"
        if old_head in js and old_check in js:
            js = js.replace(old_head, "const head = { x: (snake[0].x + dir.x + COLS) % COLS, y: (snake[0].y + dir.y + ROWS) % ROWS };", 1)
            js = js.replace(old_check, "if (snake.some(s => s.x === head.x && s.y === head.y)) {", 1)
            b.set("game.js", js, "Enable wrap-around portal edges.")
            b.add_step("Enable wrap-around edges", "- **Wrap Walls**: snake wraps around opposite edges instead of hitting walls.")

    if all_up or re.search(r"\b(?:boost|dash|turbo|abilities|ability|golden)\b", q):
        if "goldFood" not in js and "  function reset() {" in js:
            js = js.replace("  let snake, dir, nextDir, food, score,", "  let goldFood = null;\n  let snake, dir, nextDir, food, score,", 1)
            js = js.replace(
                "    food = placeFood();",
                "    food = placeFood();\n    goldFood = Math.random() < 0.5 ? placeFood() : null;",
                1,
            )
            js = js.replace(
                "    if (head.x === food.x && head.y === food.y) {",
                "    if (goldFood && head.x === goldFood.x && head.y === goldFood.y) { score += 3; goldFood = null; }\n    if (head.x === food.x && head.y === food.y) {",
                1,
            )
            js = js.replace(
                '    snake.forEach((seg, i) => {',
                '    if (goldFood) { ctx.fillStyle = "#facc15"; ctx.fillRect(goldFood.x * SIZE + 3, goldFood.y * SIZE + 3, SIZE - 6, SIZE - 6); }\n    snake.forEach((seg, i) => {',
                1,
            )
            b.set("game.js", js, "Add golden +3 bonus orb.")
            b.add_step("Add golden +3 bonus orb", "- **Bonus Ability/Food**: spawns a golden `+3` energy orb.")

    if re.search(r"\b(?:obstacles|walls|blocks|barriers)\b", q) and "no walls" not in q:
        if "const obstacles =" not in js and "  function draw() {" in js:
            obs_def = "  const obstacles = [{ x: 6, y: 5 }, { x: 17, y: 5 }, { x: 6, y: 12 }, { x: 17, y: 12 }];\n"
            js = js.replace("  function draw() {", obs_def + "  function draw() {", 1)
            js = js.replace(
                '    ctx.fillStyle = "#38bdf8";',
                '    ctx.fillStyle = "#64748b"; for (const ob of obstacles) ctx.fillRect(ob.x * SIZE + 1, ob.y * SIZE + 1, SIZE - 2, SIZE - 2);\n    ctx.fillStyle = "#38bdf8";',
                1,
            )
            js = js.replace(
                "snake.some(s => s.x === head.x && s.y === head.y)",
                "(snake.some(s => s.x === head.x && s.y === head.y) || obstacles.some(o => o.x === head.x && o.y === head.y))",
                1,
            )
            b.set("game.js", js, "Add interior obstacle blocks.")
            b.add_step("Add interior obstacles", "- **Obstacles**: added 4 hazard blocks inside the arena.")

    if re.search(r"\bfaster\b", q):
        new_js = js.replace("setInterval(step, 120)", "setInterval(step, 75)", 1)
        if new_js != js:
            b.set("game.js", new_js, "Speed up Snake tick rate to 75ms.")
            b.add_step("Speed up Snake", "- Increased Snake speed (`120ms` → `75ms` tick).")
    elif re.search(r"\bslower\b", q):
        new_js = js.replace("setInterval(step, 120)", "setInterval(step, 180)", 1)
        if new_js != js:
            b.set("game.js", new_js, "Slow down Snake tick rate to 180ms.")
            b.add_step("Slow down Snake", "- Decreased Snake speed (`120ms` → `180ms` tick).")


# ---------------------------------------------------------------------------
# Raycaster 3D upgrades
# ---------------------------------------------------------------------------

def _raycaster_upgrades(b: _PlanBuilder, q: str) -> None:
    all_up = bool(re.search(r"\b(?:upgrade everything|add everything|full upgrade|make it better)\b", q))
    js = b.files["game.js"]

    if all_up or re.search(r"\b(?:sprint|dash|abilities|ability|boost)\b", q):
        if "sprintMult" not in js and "* 2.6 * dt;" in js:
            js = js.replace("* 2.6 * dt;", "* (keys.has(\"shift\") ? 4.3 : 2.6) * dt;", 1)
            js = js.replace("  const keys = new Set();", "  const keys = new Set();\n  const sprintMult = 1.65;", 1)
            b.set("game.js", js, "Add Shift sprint ability.")
            b.add_step("Add Shift sprint", "- **Sprint**: hold `Shift` to move 1.65× faster through corridors.")

    if all_up or re.search(r"\b(?:sound|sfx|audio|music)\b", q):
        if "function playTone(" not in js and "  function isWall(" in js:
            js = js.replace("  function isWall(", _AUDIO_HELPER + "\n\n  function isWall(", 1)
            js = js.replace("o.got = true; found++;", 'o.got = true; found++; playTone(found === orbs.length ? 880 : 660, 0.16, "sine");', 1)
            b.set("game.js", js, "Add Web Audio beacon chime.")
            b.add_step("Add beacon audio", "- **Sound**: plays Web Audio chimes when collecting beacons.")

    if all_up or re.search(r"\b(?:pause|esc)\b", q):
        if "let paused =" not in js and "  function update(dt) {" in js:
            js = js.replace("  function update(dt) {", "  let paused = false;\n  function update(dt) {\n    if (paused) return;", 1)
            js = js.replace(
                "    const k = e.key.toLowerCase();",
                '    const k = e.key.toLowerCase();\n    if (k === "p" || e.key === "Escape") { paused = !paused; return; }',
                1,
            )
            b.set("game.js", js, "Add pause toggle (P / Escape).")
            b.add_step("Add pause toggle", "- **Pause**: press `P` or `Escape` to pause/resume.")

    if re.search(r"\b(?:more beacons|more orbs|harder|6 beacons|6 orbs)\b", q):
        old_orbs = 'orbs = [{ x: 6.5, y: 1.5, got: false }, { x: 4.5, y: 4.5, got: false }, { x: 6.5, y: 6.5, got: false }];'
        new_orbs = 'orbs = [{ x: 6.5, y: 1.5, got: false }, { x: 4.5, y: 4.5, got: false }, { x: 6.5, y: 6.5, got: false }, { x: 1.5, y: 6.5, got: false }, { x: 3.5, y: 1.5, got: false }, { x: 6.5, y: 3.5, got: false }];'
        if old_orbs in js:
            js = js.replace(old_orbs, new_orbs, 1)
            b.set("game.js", js, "Increase beacons from 3 to 6.")
            html = b.files.get("index.html", "")
            if html:
                b.set("index.html", html.replace("0/3", "0/6").replace("all 3 beacons", "all 6 beacons"), "Update beacon count to 6.")
            b.add_step("Double beacons to 6", "- **Beacons**: expanded from `3` to `6` beacons across the maze.")

    if all_up or re.search(r"\b(?:compass|crosshair|reticle|hud)\b", q):
        if "COMPASS" not in js and "    ctx.stroke();\n  }\n\n  function loop" in js:
            hud_draw = """    ctx.stroke();
    // Crosshair + compass
    ctx.strokeStyle = "rgba(248,250,252,0.75)"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(W / 2 - 8, H / 2); ctx.lineTo(W / 2 + 8, H / 2); ctx.moveTo(W / 2, H / 2 - 8); ctx.lineTo(W / 2, H / 2 + 8); ctx.stroke();
    const dirs = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"];
    const COMPASS = dirs[((Math.round(ang / (Math.PI / 4)) % 8) + 8) % 8];
    ctx.fillStyle = "rgba(15,23,42,0.72)"; ctx.fillRect(W - 58, 8, 50, 24);
    ctx.fillStyle = "#38bdf8"; ctx.font = "bold 13px system-ui,sans-serif"; ctx.textAlign = "center";
    ctx.fillText(COMPASS, W - 33, 25);
  }

  function loop"""
            js = js.replace("    ctx.stroke();\n  }\n\n  function loop", hud_draw, 1)
            b.set("game.js", js, "Add crosshair reticle and cardinal compass.")
            b.add_step("Add crosshair & compass", "- **HUD**: added center crosshair and live `N/E/S/W` compass.")


# ---------------------------------------------------------------------------
# Kanban Board upgrades
# ---------------------------------------------------------------------------

def _kanban_upgrades(b: _PlanBuilder, q: str) -> None:
    all_up = bool(re.search(r"\b(?:upgrade everything|add everything|full upgrade|make it better)\b", q))
    js = b.files["app.js"]
    html = b.files.get("index.html", "")

    if all_up or re.search(r"\b(?:save|persist|localstorage|storage)\b", q):
        if "lia_kanban_v1" not in js and "  function sync() {" in js:
            save_fn = """  function saveBoard() {
    try {
      const data = Object.fromEntries(cols.map(c => [c, Array.from(lists[c].querySelectorAll("h3"), h => h.textContent)]));
      localStorage.setItem("lia_kanban_v1", JSON.stringify(data));
    } catch (_) {}
  }
  function sync() {
    for (const c of cols) counts[c].textContent = String(lists[c].children.length);
    saveBoard();
  }"""
            js = js.replace(
                "  function sync() {\n    for (const c of cols) counts[c].textContent = String(lists[c].children.length);\n  }",
                save_fn,
                1,
            )
            seed = '  addCard("Plan scope", "done");\n  addCard("Build UI", "doing");\n  addCard("Test app", "todo");'
            restore = """  let restored = false;
  try {
    const saved = JSON.parse(localStorage.getItem("lia_kanban_v1") || "null");
    if (saved && typeof saved === "object") {
      for (const c of cols) (saved[c] || []).forEach(t => addCard(t, c));
      restored = true;
    }
  } catch (_) {}
  if (!restored) {
    addCard("Plan scope", "done");
    addCard("Build UI", "doing");
    addCard("Test app", "todo");
  }"""
            js = js.replace(seed, restore, 1)
            b.set("app.js", js, "Persist Kanban board state in localStorage.")
            b.add_step("Add localStorage persistence", "- **Save**: auto-saves and restores all 3 Kanban columns (`lia_kanban_v1`).")

    if all_up or re.search(r"\b(?:search|filter)\b", q):
        if "data-ksearch" not in html and '<div class="kanban">' in html:
            html = html.replace(
                '<div class="kanban">',
                '<input class="filter" data-ksearch type="search" placeholder="Filter cards…" aria-label="Filter cards">\n      <div class="kanban">',
                1,
            )
            b.set("index.html", html, "Add live Kanban card search input.")
        if "data-ksearch" not in js:
            js += """
  const kSearch = find("[data-ksearch]");
  if (kSearch) kSearch.oninput = () => {
    const q = kSearch.value.trim().toLowerCase();
    for (const card of root.querySelectorAll(".cards article")) {
      card.hidden = !!q && !card.textContent.toLowerCase().includes(q);
    }
  };
"""
            b.set("app.js", js, "Wire live Kanban search filter.")
            b.add_step("Add live card search filter", "- **Search**: live filter input across all Kanban columns.")

    if all_up or re.search(r"\b(?:clear done|clear|purge)\b", q):
        if "data-kclear" not in html and '<div class="col" data-col="done">' in html:
            html = html.replace(
                '<button type="submit">Add</button>',
                '<button type="submit">Add</button>\n        <button type="button" data-kclear>Clear done</button>',
                1,
            )
            b.set("index.html", html, "Add Clear done button.")
        if "data-kclear" not in js:
            js += """
  const kClear = find("[data-kclear]");
  if (kClear) kClear.onclick = () => { lists.done.innerHTML = ""; sync(); };
"""
            b.set("app.js", js, "Wire Clear done button.")
            b.add_step("Add Clear done button", "- **Clear Done**: one-click removal of completed cards.")

    if all_up or re.search(r"\b(?:priority|tags?|labels?)\b", q):
        if "PRIORITIES" not in js and '    const del = document.createElement("button");' in js:
            prio_code = """    const PRIORITIES = ["Low", "Med", "High"];
    let pi = 1;
    const tag = document.createElement("button"); tag.type = "button"; tag.textContent = PRIORITIES[pi];
    tag.onclick = () => { pi = (pi + 1) % PRIORITIES.length; tag.textContent = PRIORITIES[pi]; };
    bar.append(tag);
    const del = document.createElement("button");"""
            js = js.replace('    const del = document.createElement("button");', prio_code, 1)
            b.set("app.js", js, "Add clickable Low/Med/High priority tags to cards.")
            b.add_step("Add priority tags", "- **Priority**: clickable `Low / Med / High` tag on every card.")


# ---------------------------------------------------------------------------
# Local Web App upgrades
# ---------------------------------------------------------------------------

def _webapp_upgrades(b: _PlanBuilder, q: str) -> None:
    all_up = bool(re.search(r"\b(?:upgrade everything|add everything|full upgrade|make it better)\b", q))
    js = b.files["app.js"]
    html = b.files.get("index.html", "")

    if all_up or re.search(r"\b(?:save|persist|localstorage|storage)\b", q):
        if "lia_webapp_items" not in js:
            js += """
  const persistItems = () => {
    try {
      const items = Array.from(grid.querySelectorAll("article h3"), h => h.textContent);
      localStorage.setItem("lia_webapp_items", JSON.stringify(items));
    } catch (_) {}
  };
  grid.addEventListener("click", persistItems);
  document.getElementById("add-form").addEventListener("submit", () => setTimeout(persistItems, 0));
"""
            b.set("app.js", js, "Persist cards in localStorage.")
            b.add_step("Add localStorage persistence", "- **Save**: persists cards in `localStorage` (`lia_webapp_items`).")

    if all_up or re.search(r"\b(?:delete|remove)\b", q):
        if "data-remove-card" not in js:
            js += """
  grid.querySelectorAll("article").forEach(card => {
    if (card.querySelector("[data-remove-card]")) return;
    const rb = document.createElement("button");
    rb.type = "button"; rb.dataset.removeCard = "1"; rb.textContent = "Remove";
    rb.onclick = () => card.remove();
    card.append(rb);
  });
"""
            b.set("app.js", js, "Add Remove button to cards.")
            b.add_step("Add card Remove buttons", "- **Delete**: working `Remove` button on every card.")

    if all_up or re.search(r"\b(?:export|download|json)\b", q):
        if "data-export-json" not in html and '<button type="submit">Add</button>' in html:
            html = html.replace(
                '<button type="submit">Add</button>',
                '<button type="submit">Add</button>\n        <button type="button" data-export-json>Export JSON</button>',
                1,
            )
            b.set("index.html", html, "Add Export JSON button.")
        if "data-export-json" not in js:
            js += """
  const expBtn = document.querySelector("[data-export-json]");
  if (expBtn) expBtn.onclick = () => {
    const items = Array.from(grid.querySelectorAll("article h3"), h => h.textContent);
    const url = URL.createObjectURL(new Blob([JSON.stringify(items, null, 2)], { type: "application/json" }));
    const a = document.createElement("a"); a.href = url; a.download = "items.json"; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
"""
            b.set("app.js", js, "Wire Export JSON download.")
            b.add_step("Add Export JSON button", "- **Export**: downloads all current items as `items.json`.")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def plan_upgrade(project, request: str, active_file: str | None = None) -> UpgradePlan | None:
    """Return a chained UpgradePlan for any supported upgrade or edit request."""
    if not project:
        return None
    raw = (request or "").strip()
    q = " ".join(raw.lower().split())
    if not q:
        return None
    files = _snapshot(project)
    if not files:
        return None
    kind = _detect_kind(files)
    b = _PlanBuilder(project, files)

    _apply_generic_ops(b, raw, q, active_file)

    if kind == "arena":
        all_up = bool(re.search(r"\b(?:upgrade everything|add everything|full upgrade|make it better)\b", q))
        if all_up or re.search(r"\b(?:abilities|ability|skills?|powers?|specials?|ult(?:imate)?|superpowers?|shockwave|nova|overdrive|dash|boost)\b", q):
            _arena_abilities(b)
        if all_up or re.search(r"\b(?:weapons?|guns?|shotgun|sniper|rifle|loadout|arsenal)\b", q):
            _arena_weapons(b)
        if all_up or re.search(r"\b(?:minimap|mini[- ]map|radar|map)\b", q):
            _arena_minimap(b)
        if all_up or re.search(r"\b(?:kill ?feed|combo|streak|feed)\b", q):
            _arena_killfeed(b)
        if all_up or re.search(r"\b(?:sound(?:s| effects?)?|sfx|audio|music|beeps?)\b", q):
            _arena_sound(b)
        if all_up or re.search(r"\b(?:pause(?: menu)?|esc(?:ape)?|resume)\b", q):
            _arena_pause(b)
        if all_up or re.search(r"\b(?:cover|walls?|obstacles?|barriers?|buildings?|bunkers?)\b", q):
            _arena_cover(b)
        if all_up or re.search(r"\b(?:high ?score|best ?score|best ?elims|leaderboard|save score|localstorage)\b", q):
            _arena_highscore(b)
        _arena_tune(b, q)
        label = "Upgrade · Storm Arena 2D"
    elif kind == "snake":
        _snake_upgrades(b, q)
        label = "Upgrade · Neon Snake 2D"
    elif kind == "raycaster":
        _raycaster_upgrades(b, q)
        label = "Upgrade · Raycaster 3D"
    elif kind == "kanban":
        _kanban_upgrades(b, q)
        label = "Upgrade · Kanban Board"
    elif kind == "webapp":
        _webapp_upgrades(b, q)
        label = "Upgrade · Local Web App"
    else:
        label = "Update Project"

    return b.build(label)


def unsupported_upgrade_hint(project, request: str) -> str | None:
    """Return a concrete, project-aware response instead of a fact-check fallback."""
    if not project:
        return None
    q = " ".join((request or "").lower().split())
    if not re.match(
        r"^(?:add|include|put|make|implement|give|create|upgrade|change|update|enable|set|replace|tune|increase|decrease)\b",
        q,
    ) and not re.search(r"\b(?:add in|add some|put in|can you add|make it better|upgrade everything)\b", q):
        return None
    files = _snapshot(project)
    kind = _detect_kind(files)
    file_list = ", ".join(list(files)[:8]) or "no indexed files"

    capabilities = {
        "arena": [
            "abilities (Q Shield Surge, E Storm Nova, R Rapid Overdrive)",
            "weapons (1 Rifle, 2 Shotgun, 3 Sniper)",
            "minimap / radar, kill feed / streak",
            "sound effects, pause menu (P/Esc), cover walls, high score (localStorage)",
            "tuning (set bots to N, set hp to N, set shield to N, faster/slower, slower/faster storm)",
            "change title / accent color / background, create file, replace X with Y, or 'upgrade everything'",
        ],
        "snake": [
            "pause, sound effects, high score (localStorage), wrap-around walls, golden +3 bonus orb, obstacles, faster/slower",
            "change title / accent color, create file, replace X with Y, or 'upgrade everything'",
        ],
        "raycaster": [
            "Shift sprint, beacon sound effects, pause, more beacons (6), crosshair & compass",
            "change title / accent color, create file, replace X with Y, or 'upgrade everything'",
        ],
        "kanban": [
            "localStorage save, live search filter, Clear done button, Low/Med/High priority tags",
            "change title / accent color, create file, replace X with Y, or 'upgrade everything'",
        ],
        "webapp": [
            "localStorage persistence, Remove buttons, Export JSON",
            "change title / accent color, create file, replace X with Y, or 'upgrade everything'",
        ],
        "generic": [
            "create file <path>, replace <old> with <new>, change title/accent/background, add dark mode",
            "add python/js function <topic> into the active file",
            "review this file, fix, rename OLD to NEW, write docs, find function NAME, run tests",
        ],
    }
    note = ""
    if kind == "arena" and "shieldSurgeCd" in files.get("game.js", "") and "abilit" in q:
        note = "\n\n(Abilities are already installed in `game.js`.)"
    return (
        f"I can see your open project ({file_list}). That specific change isn't applied automatically yet — "
        "either it's already installed or needs a manual edit.\n\n"
        "Real code modifications I can patch straight into your files:\n"
        + "\n".join(f"- {line}" for line in capabilities[kind])
        + note
    )
