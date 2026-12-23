"""Compare mixed English/Indic synthetic plans without touching the microphone or apps."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median
from unittest.mock import patch
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.plans import parse_plan
from jarvis.voice import VoiceEngine, VoiceError, SAMPLE_RATE, TURBO_PATH
from scripts.check_screen_hud import synthetic_question
from scripts.check_spoken_plan import audio


def render(pieces):
    gap = np.zeros(SAMPLE_RATE//10, dtype='float32')
    chunks = [gap]
    for lang, phrase in pieces:
        samples = synthetic_question(phrase) if lang == 'en' else audio(lang, phrase)
        active = np.flatnonzero(np.abs(samples) > .003)
        if not len(active):
            raise ValueError('Empty synthetic utterance')
        clip = samples[max(0, active[0]-320):active[-1]+320]
        chunks.extend([clip * (.75 / np.max(np.abs(clip))), gap])
    return np.concatenate(chunks)


def cases():
    for first, second in (('Notepad', 'Calculator'), ('Calculator', 'Notepad')):
        expected = (('open_app', first.lower()), ('open_app', second.lower()))
        yield 'en', [('en', f'Open {first} then open {second}.')], expected
        for lang, join, end, negative in (('hi', 'खोलो और फिर', 'खोल दो', 'मत खोलो'),
                                         ('mr', 'उघडा आणि मग', 'उघडा', 'उघडू नका')):
            start = [('en', first), (lang, join), ('en', second)]
            yield lang, [*start, (lang, end)], expected
            yield lang, [*start, (lang, negative)], ()


def steps(text):
    try:
        return tuple((item.name, item.value) for item in parse_plan(text).steps)
    except (ValueError, OSError):
        return ()


def main():
    parser = ArgumentParser()
    parser.add_argument('--turbo', action='store_true')
    parser.add_argument('--noise', action='store_true')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    engine = VoiceEngine(TURBO_PATH if args.turbo else None)
    rng = np.random.default_rng(2312)
    print(engine.model_path.name, 'noise' if args.noise else 'clean', flush=True)
    results = {}
    for index, (language, pieces, expected) in enumerate(cases(), 1):
        if steps(' '.join(phrase for _, phrase in pieces)) != expected:
            raise RuntimeError('Written control failed')
        pcm = render(pieces)
        if args.noise:
            pcm = np.clip(pcm+rng.normal(0, np.sqrt(np.mean(pcm**2))/5.623, pcm.shape),
                          -1, 1).astype('float32')
        for hint in (None, language):
            if (ROOT/'.cache/execution/windows-active').exists():
                raise SystemExit('Stopped for VM run')
            start = time.monotonic()
            try:
                with patch('jarvis.voice.preferred_language', return_value=None):
                    text = engine.transcribe(pcm, language_hint=hint)
            except VoiceError as exc:
                if engine.model is None or engine.backend != 'Whisper':
                    raise
                text = ''
            actual = steps(text)
            outcome = ('exact' if expected else 'refusal') if actual == expected else (
                'wrong' if actual else 'miss')
            mode = language + ('-hint' if hint else '-auto')
            results.setdefault(mode, []).append((outcome, time.monotonic()-start))
            print(index, mode, outcome, repr(text)[:100], flush=True)
    for mode, trials in results.items():
        print(mode, {k: sum(result == k for result, _ in trials)
                     for k in ('exact', 'miss', 'refusal', 'wrong')},
              f'median {median(duration for _, duration in trials):.2f}s')


if __name__ == '__main__':
    main()
