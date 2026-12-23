from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis.voice import VoiceEngine, VoiceError, TURBO_PATH
from scripts.preview_spoken_plan import compare, preview, signal_summary


class SpokenPreviewTests(TestCase):
    def test_recording_diagnostics(self):
        self.assertIn('Low level', signal_summary(np.zeros(16000)))
        self.assertIn('clipping', signal_summary(np.ones(16000)))
        self.assertIn('Very short', signal_summary(np.ones(100)))
        self.assertIn('2.0 s recorded', signal_summary(np.full(32000, .12)))

    def test_turbo_is_explicit_and_gets_the_same_samples(self):
        current = Mock()
        current.transcribe.return_value = 'unknown'
        turbo = VoiceEngine(TURBO_PATH)
        turbo.model = Mock()
        turbo.model.transcribe.return_value = ([SimpleNamespace(text='hello')], None)
        samples = np.ones(16000, dtype=np.float32)
        results = {}
        with patch('scripts.preview_spoken_plan.VoiceEngine', return_value=turbo) as factory:
            compare(current, samples, 'hi', results.__setitem__, lambda: False, turbo=True)
            factory.assert_called_once_with(TURBO_PATH)
        current.transcribe.assert_called_once_with(samples, language_hint=None)
        self.assertIs(turbo.model.transcribe.call_args.args[0], samples)
        self.assertEqual(turbo.model.transcribe.call_args.kwargs['language'], 'hi')
        self.assertIn('No valid plan', results['Turbo with language hint'])
        self.assertNotEqual(VoiceEngine().model_path, TURBO_PATH)

    @patch('jarvis.voice.preferred_language', return_value='en')
    def test_temporary_language_does_not_change_next_transcription(self, preference):
        engine = VoiceEngine('base')
        engine.model = Mock()
        engine.model.transcribe.return_value = ([SimpleNamespace(text='Test')], None)
        audio = np.ones(16000, dtype=np.float32)
        engine.transcribe(audio, language_hint='mr')
        engine.transcribe(audio)
        self.assertEqual([call.kwargs['language'] for call in engine.model.transcribe.call_args_list],
                         ['mr', 'en'])
        preference.assert_called_once_with()

    def test_english_backend_reports_unsupported_hint(self):
        engine = VoiceEngine('base.en')
        engine.model = Mock()
        with self.assertRaisesRegex(VoiceError, 'multilingual Whisper'):
            engine.transcribe(object(), language_hint='hi')
        engine.model.transcribe.assert_not_called()

    @patch('jarvis.tools.ToolRequest.execute')
    def test_same_recording_and_no_execution(self, execute):
        audio = object()
        engine = Mock()
        engine.transcribe.side_effect = [VoiceError('unclear'), 'Notepad kholo aur phir calculator khol do']
        results = {}
        compare(engine, audio, 'hi', results.__setitem__, lambda: False)
        self.assertEqual(results['Current settings'], 'unclear')
        self.assertIn('open notepad → open calculator', results['Temporary hint'])
        self.assertTrue(all(c.args[0] is audio for c in engine.transcribe.call_args_list))
        self.assertEqual(preview('confirm action'), 'No valid plan')
        execute.assert_not_called()

    def test_close_stops_second_pass(self):
        engine = Mock()
        engine.transcribe.return_value = 'hello'
        compare(engine, object(), 'mr', Mock(), Mock(side_effect=[False, True]))
        engine.transcribe.assert_called_once()
