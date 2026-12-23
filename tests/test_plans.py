import unittest
from unittest.mock import Mock, patch
from jarvis.plans import verify_launch, step_succeeded
from jarvis.chat import ChatSession
from jarvis.tools import ToolRequest
from jarvis.actions import handle_spoken_action


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.session = ChatSession(client=Mock())

    def test_preview_and_one_step_per_confirmation(self):
        with patch('jarvis.chat.verify_launch', return_value=True), patch.object(ToolRequest, 'execute', side_effect=['Launch requested for notepad.', 'Launch requested for calculator.']) as execute:
            self.assertIn('Nothing has run', self.session.ask('Open Notepad then open Calculator'))
            execute.assert_not_called()
            self.assertIn('step 2', self.session.ask('confirm action'))
            self.assertEqual(execute.call_count, 1)
            self.assertIn('Plan finished', self.session.ask('confirm action'))
            self.assertEqual(execute.call_count, 2)
            self.assertIsNone(self.session.pending_plan)
        self.session.client.chat.assert_not_called()

    def test_arithmetic_plan_actual_execution(self):
        self.session.ask('Calculate 4+4 then calculate 15 percent of 200')
        self.assertIn(' = 8.', self.session.ask('confirm action'))
        self.assertIn(' = 30.', self.session.ask('confirm action'))

    def test_invalid_later_step_prevents_all_execution(self):
        with patch.object(ToolRequest, 'execute') as execute:
            for text in ['open notepad then delete files', 'calculate 4+4 then calculate 1/0',
                         'open notepad then close it', "don't open notepad then open calculator",
                         'calculate 1 then calculate 2 then calculate 3 then calculate 4']:
                self.assertIn('nothing ran', self.session.ask(text))
                self.assertIsNone(self.session.pending_plan)
            execute.assert_not_called()

    def test_cancel_between_steps(self):
        self.session.ask('calculate 4+4 then open calculator')
        self.session.ask('confirm action')
        with patch.object(ToolRequest, 'execute') as execute:
            self.assertIn('after 1', self.session.ask('cancel'))
            self.assertIn('No current action', self.session.ask('confirm action'))
            execute.assert_not_called()

    def test_failure_stops_remaining_without_replaying(self):
        self.session.ask('open notepad then open calculator then calculate 4+4')
        with patch('jarvis.chat.verify_launch', return_value=True), patch.object(ToolRequest, 'execute', side_effect=['Launch requested for notepad.', 'Could not open calculator']) as execute:
            self.session.ask('confirm action')
            self.assertIn('Plan stopped', self.session.ask('confirm action'))
            self.assertIn('No current action', self.session.ask('confirm action'))
            self.assertEqual(execute.call_count, 2)

    def test_launch_receipt_alone_cannot_advance(self):
        receipt = 'Launch requested for notepad.'
        self.assertFalse(step_succeeded(ToolRequest('open_app', 'notepad'), receipt))
        with patch.object(ToolRequest, 'execute', return_value=receipt) as execute, \
                patch('jarvis.chat.verify_launch', return_value=False):
            self.session.ask('Open Notepad then calculate 4+4')
            self.assertIn('could not verify', self.session.ask('confirm action'))
            self.assertIsNone(self.session.pending_plan)
            self.assertIsNone(self.session.task_reference)
            self.assertIn('No current action', self.session.ask('confirm action'))
            execute.assert_called_once()

    def test_wait_for_stable_identity_and_cancel(self):
        with patch('jarvis.plans.resolve'), patch('jarvis.plans.foreground_identity') as read, \
                patch('jarvis.plans.time.sleep'):
            read.side_effect = [None, (1, 2), (1, 3), (1, 3)]
            self.assertTrue(verify_launch('notepad', lambda: False))
            self.assertEqual(read.call_count, 4)
            read.side_effect = [None]
            self.assertFalse(verify_launch('notepad', Mock(side_effect=[False, True])))
            self.assertFalse(verify_launch('notepad', lambda: False, timeout=0))
            self.assertEqual(read.call_count, 5)

    def test_reset_during_verification_discards_remaining_plan(self):
        with patch.object(ToolRequest, 'execute', return_value='Launch requested for notepad.'), \
                patch('jarvis.plans.resolve'), patch('jarvis.plans.foreground_identity',
                    side_effect=lambda app: self.session.reset()):
            self.session.ask('Open Notepad then calculate 4+4')
            self.assertIn('interrupted', self.session.ask('confirm action'))
            self.assertIsNone(self.session.pending_plan)
            self.assertEqual(self.session.history, [])

    def test_mixed_language_plan_is_preview_only(self):
        for text in ('Notepad kholo aur phir calculator khol do',
                     'नोटपॅड उघडा, आणि मग कॅल्क्युलेटर उघडा।',
                     'Notepad ughada ani mag calculator suru kara',
                     'नोटपैड खोलो और फिर कैलकुलेटर खोलें', 'नोटपॅड उघडा then open calculator'):
            self.assertIsNone(handle_spoken_action(text))
            with patch.object(ToolRequest, 'execute') as execute:
                self.assertIn('Nothing has run', self.session.ask(text))
                self.assertEqual([s.value for s in self.session.pending_plan.steps], ['notepad', 'calculator'])
                execute.assert_not_called()
        self.assertIn('nothing ran', self.session.ask('likho test aur phir open calculator'))

    def test_marathi_incomplete_or_negated_plan_cannot_run(self):
        with patch.object(ToolRequest, 'execute') as execute:
            for text in ('नोटपॅड उघडा आणि मग', 'नोटपॅड उघडा आणि मग कॅल्क्युलेटर उघडू नका'):
                self.assertIsNone(handle_spoken_action(text))
                self.assertIn('nothing ran', self.session.ask(text))
                self.assertIsNone(self.session.pending_plan)
            execute.assert_not_called()

    def test_exception_stops_plan(self):
        self.session.ask('open notepad then open calculator')
        with patch.object(ToolRequest, 'execute', side_effect=OSError('unavailable')):
            self.assertIn('Plan stopped', self.session.ask('confirm action'))
        self.assertIsNone(self.session.pending_plan)

    def test_expiry_reset_and_local_action_invalidate_plan(self):
        for clear in ('expire', 'reset', 'local'):
            self.session.ask('open notepad then open calculator')
            if clear == 'expire':
                self.session.pending_plan.created = -1000
            elif clear == 'reset':
                self.session.clear_task_context()
            else:
                self.session.record_local_action('calculate 4+4', '4+4 = 8.')
            with patch.object(ToolRequest, 'execute') as execute:
                self.session.ask('confirm action')
                execute.assert_not_called()

    def test_voice_fast_path_defers_sequence(self):
        with patch('jarvis.actions.open_app') as launch:
            self.assertIsNone(handle_spoken_action('open notepad then open calculator'))
            launch.assert_not_called()

    def test_then_followup_is_not_a_new_plan(self):
        self.session.ask('calculate 4+4')
        self.assertTrue(self.session.ask('then multiply that by three').endswith(' = 24.'))
