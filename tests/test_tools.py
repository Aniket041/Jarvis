from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.chat import ChatSession
from jarvis.tools import ToolRequest


def proposal(name='open_app', arguments=None):
    return NS(message=NS(content='', tool_calls=[NS(function=NS(name=name, arguments=arguments or {'name': 'calculator'}))]))


class ToolTests(TestCase):
    def test_self_edit_questions_get_factual_reply_without_inference(self):
        client = Mock()
        session = ChatSession(client=client)
        for text in ['Can you rewrite your own source code?', 'Update your source code now.', 'If I give you permission, can you rewrite your own Python source files?']:
            answer = session.ask(text)
            self.assertIn('has Python source files', answer)
            self.assertIn('/code', answer)
            self.assertIn('explicit approval', answer)
            self.assertIn('isolated Linux', answer)
            self.assertIn('cannot change my source autonomously', answer)
            self.assertIsNone(session.pending_tool)
        client.chat.assert_not_called()
        client.chat.return_value = NS(message=NS(content='A variable stores a value.', tool_calls=None))
        session.ask('Explain this Python source code: x = 1')
        client.chat.assert_called_once()
    def test_browser_tool_proposal_uses_same_alias_and_confirmation(self):
        client = Mock()
        client.chat.return_value = proposal('open_app', {'name': 'browser'})
        session = ChatSession(client=client)
        with patch('jarvis.actions.Path.is_file', return_value=True), patch('jarvis.actions.subprocess.Popen') as launch:
            self.assertIn('open microsoft edge', session.ask('Bring up my browser'))
            launch.assert_not_called()
            self.assertEqual(session.ask('confirm action'), 'Launch requested for microsoft edge.')
            launch.assert_called_once()

    def test_conversational_leadin_executes_without_model(self):
        client = Mock()
        session = ChatSession(client=client)
        with patch('jarvis.actions.subprocess.Popen') as launch:
            result = session.ask('One more thing. Can you open Notepad for me?')
        launch.assert_called_once()
        client.chat.assert_not_called()
        self.assertEqual(result, 'Launch requested for notepad.')
        self.assertEqual(session.history[-1]['content'], result)

    def test_model_proposal_requires_confirmation_then_returns_real_result(self):
        client = Mock()
        client.chat.return_value = proposal()
        session = ChatSession(client=client)
        with patch('jarvis.actions.subprocess.Popen') as launch:
            self.assertIn('confirm action', session.ask('Bring up the calculator application'))
            launch.assert_not_called()
            self.assertEqual(session.ask('Confirm action.'), 'Launch requested for calculator.')
            launch.assert_called_once()
            self.assertIn('No current action', session.ask('confirm action'))

    def test_cancel_reset_expiry_and_other_turn_clear_proposal(self):
        for operation in ['cancel', 'reset', 'expire', 'other']:
            client = Mock()
            client.chat.return_value = proposal()
            session = ChatSession(client=client)
            session.ask('Bring up calculator')
            if operation == 'reset':
                session.reset()
            elif operation == 'expire':
                session.pending_tool = (session.pending_tool[0], -1000)
            else:
                client.chat.return_value = NS(message=NS(content='Hello', tool_calls=None))
                session.ask('cancel' if operation == 'cancel' else 'hello')
            with patch('jarvis.actions.subprocess.Popen') as launch:
                self.assertIn('No current action', session.ask('confirm action'))
                launch.assert_not_called()

    def test_invalid_tool_arguments_cannot_execute(self):
        for name, args in [('shell', {'name': 'calc'}), ('open_app', {'name': 'unregistered test app'}), ('open_app', {'name': 'calculator', 'args': '/x'}), ('find_file', {'query': '../secret'}), ('find_file', {'query': '*'}), ('open_app', {'name': 4})]:
            with self.assertRaises(ValueError):
                ToolRequest.validate(name, args)

    def test_quoted_and_negated_requests_do_not_use_direct_launch(self):
        client = Mock()
        client.chat.return_value = proposal()  # Even if model misreads these.
        with patch('jarvis.actions.subprocess.Popen') as launch:
            for text in ['One more thing. Do not open Notepad.', 'He said can you open Notepad?', 'What if I tell you to open Notepad?']:
                result = ChatSession(client=client).ask(text)
                self.assertIn('Nothing was executed or queued', result)
                self.assertEqual(client.chat.call_args.kwargs['tools'], [])
            launch.assert_not_called()

    def test_capabilities_and_tools_are_supplied_to_model(self):
        client = Mock()
        client.chat.return_value = NS(message=NS(content='I can open supported apps.', tool_calls=None))
        ChatSession(client=client).ask('List supported tools for me.')
        args = client.chat.call_args.kwargs
        self.assertEqual([tool['function']['name'] for tool in args['tools']], ['open_app', 'find_file', 'close_app', 'calculate'])
        self.assertIn('Windows SAPI', args['messages'][0]['content'])
        self.assertNotIn('You cannot open apps', args['messages'][0]['content'])

    def test_actual_launch_failure_is_not_rewritten_as_success(self):
        client = Mock()
        client.chat.return_value = proposal()
        session = ChatSession(client=client)
        session.ask('Bring up calculator')
        with patch('jarvis.actions.subprocess.Popen', side_effect=OSError('unavailable')):
            self.assertIn('Could not open calculator', session.ask('confirm action'))

    def test_capability_facts_do_not_depend_on_model_or_execute_tools(self):
        client = Mock()
        session = ChatSession(model='test-model', client=client)
        with patch('jarvis.actions.subprocess.Popen') as launch:
            answer = session.ask('What can you actually do on my computer?')
            self.assertIn('notepad, calculator', answer)
            self.assertIn('does not let me enter calculations', answer)
            answer = session.ask('What is your tech stack?')
            self.assertIn('test-model', answer)
            self.assertIn('Local Whisper transcribes', answer)
            self.assertIn('Windows SAPI produces', answer)
            self.assertEqual(session.history[-1]['content'], answer)
            client.chat.assert_not_called()
            launch.assert_not_called()

    def test_blocked_proposal_cannot_be_confirmed(self):
        client = Mock()
        client.chat.return_value = proposal()
        session = ChatSession(client=client)
        with patch('jarvis.actions.subprocess.Popen') as launch:
            session.ask('Do not open Notepad.')
            self.assertIsNone(session.pending_tool)
            self.assertIn('No current action', session.ask('confirm action'))
            launch.assert_not_called()

    def test_mixed_negative_request_does_not_use_search_fast_path(self):
        client = Mock()
        client.chat.return_value = proposal('find_file', {'query': 'README'})
        with patch('jarvis.actions.search_files') as search:
            result = ChatSession(client=client).ask('Find file README but do not open it.')
            self.assertIn('Nothing was executed or queued', result)
            search.assert_not_called()

    def test_cancel_is_remembered_as_an_actual_outcome(self):
        client = Mock()
        client.chat.return_value = proposal()
        session = ChatSession(client=client)
        session.ask('Bring up calculator')
        session.ask('cancel')
        self.assertEqual(session.history[-1]['content'], 'Action cancelled.')

    def test_ambiguous_app_asks_for_target_without_launch_or_model(self):
        client = Mock()
        with patch('jarvis.actions.subprocess.Popen') as launch:
            answer = ChatSession(client=client).ask('Can you open it for me?')
            self.assertIn('Which app', answer)
            launch.assert_not_called()
            client.chat.assert_not_called()
