from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
import sqlite3

from jarvis.memory import PreferenceStore, handle_memory_command
from jarvis.chat import ChatError, ChatSession
from jarvis.desktop import respond


class MemoryTests(TestCase):
    def test_database_failure_does_not_silently_lose_preferences_or_call_model(self):
        store, client = Mock(), Mock()
        store.all.side_effect = sqlite3.DatabaseError('corrupt database')
        session = ChatSession(client=client, preferences=store)
        with self.assertRaisesRegex(ChatError, 'Cannot read saved preferences'):
            session.ask('hello')
        client.chat.assert_not_called()
        self.assertEqual(session.history, [])
        self.assertIn('Could not access', handle_memory_command('/memory', store))

    def test_preferences_persist_update_and_delete(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'prefs.sqlite3'
            store = PreferenceStore(path)
            self.assertEqual(store.all(), {})
            self.assertFalse(path.exists())
            store.save('name', 'Alex')
            self.assertEqual(PreferenceStore(path).all(), {'name': 'Alex'})
            store.save('name', 'Sam')
            store.save('language', 'English')
            store.forget('name')
            self.assertEqual(store.all(), {'language': 'English'})
            store.forget('all')
            self.assertEqual(PreferenceStore(path).all(), {})

    def test_invalid_values_and_sql_characters(self):
        with TemporaryDirectory() as directory:
            store = PreferenceStore(Path(directory) / 'prefs.sqlite3')
            for key, value in [('password', 'secret'), ('name', ''), ('name', 'x' * 201), ('name', 'a\nb')]:
                with self.assertRaises(ValueError):
                    store.save(key, value)
            store.save('name', "O'Brien")
            self.assertEqual(store.all()['name'], "O'Brien")

    def test_commands_do_not_save_ordinary_conversation(self):
        store = Mock()
        self.assertIsNone(handle_memory_command('Remember my name is Alex', store))
        store.save.assert_not_called()
        self.assertIn('Saved', handle_memory_command('/remember name=Alex', store))
        store.save.assert_called_once_with('name', 'Alex')
        handle_memory_command('/forget all', store)
        store.forget.assert_called_once_with('all')

    def test_chat_uses_current_preferences_and_reset_keeps_them(self):
        with TemporaryDirectory() as directory:
            store = PreferenceStore(Path(directory) / 'prefs.sqlite3')
            client = Mock()
            client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content='Hello'))
            session = ChatSession(client=client, preferences=store)
            store.save('name', 'Alex')
            session.ask('hello')
            self.assertIn('Alex', client.chat.call_args.kwargs['messages'][0]['content'])
            session.reset()
            self.assertEqual(store.all(), {'name': 'Alex'})
            store.forget('all')
            session.ask('hello')
            self.assertNotIn('Alex', client.chat.call_args.kwargs['messages'][0]['content'])

    def test_desktop_commands_bypass_model(self):
        with TemporaryDirectory() as directory:
            store = PreferenceStore(Path(directory) / 'prefs.sqlite3')
            session = Mock()
            respond(session, '/remember response_style=brief', store)
            self.assertIn('brief', respond(session, '/memory', store))
            respond(session, '/forget all', store)
            self.assertIn('No saved', respond(session, '/memory', store))
            respond(session, '/reset', store)
            session.reset.assert_called_once()
            session.ask.assert_not_called()
            respond(session, 'hello', store)
            session.ask.assert_called_once_with('hello')
