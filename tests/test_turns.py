"""Regressions for limits, attachment boundaries, chat management and atomic storage."""

import tempfile
import threading
import unittest
from pathlib import Path

from lia.deliberation import Limits, Turn, LimitReached
from lia.knowledge import KnowledgeBase, Fact
from lia.memory import Memory
from lia.reasoning import Effort
from lia.working import restore, serialize


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.m = Memory()
        self.addCleanup(self.m.close)
        self.a = self.m.create_conversation("Alpha")
        self.b = self.m.create_conversation("Beta")

    def test_scoped_search(self):
        m = self.m
        m.add_turn(self.a, "A yellow bicycle", "Blue wheels")
        for _ in range(32):
            m.add_turn(self.b, "bicycle", "Another bicycle")
        m.add_turn(self.a, "bicycle", "bicycle")
        self.assertEqual(
            m.search("yellow bicycle", cid=self.a, limit=1)[0].text, "A yellow bicycle"
        )
        self.assertEqual(
            m.context(self.a, query="yellow", recent=1, relevant=1)[0].text,
            "A yellow bicycle",
        )
        m.organize(self.a, folder="  Old  bike ", pinned=True)
        self.assertEqual(m.chats()[0]["folder"], "Old bike")
        self.assertEqual(m.chats(query="wheels")[0]["id"], self.a)
        self.assertEqual(
            m.earlier(self.a, before=m.history(self.a)[2].id, limit=1)[0].text,
            "Blue wheels",
        )
        m.organize(self.a, trash=True)
        self.assertFalse(m.search("yellow"))
        self.assertFalse(m.chats(query="Alpha"))
        self.assertEqual(m.chats("trash")[0]["id"], self.a)
        self.assertEqual([x["id"] for x in m.list_conversations()], [self.b])
        self.assertNotIn("yellow", str(m.export_json()))
        m.organize(self.a, trash=False)
        self.assertTrue(m.search("yellow"))

    def test_archive_collision_and_rollback(self):
        m = self.m
        m.remember("theme", "blue")
        m.add_turn(self.a, "start", "one", snapshot="first")
        m.add_turn(self.a, "next", "two", snapshot="second")
        m.organize(self.a, pinned=True)
        branch = m.duplicate_chat(self.a, m.history(self.a)[1].id)
        self.assertEqual(m.message_count(branch), 2)
        self.assertFalse(m.working_state(branch))
        self.assertEqual(m.working_state(m.duplicate_chat(self.a)), "second")
        archive = m.export_json(cid=self.a)
        self.assertFalse(archive["long_term"])
        m.import_json(archive)
        self.assertEqual(m.message_count(self.a), 4)
        self.assertEqual(len([c for c in m.chats() if c["pinned"]]), 2)
        before = m.export_json()
        archive["messages"].append({"role": "user", "conversation_id": self.b})
        with self.assertRaises(ValueError):
            m.import_json(archive)
        self.assertEqual(before, m.export_json())
        m.delete_conversation(self.a)
        self.assertFalse(m.working_state(self.a))
        self.assertEqual(m.add_turn(self.a, "a", "b"), -1)

    def test_serialization(self):
        data = {"counts": {"boxes": {("sam", "amy"): 4}}, "notes": {"city": "Žilina"}}
        self.assertEqual(restore(serialize(dict(data, extra="attachment"))), data)
        for text in [
            "{}x",
            '{"items":[["notes",1]]}',
            '{"items":[["exec",0]]}',
            "[" * 5000,
        ]:
            self.assertEqual(restore(text), {})
        self.assertFalse(serialize({"notes": {"a": "x" * 99000}}))

    def test_pending_memory(self):
        with Turn(Effort.HIGH) as turn:
            turn.store = self.m
            self.m.remember("a", "1")
            self.assertEqual(self.m.recall("A"), "1")
        self.assertFalse(self.m.recall("A"))
        self.m.add_turn(self.a, "q", "a", changes=turn.writes)
        self.assertEqual(self.m.recall("A"), "1")


class EngineTurnTests(unittest.TestCase):
    def test_cancel_and_restart(self):
        from lia import LiaEngine

        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "chats"
            e = LiaEngine(memory_path=db, defer_packs=True)
            try:
                a = e.memory.create_conversation()
                b = e.memory.create_conversation()
                e.respond("Mira has 23 scarves.", conversation_id=a)
                flag = threading.Event()

                def cancel(event):
                    if event.stage == "compose":
                        flag.set()

                with self.assertRaises(InterruptedError):
                    e.respond(
                        "Actually Mira has 5 scarves.",
                        conversation_id=a,
                        observe=cancel,
                        cancel=flag,
                    )
                self.assertEqual(e.memory.message_count(a), 2)
                self.assertIn(
                    "23",
                    e.respond(
                        "How many scarves does Mira have?", conversation_id=a
                    ).text,
                )
                e.respond(
                    "Do not store raw_note_375",
                    store_as="Attachment",
                    conversation_id=a,
                )
                self.assertNotIn("raw_note", e.memory.working_state(a))
                self.assertEqual(e.memory.history(a)[-2].text, "Attachment")
            finally:
                e.close()
            e = LiaEngine(memory_path=db, defer_packs=True)
            try:
                ask = lambda cid: e.respond(
                    "How many scarves does Mira have?", conversation_id=cid
                ).text
                self.assertNotIn("23", ask(b))
                self.assertIn("23", ask(a))
                e.forget_context(a)
                self.assertNotIn("23", ask(a))
            finally:
                e.close()

    def test_index_lifecycle(self):
        kb = KnowledgeBase()
        f = Fact("star", "orbits", "center", 0.8)
        kb.add_fact(f)
        self.assertEqual(kb.query("star"), [f])
        self.assertTrue(kb.discard_id(f.id))
        self.assertFalse(kb.query(predicate="orbits"))
        kb.add_fact(f)
        kb.add_fact(Fact("comet", "orbits", "star", 0.9, id=f.id))
        self.assertFalse(kb.query("star"))
        self.assertTrue(kb.query("comet"))

    def test_limits(self):
        self.assertEqual(Effort("Ultra High"), Effort.ULTRA_HIGH)
        for kw in (
            dict(seconds=float("nan")),
            dict(depth=0),
            dict(verification=True),
            dict(memory_mib=-2),
        ):
            with self.assertRaises(ValueError):
                Limits(**kw)
        for args in (dict(depth=3), dict(bytes_used=2**21), dict(n=4)):
            with Turn(Effort.LOW, Limits(operations=3)) as turn:
                with self.assertRaises(LimitReached):
                    turn.charge(**args)


if __name__ == "__main__":
    unittest.main()
