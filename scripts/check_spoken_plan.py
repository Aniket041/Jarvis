"""Offline speech diagnostics. Only --focus launches the two fixed Windows apps."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.chat import ChatSession
from jarvis.plans import parse_plan
from jarvis.voice import VoiceEngine, VoiceError, SAMPLE_RATE, TURBO_PATH


def audio(language, phrase):
    exe = ROOT / '.cache/speech/offline/eSpeak NG/espeak-ng.exe'
    data = subprocess.run([str(exe), f'--path={exe.parent}', '--stdout', '-v', language,
                           '-s', '145', '-b', '1', '--stdin'],
                          input=phrase.encode(), capture_output=True, timeout=10, check=True).stdout
    with wave.open(BytesIO(data)) as stream:
        assert stream.getnchannels() == 1 and stream.getsampwidth() == 2
        samples = np.frombuffer(stream.readframes(stream.getnframes()), dtype='<i2')
        ratio = stream.getframerate() / SAMPLE_RATE
    return np.interp(np.arange(0, len(samples), ratio), np.arange(len(samples)), samples).astype('float32') / 32768


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    fixed = 'Notepad kholo aur phir calculator khol do'
    expected = [('open_app', 'notepad'), ('open_app', 'calculator')]
    def steps(text):
        return [(step.name, step.value) for step in parse_plan(text).steps]

    if steps(fixed) != expected:
        raise RuntimeError('Unexpected fixed plan')
    if sys.argv[1:] == ['--focus']:
        session = ChatSession()
        print(session.ask(fixed))
        for receipt in ('step 2', 'Plan finished'):
            reply = session.ask('confirm action')
            print(reply)
            if receipt not in reply:
                raise RuntimeError('Focus check stopped')
        return
    engine = VoiceEngine(TURBO_PATH if '--turbo' in sys.argv else None)
    passed = 0
    for language, phrase in [('hi', 'नोटपैड खोलो और फिर कैलकुलेटर खोल दो'),
                             ('mr', 'नोटपॅड उघडा आणि मग कॅल्क्युलेटर उघडा')]:
        try:
            text = engine.transcribe(audio(language, phrase), language_hint=language)
            print(language, engine.backend, repr(text))
            passed += steps(text) == expected
        except (VoiceError, ValueError) as exc:
            print(language, str(exc))
    print('Synthetic speech plans recognized', passed, '/ 2')
    return int(passed != 2)


if __name__ == '__main__':
    raise SystemExit(main())
