"""Silent synthetic-speech check: no microphone, playback, or real app launches.

Run with the project's Python from any working directory. Writes only generated
test audio and a timing/results report beneath .cache/handsfree-check.
"""

from pathlib import Path
import json
import sys
import time
import wave
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import win32com.client

from jarvis.handsfree import BLOCK_SIZE, Segmenter, wake_request
from jarvis.voice import VoiceEngine, SAMPLE_RATE
from jarvis.actions import handle_spoken_action


def generate_file(text, path):
    voice = win32com.client.Dispatch('SAPI.SpVoice')
    stream = win32com.client.Dispatch('SAPI.SpFileStream')
    stream.Open(str(path), 3, False)  # SSFMCreateForWrite
    try:
        voice.AudioOutputStream = stream  # Explicitly route to file, never speakers.
        voice.Speak(text)
    finally:
        stream.Close()


def read_audio(path):
    with wave.open(str(path), 'rb') as source:
        if source.getsampwidth() != 2:
            raise RuntimeError('Synthetic speech must be 16-bit PCM.')
        rate = source.getframerate()
        channels = source.getnchannels()
        audio = np.frombuffer(source.readframes(source.getnframes()), dtype='<i2').astype(np.float32) / 32768
    audio = audio.reshape(-1, channels).mean(axis=1)
    count = round(len(audio) * SAMPLE_RATE / rate)
    return np.interp(np.arange(count) * rate / SAMPLE_RATE, np.arange(len(audio)), audio).astype(np.float32)


def main():
    output = ROOT / '.cache' / 'handsfree-check'
    output.mkdir(parents=True, exist_ok=True)
    samples = [
        ('Jarvis, open Notepad.', 'app', 'notepad.exe'),
        ('Hey Jarvis, open Calculator.', 'app', 'calc.exe'),
        ('Jarvis, find file README.', 'search', None),
        ('Open Notepad.', 'ignore', None),
        ('We talked about Jarvis yesterday.', 'ignore', None),
        ('The calculator is on my desk.', 'ignore', None),
        ('Jarvis, do not open Notepad.', 'no_action', None),
        ('Jarvis, open command prompt.', 'unsupported', None),
    ]
    engine = VoiceEngine()
    rows = []
    started = time.monotonic()
    engine.prepare()
    load_seconds = round(time.monotonic() - started, 3)
    for index, (phrase, kind, executable) in enumerate(samples):
        path = output / f'sample-{index}.wav'
        generate_file(phrase, path)
        audio = read_audio(path)
        # Run actual segmentation as well as transcription/routing. Supply
        # trailing silence so end-of-speech detection can complete.
        padded = np.pad(audio, (BLOCK_SIZE * 3, BLOCK_SIZE * 12))
        segmenter = Segmenter()
        utterances = []
        for offset in range(0, len(padded) - BLOCK_SIZE + 1, BLOCK_SIZE):
            utterance = segmenter.feed(padded[offset:offset + BLOCK_SIZE])
            if utterance is not None:
                utterances.append(utterance)
        if len(utterances) != 1:
            raise RuntimeError(f'Expected one utterance, got {len(utterances)} for {phrase}')
        started = time.monotonic()
        transcript = engine.transcribe(utterances[0])
        seconds = round(time.monotonic() - started, 3)
        request = wake_request(transcript)
        with patch('jarvis.actions.subprocess.Popen') as launch, patch('jarvis.actions.search_files', return_value='Synthetic search result: README.md') as search:
            response = handle_spoken_action(request) if request else None
            if kind == 'ignore':
                passed = request is None and not launch.called and not search.called
            elif kind == 'app':
                passed = launch.call_count == 1 and launch.call_args.args[0][0].lower().endswith(executable) and not search.called
            elif kind == 'no_action':
                passed = request is not None and response is None and not launch.called and not search.called
            elif kind == 'unsupported':
                passed = response is not None and 'Supported apps' in response and not launch.called and not search.called
            else:
                passed = search.call_count == 1 and 'readme' in search.call_args.args[0].replace(' ', '').lower() and not launch.called
        rows.append(dict(phrase=phrase, transcript=transcript, request=request,
                         audio_seconds=round(len(audio) / SAMPLE_RATE, 3),
                         transcription_seconds=seconds, passed=passed))
        print(f'{"PASS" if passed else "FAIL"}: {phrase} -> {transcript} ({seconds}s)', flush=True)
    report = {'model_load_seconds': load_seconds, 'samples': rows,
              'limitations': 'Synthetic SAPI speech only. No real microphone, playback, room-noise, or sign-in validation.'}
    (output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Report: {output / "results.json"}')
    return 0 if all(row['passed'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
