"""Small synthetic projects only. No shell, external services or real developer files."""

import os
import subprocess
import shutil
import unittest
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from lia.project_space import ProjectSpace, redact, inspect_file
from lia.project_actions import Runner, plan, rename_symbol, fix


class CodeWorkspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        self.file = self.project / "items.py"
        self.broken = "def total(values):\n    return sum(vaues)\n"
        self.file.write_text(self.broken)
        self.s = ProjectSpace(self.project, self.root / "audit")
        self.r = Runner(self.s)

    def run_tests(self):
        return self.r.run(self.r.prepare("Python tests", 10).token)

    def test_failed_to_fixed_and_back(self):
        test = self.project / "test_items.py"
        test.write_text(
            "import unittest,items\nclass Test(unittest.TestCase):\n    def test_total(self):self.assertEqual(items.total([1,4]),5)\n"
        )
        self.assertEqual(self.run_tests().status, "failed")
        self.assertEqual(self.s.scan(), ["items.py", "test_items.py"])
        self.assertIn("values", str(self.s.search("values")))
        self.assertIn("total", str(self.s.search("total", symbols=True)))
        p = plan(
            self.s,
            self.s.read("items.py"),
            "fix and add a regression test for total([2,4,8]) == 14",
        )
        self.assertEqual(self.file.read_text(), self.broken)
        self.assertEqual(len(p.edits), 2)
        with self.assertRaises(ValueError):
            self.s.apply("stale")
        self.assertIn("sum(values)", p.report)
        self.s.apply(p.token)
        with self.assertRaises(ValueError):
            self.s.apply(p.token)
        result = self.run_tests()
        self.assertEqual(result.status, "finished", result.output)
        self.assertIn("Ran 2 tests", result.output)
        undo = self.s.rollback()
        self.assertIn("Remove the newly created file", undo.report)
        self.s.apply(undo.token)
        self.assertEqual(self.file.read_text(), self.broken)
        self.assertFalse((self.project / "test_items_total.py").exists())

    def test_lost_update_and_cancel(self):
        d = self.s.read("items.py")
        p = self.s.propose([(d, "x=123", "example")])
        self.file.write_text("value=4")
        with self.assertRaises(ValueError):
            self.s.apply(p.token)
        with self.assertRaises(ValueError):
            self.s.propose([(d, "x=55", "example")])
        self.assertEqual(self.file.read_text(), "value=4")
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            self.s.scan(cancel)
        cmd = self.r.prepare("Python tests")
        with self.assertRaises(InterruptedError):
            self.r.run(cmd.token, cancel)

    def test_multi_file_rollback(self):
        a, b = self.s.read("items.py"), self.s.read("new.txt", True)
        p = self.s.propose([(a, "x=4", "a"), (b, "hello", "b")])
        write = self.s._write

        def fail(name, old, new):
            if name == "new.txt":
                raise OSError("test failure")
            write(name, old, new)

        with patch.object(self.s, "_write", side_effect=fail):
            with self.assertRaises(OSError):
                self.s.apply(p.token)
        self.assertEqual(self.file.read_text(), self.broken)

    def test_scoped_traversal_and_secrets(self):
        for name in (
            "../escape.py",
            "/tmp/x.py",
            ".git/index",
            "x/../../a.py",
            "D:/code/x.py",
            "pass.txt:extra",
            "C:\\code\\a.py",
            "../project/items.py",
            ".env",
            "secrets.json",
            "node_modules/app.js",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.s.read(name, new=True)
        for value in (
            "api_key='abcdefghijk'",
            "Authorization: Bearer abcdefghijklmn",
            "https://name:verypriv@host/path",
        ):
            self.assertNotIn(value, redact("a\n" + value))
            (self.project / "config.txt").write_text(value)
            with self.assertRaises(ValueError):
                self.s.read("config.txt")
        self.assertNotIn("config.txt", self.s.scan())
        with self.assertRaises(ValueError):
            self.s.propose(
                [(self.s.read("items.py"), "password='keepmeout'", "sample")]
            )

    @unittest.skipIf(os.name == "nt", "symlink creation may be unavailable")
    def test_links(self):
        outside = self.root / "other"
        outside.mkdir()
        data = outside / "test.py"
        data.write_text("ok")
        (self.project / "link").symlink_to(outside, target_is_directory=True)
        (self.project / "linked.py").symlink_to(data)
        os.link(data, self.project / "hard.py")
        for name in ("link/test.py", "linked.py", "hard.py"):
            with self.assertRaises(ValueError):
                self.s.read(name)
        self.assertEqual(self.s.scan(), ["items.py"])

    def test_instruction_and_validation(self):
        self.assertEqual(self.run_tests().status, "no tests discovered")
        for fake in ("python -c print(1)", "Git add", "Node install", "shell"):
            with self.assertRaises(ValueError):
                self.r.prepare(fake)
        for text in (
            "write test for total(open('file')) == 3",
            "test total([1]) == eval('1')",
            "test total(a) == 1",
        ):
            with self.assertRaises(ValueError):
                plan(self.s, self.s.read("items.py"), text)
        with self.assertRaises(ValueError):
            self.r.run("invalid")
        self.assertFalse(self.s.trusted)

    def test_timeout_truncation_and_secret_redaction(self):
        p = self.project / "test_limits.py"
        p.write_text("import time\ntime.sleep(8)\n")
        result = self.r.run(self.r.prepare("Python tests", 1).token)
        self.assertEqual(result.status, "timed out")
        self.assertLess(result.seconds, 5)
        cancel = threading.Event()
        timer = threading.Timer(0.25, cancel.set)
        timer.start()
        self.addCleanup(timer.cancel)
        self.assertEqual(
            self.r.run(self.r.prepare("Python tests", 10).token, cancel).status,
            "cancelled",
        )
        p.write_text("print('api_key=testfixturemagic')\n")
        result = self.run_tests()
        self.assertNotIn("testfixturemagic", result.output)
        self.assertIn("withheld", result.output)
        p.write_text("print('Q'*410000)")
        self.assertEqual(self.run_tests().status, "output limit")

    def test_refactor_and_encoding(self):
        text = "def speak(x):\n    # speak here\n    return 'speak'\n"
        self.assertEqual(
            rename_symbol(text, "speak", "talk"), text.replace("def speak", "def talk")
        )
        self.file.write_bytes(text.replace("\n", "\r\n").encode("utf-8-sig"))
        d = self.s.read("items.py")
        self.s.apply(plan(self.s, d, "rename speak to talk").token)
        self.assertEqual(
            self.file.read_bytes(),
            text.replace("def speak", "def talk")
            .replace("\n", "\r\n")
            .encode("utf-8-sig"),
        )
        self.s.apply(plan(self.s, self.s.read("items.py"), "write docs").token)
        self.assertIn("talk", (self.project / "items.py.md").read_text())

    def test_repair(self):
        self.assertIn("def send():", fix("def send()\n    return 32\n", "a.py")[0])
        self.assertIn(
            "    obj.append",
            fix("def add(obj):\n    obj = obj.append(4)\n    return obj", "a.py")[0],
        )

    @unittest.skipUnless(shutil.which("git"), "requires local git")
    def test_git_checkpoint(self):
        def git(*args):
            return subprocess.check_output(
                ["git", *args], cwd=self.project, stderr=subprocess.STDOUT
            ).decode()

        git("init", "-q")
        git("add", "items.py")
        git(
            "-c",
            "user.name=Smoke",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        )
        before = git("rev-parse", "HEAD")
        for action in ("Git status", "Git diff", "Git checkpoint"):
            cmd = self.r.prepare(action)
            self.assertEqual(self.r.run(cmd.token).code, 0)
        self.assertIn("cofriend/checkpoint-", git("branch", "--list"))
        self.assertEqual(git("rev-parse", "HEAD"), before)

    def test_terminal_approval_and_arguments(self):
        (self.project / "echo.py").write_text("import sys\nprint(sys.argv[1:])\n")
        p = self.r.terminal('python echo.py "left right"')
        self.assertFalse(self.r.trusted(p))
        result = self.r.run(p.token, trust=True)
        self.assertIn("['left right']", result.output)
        self.assertFalse(self.r.trusted(p))
        t = self.r.terminal("python -m unittest")
        self.r.run(t.token, trust=True)
        self.assertTrue(self.r.trusted(t))
        self.r.revoke()
        self.assertFalse(self.r.trusted(t))
        for bad in (
            "python -c nothing",
            "python ../escape.py",
            "git checkout",
            "python echo.py | echo x",
            "python echo.py password=unknown123",
        ):
            with self.assertRaises((ValueError, FileNotFoundError)):
                self.r.terminal(bad)
