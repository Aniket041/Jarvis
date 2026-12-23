import base64
import io
import wave
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from jarvis.windows_speech import WindowsSpeechModel


class WindowsSpeechTests(TestCase):
    def test_audio_is_encoded_as_memory_wav(self):
        with patch.object(WindowsSpeechModel, '_run', return_value='open Notepad') as run:
            model = WindowsSpeechModel()
            segments, _ = model.transcribe(np.full(16000, .1, dtype=np.float32))
            self.assertEqual(segments[0].text, 'open Notepad')
            with wave.open(io.BytesIO(base64.b64decode(run.call_args.args[0])), 'rb') as audio:
                self.assertEqual(audio.getframerate(), 16000)
                self.assertEqual(audio.getnchannels(), 1)
                self.assertEqual(audio.getnframes(), 16000)

    def test_invalid_audio_does_not_launch_recognizer(self):
        with patch.object(WindowsSpeechModel, '_run') as run:
            model = WindowsSpeechModel()
            run.reset_mock()
            for audio in [np.zeros((2, 2)), np.array([float('nan')]), np.zeros(480001)]:
                with self.assertRaises(ValueError):
                    model.transcribe(audio)
            run.assert_not_called()
