from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis.handsfree import BLOCK_SIZE, HandsFreeLoop, Segmenter, capture_utterance, wake_request
from jarvis.voice import VoiceError
from jarvis.chat import ChatError


class HandsFreeTests(TestCase):
    def test_end_conversation_is_local_and_never_dispatched(self):
        engine, session, emit, handler = self.run_transcripts(['End conversation.'])
        handler.assert_not_called()
        session.ask.assert_not_called()
        engine.speak.assert_not_called()
        self.assertIn('Conversation ended', str(emit.call_args_list))

    def test_quiet_voice_is_segmented_and_sensitivity_can_be_reduced(self):
        quiet_voice = np.full(BLOCK_SIZE, 0.005, dtype=np.float32)
        sensitive, standard = Segmenter(), Segmenter(threshold=0.012)
        for _ in range(5):
            sensitive.feed(quiet_voice)
            self.assertIsNone(standard.feed(quiet_voice))
        result = None
        for _ in range(8):
            result = sensitive.feed(np.zeros(BLOCK_SIZE, dtype=np.float32))
        self.assertIsNotNone(result)
        self.assertFalse(standard.blocks)

    def test_capture_reports_input_levels_without_transcripts(self):
        cancel = Event()
        callback = Mock()
        stream = Mock()
        def read(size):
            cancel.set()
            return np.full((size, 1), 0.005, dtype=np.float32), False
        stream.read.side_effect = read
        with patch('jarvis.handsfree.sd.InputStream') as factory:
            factory.return_value.__enter__.return_value = stream
            capture_utterance(cancel, on_level=callback)
        callback.assert_called_once()
        self.assertAlmostEqual(callback.call_args.args[0], 0.005, places=5)
        self.assertTrue(callback.call_args.args[1])

    def test_wake_prefix_is_required_and_word_bounded(self):
        self.assertEqual(wake_request('Hey Jarvis, open Notepad.'), 'open Notepad.')
        self.assertEqual(wake_request('JARVIS: find file README'), 'find file README')
        self.assertEqual(wake_request('Jarvis.'), '')
        for text in ['open Notepad', 'I said Jarvis open Notepad', 'Jarvison open Notepad', 'Do not Jarvis open Notepad']:
            self.assertIsNone(wake_request(text))

    def test_silence_does_not_accumulate_unbounded_audio(self):
        segmenter = Segmenter()
        for _ in range(1000):
            self.assertIsNone(segmenter.feed(np.zeros(BLOCK_SIZE, dtype=np.float32)))
        self.assertEqual(len(segmenter.before), 3)
        self.assertFalse(segmenter.blocks)

    def test_phrase_ends_after_silence_and_continuous_sound_is_bounded(self):
        segmenter = Segmenter()
        loud = np.full(BLOCK_SIZE, 0.1, dtype=np.float32)
        quiet = np.zeros(BLOCK_SIZE, dtype=np.float32)
        for _ in range(5):
            self.assertIsNone(segmenter.feed(loud))
        for _ in range(7):
            self.assertIsNone(segmenter.feed(quiet))
        self.assertEqual(len(segmenter.feed(quiet)), 13 * BLOCK_SIZE)
        self.assertFalse(segmenter.blocks)
        for _ in range(99):
            self.assertIsNone(segmenter.feed(loud))
        self.assertEqual(len(segmenter.feed(loud)), 100 * BLOCK_SIZE)
        self.assertFalse(segmenter.blocks)
        self.assertIsNone(segmenter.feed(loud))

    def test_background_noise_does_not_stop_listener_before_next_command(self):
        for noise_result in [VoiceError('No clear speech detected.')]:
            with self.subTest(noise_result=noise_result):
                cancel = Event()
                engine, emit = Mock(), Mock()
                engine.transcribe.side_effect = ['Jarvis open Notepad']
                engine.speak.side_effect = lambda answer: cancel.set()
                capture = Mock(side_effect=[np.ones(160000), np.ones(16000)])
                loop = HandsFreeLoop(Mock(), emit, engine_factory=lambda: engine, capture=capture)
                with patch('jarvis.handsfree.handle_spoken_action', return_value='launched') as action:
                    loop.run(cancel)
                self.assertEqual(capture.call_count, 2)
                engine.transcribe.assert_called_once()
                action.assert_called_once_with('open Notepad')
                engine.speak.assert_called_once_with('launched')
                self.assertFalse(any(call.args[0] == 'error' for call in emit.call_args_list))

    def test_capture_closes_on_cancel_and_overflow(self):
        for overflow in [False, True]:
            cancel = Event()
            stream = Mock()
            def read(size):
                cancel.set()
                return np.zeros((size, 1), dtype=np.float32), overflow
            stream.read.side_effect = read
            with patch('jarvis.handsfree.sd.InputStream') as factory:
                factory.return_value.__enter__.return_value = stream
                if overflow:
                    with self.assertRaises(VoiceError):
                        capture_utterance(cancel)
                else:
                    self.assertIsNone(capture_utterance(cancel))
                factory.return_value.__exit__.assert_called_once()

    def run_transcripts(self, transcripts, action='launched', cancel_after_transcribe=False):
        cancel = Event()
        cancel.wait = Mock(return_value=False)
        engine, session, emit = Mock(), Mock(), Mock()
        capture = Mock(side_effect=[np.ones(16000)] * len(transcripts) + [None])
        if cancel_after_transcribe:
            def transcribe(audio):
                cancel.set()
                return transcripts[0]
            engine.transcribe.side_effect = transcribe
        else:
            engine.transcribe.side_effect = transcripts
        loop = HandsFreeLoop(session, emit, engine_factory=lambda: engine, capture=capture, clock=lambda: 10)
        with patch('jarvis.handsfree.handle_spoken_action', return_value=action) as handler:
            loop.run(cancel)
        engine.close.assert_called_once()
        return engine, session, emit, handler

    def test_post_wake_command_and_duplicate_action_suppressed(self):
        engine, session, emit, handler = self.run_transcripts(['open Notepad.', 'Jarvis, open Notepad.'])
        handler.assert_called_once_with('open Notepad.')
        session.ask.assert_not_called()
        engine.speak.assert_called_once_with('launched')
        self.assertNotIn('ordinary conversation', str(emit.call_args_list))

    def test_pause_during_recognition_prevents_actions_and_speech(self):
        engine, session, emit, handler = self.run_transcripts(['Jarvis open Notepad'], cancel_after_transcribe=True)
        handler.assert_not_called()
        engine.speak.assert_not_called()

    def test_chat_errors_recover_and_playback_errors_pause(self):
        cancel = Event()
        cancel.wait = Mock(return_value=False)
        engine, session, emit = Mock(), Mock(), Mock()
        engine.transcribe.return_value = 'Jarvis tell me something'
        session.ask.side_effect = ChatError('offline')
        loop = HandsFreeLoop(session, emit, engine_factory=lambda: engine,
                             capture=Mock(side_effect=[np.ones(16000), None]))
        with patch('jarvis.handsfree.handle_spoken_action', return_value=None):
            loop.run(cancel)
        engine.speak.assert_not_called()
        self.assertIn('offline', str(emit.call_args_list))
        engine.reset_mock()
        engine.speak.side_effect = VoiceError('speaker failed')
        loop.last_request = None
        loop.capture = Mock(side_effect=[np.ones(16000), None])
        with patch('jarvis.handsfree.handle_spoken_action', return_value='done'):
            loop.run(cancel)
        loop.capture.assert_called_once()
        self.assertIn('speaker failed', str(emit.call_args_list))

    def test_capture_is_closed_before_transcribe_and_speak(self):
        active = False
        engine = Mock()
        cancel = Event()
        stream = Mock()
        blocks = [np.full((BLOCK_SIZE, 1), 0.1, dtype=np.float32)] * 5 + [np.zeros((BLOCK_SIZE, 1), dtype=np.float32)] * 8
        stream.read.side_effect = [(block, False) for block in blocks]
        def enter():
            nonlocal active
            active = True
            return stream
        def leave(*args):
            nonlocal active
            active = False
        def transcribe(audio):
            self.assertFalse(active)
            return 'Jarvis open Notepad'
        def acknowledge():
            self.assertFalse(active)
        def speak(answer):
            self.assertFalse(active)
            cancel.set()
        engine.acknowledge.side_effect = acknowledge
        engine.transcribe.side_effect = transcribe
        engine.speak.side_effect = speak
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', return_value=True), patch('jarvis.handsfree.handle_spoken_action', return_value='done'), patch('jarvis.handsfree.sd.InputStream') as factory:
            factory.return_value.__enter__.side_effect = enter
            factory.return_value.__exit__.side_effect = leave
            HandsFreeLoop(Mock(), Mock(), engine_factory=lambda: engine).run(cancel)
            factory.return_value.__exit__.assert_called_once()
        engine.acknowledge.assert_called_once_with()
        engine.speak.assert_called_once_with('done')

    def test_cli_defaults_to_wake_listening(self):
        from jarvis.__main__ import main
        with patch('sys.argv', ['jarvis', '--hands-free']), patch('jarvis.handsfree.run_handsfree', return_value=0) as run:
            self.assertEqual(main(), 0)
            self.assertTrue(run.call_args.kwargs['listen'])

    def test_cli_can_open_paused(self):
        from jarvis.__main__ import main
        with patch('sys.argv', ['jarvis', '--hands-free', '--paused']), patch('jarvis.handsfree.run_handsfree', return_value=0) as run:
            self.assertEqual(main(), 0)
            self.assertFalse(run.call_args.kwargs['listen'])

    def test_cli_rejects_conflicting_modes_before_starting_audio(self):
        from jarvis.__main__ import main
        with patch('sys.argv', ['jarvis', '--desktop', '--hands-free']), patch('sys.stderr'), patch('jarvis.handsfree.run_handsfree') as run:
            with self.assertRaises(SystemExit):
                main()
            run.assert_not_called()

    def test_model_load_failure_never_opens_microphone(self):
        engine, capture, emit = Mock(), Mock(), Mock()
        engine.prepare.side_effect = VoiceError('missing model')
        HandsFreeLoop(Mock(), emit, engine_factory=lambda: engine, capture=capture).run(Event())
        capture.assert_not_called()
        engine.close.assert_called_once()
        self.assertIn('missing model', str(emit.call_args_list))

    def test_quit_completely_exits_without_model_or_app_dispatch(self):
        engine, session, emit, handler = self.run_transcripts(['Quit completely.'])
        handler.assert_not_called()
        session.ask.assert_not_called()
        self.assertIn('computer will stay on', engine.speak.call_args.args[0])
        self.assertTrue(any(c.args[0] == 'exit' for c in emit.call_args_list))
        engine.close.assert_called_once()

    def test_close_jarvis_hides_without_exit(self):
        engine, session, emit, handler = self.run_transcripts(['Close Jarvis.'])
        handler.assert_not_called()
        session.ask.assert_not_called()
        self.assertIn('background', engine.speak.call_args.args[0])
        self.assertTrue(any(c.args[0] == 'background' for c in emit.call_args_list))
        self.assertFalse(any(c.args[0] == 'exit' for c in emit.call_args_list))

    def test_shutdown_proposal_never_reaches_model_or_app_dispatch(self):
        engine, session, emit, handler = self.run_transcripts(['Shut down my PC.'])
        handler.assert_not_called()
        session.ask.assert_not_called()
        self.assertIn('confirm shutdown', engine.speak.call_args.args[0])
