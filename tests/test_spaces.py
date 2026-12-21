"""Isolation, backwards compatibility and simultaneous first start."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import threading
import unittest

from lia.memory import Memory
from lia.templates import TemplateStore
from lia.engine import DATA_DIR


class Spaces(unittest.TestCase):
    def test_scoped_archive(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "history.db"
            m = Memory(db)
            chat = m.create_conversation("Notes")
            code = m.create_conversation("Source", space="code")
            m.add_turn(code, "private notes", "local answer")
            self.assertEqual(m.chats(query="private", space="chat"), [])
            self.assertEqual(m.chats(query="private", space="code")[0]["id"], code)
            self.assertEqual(m.space(m.duplicate_chat(code)), "code")
            m.archive_conversation(code, True)
            self.assertEqual(len(m.chats(space="code")), 1)
            m.close()
            m = Memory(db)
            self.addCleanup(m.close)
            self.assertEqual(m.space(chat), "chat")
            self.assertEqual(m.space(code), "code")
            self.assertEqual(len(m.list_conversations(True, space="code")), 2)
            doc = m.export_json(cid=code)
            self.assertEqual(doc["conversations"][0]["space"], "code")
            self.assertNotIn("permissions", doc["conversations"][0])
            m.import_json(doc)
            self.assertEqual(len(m.list_conversations(True, space="code")), 3)
            doc["conversations"][0].pop("space")
            m.import_json(doc)
            self.assertEqual(len(m.list_conversations(True, space="chat")), 2)
            m.delete_conversation(code)
            self.assertIsNone(m.space(code))
            with self.assertRaises(ValueError):
                m.create_conversation("bad", space="bad")
            with self.assertRaises(ValueError):
                m.chats(space="wrong")

    def test_concurrent_seed(self):
        with tempfile.TemporaryDirectory() as d:
            stores = [
                TemplateStore(Path(d) / "templates.db", low_memory=i % 2 == 1)
                for i in range(4)
            ]
            gate = threading.Barrier(len(stores))

            def load(store):
                gate.wait(timeout=10)
                return store.load_json_file(DATA_DIR / "seed_templates.json")

            try:
                with ThreadPoolExecutor(max_workers=4) as pool:
                    counts = list(pool.map(load, stores))
                self.assertEqual(sum(r["added"] for r in counts), 383)
                self.assertTrue(all(store.indexed_count() == 383 for store in stores))
            finally:
                for store in stores:
                    store.close()
