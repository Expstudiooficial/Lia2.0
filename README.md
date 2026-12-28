# LIA 2.0 · PI Starter & Cofriend

LIA is Expstudio’s experimental PI engine built around **NTOC (No Training, Only Code)**. It uses inspectable Python procedures, a structured knowledge graph, templates, and explicit conversation state. Run it on a CPU with Python’s standard library — no pretrained language models, no GPU, and no hosted inference API required.

This GPLv3 release contains the engine, a terminal client, 383 starter templates, 1,924,123 offline reference entries, and seed knowledge. The [Cofriend interface and full template packs](cofriend/) are public in this repository and built separately from the starter wheel.

[Download LIA 2.0.0-alpha.45](https://github.com/Expstudiooficial/Lia2.0/releases/tag/lia-v2.0.0-alpha.45) · [Cofriend 1.23.0 Downloads](#cofriend-app-downloads) · [NTOC & PI Specification](NTOC.md)

## Alpha 45 and Cofriend 1.23.0

Alpha 45 / Cofriend 1.23.0 adds playable offline **`Voxel Craft 2D`** (`"make me minecraft"` / `"voxel"` / `"terraria"` / `"block sandbox"` in both single-file HTML and 4-file Cofriend Code blueprint: procedural terrain, jump/gravity/collision, Left-click mine, Right-click/`E` place, hotbar `1–5`, day/night cycle, `localStorage` save, 0 unused CSS selectors, `node --check`-verified) and adds `portal|scheduler|registry|board|suite|hub` to `app_compiler.parse_app_spec`.

## Alpha 44 and Cofriend 1.22.0

Alpha 44 / Cofriend 1.22.0 upgrades **autonomous Python program repair (`src/lia/debug_loop.py`)** and **domain-specific schema inference (`src/lia/app_compiler.py`)**:

- **Search-based AST Program Repair (`debug_loop.py`):** detects missing stdlib imports via `sys.stdlib_module_names` + AST analysis, runs bounded fault-localized AST-mutation search across 12 general operators (operators, comparisons, boundaries, tuple swaps, sort direction, string case/separator, constants, `abs()`, recursion base-cases, `KeyError` alignment, `ZeroDivisionError` guards), runs tests with `-B` (eliminating stale `.pyc` bugs), and confirms every repair via real `subprocess` execution with rollback.
- **Unseen domain schema inference (`app_compiler.py`):** infers domain-specific typed fields for 13+ unfamiliar app categories and fixes `application`/`system` matching.
- **Verified audit scores:**
  - Original 100-test audit (unchanged): **`81/100 → 100/100 (100.0%)`** (failure handling `7/25 → 25/25`, domain-specific unseen apps `12/25 → 25/25`).
  - Brand-new 100-test unseen adversarial audit: **`93/100 (93.0%)`** (`21/25` unseen apps, `25/25` multi-turn edits, `25/25` runtime edge cases, `22/25` logic/error bugs).

## Alpha 43 and Cofriend 1.21.0

Alpha 43 / Cofriend 1.21.0 delivers 3 reusable NTOC architectural systems (zero placeholders, zero pretrained models):

- **General Spec-to-Application Compiler (`src/lia/app_compiler.py`):** compiles natural-language requests via a typed `AppSpec` IR into runnable 6-file offline web apps (`core.js`, `app.js`, `index.html`, `style.css`, `test_core.js`, `README.md`) with CRUD, search/filter, category budgets, inline SVG bar charts, prerequisite dependency blocking, CSV import/export, JSON backup, `localStorage`, and Undo/Redo.
- **Versioned History & Selective Undo (`src/lia/project_history.py`):** wired into Cofriend Code (`project history`, `undo <topic>`, `revert <topic>`) to revert targeted edits while preserving unrelated later edits.
- **AST Codebase Analysis & Bounded Autonomous Debug Loop (`src/lia/debug_loop.py`):** analyzes Python codebases with `ast`, runs `unittest`, applies checkpointed repairs with rollback on failure, and re-verifies.
- **Executable Challenge A–E Benchmark (`tests/test_generalization_benchmark.py`):** Expense Tracker (A), Project Management Tool (B), Game + Selective Undo (C), Existing-Project Modification + Autonomous Debug Loop (D), Novel Algorithm (E), and unseen Workout Log — all executed via Node.js and Python `unittest`.

## Alpha 42 and Cofriend 1.20.0

Alpha 42 / Cofriend 1.20.0 adds **`src/lia/code_synth.py`** — a pure-stdlib **Compositional NTOC Code & Feature Synthesizer** wired into both LIA chat/CLI (`small_programs.py`) and Cofriend Code (`project_upgrades.py`):

- **Arbitrary classes / dataclasses + CRUD stores** with user-chosen names and fields (`validate()`, `to_dict`/`toJSON`, `from_dict`/`fromJSON`, optional `<Name>Store`).
- **Arbitrary finite state machines** with validated transitions, `.history`, and `.reset()`.
- **Arbitrary chained data-pipeline functions** (filter, transform, deduplicate, sort, slice, aggregate) in Python and JavaScript.
- **Arbitrary safe math formula functions** (AST-restricted to arithmetic over declared parameters — rejects arbitrary imports/calls).
- **Arbitrary Cofriend Code features:** custom HUD stat counters, custom keybind actions, custom HTML sections/buttons, and direct synthesis into the active `.py`/`.js` file.
- **Verified:** **`1,000,000 / 1,000,000 (100.00%, 37.22s, 26,870 tests/sec)`** compositional synthesis stress suite + **1,000/1,000 Python `ast.parse`+`exec`** + **500/500 JS `node` execution** + **61/61** unit tests + **`364/364`** evals.

## Alpha 41 and Cofriend 1.19.0

Alpha 41 / Cofriend 1.19.0 reworks `src/lia/project_upgrades.py` into a **general multi-project, multi-feature chaining engine** (zero placeholders) covering all 5 interactive blueprints plus generic file/text/CSS/function edits:

- **Chain multiple features in one prompt:** e.g. `"add abilities, weapons, minimap, kill feed, sound, pause, cover walls, set bots to 20, set hp to 200, and add high score"` emits one combined diff preview and Task Checklist, all verified with `node --check`.
- **Generic operations on any open project:** `create file <path>`, `replace <old> with <new>`, rename HTML title/heading, change CSS `--accent`/background color, add dark-mode toggle, and append real Python/JS utility functions (`ast.parse`-verified) into the active file.
- **All 5 blueprints covered:** `Storm Arena 2D`, `Neon Snake 2D`, `Raycaster 3D`, `Kanban Board`, and `Local Web App` (plus `"upgrade everything"` shortcut).

## Alpha 40 and Cofriend 1.18.0

Alpha 40 / Cofriend 1.18.0 fixes the Cofriend Code follow-up routing bug where requests like `"can you add in abilities?"` triggered the fact-checking fallback (`"I can't verify that from what I have"`) instead of editing the open project.

- **Iterative Project Feature Upgrades (`src/lia/project_upgrades.py`):** patches the open `Storm Arena 2D` project's real `game.js` / `index.html` with live Task Checklists and diff previews: **abilities** (`Q` Shield Surge, `E` Storm Nova, `R` Rapid Overdrive; `Shift` dash already built in), **sound effects** (Web Audio API), **pause menu** (`P` / `Escape`), **cover walls**, **more bots** (`8 → 16`), and **high score** (`localStorage`). Every upgraded `game.js` passes `node --check` in `test_project_upgrades_with_node_check`.
- **Project-aware fallback hints:** unsupported follow-up add/change requests now name the open files and list available upgrades instead of asking for a source to fact-check.

## Alpha 39 and Cofriend 1.17.0

Alpha 39 / Cofriend 1.17.0 fixes the 2 CI test regressions (`test_continuity.test_code_choice` and `test_constraints.test_order_and_route`) plus adds a GitHub tag-propagation retry in `publish-native.yml` so Windows/Android releases never fail with a transient HTTP 404.

## Alpha 38 and Cofriend 1.16.0

Alpha 38 / Cofriend 1.16.0 adds **offline retro 3D `Raycaster 3D`** (pure HTML5 Canvas DDA raycaster with minimap, beacons & honest prototype note — not an AAA Unreal/GTA engine) and an interactive 3-column **`Kanban Board`** (add, move left/right, remove, live counters), both as single-page HTML apps and 4-file Cofriend Code blueprints.

- **10,000 zero-duplicate Quality Judge (`quality_judge_10k.py`):** **`10,000 / 10,000 (100.00%, 0 errors)` in 2.1s** — strictly checking real `<script>` interactivity (no static HTML), zero unused CSS selectors, `node --check` on all 4 generated JS apps, Python `ast.parse`, balanced C/C++/Rust/Go/TS code, exact math/ordering truth, honest unknowns, and speech quality.
- **Executable behavioral tests (`test_blueprints_and_sites.py`):** directly executes generated Python (`exec`) and JavaScript (`node -e`) functions and asserts exact return values.
- **Transitive ordering fix (`interpretation.py`):** handles leading/inline notes (`"Note 0: who is the tallest?"`) cleanly including antonym superlatives (`shortest`/`slowest`/etc.).

## Alpha 37 and Cofriend 1.15.0

Alpha 37 / Cofriend 1.15.0 fixes **C / C++ / Rust / Go / TypeScript routing** in `build_requests.py` and the **`age calculator` hijack** in `small_programs.py`, passing our full **100,000-case parameterized stress suite** (`100,000 / 100,000 = 100.00%, 0 errors` in **24.1s**, ~4,150 tests/sec across 8 workers) alongside 100% on every official suite.

| 100K Stress Pillar | Score |
|---|---|
| `coding_html_and_games` | **10,000 / 10,000 (100.00%)** |
| `coding_py_js_systems` | **15,000 / 15,000 (100.00%)** |
| `normal_chat_en_sk` | **20,000 / 20,000 (100.00%)** |
| `expected_reasoning` | **20,000 / 20,000 (100.00%)** |
| `unexpected_adversarial` | **15,000 / 15,000 (100.00%)** |
| `private_multiturn` | **20,000 / 20,000 (100.00%)** |

## Alpha 36 and Cofriend 1.14.0

Alpha 36 / Cofriend 1.14.0 fixes **sticky site/game state** across multi-turn chats (`make me a fortnite clone` → `make me a website` now switches cleanly instead of keeping the old game!), adds **Slovak & English game triggers** (`ahoj urob mi hru`, `i want to make a game` → playable HTML5 Canvas `Neon Snake 2D` instead of a riddle or greeting), and ships dynamic version reading in the Cofriend Windows/Android release workflow.

## Alpha 35 and Cofriend 1.13.0

Alpha 35 / Cofriend 1.13.0 drives our 4 targeted unseen stress-test pillars up sharply:
- `voice_tests`: **194/200 (97.0%) → 200/200 (100.0%)**
- `honest_unknown`: **289/300 (96.3%) → 300/300 (100.0%)**
- `code_html`: **606/700 (86.6%) → 642/700 (91.7%)**
- `code_mt_and_bare`: **293/400 (73.2%) → 302/400 (75.5%)**

## Alpha 34 and Cofriend 1.12.0

Alpha 34 / Cofriend 1.12.0 closes major **unseen 5K stress-test gaps** (JS codegen routing, `gonna need you to` lead stripping, `page`/`product`/`testimonials`, uncountable exact-count honest unknowns, Slovak/English casual slang), adds **playable `Neon Snake 2D`** game + 4-file blueprint, expands **12 more Python/JS utilities** (`localStore`, `sessionStore`, `copyToClipboard`, `parseCsv`, `longest_common_prefix`, `word_frequency`, `RateLimiter`, `retry`, `is_valid_url`, `formatDate`), and adds AST **`redundant_pass`** detection to `self_improve.py`.

## Alpha 33 and Cofriend 1.11.0

Alpha 33 / Cofriend 1.11.0 fixes the **HTML UI routing gap** (`ui`, `card`, `sidebar`, `navigation`, `kanban`, `board`, `player`, `modal`, `accordion`, `carousel`, `tabs`), expands **Python & JavaScript utilities** (`is_balanced`, `fibonacci`, `aggregate_csv_column`, `markdown_to_html`, `memoize`, `chunk`, `arrayDifference`, `curry`, `sleep`, `createStore`), and brings **Go & TypeScript parity** across all `systems_code.py` topics (`palindrome`, `cli`, `file`, `struct`).

## Alpha 32 and Cofriend 1.10.0

Alpha 32 / Cofriend 1.10.0 applies LIA's own **AST self-improvement cleanups** (**0 remaining findings** in `src/`), expands **C, C++, and Rust** coding topics (`palindrome`, `cli`, `file`, `struct`), and fixes top **5K unseen stress-test** failure clusters (Slovak/English casual slang, bare `kod`, and `quick math` slang).

## Alpha 31 and Cofriend 1.9.0

Alpha 31 / Cofriend 1.9.0 upgrades **self-improvement to true AST node matching** (0 false positives on LIA's own 230 files), adds **C, C++, Rust, Go, and TypeScript** code generation plus **Rust Cargo & C++17 multi-file blueprints**, and tunes **LIA Voice** for faster first-phrase audio playback.

- **AST-based self-improvement (`self_improve.py`):** `duplicate_import`, `bare_except`, and new `unused_import` all operate on Python `ast` nodes (immune to triple-quoted strings and comments). Scanning `Lia-2.0` (230 files) produced **0 false positives** and found **18 real unused top-level imports**.
- **Systems & typed languages (`systems_code.py`, `project_blueprints.py`):** added idiomatic C, C++, Rust, Go, and TypeScript snippets (`prime`, `fibonacci`, `binary search`, `fizzbuzz`, `factorial`, `sort`, Go `http`, starters) plus **Rust Cargo** (`Cargo.toml`, `src/main.rs`, `README.md`) and **C++17** (`main.cpp`, `Makefile`, `README.md`) multi-file blueprints.
- **Snappier LIA Voice (`voice.py`):** `phrases()` flushes the first chunk at `>= 65` chars or first sentence boundary for lower time-to-first-audio.

## Alpha 30 and Cofriend 1.8.0

Alpha 30 / Cofriend 1.8.0 builds directly on Alpha 29 with **pruned zero-waste CSS, real client-side interactivity, a playable 2D Canvas Battle Royale prototype, multi-file Cofriend Code blueprints with a live Task Checklist, bounded Persistent Self-Improve Mode (Approve/Reject), and cleaner LIA Voice summaries**.

### What changed in Alpha 30 / Cofriend 1.8.0
- **Dynamic CSS pruning (`site_pages.py`):** every generated webpage now runs `prune_css()` against its rendered HTML and JS so only selectors actually used by that page are emitted (zero unused `.class` / `#id` rules).
- **Interactive webpages by default:** interactive pages now include a live search/filter box, clickable `<dialog>` item detail panels, and a Copy-email button with `<output class="status">` feedback (while `no js` / `html only` requests stay strictly zero-JS).
- **Playable 2D Arena game (`Storm Arena 2D`):** asking for a Fortnite-style / battle royale / arena game generates a playable local 2D HTML5 Canvas prototype (`WASD`/arrows, mouse aim + shoot, `Shift` dash, shrinking storm circle, medkit/shield loot crates, 8 AI bots, HUD, Restart) — honestly labeled as a local 2D prototype, not a 3D multiplayer engine.
- **Cofriend Code multi-file blueprints + Task Checklist (`project_blueprints.py`, `code_ui.py`):** scaffold a 4-file Storm Arena 2D game (`index.html`, pruned `style.css`, `game.js`, `README.md`), 4-file interactive web app, or 3-file Python CLI starter with a visible task checklist strip in Cofriend Code, respecting folder permissions (`Ask` / `Accept edits` / `Auto`).
- **Persistent Mode & Human-Approved Self-Improvement (`self_improve.py`, `code_ui.py`):** bounded local loop (up to 25 rounds) that scans safe Python files (never touching `NTOC.md`, dotfiles, or `SENSITIVE` paths), AST-verifies every proposed diff (`diagnostics_fix`, `duplicate_import`, `bare_except`), and waits for explicit **Approve & Next**, **Reject**, or **Stop Persistent** decisions.
- **LIA Voice polish (`voice.py`):** `spoken()` now summarizes completed task checklists and code blocks naturally instead of reading raw `[x]` markers or code fences.

## Alpha 29 and Cofriend 1.7.0

Alpha 29 focuses entirely on **LIA’s core NTOC/PI engine, coding, reasoning, Slovak/English chat, and LIA Voice**. The separate Pulse (music) and Prism/Sculta (image/3D) models were removed to keep the project lighter, faster, and focused on intelligence and app quality.

### What changed in Alpha 29 / Cofriend 1.7.0
- **Natural chat, slang & Slovak:** improved leading-greeting stripping (`hi!`, `hey mate,`, `ok so`), slang/acronym lookup (`tysm`, `wdym`, `ngl`, `tbh`, `no cap`, `wanna`, `irl`, `hbu`, `omw`, etc.), Slovak polite intros and genitive country capitals (`Poľska`, `Japonska`, `Číny`, `Francúzska`, `Nemecka`, etc.), everyday good-news replies, activity invitations, practical kitchen advice, and honest-unknown guards for live/future/private/fictional questions.
- **Reasoning & word problems:** added direct first/last answers for ordering questions, casual clock (`what time will it be in X minutes`), forward/backward weekday offsets (`in X days` / `X days ago`), proportional recipe/serving scaling, discounted carts (`qty × price` with `% off`), equal-groups with extra items, two-person transfers, schedule margins, mixed-currency exchange-rate clarification, affirming-the-consequent detection, wage + hours, bus get-on/get-off chains, and interruption-safe nested container tracking (`location-interruption`).
- **Coding overhaul:** expanded standalone Python & JavaScript utility generators (AST-checked Python), SQL guards so SQL aggregation stays in SQL mode, diacritic-normalized bare coding prompts (`code`, `kod`, `gonna code`, `code mode`), and multi-turn website edits (`button`, `footer`, `responsive`, `search`, `sidebar`, `cards`, `hero`, `modal`, `icons`, `font`, `shadow`, `rounded`).
- **Windows fixes:** preserved `SYSTEMROOT`/`WINDIR` in `run_python_safely` so restricted Python checks work on Windows, and resolved `python`/`python3` to `sys.executable` in `project_actions.py`.
- **LIA Voice preserved & hardened:** shared chat context, interruption tokens, live captions, optional local Kokoro TTS (54 voices) + Silero VAD + Whisper Base recognition, and updated upstream SHA-256 verification.
- **Cofriend UI polish:** refined the draggable **Reasoning Effort Slider** into a sleek rounded pill with accent borders, tooltip, and smooth `EASE_OUT_CUBIC` transitions, plus animated active-mode pills (`Chat`, `Voice`, `Code`).

### Measured Results (Alpha 29 local verification)

| Suite | Score |
|---|---|
| Official `public` acceptance (`--sample 100`, `auto`) | **2,300 / 2,300 (100.0%)** |
| Official `private` acceptance (`--sample 100`, `auto`) | **2,400 / 2,400 (100.0%)** |
| Official `coding` acceptance (`--sample 100`, `ultra_high`) | **1,200 / 1,200 (100.0%)** |
| `evals/run_evals.py` | **364 / 364 (100.0%)** |
| `tests/test_voice.py` | **6 / 6 (100.0%)** |
| Unseen 5,000-case `stress_5k.py` | **3,443 / 5,000 (68.9%)** |

The Python starter wheel has **1,924,506** stored text templates (383 seed + 1,924,123 offline reference entries). Cofriend loads **3,006,426** templates with the full packs. See [the reference guide and data credits](docs/REFERENCE.md) for licenses, counts, and limits.

## Cofriend app downloads

- [Cofriend 1.7.0 for Windows](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.7.0-windows) — download and extract the ZIP, then open Cofriend.
- [Cofriend 1.7.0 for Android](https://github.com/Expstudiooficial/Lia2.0/releases/tag/cofriend-v1.7.0-android) — download and open the APK.

The Windows build is unsigned and the Android build is debug-signed. See [build and launch checks](https://github.com/Expstudiooficial/Lia2.0/actions). Export your chats before upgrading. Both releases include SHA-256 files and use the source under [`cofriend/`](cofriend/).

## Work with the source

```console
git clone https://github.com/Expstudiooficial/Lia2.0.git
cd Lia2.0
python -m pip install -e .
python -m unittest discover -s tests -v
```

Use the engine directly from Python:

```python
from lia import LiaEngine

engine = LiaEngine()
try:
    chat = engine.memory.create_conversation("Example")
    engine.respond("My keys are in the blue pouch", conversation_id=chat)
    answer = engine.respond("Where are my keys?", conversation_id=chat)
    print(answer.text)
    print("\n".join(answer.trace))
finally:
    engine.close()
```

Read [the NTOC and PI specification](NTOC.md) for the architecture, [docs/COFRIEND-RELEASES.md](docs/COFRIEND-RELEASES.md) for release packaging, and [docs/ULTIMATE.md](docs/ULTIMATE.md) for the evaluation guide. The engine source is licensed under [GNU GPLv3](LICENSE).
