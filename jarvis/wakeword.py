"""Dedicated local Hey Jarvis detection, with no speech transcription."""

from pathlib import Path
import time
import numpy as np
import sounddevice as sd

from .voice import VoiceError, SAMPLE_RATE

MODEL_DIR = Path(__file__).resolve().parents[1] / '.cache' / 'models' / 'wakeword'
WAKE_SAMPLES = 1280  # openWakeWord consumes 80 ms frames at 16 kHz.
OPTIONAL_JARVIS_MODEL = 'jarvis.onnx'
JARVIS_SINGLE_FRAME_THRESHOLD = 0.60


class WakeDetector:
    def __init__(self, model_dir=MODEL_DIR, threshold=0.5):
        from openwakeword.model import Model
        directory = Path(model_dir)
        files = ['hey_jarvis_v0.1.onnx', 'melspectrogram.onnx', 'embedding_model.onnx']
        if any(not (directory / name).is_file() for name in files):
            raise VoiceError('Wake models missing. Run .\\.venv\\Scripts\\python.exe scripts\\prepare_wakeword.py')
        wake_models = [str(directory / files[0])]
        if (directory / OPTIONAL_JARVIS_MODEL).is_file():
            wake_models.append(str(directory / OPTIONAL_JARVIS_MODEL))
        self.phrases = 'Jarvis or Hey Jarvis' if len(wake_models) == 2 else 'Hey Jarvis'
        self.model = Model(wakeword_models=wake_models,
                           inference_framework='onnx',
                           melspec_model_path=str(directory / files[1]),
                           embedding_model_path=str(directory / files[2]))
        self.threshold = threshold
        self.positive_frames = 0
        self.model_frames = {}
        self.last_scores = {}

    def reset(self):
        self.model.reset()
        self.positive_frames = 0
        self.model_frames = {}
        self.last_scores = {}

    def detected(self, audio):
        if audio.dtype != np.int16 or audio.shape != (WAKE_SAMPLES,):
            raise ValueError('Wake detection needs mono int16 80 ms frames.')
        scores = self.model.predict(audio)
        self.last_scores = {name: float(scores.get(name, 0)) for name in ('hey_jarvis_v0.1', 'jarvis')}
        # Require two consecutive positives from the same model; alternating
        # weak detections from different phrases must not combine into a wake.
        if not hasattr(self, 'model_frames'):
            self.model_frames = {}
        for name in ('hey_jarvis_v0.1', 'jarvis'):
            positive = float(scores.get(name, 0)) >= self.threshold
            self.model_frames[name] = self.model_frames.get(name, 0) + 1 if positive else 0
        self.positive_frames = max(self.model_frames.values())
        return (self.positive_frames >= 2 or
                self.last_scores['jarvis'] >= max(JARVIS_SINGLE_FRAME_THRESHOLD, self.threshold))


def wait_for_wake(cancel, detector, device=None, on_level=None, on_diagnostic=None):
    """Return only on acoustic activation or cancellation; never invoke Whisper."""
    detector.reset()
    peaks = {'jarvis': 0.0, 'hey_jarvis_v0.1': 0.0}
    last_report = time.monotonic()
    sound_seen = False
    try:
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype='int16',
                            blocksize=WAKE_SAMPLES, device=device) as stream:
            while not cancel.is_set():
                block, overflow = stream.read(WAKE_SAMPLES)
                if overflow:
                    raise VoiceError('Microphone overflow while waiting for Hey Jarvis. Please retry.')
                audio = block[:, 0]
                scaled = audio.astype(np.float32) / 32768
                rms = float(np.sqrt(np.mean(scaled * scaled)))
                sound_seen |= rms >= 0.005
                if on_level is not None:
                    on_level(rms, False)
                if detector.detected(audio) and not cancel.is_set():
                    return True
                if on_diagnostic is not None:
                    for name in peaks:
                        peaks[name] = max(peaks[name], detector.last_scores.get(name, 0))
                    if time.monotonic() - last_report >= 5:
                        if sound_seen:
                            on_diagnostic(f'Wake check: Jarvis peak {peaks["jarvis"]:.2f}; Hey Jarvis peak {peaks["hey_jarvis_v0.1"]:.2f}; threshold {detector.threshold:.2f} for two consecutive frames, or Jarvis alone at {max(JARVIS_SINGLE_FRAME_THRESHOLD, detector.threshold):.2f} for one frame. No wake detected.')
                        peaks = dict.fromkeys(peaks, 0.0)
                        sound_seen = False
                        last_report = time.monotonic()
    except (sd.PortAudioError, OSError, ValueError) as exc:
        raise VoiceError(f'Cannot listen for Hey Jarvis: {exc}') from exc
    return False
