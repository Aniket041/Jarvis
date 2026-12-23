from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from jarvis.handsfree import HandsFreeLoop, capture_utterance
from jarvis.wakeword import wait_for_wake, WAKE_SAMPLES, WakeDetector
from jarvis.voice import VoiceError


class WakeTests(TestCase):
    def test_reply_finishes_before_full_followup_window_starts(self):
        cancel = Event()
        cancel.wait = Mock(return_value=False)
        engine, events = Mock(), []
        engine.transcribe.side_effect = ['hello', 'another question']
        engine.acknowledge.side_effect = lambda: events.append('acknowledgment finished')
        engine.speak.side_effect = lambda text: events.append('speech finished')
        loop = HandsFreeLoop(Mock(), Mock(), engine_factory=lambda: engine)
        calls = 0
        def capture(*args, **kwargs):
            nonlocal calls
            calls += 1
            events.append(('capture', kwargs['start_timeout']))
            return np.ones(16000) if calls <= 2 else None
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', side_effect=[True, False]) as wake, patch('jarvis.handsfree.capture_utterance', side_effect=capture), patch('jarvis.handsfree.handle_spoken_action', return_value='reply'):
            loop.run(cancel)
        self.assertEqual(events, ['acknowledgment finished', ('capture', 20), 'speech finished', ('capture', 20), 'speech finished', ('capture', 20)])
        self.assertEqual(wake.call_count, 2)  # Initial wake, then after idle expiry.
        self.assertFalse(loop.conversation_active)

    def test_followup_needs_one_wake_and_one_acknowledgment(self):
        loop = HandsFreeLoop(Mock(), Mock())
        loop.acknowledge = Mock()
        cancel = Event()
        cancel.wait = Mock(return_value=False)
        audio = np.ones(16000)
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', return_value=True) as wake, patch('jarvis.handsfree.capture_utterance', return_value=audio) as capture:
            self.assertIs(loop._capture(cancel), audio)
            self.assertIs(loop._capture(cancel), audio)
        wake.assert_called_once()
        loop.acknowledge.assert_called_once()
        self.assertEqual(capture.call_count, 2)
        self.assertTrue(loop.conversation_active)

    def test_command_after_fifteen_seconds_silence_is_captured(self):
        blocks = [np.zeros((1600, 1), dtype=np.float32)] * 150
        blocks += [np.full((1600, 1), .1, dtype=np.float32)] * 5
        blocks += [np.zeros((1600, 1), dtype=np.float32)] * 8
        with patch('jarvis.handsfree.sd.InputStream') as factory:
            stream = factory.return_value.__enter__.return_value
            stream.read.side_effect = [(block, False) for block in blocks]
            self.assertIsNotNone(capture_utterance(Event(), start_timeout=20))
            self.assertEqual(stream.read.call_count, 163)

    def test_followup_idle_returns_to_wake_detector(self):
        loop = HandsFreeLoop(Mock(), Mock())
        loop.conversation_active = True
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.capture_utterance', return_value=None) as capture, patch('jarvis.handsfree.wait_for_wake', return_value=False) as wake:
            self.assertIsNone(loop._capture(Event()))
        capture.assert_called_once()
        wake.assert_called_once()
        self.assertFalse(loop.conversation_active)

    def test_wake_requires_consecutive_scores_and_reset_clears_history(self):
        detector = WakeDetector.__new__(WakeDetector)
        detector.model = Mock()
        detector.threshold = 0.5
        detector.positive_frames = 0
        detector.model.predict.side_effect = [{'hey_jarvis_v0.1': score} for score in [.8, .1, .9, .9, .8]]
        audio = np.zeros(1280, dtype=np.int16)
        self.assertEqual([detector.detected(audio) for _ in range(4)], [False, False, False, True])
        detector.reset()
        self.assertFalse(detector.detected(audio))

    def test_acknowledgment_precedes_capture_and_pause_cancels_it(self):
        cancel = Event()
        loop = HandsFreeLoop(Mock(), Mock())
        loop.acknowledge = Mock(side_effect=cancel.set)
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', return_value=True), patch('jarvis.handsfree.capture_utterance') as capture:
            self.assertIsNone(loop._capture(cancel))
        loop.acknowledge.assert_called_once()
        capture.assert_not_called()

    def test_ready_is_reported_only_after_command_stream_opens(self):
        cancel = Event()
        events = []
        with patch('jarvis.handsfree.sd.InputStream') as factory:
            stream = factory.return_value.__enter__.return_value
            def enter():
                events.append('opened')
                return stream
            factory.return_value.__enter__.side_effect = enter
            def ready():
                events.append('ready')
                cancel.set()
            capture_utterance(cancel, on_ready=ready)
            self.assertEqual(events, ['opened', 'ready'])
            stream.read.assert_not_called()
            factory.return_value.__exit__.assert_called_once()

    def test_open_failure_never_reports_ready(self):
        ready = Mock()
        with patch('jarvis.handsfree.sd.InputStream', side_effect=OSError('device disconnected')):
            with self.assertRaises(VoiceError):
                capture_utterance(Event(), on_ready=ready)
        ready.assert_not_called()

    def test_standby_never_transcribes_dispatches_or_speaks(self):
        engine, session = Mock(), Mock()
        loop = HandsFreeLoop(session, Mock(), engine_factory=lambda: engine)
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', return_value=False), patch('jarvis.handsfree.capture_utterance') as command, patch('jarvis.handsfree.handle_spoken_action') as action:
            loop.run(Event())
        command.assert_not_called()
        engine.transcribe.assert_not_called()
        session.ask.assert_not_called()
        action.assert_not_called()
        engine.speak.assert_not_called()

    def test_command_timeout_returns_to_wake_standby(self):
        loop = HandsFreeLoop(Mock(), Mock())
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', side_effect=[True, False]) as wake, patch('jarvis.handsfree.capture_utterance', return_value=None) as command:
            self.assertIsNone(loop._capture(Event()))
        self.assertEqual(wake.call_count, 2)
        self.assertEqual(command.call_args.kwargs['start_timeout'], 20)

    def test_pause_at_activation_prevents_command_capture(self):
        cancel = Event()
        def activate(*args, **kwargs):
            cancel.set()
            return True
        loop = HandsFreeLoop(Mock(), Mock())
        with patch('jarvis.handsfree.WakeDetector'), patch('jarvis.handsfree.wait_for_wake', side_effect=activate), patch('jarvis.handsfree.capture_utterance') as command:
            self.assertIsNone(loop._capture(cancel))
        command.assert_not_called()

    def test_wake_wait_ignores_nonmatching_frames_and_closes_before_return(self):
        detector = Mock()
        detector.detected.side_effect = [False, False, True]
        with patch('jarvis.wakeword.sd.InputStream') as factory:
            stream = factory.return_value.__enter__.return_value
            stream.read.return_value = (np.zeros((WAKE_SAMPLES, 1), dtype=np.int16), False)
            self.assertTrue(wait_for_wake(Event(), detector))
            self.assertEqual(stream.read.call_count, 3)
            factory.return_value.__exit__.assert_called_once()
            self.assertEqual(factory.call_args.kwargs['dtype'], 'int16')
        detector.reset.assert_called_once()

    def test_wake_overflow_closes_stream(self):
        with patch('jarvis.wakeword.sd.InputStream') as factory:
            factory.return_value.__enter__.return_value.read.return_value = (np.zeros((1280, 1), dtype=np.int16), True)
            with self.assertRaises(VoiceError):
                wait_for_wake(Event(), Mock())
            factory.return_value.__exit__.assert_called_once()

    def test_command_silence_times_out(self):
        with patch('jarvis.handsfree.sd.InputStream') as factory:
            stream = factory.return_value.__enter__.return_value
            stream.read.return_value = (np.zeros((1600, 1), dtype=np.float32), False)
            self.assertIsNone(capture_utterance(Event(), start_timeout=6))
            self.assertEqual(stream.read.call_count, 60)
            factory.return_value.__exit__.assert_called_once()

    def test_separate_phrase_scores_do_not_combine(self):
        detector = WakeDetector.__new__(WakeDetector)
        detector.model = Mock()
        detector.threshold = .5
        detector.model.predict.side_effect = [
            {'hey_jarvis_v0.1': .55, 'jarvis': .1},
            {'hey_jarvis_v0.1': .1, 'jarvis': .55},
            {'jarvis': .55}]
        frame = np.zeros(1280, dtype=np.int16)
        self.assertEqual([detector.detected(frame) for _ in range(3)], [False, False, True])
        detector.reset()
        self.assertEqual(detector.model_frames, {})

    def test_optional_model_loads_only_when_present(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as directory, patch('openwakeword.model.Model') as model:
            root = Path(directory)
            for name in ('hey_jarvis_v0.1.onnx', 'melspectrogram.onnx', 'embedding_model.onnx'):
                (root / name).touch()
            self.assertEqual(WakeDetector(root).phrases, 'Hey Jarvis')
            self.assertEqual(len(model.call_args.kwargs['wakeword_models']), 1)
            (root / 'jarvis.onnx').touch()
            self.assertEqual(WakeDetector(root).phrases, 'Jarvis or Hey Jarvis')
            self.assertEqual(len(model.call_args.kwargs['wakeword_models']), 2)

    def test_diagnostic_reports_scores_without_triggering(self):
        cancel = Event()
        detector = Mock()
        detector.threshold = .5
        detector.last_scores = {'jarvis': .23, 'hey_jarvis_v0.1': .1}
        detector.detected.return_value = False
        report = Mock(side_effect=lambda message: cancel.set())
        with patch('jarvis.wakeword.sd.InputStream') as factory, patch('jarvis.wakeword.time.monotonic', side_effect=[0, 6, 6]):
            factory.return_value.__enter__.return_value.read.return_value = (np.full((1280, 1), 1000, dtype=np.int16), False)
            self.assertFalse(wait_for_wake(cancel, detector, on_diagnostic=report))
        self.assertIn('Jarvis peak 0.23', report.call_args.args[0])
        self.assertIn('No wake detected', report.call_args.args[0])

    def test_short_jarvis_peak_but_not_weak_or_hey_peak_wakes(self):
        detector = WakeDetector.__new__(WakeDetector)
        detector.model = Mock()
        detector.threshold = .5
        detector.model.predict.side_effect = [
            {'jarvis': .17}, {'jarvis': .59}, {'jarvis': .0},
            {'hey_jarvis_v0.1': .61}, {'jarvis': .61}]
        frame = np.zeros(1280, dtype=np.int16)
        self.assertEqual([detector.detected(frame) for _ in range(5)], [False, False, False, False, True])
