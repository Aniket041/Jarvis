from queue import Queue
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, call, patch

from jarvis.screen_demo import ScreenObservationDemo
from jarvis.screen_voice import VoiceQuestion, VoiceUpdate
from jarvis.voice import VoiceEngine, VoiceError


class ScreenVoiceTests(TestCase):
    def setUp(self):
        self.messages = Queue()
        self.job = VoiceQuestion(3, self.messages)
        self.engine = Mock()
        self.engine.transcribe.return_value = 'Open calculator'
        self.guide = Mock()
        self.guide.answer.return_value = 'Read only'
        self.validate = Mock(return_value=None)

    def record(self, seconds, stop_requested, write):
        self.assertEqual(seconds, 20)
        self.assertFalse(stop_requested())
        write('ready', flush=True)
        self.job.finished.set()
        self.assertTrue(stop_requested())
        return b'fixture'

    def process(self):
        self.job.run(self.guide, ('READY', 'button'), self.validate,
                     recorder=self.record, engine=self.engine)
        return [item.phase for item in self.messages.queue]

    def test_spoken_number_stays_local_and_does_not_confirm(self):
        self.engine.transcribe.return_value = 'Preview number three.'
        self.assertEqual(self.process(), ['recording', 'transcribing', 'numbers', 'done'])
        self.guide.answer.assert_not_called()
        self.engine.speak.assert_not_called()
        hud = ScreenObservationDemo.__new__(ScreenObservationDemo)
        hud.voice_job = self.job
        hud.guide_request_id = self.job.request_id
        hud.capturing = True
        hud.guide_question = Mock()
        hud.status = Mock()
        hud.guide_answer = Mock()
        hud._update_guide_controls = Mock()
        hud._numbers = Mock()
        for update in self.messages.queue:
            hud._handle_voice_update(update)
        hud._numbers.assert_called_once_with(3)
        self.assertIsNone(hud.voice_job)

    def test_spoken_command_is_only_a_guide_question(self):
        self.assertEqual(self.process(), ['recording', 'transcribing', 'question', 'answer', 'done'])
        self.guide.answer.assert_called_once_with('Open calculator', 'READY', elements_text='button')
        self.guide.preview.assert_not_called()
        self.engine.speak.assert_called_once_with('Read only', cancelled=self.job.cancelled)
        self.engine.close.assert_called_once()
        self.assertEqual(self.validate.call_count, 4)

    def test_voice_plan_only_fills_draft(self):
        self.engine.transcribe.return_value = 'Preview plan, scroll down then scroll up.'
        self.assertEqual(self.process(), ['recording', 'transcribing', 'draft', 'done'])
        self.guide.answer.assert_not_called()
        self.guide.preview.assert_not_called()
        hud = ScreenObservationDemo.__new__(ScreenObservationDemo)
        hud.voice_job = self.job
        hud.guide_request_id = self.job.request_id
        hud.capturing = True
        hud.guide_question = Mock()
        hud.guide_answer = Mock()
        hud._hide_numbers = Mock()
        hud.status = Mock()
        hud._update_guide_controls = Mock()
        hud._start_sequence = Mock()
        for update in self.messages.queue:
            hud._handle_voice_update(update)
        hud._start_sequence.assert_not_called()
        hud.guide_question.set.assert_called_once_with('Plan scroll down then scroll up')
        self.engine.speak.assert_not_called()

    def test_localized_number_and_drafts_do_not_grant_permission(self):
        from jarvis.screen_voice import number_command, plan_draft
        for text in ('क्रमांक दोन दाखवा', 'नंबर २ दिखाओ', 'नंबर दो दिखाओ', 'number do dikhao'):
            self.assertEqual(number_command(text), 2)
        self.assertEqual(number_command('क्रमांक दाखवा'), 'show')
        self.assertEqual(number_command('नंबर लपवा'), 'hide')
        for text in ('नंबर दो मत दिखाओ', 'Confirm two', 'नंबर दोन दाखवू नका', 'click 1 then click 2'):
            self.assertIsNone(number_command(text))
        self.assertEqual(plan_draft('प्लान प्रीव्यू अगला पन्ना खोलो।'), 'Plan अगला पन्ना खोलो')
        self.assertEqual(plan_draft('प्लॅन प्रीव्ह्यू पुढचे पान उघडा'), 'Plan पुढचे पान उघडा')
        self.assertIsNone(plan_draft('Confirm simulation'))

    def test_stop_before_recording(self):
        self.job.cancel()
        self.assertEqual(self.process(), ['done'])
        self.engine.transcribe.assert_not_called()

    def test_stop_during_transcription(self):
        self.engine.transcribe.side_effect = lambda audio: self.job.cancel()
        self.assertEqual(self.process(), ['recording', 'transcribing', 'done'])
        self.guide.answer.assert_not_called()

    def test_stop_during_model_call(self):
        self.guide.answer.side_effect = lambda *args, **kwargs: self.job.cancel()
        self.assertNotIn('answer', self.process())
        self.engine.speak.assert_not_called()

    def test_target_lost_before_playback(self):
        self.validate.side_effect = [None, None, None, 'Window closed']
        self.assertEqual(self.process()[-2:], ['error', 'done'])
        self.engine.speak.assert_not_called()

    def test_speech_error_preserves_visible_answer(self):
        self.engine.speak.side_effect = VoiceError('No output')
        self.process()
        hud = ScreenObservationDemo.__new__(ScreenObservationDemo)
        hud.voice_job = self.job
        hud.guide_request_id = 3
        hud.capturing = True
        hud.status = Mock()
        hud.guide_answer = Mock()
        hud.guide_question = Mock()
        hud._update_guide_controls = Mock()
        for update in self.messages.queue:
            hud._handle_voice_update(update)
        hud.guide_answer.set.assert_called_with('Read only')
        hud.status.set.assert_called_with('Speech failed. Read the reply below.')
        self.assertIsNone(hud.voice_job)

    def test_late_updates_after_stop_are_silent(self):
        hud = ScreenObservationDemo.__new__(ScreenObservationDemo)
        hud.voice_job = self.job
        hud.voice_button = Mock()
        hud.guide_request_id = 3
        hud.capturing = True
        hud.guide_answer = Mock()
        hud._update_guide_controls = Mock()
        hud._invalidate_guide_context()
        self.assertTrue(self.job.cancelled.is_set())
        self.assertTrue(self.job.finished.is_set())
        hud._handle_voice_update(VoiceUpdate(3, 'answer', 'stale'))
        hud._handle_voice_update(VoiceUpdate(3, 'done'))
        hud.guide_answer.set.assert_not_called()
        self.assertIsNone(hud.voice_job)

    def test_windows_voice_purged_on_stop(self):
        engine = VoiceEngine()
        token = Event()
        speaker = engine.speaker = Mock()
        speaker.WaitUntilDone.side_effect = lambda ms: token.set()
        engine.speak('Checking', cancelled=token)
        self.assertEqual(speaker.Speak.call_args_list, [call('Checking', 17), call('', 2)])
        self.assertIsNone(engine.speaker)
