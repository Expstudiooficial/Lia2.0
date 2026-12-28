"""Executable generalization benchmark for Challenges A-E + unseen compiled apps."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lia.app_compiler import compile_app, parse_app_spec
from lia.code_synth import synthesize_code
from lia.debug_loop import analyze_codebase, modify_python_project, run_debug_loop
from lia.project_blueprints import match_blueprint
from lia.project_history import ProjectHistory
from lia.project_upgrades import plan_upgrade


class _Doc:
    def __init__(self, name: str, body: str):
        self.name = name
        self.body = body


class _MemProject:
    def __init__(self, mapping: dict[str, str]):
        self._files = dict(mapping)
        self.files = list(mapping)

    def read(self, name: str) -> _Doc:
        return _Doc(name, self._files[name])

    def snapshot(self) -> dict[str, str]:
        return dict(self._files)

    def apply_plan(self, up, history: ProjectHistory | None = None, label: str | None = None):
        before = {p: self._files.get(p) for p, _, _ in up.edits}
        after = {p: body for p, body, _ in up.edits}
        for p, body, _ in up.edits:
            self._files[p] = body
            if p not in self.files:
                self.files.append(p)
        if history is not None:
            history.record(label or up.title, before, after)


class GeneralizationBenchmarkTests(unittest.TestCase):
    def _write_and_test_node(self, files: list[tuple[str, str]], extra_js: str = ""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in files:
                (root / name).write_text(content, encoding="utf-8")
            for js_name in ("core.js", "app.js"):
                if (root / js_name).exists():
                    chk = subprocess.run(["node", "--check", str(root / js_name)], capture_output=True, text=True)
                    self.assertEqual(chk.returncode, 0, f"{js_name}: {chk.stderr}")
            run_t = subprocess.run(["node", str(root / "test_core.js")], capture_output=True, text=True)
            self.assertEqual(run_t.returncode, 0, run_t.stdout + run_t.stderr)
            if extra_js:
                run_x = subprocess.run(["node", "-e", extra_js], cwd=str(root), capture_output=True, text=True)
                self.assertEqual(run_x.returncode, 0, run_x.stdout + run_x.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_challenge_a_expense_tracker(self):
        bp = match_blueprint(
            "Build an offline expense tracker with editable transactions, category budgets, charts, CSV import/export, persistence, and undo/redo"
        )
        self.assertIsNotNone(bp)
        self.assertEqual(bp.kind, "compiled_app")
        extra = """
const assert = require('assert');
const { createStore } = require('./core.js');
const s = createStore();
s.setBudget('Food', 50);
s.addRecord('Transaction', { title: 'Groceries', amount: 35, category: 'Food', date: '2026-12-28', note: 'Weekly' });
s.addRecord('Transaction', { title: 'Dinner', amount: 25, category: 'Food', date: '2026-12-28', note: 'Cafe' });
const sum = s.budgetSummary('Transaction', 'category', 'amount').find(x => x.category === 'Food');
assert.strictEqual(sum.spent, 60);
assert.strictEqual(sum.overBudget, true);
assert.strictEqual(s.chartData('Transaction', 'category', 'amount')[0].value, 60);
assert.strictEqual(s.undo(), true);
assert.strictEqual(s.listRecords('Transaction').length, 1);
assert.strictEqual(s.redo(), true);
assert.strictEqual(s.listRecords('Transaction').length, 2);
const csv = s.exportCSV('Transaction');
const s2 = createStore();
assert.strictEqual(s2.importCSV('Transaction', csv), 2);
console.log('CHALLENGE_A_OK');
"""
        self._write_and_test_node(bp.files, extra)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_challenge_b_project_management_tool(self):
        bp = match_blueprint(
            "Build a project management tool with projects, tasks, dependencies, filtering, deadlines, persistence, and export"
        )
        self.assertIsNotNone(bp)
        self.assertEqual(bp.kind, "compiled_app")
        extra = """
const assert = require('assert');
const { createStore } = require('./core.js');
const s = createStore();
const p = s.addRecord('Project', { name: 'Alpha', owner: 'Andrej', deadline: '2027-01-15', status: 'Active' });
const t1 = s.addRecord('Task', { title: 'Design IR', project_id: p.id, depends_on: '', deadline: '2027-01-05', priority: 'High', status: 'Todo' });
const t2 = s.addRecord('Task', { title: 'Implement pass', project_id: p.id, depends_on: t1.id, deadline: '2027-01-10', priority: 'High', status: 'Blocked' });
assert.strictEqual(s.canComplete('Task', t2.id).ok, false);
s.updateRecord('Task', t1.id, { status: 'Done' });
assert.strictEqual(s.canComplete('Task', t2.id).ok, true);
assert.strictEqual(s.listRecords('Task', { query: 'Design' }).length, 1);
console.log('CHALLENGE_B_OK');
"""
        self._write_and_test_node(bp.files, extra)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_challenge_c_game_and_selective_undo(self):
        bp = match_blueprint("make me a fortnite clone")
        proj = _MemProject(dict(bp.files))
        hist = ProjectHistory()

        up_ab = plan_upgrade(proj, "add abilities, weapons, minimap, pause, and sound")
        self.assertIsNotNone(up_ab)
        proj.apply_plan(up_ab, hist, label="Add abilities, weapons, minimap, pause, sound")

        up_col = plan_upgrade(proj, "change accent color to #ef4444")
        self.assertIsNotNone(up_col)
        proj.apply_plan(up_col, hist, label="Change accent color graphics")

        self.assertIn("--accent: #ef4444", proj.read("style.css").body)
        res = hist.selective_undo(proj.snapshot(), "undo the color graphics changes")
        self.assertIsNotNone(res)
        _, rev_edits = res
        for path, body, _ in rev_edits:
            proj._files[path] = body

        # Color reverted while abilities/weapons/minimap remain intact
        self.assertNotIn("--accent: #ef4444", proj.read("style.css").body)
        self.assertIn("shieldSurgeCd", proj.read("game.js").body)
        self.assertIn("WEAPONS =", proj.read("game.js").body)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "game.js"
            p.write_text(proj.read("game.js").body, encoding="utf-8")
            chk = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_challenge_d_existing_project_mod_and_debug_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Unfamiliar Python codebase with an existing bug (missing colon)
            (root / "math_ops.py").write_text(
                "def clamp(x, lo, hi)\n    return max(lo, min(hi, x))\n",
                encoding="utf-8",
            )
            (root / "test_math_ops.py").write_text(
                "import unittest\nfrom math_ops import clamp\n"
                "class T(unittest.TestCase):\n"
                "    def test_clamp(self): self.assertEqual(clamp(15, 0, 10), 10)\n",
                encoding="utf-8",
            )
            info = analyze_codebase(root)
            self.assertIn("test_math_ops.py", info["test_files"])

            # Autonomous repair fixes missing colon and passes existing tests
            rep = run_debug_loop(root)
            self.assertTrue(rep.passed, rep.stderr)
            self.assertTrue(rep.repairs)

            # Synthesize a new function into the unfamiliar project and verify both test suites pass
            rep2 = modify_python_project(
                root,
                "math_ops.py",
                "write a python function norm_scores taking scores that filters > 0, doubles each, and sorts descending",
                test_code=(
                    "import unittest\nfrom math_ops import norm_scores\n"
                    "class T2(unittest.TestCase):\n"
                    "    def test_norm(self): self.assertEqual(norm_scores([-2, 3, 5]), [10, 6])\n"
                ),
            )
            self.assertTrue(rep2.passed, rep2.stderr)

    def test_challenge_e_novel_algorithm(self):
        sym, code, _ = synthesize_code(
            "write a python function trim_outliers taking readings that filters >= 10, filters <= 90, deduplicates, sorts ascending, and averages",
            "python",
        )
        ns = {}
        exec(code, ns)
        self.assertEqual(sym, "trim_outliers")
        self.assertEqual(ns["trim_outliers"]([2, 20, 20, 40, 60, 150]), 40.0)

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_unseen_workout_log_compiles_and_passes(self):
        spec = parse_app_spec("Build a workout log with exercises, sets, reps, weight, charts, csv export, and undo/redo")
        self.assertIsNotNone(spec)
        compiled = compile_app(spec)
        self._write_and_test_node(compiled.files)


if __name__ == "__main__":
    unittest.main()
