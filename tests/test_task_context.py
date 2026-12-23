import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jarvis.chat import ChatSession
from jarvis.task_context import TaskReference


class TaskContextTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content='Hello', tool_calls=None))
        self.session = ChatSession(client=self.client)

    def test_math_chain_is_local(self):
        self.assertEqual(self.session.ask('calculate 4+4'), '4+4 = 8.')
        self.assertTrue(self.session.ask('multiply that result by three').endswith(' = 24.'))
        self.assertTrue(self.session.ask('subtract four from it').endswith(' = 20.'))
        self.assertTrue(self.session.ask('add two to that').endswith(' = 22.'))
        self.client.chat.assert_not_called()

    def test_app_reference_uses_actual_result(self):
        self.session.record_local_action('open browser', 'Launch requested for microsoft edge.')
        with patch('jarvis.actions.close_app', return_value='Close requested.') as close:
            self.assertEqual(self.session.ask('Can you close it for me?'), 'Close requested.')
            close.assert_called_once_with('microsoft edge')
        self.client.chat.assert_not_called()
        self.assertIsNone(self.session.task_reference)

    def test_missing_wrong_kind_and_expired_references_clarify(self):
        self.assertIn('Which app', self.session.ask('close it'))
        self.session.ask('calculate 4+4')
        self.assertIn('Which app', self.session.ask('close that app'))
        self.session.task_reference = TaskReference('app', 'paint', -1000)
        self.assertIn('Which app', self.session.ask('close it'))
        self.assertIn('Which result', self.session.ask('multiply that by three'))
        self.client.chat.assert_not_called()

    def test_model_prose_cannot_create_reference(self):
        self.client.chat.return_value.message.content = 'Launch requested for paint.'
        self.session.ask('hello')
        self.assertIn('Which app', self.session.ask('close it'))
        self.assertEqual(self.client.chat.call_count, 1)

    def test_intervening_request_and_reset_clear_reference(self):
        for intervening in ('hello', 'confirm action'):
            self.session.ask('calculate 4+4')
            self.session.ask(intervening)
            self.assertIn('Which result', self.session.ask('multiply that by three'))
        self.session.ask('calculate 4+4')
        self.session.reset()
        self.assertIsNone(self.session.task_reference)

    def test_failed_action_does_not_reuse_old_reference(self):
        self.session.record_local_action('open paint', 'Launch requested for paint.')
        self.session.record_local_action('open unknown', 'Could not open unknown.')
        self.assertIn('Which app', self.session.ask('close it'))

    def test_approximation_and_invalid_math(self):
        self.session.ask('calculate 1/3')
        self.assertIn('approximately', self.session.ask('multiply that by two'))
        self.assertIn('Cannot calculate', self.session.ask('divide it by zero'))
        self.assertIsNone(self.session.task_reference)

    def test_negated_request_does_not_close(self):
        self.session.record_local_action('open paint', 'Launch requested for paint.')
        with patch('jarvis.actions.close_app') as close:
            self.session.ask("Don't close it")
            close.assert_not_called()
        self.assertIsNone(self.session.task_reference)

    def test_lifecycle_clear_also_discards_pending_proposal(self):
        self.session.ask('calculate 4+4')
        self.session.pending_tool = ('pending', 1)
        self.session.clear_task_context()
        self.assertIsNone(self.session.pending_tool)
        self.assertIsNone(self.session.task_reference)
