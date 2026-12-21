import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from lia import LiaEngine
from lia.inspection import decode_message_details
from lia.memory import Memory
from lia.web_research import WebRequest, research


class PublicStarterTests(unittest.TestCase):
    def setUp(self):
        delay = patch.dict('os.environ', {'LIA_MIN_THINK': '0'})
        delay.start()
        self.addCleanup(delay.stop)
        self.engine = LiaEngine()
        self.addCleanup(self.engine.close)

    def test_seed_bundle_and_local_graph(self):
        self.assertEqual(self.engine.templates.indexed_count(), 383)
        self.assertEqual(len(self.engine.templates), 383 + self.engine.templates.reference.total)
        response = self.engine.respond('Which countries border both Italy and Germany?')
        self.assertIn('Austria, France, Switzerland', response.text)

    def test_scoped_conversation_and_recorded_steps(self):
        chat = self.engine.memory.create_conversation('Example')
        self.engine.respond('My keys are in the blue pouch', conversation_id=chat)
        self.engine.respond('I moved the blue pouch to the desk', conversation_id=chat)
        reply = self.engine.respond('Where are my keys?', conversation_id=chat)
        self.assertIn('blue pouch', reply.text)
        self.assertIn('desk', reply.text)
        archived = self.engine.memory.history(chat)[-1]
        label, detail = decode_message_details(archived.details)
        self.assertEqual(label, 'Reasoning')
        self.assertIn('memory_query', detail)
        self.assertNotIn('blue pouch', self.engine.respond('Where are my keys?').text)

    def test_generated_python_and_valid_word_preserved(self):
        reply = self.engine.respond('Write Python code to count words in a string')
        self.assertIn('return len(text.split())', reply.text)
        self.assertIn('example checks passed', reply.text)
        self.assertNotIn('count', reply.corrections)

    def test_archive_upgrade_preserves_existing_turns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'old.db'
            with sqlite3.connect(path) as old:
                old.executescript('''
                    CREATE TABLE conversations(id TEXT PRIMARY KEY, title TEXT, created_at REAL, archived INTEGER);
                    CREATE TABLE messages(id INTEGER PRIMARY KEY, conversation_id TEXT, role TEXT, text TEXT, created_at REAL);
                    INSERT INTO conversations VALUES ('test', 'Old chat', 0, 0);
                    INSERT INTO messages VALUES (1, 'test', 'user', 'Old question', 0);
                ''')
            migrated = Memory(path)
            try:
                self.assertEqual(migrated.history('test')[0].text, 'Old question')
                self.assertEqual(migrated.history('test')[0].details, '')
            finally:
                migrated.close()

    @patch('lia.web_research._search_duck', return_value=())
    @patch('lia.web_research._get_json')
    def test_explicit_research_links_to_provider_result(self, get, duck):
        get.return_value = json.loads('{"query":{"search":[{"title":"Query plan","snippet":"A sequence of steps"}]}}')
        result = research(WebRequest('query plan'), key='')
        self.assertIn('https://en.wikipedia.org/wiki/Query_plan', result.render())
        self.assertEqual(get.call_args.args[1]['srsearch'], 'query plan')
