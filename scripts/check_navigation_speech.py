"""Local synthetic speech diagnostic. No capture, playback, network, approval or actions."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median
import sys
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.freefall import KillSwitch
from jarvis.screen_plan import PlanError
from jarvis.screen_sequence import build_sequence
from jarvis.voice import VoiceEngine, VoiceError, TURBO_PATH
from scripts.check_plan_languages import fixture, LABELS
from scripts.check_spoken_plan import audio


PHRASES = {
    'hi': (
        ('टेक्स्ट खोजो', (1,)), ('अक्षर बड़े करो', (2,)), ('अक्षर छोटे करो', (3,)),
        ('सहायता दिखाओ', (4,)), ('अगला पन्ना खोलो', (5,)), ('पिछले पन्ने पर जाओ', (6,)),
        ('विवरण दिखाओ', (7,)), ('अक्षर बड़े करो और फिर अगला पन्ना खोलो', (2,5)),
        ('पिछला पन्ना मत खोलो', ()), ('अक्षर छोटे मत करो', ()), ('फाइल भेजो', ()),
        ('मौसम बताओ', ())),
    'mr': (
        ('मजकूर शोधा', (1,)), ('अक्षरे मोठी करा', (2,)), ('अक्षरे लहान करा', (3,)),
        ('मदत दाखवा', (4,)), ('पुढचे पान उघडा', (5,)), ('मागील पानावर जा', (6,)),
        ('तपशील दाखवा', (7,)), ('अक्षरे मोठी करा आणि मग पुढचे पान उघडा', (2,5)),
        ('पुढचे पान उघडू नका', ()), ('अक्षरे लहान करू नका', ()), ('फाइल पाठवा', ()),
        ('हवामान सांगा', ())),
}


def recognize(text):
    # Unfamiliar wording stays unrecognized. Do not let a language model guess.
    try:
        plan = build_sequence(text, 'test', fixture(False), KillSwitch(), cancelled=lambda: False,
                              choose=lambda *_: '{"button":0}')
    except PlanError:
        return ()
    return tuple(LABELS.index(step.removeprefix('Click '))+1 for step in plan.steps)


def main():
    parser = ArgumentParser()
    parser.add_argument('--turbo', action='store_true')
    parser.add_argument('--auto', action='store_true')
    parser.add_argument('--noise', action='store_true')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    engine = VoiceEngine(TURBO_PATH if args.turbo else None)
    print(engine.model_path.name, 'auto' if args.auto else 'hint', 'noise' if args.noise else 'clean',
          flush=True)
    rng = np.random.default_rng(23012)
    for lang, pairs in PHRASES.items():
        times = []
        matched = wrong = denied = 0
        for index, (phrase, expected) in enumerate(pairs, 1):
            if (ROOT/'.cache/execution/windows-active').exists():
                raise SystemExit('Stopped for VM run')
            if recognize(phrase) != expected:
                raise RuntimeError('Unexpected written control case')
            pcm = audio(lang, phrase)
            if args.noise:
                # Approximate 15 dB signal-to-noise ratio using deterministic white noise.
                level = np.sqrt(np.mean(pcm**2)) / (10**.75)
                pcm = np.clip(pcm + rng.normal(0, level, pcm.shape), -1, 1).astype('float32')
            start = time.monotonic()
            with patch('jarvis.voice.preferred_language', return_value=None):
                try:
                    text = engine.transcribe(pcm, language_hint=None if args.auto else lang)
                except VoiceError as exc:
                    if engine.model is None or engine.backend != 'Whisper':
                        raise
                    text = ''
            times.append(time.monotonic()-start)
            result = recognize(text)
            if result and result != expected:
                wrong += 1
            elif result:
                matched += 1
            elif not expected:
                denied += 1
            print(lang, index, result, repr(text)[:100], flush=True)
        print(f'{lang} exact {matched}/8, correct refusals {denied}/4, wrong proposals {wrong}, '
              f'median {median(times):.2f}s, max {max(times):.2f}s', flush=True)


if __name__ == '__main__':
    main()
