"""Silent current-runtime checks: generated files only, no mic, playback or launches."""
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.check_handsfree import generate_file, read_audio
from jarvis.voice import VoiceEngine
from jarvis.wakeword import WakeDetector
from jarvis.actions import handle_spoken_action
import numpy as np


def main():
    folder = ROOT / '.cache' / 'voice-pipeline'
    folder.mkdir(parents=True, exist_ok=True)
    engine = VoiceEngine()
    engine.prepare()
    detector = WakeDetector()
    rows = []
    cases = [
        ('Hey Jarvis.', 'wake'),
        ('Open Notepad.', 'notepad'),
        ('Open calculator.', 'calculator'),
        ('Find file read me.', 'search'),
        ('What time is it?', 'chat'),
        ('Do not open Notepad.', 'chat'),
        ('The calculator is on my desk.', 'chat'),
        ('Open imaginary application.', 'unsupported'),
    ]
    try:
        for i, (phrase, expected) in enumerate(cases):
            path = folder / f'synthetic-{i}.wav'
            generate_file(phrase, path)
            audio = read_audio(path)
            pcm = np.pad((audio * 32767).astype(np.int16), (16000, 16000))
            detector.reset()
            start = time.monotonic()
            activated = False
            for offset in range(0, len(pcm) - 1279, 1280):
                activated |= detector.detected(pcm[offset:offset + 1280])
            wake_seconds = time.monotonic() - start
            passed = activated == (expected == 'wake')
            text, response, seconds = '', None, 0
            if expected != 'wake':
                # Simulate post-wake command input separately, not acoustic playback.
                start = time.monotonic()
                text = engine.transcribe(audio)
                seconds = time.monotonic() - start
                with patch('jarvis.actions.subprocess.Popen') as launch:
                    response = handle_spoken_action(text)
                    if expected in {'notepad', 'calculator'}:
                        executable = 'notepad.exe' if expected == 'notepad' else 'calc.exe'
                        passed &= launch.call_count == 1 and Path(launch.call_args.args[0][0]).name == executable
                    elif expected == 'search':
                        passed &= not launch.called and response is not None and 'README.md' in response
                    elif expected == 'unsupported':
                        passed &= not launch.called and response is not None and 'Supported apps' in response
                    else:
                        passed &= not launch.called and response is None
            rows.append(dict(phrase=phrase, transcript=text, wake=bool(activated), passed=bool(passed),
                             transcription_seconds=round(seconds, 3), wake_processing_seconds=round(wake_seconds, 3)))
            print(rows[-1], flush=True)
    finally:
        engine.close()
    report = dict(backend=engine.backend, cases=rows,
                  limitations='Synthetic speech only; no real-room, microphone, playback or sign-in validation.')
    (folder / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return 0 if all(row['passed'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
