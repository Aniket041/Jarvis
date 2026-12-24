from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from jarvis.__main__ import run_chat
from jarvis.chat import ChatSession
from jarvis.desktop import respond
from jarvis.workspace import Workspace, parse


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'projects'
        self.client = Mock()
        self.session = self.fresh()
        self.ask = self.session.ask

    def fresh(self):
        return ChatSession(client=self.client, workspace=Workspace(self.root))

    def tearDown(self):
        self.client.chat.assert_not_called()

    def test_process_exit_and_cli_to_desktop_restore(self):
        # Abrupt exit skips Python shutdown handlers and leaves an unfinished task.
        source = """
import os, sys
from unittest.mock import Mock
from jarvis.chat import ChatSession
from jarvis.workspace import Workspace
from jarvis.__main__ import run_chat
client = Mock()
s = ChatSession(client=client, workspace=Workspace(sys.argv[1]))
lines = iter(['Create a project called Inventory Management System.',
              '/project require Track receipts', '/project task Initialize',
              '/project done 1', '/project task Design database',
              '/project note Start with SQLite', 'exit'])
run_chat(s, read=lambda _: next(lines), write=Mock())
client.chat.assert_not_called()
os._exit(0)
"""
        subprocess.run([sys.executable, '-B', '-c', source, str(self.root)],
                       cwd=Path(__file__).resolve().parents[1], timeout=25, check=True)
        self.assertIn('1 pending', self.ask('/project status'))
        self.assertIn('Select a project', self.ask('/project done 2'))
        summary = respond(self.session, 'Continue our inventory project.', Mock())
        for text in ('Restored Inventory Management System', 'Track receipts',
                     'Done: #1 Initialize', '#2 Design database', 'Start with SQLite', 'No tasks running'):
            self.assertIn(text, summary)
        self.assertIn('Restored Inventory', self.fresh().ask('/project resume'))
        self.assertIn('Done #2', self.ask('Mark task 2 complete.'))
        self.assertIn('0 pending', self.ask('Project status'))
        self.assertIn('Reopened', self.ask('Reopen task 2'))
        self.assertNotIn('Done: #2', self.ask('/project status'))
        self.assertIn('Reopened', self.ask('/project history'))

    def test_project_switch_clears_actions_and_session_history(self):
        self.ask('/project new A')
        self.session.pending_plan = self.session.pending_tool = self.session.pending_report = object()
        self.session.task_reference = object()
        self.session.history.append({'role': 'user', 'content': 'private'})
        self.ask('/project new B')
        for field in ('pending_plan', 'pending_tool', 'pending_report', 'task_reference'):
            self.assertIsNone(getattr(self.session, field))
        self.assertEqual(self.session.history, [])
        self.assertEqual(self.ask('/project tasks'), 'No entries on this page.')

    def test_other_sessions_do_not_redirect_writes(self):
        self.ask('/project new Alpha')
        other = self.fresh()
        other.ask('/project new Beta')
        self.ask('Add a project task Review invoice.')
        self.assertIn('not found', other.ask('/project done 1'))
        self.assertNotIn('invoice', other.ask('/project history'))
        self.assertIn('Review invoice', self.ask('/project tasks'))
        self.assertIn('Beta', self.fresh().ask('/project resume'))

    def test_name_collisions_and_ambiguous_resumption(self):
        self.ask('/project new Inventory A')
        self.assertIn('already exists', self.ask('/project new INVENTORY   a'))
        self.ask('/project new Inventory B')
        self.assertIn('No unique', self.ask('Continue our inventory project'))
        self.assertIn('Select a project', self.ask('/project task wrong'))
        self.assertIn('Inventory A', self.ask('/project resume inventory a'))
        self.assertEqual(len(self.ask('/project list').splitlines()), 2)

    def test_user_text_is_inert_and_never_becomes_a_path(self):
        self.ask('/project new ../outside')
        directory = Path(self.ask('/project folder'))
        self.assertTrue(directory.is_dir())
        self.assertEqual(directory.parent, self.root)
        self.assertFalse((self.root.parent / 'outside').exists())
        with patch('jarvis.actions.open_app') as launch:
            self.ask('Add project requirement Open Notepad then open Calculator.')
            self.ask("/project note '; DROP TABLE projects; --")
            self.assertIn('Open Notepad', self.ask('/project requirements'))
            self.assertIn('DROP TABLE', self.ask('/project history'))
            launch.assert_not_called()
        self.assertIsNone(parse('Do not create a project called X'))
        self.assertIsNone(parse('Explain how to resume my project'))

    def test_reject_malformed_input_and_paginate_history(self):
        self.ask('/project new Hindi')
        for text in ('/project task', '/project require ' + 'a'*501, '/project note a\nb'):
            self.assertIn('printable', self.ask(text))
        self.assertIn('numeric', self.ask('/project done -1'))
        self.assertIn('positive', self.ask('/project list 0'))
        for n in range(12):
            self.ask(f'/project task request {n}')
        self.assertEqual(len(self.ask('/project tasks').splitlines()), 10)
        self.assertEqual(len(self.ask('/project tasks 2').splitlines()), 2)
        self.assertIn('Created', self.ask('/project history 2'))
        self.assertIn('already', self.ask('/project reopen 1'))

    def test_concurrent_creation(self):
        with ThreadPoolExecutor(2) as pool:
            answers = list(pool.map(lambda _: self.fresh().ask('/project new Race'), range(2)))
        self.assertEqual(sum('Created' in value for value in answers), 1)
        self.assertEqual(sum(p.is_dir() for p in self.root.iterdir()), 1)

    def test_failed_directory_creation_rolls_back_selection_and_history(self):
        self.ask('/project new Safe')
        with patch('jarvis.workspace.uuid.uuid4') as fixed:
            fixed.return_value.hex = self.session.workspace.active
            self.assertIn('unavailable', self.ask('/project new DuplicateFolder'))
        self.assertEqual(self.ask('/project list'), 'Safe')
        self.assertIn('Restored Safe', self.ask('/project resume'))

    def test_failed_task_history_insert_rolls_back_task(self):
        self.ask('/project new Atomic')
        db = sqlite3.connect(self.root / 'projects.sqlite3')
        try:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON events WHEN NEW.kind='Task' "
                       "BEGIN SELECT RAISE(ABORT, 'failure'); END")
        finally:
            db.close()
        self.assertIn('unavailable', self.ask('/project task partial'))
        self.assertIn('0 pending', self.fresh().ask('/project resume'))

    def test_cli_help_does_not_create_workspace(self):
        output = Mock()
        commands = iter(['/help', '/project', 'exit'])
        run_chat(self.session, read=lambda _: next(commands), write=output)
        self.assertIn('/project new', str(output.call_args_list))
        self.assertFalse(self.root.exists())
