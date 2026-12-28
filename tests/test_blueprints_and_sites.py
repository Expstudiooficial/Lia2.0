import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from lia.project_blueprints import format_checklist, match_blueprint
from lia.reasoning import Effort
from lia.self_improve import PersistentSession, scan_improvements
from lia.site_pages import page, prune_css
from lia.systems_code import generate_systems
from lia.site_builder import site_request
from lia.deliberation import Turn
from lia.voice import spoken


def _extract_css(html: str) -> str:
    m = re.search(r"<style>(.*?)</style>", html, flags=re.S)
    return m.group(1) if m else ""


def _extract_scripts(html: str) -> str:
    return "\n".join(re.findall(r"<script>(.*?)</script>", html, flags=re.S))


def _strip_style_and_script(html: str) -> str:
    text = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
    return re.sub(r"<script>.*?</script>", "", text, flags=re.S)


def _unused_classes_and_ids(css: str, html_body: str, script: str) -> tuple[set[str], set[str]]:
    body_classes = set()
    for val in re.findall(r'\bclass\s*=\s*"([^"]*)"', html_body):
        body_classes.update(val.split())
    body_ids = set(re.findall(r'\bid\s*=\s*"([^"]*)"', html_body))
    for cls in re.findall(r"""className\s*=\s*["']([^"']+)["']""", script):
        body_classes.update(cls.split())
    for cls in re.findall(r"""classList\.(?:add|toggle|remove|contains)\(\s*["']([^"']+)["']""", script):
        body_classes.add(cls)
    for sel in re.findall(r"""querySelector(?:All)?\(\s*["']([^"']+)["']""", script):
        body_classes.update(re.findall(r"\.([a-zA-Z_-][a-zA-Z0-9_-]*)", sel))
        body_ids.update(re.findall(r"#([a-zA-Z_-][a-zA-Z0-9_-]*)", sel))
    # Ignore :root.dark and always-keep selectors
    body_classes.add("dark")

    css_no_media = re.sub(r"@media\s*\([^)]*\)", "", css)
    css_classes = set()
    css_ids = set()
    for sel in re.findall(r"([^{}]+)\{", css_no_media):
        sel_clean = re.sub(r"\[[^\]]*\]", "", sel)
        sel_clean = re.sub(r"::?[a-zA-Z-]+(?:\([^)]*\))?", "", sel_clean)
        css_classes.update(re.findall(r"\.([a-zA-Z_-][a-zA-Z0-9_-]*)", sel_clean))
        css_ids.update(re.findall(r"#([a-zA-Z_-][a-zA-Z0-9_-]*)", sel_clean))
    return css_classes - body_classes, css_ids - body_ids


class BlueprintAndSiteTests(unittest.TestCase):
    def test_pruned_css_has_zero_unused_selectors(self):
        cases = [
            {"kind": "studio", "features": ["contact", "theme"], "platform": "HTML"},
            {"kind": "portfolio", "features": ["contact", "theme", "gallery"], "platform": "HTML"},
            {"kind": "coffee", "features": ["contact", "theme", "cart", "faq"], "platform": "HTML"},
            {"kind": "games", "features": ["arena", "theme"], "platform": "HTML"},
            {"kind": "studio", "features": ["contact"], "platform": "HTML"},
            {"kind": "tool", "features": ["timer"], "platform": "HTML"},
        ]
        for brief in cases:
            with self.subTest(brief=brief):
                html = page(brief)
                css = _extract_css(html)
                script = _extract_scripts(html)
                body = _strip_style_and_script(html)
                unused_cls, unused_ids = _unused_classes_and_ids(css, body, script)
                self.assertEqual(unused_cls, set(), f"Unused classes: {unused_cls}")
                self.assertEqual(unused_ids, set(), f"Unused IDs: {unused_ids}")

    def test_interactive_and_static_modes(self):
        interactive = page({"kind": "studio", "features": ["contact", "theme"], "platform": "HTML"})
        self.assertIn('class="filter"', interactive)
        self.assertIn('id="detail"', interactive)
        self.assertIn("data-copy=", interactive)
        self.assertIn("<script>", interactive)

        static = page({"kind": "studio", "features": ["contact"], "platform": "HTML"})
        self.assertNotIn("<script>", static)
        self.assertNotIn('class="filter"', static)
        self.assertNotIn("data-copy=", static)

    def test_arena_site_request_and_js_syntax(self):
        turn = Turn(Effort.AUTO)
        state = {}
        ans = site_request(
            "make me a fortnite clone",
            "make me a fortnite clone",
            {},
            state,
            turn,
            in_code=True,
        )
        self.assertIsNotNone(ans)
        self.assertIn("Storm Arena 2D", ans.text)
        self.assertIn("2D HTML5 Canvas Battle Royale prototype", ans.text)
        self.assertIn("<canvas", ans.text)
        if shutil.which("node"):
            scripts = re.findall(r"<script>(.*?)</script>", ans.text, flags=re.S)
            self.assertTrue(scripts)
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "check.js"
                p.write_text("\n".join(scripts), encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_blueprints_and_checklist(self):
        bp_game = match_blueprint("make me a fortnite clone")
        self.assertIsNotNone(bp_game)
        names = [n for n, _ in bp_game.files]
        self.assertEqual(names, ["index.html", "style.css", "game.js", "README.md"])
        checklist = format_checklist(bp_game)
        self.assertIn("- [x]", checklist)
        files = dict(bp_game.files)
        unused_cls, unused_ids = _unused_classes_and_ids(
            files["style.css"], files["index.html"], files["game.js"]
        )
        self.assertEqual(unused_cls, set())
        self.assertEqual(unused_ids, set())

        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "game.js"
                p.write_text(files["game.js"], encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

        bp_web = match_blueprint("create a web app project")
        self.assertIsNotNone(bp_web)
        web_files = dict(bp_web.files)
        unused_cls, unused_ids = _unused_classes_and_ids(
            web_files["style.css"], web_files["index.html"], web_files["app.js"]
        )
        self.assertEqual(unused_cls, set())
        self.assertEqual(unused_ids, set())
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "app.js"
                p.write_text(web_files["app.js"], encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

        bp_py = match_blueprint("scaffold a python cli project")
        self.assertIsNotNone(bp_py)
        self.assertEqual([n for n, _ in bp_py.files], ["main.py", "test_main.py", "README.md"])

    def test_voice_spoken_summarizes_tasks_and_code(self):
        msg = (
            "Prepared a 4-file playable 2D arena prototype.\n\n"
            "Tasks:\n"
            "- [x] Plan layout\n"
            "- [x] Build HTML\n"
            "- [x] Build JS\n\n"
            "```js\nconsole.log(1);\n```"
        )
        said = spoken(msg)
        self.assertIn("I completed all 3 tasks", said)
        self.assertIn("code in the chat", said)
        self.assertNotIn("[x]", said)
        self.assertNotIn("console.log", said)

    def test_self_improve_and_persistent_session(self):
        class _Doc:
            def __init__(self, body):
                self.body = body

        class _FakeProject:
            def __init__(self, mapping):
                self._files = dict(mapping)
                self.files = list(mapping)

            def read(self, name):
                return _Doc(self._files[name])

        proj = _FakeProject(
            {
                "NTOC.md": "import os\nimport os\ntry:\n    pass\nexcept:\n    pass\n",
                "app.py": "import os\nimport os\n\ndef run():\n    try:\n        return os.name\n    except:\n        return 'x'\n",
            }
        )
        items = scan_improvements(proj)
        self.assertTrue(items)
        self.assertTrue(all(it.path != "NTOC.md" for it in items))
        rules = {it.rule for it in items}
        self.assertIn("duplicate_import", rules)
        self.assertIn("bare_except", rules)

        session = PersistentSession(max_rounds=5)
        seen = []
        while True:
            session.round_num += 1
            nxt = session.next_improvement(proj)
            if nxt is None:
                break
            seen.append((nxt.path, nxt.rule))
            session.reject(nxt)
        self.assertEqual(seen, [("app.py", "duplicate_import"), ("app.py", "bare_except")])
        self.assertEqual(len(session.rejected), 2)
        self.assertTrue(session.task_items("Done"))

    def test_ast_self_improve_ignores_strings_and_finds_unused_import(self):
        class _Doc:
            def __init__(self, body):
                self.body = body

        class _FakeProject:
            def __init__(self, mapping):
                self._files = dict(mapping)
                self.files = list(mapping)

            def read(self, name):
                return _Doc(self._files[name])

        proj = _FakeProject(
            {
                "tmpl.py": (
                    'import os\n'
                    'EXAMPLE = """\n'
                    'import os\n'
                    'try:\n'
                    '    pass\n'
                    'except:\n'
                    '    pass\n'
                    '"""\n'
                    'def get_name():\n'
                    '    return os.name + EXAMPLE\n'
                ),
                "unused.py": "import math\nimport sys\nprint(sys.version)\n",
            }
        )
        items = scan_improvements(proj)
        self.assertEqual([(it.path, it.rule) for it in items], [("unused.py", "unused_import")])
        self.assertNotIn("import math", items[0].after)
        self.assertIn("import sys", items[0].after)

    def test_systems_code_and_blueprints(self):
        for prompt, fence in (
            ("write a prime checker in c", "```c"),
            ("write a palindrome checker in c", "```c"),
            ("write fibonacci in c++", "```cpp"),
            ("write a file line counter in c++", "```cpp"),
            ("implement binary search in rust", "```rust"),
            ("show a struct example in rust", "```rust"),
            ("write a cli example in rust", "```rust"),
            ("make an http server in go", "```go"),
            ("write a palindrome checker in go", "```go"),
            ("show a struct in go", "```go"),
            ("write binary search in typescript", "```ts"),
            ("write a palindrome checker in typescript", "```ts"),
            ("write a cli example in typescript", "```ts"),
        ):
            with self.subTest(prompt=prompt):
                ans = generate_systems(prompt, prompt, {}, Turn(Effort.AUTO))
                self.assertIsNotNone(ans)
                self.assertIn(fence, ans.text)

        bp_rs = match_blueprint("scaffold a rust project")
        self.assertIsNotNone(bp_rs)
        self.assertEqual([n for n, _ in bp_rs.files], ["Cargo.toml", "src/main.rs", "README.md"])

        bp_cpp = match_blueprint("create a c++ project")
        self.assertIsNotNone(bp_cpp)
        self.assertEqual([n for n, _ in bp_cpp.files], ["main.cpp", "Makefile", "README.md"])

    def test_extra_python_js_utilities(self):
        from lia.small_programs import extra_program

        py_ans = extra_program("balanced parentheses checker", "python", {}, Turn(Effort.AUTO))
        self.assertIsNotNone(py_ans)
        self.assertIn("def is_balanced", py_ans.text)

        js_ans = extra_program("array difference helper", "javascript", {}, Turn(Effort.AUTO))
        self.assertIsNotNone(js_ans)
        self.assertIn("function arrayDifference", js_ans.text)

        js_sleep = extra_program("sleep async helper", "javascript", {}, Turn(Effort.AUTO))
        self.assertIsNotNone(js_sleep)
        self.assertIn("function sleep", js_sleep.text)

        js_curry = extra_program("curry function", "javascript", {}, Turn(Effort.AUTO))
        self.assertIsNotNone(js_curry)
        self.assertIn("function curry", js_curry.text)

        self.assertIn("longest_common_prefix", extra_program("longest common prefix", "python", {}, Turn(Effort.AUTO)).text)
        self.assertIn("localStore", extra_program("local storage wrapper", "javascript", {}, Turn(Effort.AUTO)).text)
        self.assertIn("copyToClipboard", extra_program("clipboard helper", "javascript", {}, Turn(Effort.AUTO)).text)

    def test_snake_blueprint_and_redundant_pass(self):
        bp_snake = match_blueprint("build neon snake")
        self.assertIsNotNone(bp_snake)
        snake_files = dict(bp_snake.files)
        self.assertEqual(list(snake_files), ["index.html", "style.css", "game.js", "README.md"])
        unused_cls, unused_ids = _unused_classes_and_ids(
            snake_files["style.css"], snake_files["index.html"], snake_files["game.js"]
        )
        self.assertEqual(unused_cls, set())
        self.assertEqual(unused_ids, set())
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "game.js"
                p.write_text(snake_files["game.js"], encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

        class _Doc:
            def __init__(self, body):
                self.body = body

        class _FakeProject:
            def __init__(self, mapping):
                self._files = dict(mapping)
                self.files = list(mapping)

            def read(self, name):
                return _Doc(self._files[name])

        proj = _FakeProject({"p.py": "def f():\n    pass\n    return 1\n"})
        items = scan_improvements(proj)
        self.assertEqual([(it.path, it.rule) for it in items], [("p.py", "redundant_pass")])
        self.assertNotIn("pass", items[0].after)

    def test_raycaster_and_kanban_blueprints(self):
        for prompt, fname in (
            ("make a 3d raycaster game", "game.js"),
            ("make a kanban board", "app.js"),
        ):
            with self.subTest(prompt=prompt):
                bp = match_blueprint(prompt)
                self.assertIsNotNone(bp)
                files = dict(bp.files)
                unused_cls, unused_ids = _unused_classes_and_ids(
                    files["style.css"], files["index.html"], files[fname]
                )
                self.assertEqual(unused_cls, set())
                self.assertEqual(unused_ids, set())
                if shutil.which("node"):
                    with tempfile.TemporaryDirectory() as tmp:
                        p = Path(tmp) / fname
                        p.write_text(files[fname], encoding="utf-8")
                        res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                        self.assertEqual(res.returncode, 0, res.stderr)

    def test_executable_generated_python_and_js(self):
        from lia.small_programs import extra_program

        def _code(ans, lang):
            m = re.search(rf"```{lang}\s*\n(.*?)```", ans.text, flags=re.S)
            self.assertIsNotNone(m, ans.text)
            return m.group(1)

        # Actually execute generated Python functions and assert real behavior.
        ns = {}
        exec(_code(extra_program("balanced parentheses checker", "python", {}, Turn(Effort.AUTO)), "python"), ns)
        self.assertTrue(ns["is_balanced"]("({[]})"))
        self.assertFalse(ns["is_balanced"]("([)]"))

        ns = {}
        exec(_code(extra_program("fibonacci generator", "python", {}, Turn(Effort.AUTO)), "python"), ns)
        self.assertEqual(ns["fibonacci"](7), [0, 1, 1, 2, 3, 5, 8])

        ns = {}
        exec(_code(extra_program("longest common prefix", "python", {}, Turn(Effort.AUTO)), "python"), ns)
        self.assertEqual(ns["longest_common_prefix"](["flower", "flow", "flight"]), "fl")

        ns = {}
        exec(_code(extra_program("chunk list", "python", {}, Turn(Effort.AUTO)), "python"), ns)
        self.assertEqual(ns["chunk"]([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

        ns = {}
        exec(_code(extra_program("age calculator", "python", {}, Turn(Effort.AUTO)), "python"), ns)
        from datetime import date
        self.assertEqual(ns["calculate_age"](2000, 12, 28, today=date(2026, 12, 28)), 26)
        self.assertEqual(ns["calculate_age"](2000, 12, 29, today=date(2026, 12, 28)), 25)

        # Actually execute generated JavaScript functions via node -e.
        if shutil.which("node"):
            js_diff = _code(extra_program("array difference helper", "javascript", {}, Turn(Effort.AUTO)), "javascript")
            res = subprocess.run(
                ["node", "-e", js_diff + "\nconsole.log(JSON.stringify(arrayDifference([1,2,3,4],[2,4])));"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "[1,3]")

            js_store = _code(extra_program("state store mini", "javascript", {}, Turn(Effort.AUTO)), "javascript")
            res = subprocess.run(
                ["node", "-e", js_store + "\nconst s=createStore(1); let seen=[]; s.subscribe(v=>seen.push(v)); s.set(5); console.log(JSON.stringify([s.get(), seen]));"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "[5,[5]]")

    def test_project_upgrades_with_node_check(self):
        import ast
        from lia.project_upgrades import plan_upgrade, unsupported_upgrade_hint

        class _Doc:
            def __init__(self, name, body):
                self.name = name
                self.body = body

        class _FakeProject:
            def __init__(self, mapping):
                self._files = dict(mapping)
                self.files = list(mapping)

            def read(self, name):
                return _Doc(name, self._files[name])

            def apply_plan(self, up):
                for rel_path, new_body, _note in up.edits:
                    self._files[rel_path] = new_body
                    if rel_path not in self.files:
                        self.files.append(rel_path)

        def _check_js(proj, fname):
            if shutil.which("node"):
                with tempfile.TemporaryDirectory() as tmp:
                    p = Path(tmp) / fname
                    p.write_text(proj.read(fname).body, encoding="utf-8")
                    res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                    self.assertEqual(res.returncode, 0, f"{fname}: {res.stderr}")

        # 1. Storm Arena 2D: chained multi-feature upgrade + tuning + title + CSS accent
        arena = _FakeProject(dict(match_blueprint("make me a fortnite clone").files))
        up = plan_upgrade(
            arena,
            "add abilities, weapons, minimap, kill feed, sound, pause, cover walls, set bots to 20, set hp to 200, and add high score",
        )
        self.assertIsNotNone(up)
        arena.apply_plan(up)
        _check_js(arena, "game.js")
        up2 = plan_upgrade(arena, "change title to Skyfall Royale")
        self.assertIsNotNone(up2)
        arena.apply_plan(up2)
        up3 = plan_upgrade(arena, "change accent color to #ff4d4f")
        self.assertIsNotNone(up3)
        arena.apply_plan(up3)
        js = arena.read("game.js").body
        html = arena.read("index.html").body
        css = arena.read("style.css").body
        for marker in (
            "shieldSurgeCd", "WEAPONS =", "mx = W - mw - 12", "killFeed",
            "function playTone(", "let paused = false;", "const walls =",
            "for (let i = 0; i < 20; i++)", "hp: 200", "lia_arena_best",
        ):
            self.assertIn(marker, js)
        self.assertIn("data-abilities", html)
        self.assertIn("data-weapon", html)
        self.assertIn("data-best", html)
        self.assertIn("<title>Skyfall Royale</title>", html)
        self.assertIn("--accent: #ff4d4f", css)

        # Idempotency + honest hint
        self.assertIsNone(plan_upgrade(arena, "can you add in abilities?"))
        hint = unsupported_upgrade_hint(arena, "can you add in abilities?")
        self.assertIsNotNone(hint)
        self.assertIn("Abilities are already installed", hint)
        self.assertNotIn("can't verify", hint.lower())

        # Generic file creation, literal replace, and real Python function append
        up_file = plan_upgrade(arena, "create file utils.py")
        self.assertIsNotNone(up_file)
        arena.apply_plan(up_file)
        self.assertIn("utils.py", arena.files)
        ast.parse(arena.read("utils.py").body)

        up_fn = plan_upgrade(arena, "add python function fibonacci", active_file="utils.py")
        self.assertIsNotNone(up_fn)
        arena.apply_plan(up_fn)
        self.assertIn("def fibonacci", arena.read("utils.py").body)
        ast.parse(arena.read("utils.py").body)

        up_rep = plan_upgrade(arena, "replace Skyfall Royale with Nova Arena")
        self.assertIsNotNone(up_rep)
        arena.apply_plan(up_rep)
        self.assertIn("Nova Arena", arena.read("index.html").body)

        # 2. Neon Snake 2D
        snake = _FakeProject(dict(match_blueprint("build neon snake").files))
        up = plan_upgrade(snake, "add pause, sound, high score, wrap around walls, abilities, and obstacles")
        self.assertIsNotNone(up)
        snake.apply_plan(up)
        _check_js(snake, "game.js")
        for m in ("let paused = false;", "function playTone(", "lia_snake_best", "goldFood", "const obstacles ="):
            self.assertIn(m, snake.read("game.js").body)

        # 3. Raycaster 3D
        rc = _FakeProject(dict(match_blueprint("make a 3d raycaster game").files))
        up = plan_upgrade(rc, "add sprint, sound, pause, more beacons, and crosshair")
        self.assertIsNotNone(up)
        rc.apply_plan(up)
        _check_js(rc, "game.js")
        for m in ("sprintMult", "function playTone(", "let paused = false;", "COMPASS"):
            self.assertIn(m, rc.read("game.js").body)
        self.assertIn("0/6", rc.read("index.html").body)

        # 4. Kanban Board
        kb = _FakeProject(dict(match_blueprint("make a kanban board").files))
        up = plan_upgrade(kb, "add localstorage, search filter, clear done, and priority tags")
        self.assertIsNotNone(up)
        kb.apply_plan(up)
        _check_js(kb, "app.js")
        for m in ("lia_kanban_v1", "data-ksearch", "data-kclear", "PRIORITIES"):
            self.assertIn(m, kb.read("app.js").body)

        # 5. Local Web App
        wa = _FakeProject(dict(match_blueprint("create a web app project").files))
        up = plan_upgrade(wa, "add localstorage, delete button, and export json")
        self.assertIsNotNone(up)
        wa.apply_plan(up)
        _check_js(wa, "app.js")
        for m in ("lia_webapp_items", "data-remove-card", "data-export-json"):
            self.assertIn(m, wa.read("app.js").body)

        # Unsupported feature request returns a project-aware hint instead of fact-check fallback.
        self.assertIsNone(plan_upgrade(arena, "add multiplayer voice chat"))
        mp_hint = unsupported_upgrade_hint(arena, "add multiplayer voice chat")
        self.assertIsNotNone(mp_hint)
        self.assertIn("game.js", mp_hint)
        self.assertIn("index.html", mp_hint)
        self.assertNotIn("can't verify", mp_hint.lower())

    def test_compositional_code_and_feature_synthesis(self):
        import ast
        from lia.code_synth import synthesize_code
        from lia.project_upgrades import plan_upgrade

        # 1. Python chained pipeline (exec + exact output)
        sym, code, _ = synthesize_code(
            "write a python function clean_scores taking scores that filters > 50, doubles each, sorts descending, and returns top 2",
            "python",
        )
        self.assertEqual(sym, "clean_scores")
        ns = {}
        exec(code, ns)
        self.assertEqual(ns["clean_scores"]([10, 60, 80, 70]), [160, 140])

        # 2. JS chained pipeline (node -e + exact output)
        if shutil.which("node"):
            sym, code, _ = synthesize_code(
                "write a js function cleanScores taking nums that filters even, squares each, and sums",
                "javascript",
            )
            self.assertEqual(sym, "cleanScores")
            res = subprocess.run(
                ["node", "-e", code + "\nconsole.log(cleanScores([1,2,3,4]));"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "20")

        # 3. Arbitrary class + CRUD store
        sym, code, _ = synthesize_code(
            "create a python class Rocket with name, thrust, fuel and store",
            "python",
        )
        self.assertEqual(sym, "Rocket")
        ns = {}
        exec(code, ns)
        store = ns["RocketStore"]()
        rid = store.add(ns["Rocket"](name="Saturn", thrust=3400, fuel=90))
        self.assertEqual(rid, 1)
        self.assertEqual(store.find_by_name("Saturn")[0].to_dict()["thrust"], 3400)

        # 4. Arbitrary finite state machine (Python exec + JS node -e)
        sym, code, _ = synthesize_code(
            "create a python state machine OrderFlow with states draft, paid, shipped, delivered",
            "python",
        )
        self.assertEqual(sym, "OrderFlow")
        ns = {}
        exec(code, ns)
        sm = ns["OrderFlow"]()
        self.assertEqual(sm.transition("paid"), "paid")
        with self.assertRaises(ValueError):
            sm.transition("delivered")

        if shutil.which("node"):
            sym, code, _ = synthesize_code(
                "create a js state machine OrderFlow with states draft, paid, shipped",
                "javascript",
            )
            res = subprocess.run(
                ["node", "-e", code + "\nconst s=new OrderFlow(); console.log(s.transition('paid'));"],
                capture_output=True, text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout.strip(), "paid")

        # 5. Arbitrary safe math formula function (Python + JS)
        sym, code, _ = synthesize_code(
            "write a python function net_price taking price, tax, discount that returns price * (1 + tax) - discount",
            "python",
        )
        ns = {}
        exec(code, ns)
        self.assertAlmostEqual(ns["net_price"](100, 0.2, 10), 110.0)
        # Ensure unsafe expression is rejected
        self.assertIsNone(
            synthesize_code("write a python function bad taking x that returns __import__('os').system('id')", "python")
        )

        # 6. Cofriend Code arbitrary feature synthesis on Storm Arena 2D
        class _Doc:
            def __init__(self, name, body):
                self.name = name
                self.body = body

        class _FakeProject:
            def __init__(self, mapping):
                self._files = dict(mapping)
                self.files = list(mapping)

            def read(self, name):
                return _Doc(name, self._files[name])

            def apply_plan(self, up):
                for rel_path, new_body, _note in up.edits:
                    self._files[rel_path] = new_body
                    if rel_path not in self.files:
                        self.files.append(rel_path)

        arena = _FakeProject(dict(match_blueprint("make me a fortnite clone").files))
        for req in (
            "add a mana counter starting at 100",
            "bind key f to heal 30",
            "add a section called Credits",
            "create file utils.py",
        ):
            up = plan_upgrade(arena, req)
            self.assertIsNotNone(up, f"Expected plan for {req!r}")
            arena.apply_plan(up)
        up_cls = plan_upgrade(arena, "add a class Enemy with name, hp, damage", active_file="utils.py")
        self.assertIsNotNone(up_cls)
        arena.apply_plan(up_cls)
        ast.parse(arena.read("utils.py").body)
        self.assertIn("data-stat-mana", arena.read("index.html").body)
        self.assertIn("liaKey_f", arena.read("game.js").body)
        self.assertIn('id="credits"', arena.read("index.html").body)
        self.assertIn("class Enemy:", arena.read("utils.py").body)
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "game.js"
                p.write_text(arena.read("game.js").body, encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

    def test_voxel_minecraft_blueprint_and_site(self):
        bp = match_blueprint("make me minecraft")
        self.assertIsNotNone(bp)
        self.assertEqual(bp.kind, "voxel")
        files = dict(bp.files)
        self.assertEqual(list(files), ["index.html", "style.css", "game.js", "README.md"])
        unused_cls, unused_ids = _unused_classes_and_ids(
            files["style.css"], files["index.html"], files["game.js"]
        )
        self.assertEqual(unused_cls, set())
        self.assertEqual(unused_ids, set())
        if shutil.which("node"):
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp) / "game.js"
                p.write_text(files["game.js"], encoding="utf-8")
                res = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)

        ans = site_request("make me minecraft", "make me minecraft", {}, {}, Turn(Effort.AUTO), in_code=True)
        self.assertIsNotNone(ans)
        self.assertIn("Voxel Craft 2D", ans.text)
        self.assertIn("<canvas", ans.text)

    def test_activity_spoken_confirmation_after_filler(self):
        from lia.engine import LiaEngine

        eng = LiaEngine(defer_packs=True)
        try:
            cid = eng.memory.create_conversation("voice-confirm")
            eng.respond("Hello", conversation_id=cid)
            r2 = eng.respond("I don't know what should we work on.", conversation_id=cid)
            self.assertIn("guessing game", r2.text.lower())
            r3 = eng.respond("Well, sure, I wanna try it.", conversation_id=cid)
            self.assertNotIn("not in my knowledge", r3.text.lower())
            self.assertTrue("```python" in r3.text or "guess" in r3.text.lower(), r3.text)
        finally:
            eng.close()


if __name__ == "__main__":
    unittest.main()
