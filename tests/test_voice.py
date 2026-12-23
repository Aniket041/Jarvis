import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import sounddevice as sd

from jarvis.chat import ChatError
from jarvis.voice import VoiceEngine, VoiceError, record_audio, run_voice


class VoiceTests(unittest.TestCase):
    def test_hint_rejects_script_mismatch_and_repetition_before_dispatch(self):
        from jarvis.voice import check_transcript
        for hint in ('hi', 'mr'):
            for text in ('நேட்பாக் खुला', 'فائل کھولو', 'ग'*20, 'कोलोर्ट, '*8,
                         'पुढचे पान मला आता दाखवा। पुढचे पान मला आता दाखवा।'):
                with self.subTest(hint=hint, text=text), self.assertRaises(VoiceError):
                    check_transcript(text, hint)
            for text in ('Open Notepad', 'नोटपॅड उघडा', 'Calculator kholo', 'फाइल résumé ढूंढो', '1000000000'):
                check_transcript(text, hint)
        check_transcript('வணக்கம்', None)

    def test_repeated_long_sentences_are_rejected_before_dispatch(self):
        engine = VoiceEngine()
        engine.model = Mock()
        for text in ["Put the file on the screen. You will not have to worry about it. You will not have to worry about it.", "See what's going on right now. I'm not sure what's going on. I'm not sure what's going on right now."]:
            engine.model.transcribe.return_value = ([SimpleNamespace(text=text)], None)
            with self.assertRaisesRegex(VoiceError, 'No clear speech'):
                engine.transcribe(np.ones(16000, dtype=np.float32))
        engine.model.transcribe.return_value = ([SimpleNamespace(text='Open Notepad.')], None)
        self.assertEqual(engine.transcribe(np.ones(16000, dtype=np.float32)), 'Open Notepad.')

    def test_application_control_uses_windows_fallback(self):
        with TemporaryDirectory() as directory:
            for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt'):
                (Path(directory) / name).touch()
            module = SimpleNamespace(WhisperModel=Mock(side_effect=ImportError('An Application Control policy has blocked this file.')))
            with patch.dict('sys.modules', {'faster_whisper': module}), patch('jarvis.windows_speech.WindowsSpeechModel') as fallback:
                engine = VoiceEngine(directory)
                engine.prepare()
                self.assertIs(engine.model, fallback.return_value)
                engine.prepare()
                fallback.assert_called_once()

    def test_application_control_block_has_specific_guidance(self):
        with TemporaryDirectory() as directory:
            for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt'):
                (Path(directory) / name).touch()
            module = SimpleNamespace(WhisperModel=Mock(side_effect=ImportError('An Application Control policy has blocked this file.')))
            with patch.dict('sys.modules', {'faster_whisper': module}), patch('jarvis.windows_speech.WindowsSpeechModel', side_effect=RuntimeError('unavailable')):
                with self.assertRaisesRegex(VoiceError, 'Windows Application Control') as caught:
                    VoiceEngine(directory).prepare()
            self.assertNotIn('Rerun scripts/prepare_voice.py', str(caught.exception))

    def test_silence_short_and_invalid_audio_do_not_load_model(self):
        engine = VoiceEngine()
        with patch.object(engine, "prepare") as prepare:
            for audio in [np.zeros(16000), np.ones(100), np.array([float("nan")]), np.ones((2, 2))]:
                with self.subTest(shape=audio.shape), self.assertRaises(VoiceError):
                    engine.transcribe(audio)
            prepare.assert_not_called()

    def test_transcription_consumes_segments_and_handles_empty_result(self):
        engine = VoiceEngine()
        engine.model = Mock()
        engine.model.transcribe.return_value = (iter([SimpleNamespace(text=" Hello "), SimpleNamespace(text="world")]), None)
        self.assertEqual(engine.transcribe(np.ones(16000, dtype=np.float32)), "Hello world")
        engine.model.transcribe.return_value = (iter([]), None)
        with self.assertRaises(VoiceError):
            engine.transcribe(np.ones(16000, dtype=np.float32))

    def test_lazy_transcription_failure_is_recoverable(self):
        def broken_segments():
            raise RuntimeError("decoder failed")
            yield
        engine = VoiceEngine()
        engine.model = Mock()
        engine.model.transcribe.return_value = (broken_segments(), None)
        with self.assertRaisesRegex(VoiceError, "Transcription failed"):
            engine.transcribe(np.ones(16000, dtype=np.float32))

    def test_missing_model_has_setup_instructions(self):
        with self.assertRaisesRegex(VoiceError, "prepare_voice.py"):
            VoiceEngine("missing-model-for-test").prepare()

    def test_partial_model_does_not_attempt_model_loading(self):
        with TemporaryDirectory() as directory:
            (Path(directory) / "model.bin").touch()
            with self.assertRaisesRegex(VoiceError, "incomplete"):
                VoiceEngine(directory).prepare()

    def test_microphone_error_is_recoverable(self):
        with patch("jarvis.voice.sd.InputStream", side_effect=sd.PortAudioError("unavailable")):
            with self.assertRaisesRegex(VoiceError, "microphone"):
                record_audio(write=Mock())

    def test_microphone_closes_on_interrupt(self):
        context = Mock()
        context.__enter__ = Mock(return_value=SimpleNamespace(active=True))
        context.__exit__ = Mock(return_value=False)
        with patch("jarvis.voice.sd.InputStream", return_value=context):
            with self.assertRaises(KeyboardInterrupt):
                record_audio(stop_requested=Mock(side_effect=KeyboardInterrupt), write=Mock())
        context.__exit__.assert_called_once()

    def test_recording_is_bounded_and_overflow_rejected(self):
        def stream_factory(overflow=False):
            def build(**kwargs):
                def enter():
                    try:
                        kwargs["callback"](np.ones((20000, 1), dtype=np.float32), 20000, None, "overflow" if overflow else None)
                    except sd.CallbackStop:
                        pass
                    return SimpleNamespace(active=False)
                context = Mock()
                context.__enter__ = Mock(side_effect=enter)
                context.__exit__ = Mock(return_value=False)
                return context
            return build
        with patch("jarvis.voice.sd.InputStream", side_effect=stream_factory()):
            self.assertEqual(len(record_audio(seconds=1, write=Mock())), 16000)
        with patch("jarvis.voice.sd.InputStream", side_effect=stream_factory(True)):
            with self.assertRaisesRegex(VoiceError, "overflowed"):
                record_audio(seconds=1, write=Mock())

    def test_pipeline_and_cleanup(self):
        engine = Mock()
        engine.transcribe.return_value = "Hello Jarvis"
        session = Mock()
        session.ask.return_value = "Hello there"
        recorder = Mock(return_value=np.ones(16000))
        self.assertEqual(run_voice(session, engine=engine, recorder=recorder, read=Mock(side_effect=["", "/reset", "exit"]), write=Mock()), 0)
        session.ask.assert_called_once_with("Hello Jarvis")
        engine.speak.assert_called_once_with("Hello there")
        session.reset.assert_called_once()
        engine.close.assert_called_once()

    def test_errors_return_to_prompt_without_spoken_error(self):
        engine = Mock()
        engine.transcribe.side_effect = [VoiceError("no speech"), "hello"]
        session = Mock()
        session.ask.side_effect = ChatError("offline")
        run_voice(session, engine=engine, recorder=Mock(), read=Mock(side_effect=["", "", "exit"]), write=Mock())
        engine.speak.assert_not_called()
        session.ask.assert_called_once_with("hello")
        engine.close.assert_called_once()

    def test_speech_failure_stops_engine_and_can_retry(self):
        engine = VoiceEngine()
        speaker = Mock()
        speaker.Speak.side_effect = RuntimeError("speaker failed")
        engine.speaker = speaker
        with self.assertRaisesRegex(VoiceError, "reply is still available"):
            engine.speak("hello")
        self.assertEqual(speaker.Speak.call_count, 2)
        self.assertIsNone(engine.speaker)

    def test_each_speech_call_uses_synchronous_plain_text(self):
        engine = VoiceEngine()
        with patch('win32com.client.Dispatch') as dispatch:
            engine.speak('Yes?')
            engine.speak('Notepad opened.')
            engine.speak('Yes?')
            dispatch.assert_called_once_with('SAPI.SpVoice')
            self.assertEqual([call.args for call in dispatch.return_value.Speak.call_args_list],
                             [('Yes?', 16), ('Notepad opened.', 16), ('Yes?', 16)])
            engine.close()
            self.assertIsNone(engine.speaker)

    def test_model_load_failure_returns_nonzero_and_cleans_up(self):
        engine = Mock()
        engine.prepare.side_effect = VoiceError("missing model")
        self.assertEqual(run_voice(Mock(), engine=engine, write=Mock()), 1)
        engine.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
