"""Opt-in Windows HUD integration check on the built-in synthetic window only."""
import sys
from pathlib import Path
from threading import Event
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.screen_demo import ScreenObservationDemo, SYNTHETIC_TARGET_LABEL, OCR_BLOCKED
from jarvis.screen_guide import ScreenGuideError, ScreenGuide
from jarvis.chat import ChatSession


def synthetic_question(phrase='What is the current state on the screen?'):
    """Generate PCM entirely in memory. Never open a recording or playback device."""
    import numpy as np
    from win32com.client import Dispatch
    stream = Dispatch('SAPI.SpMemoryStream')
    fmt = Dispatch('SAPI.SpAudioFormat')
    fmt.Type = 18  # SAFT16kHz16BitMono
    stream.Format = fmt
    voice = Dispatch('SAPI.SpVoice')
    voice.AudioOutputStream = stream
    voice.Speak(phrase, 16)
    return np.frombuffer(bytes(stream.GetData()), dtype='<i2').astype('float32') / 32768


def check_voice(demo, *, numbers=False, plan=False):
    from win32com.client import Dispatch
    from jarvis.voice import VoiceEngine
    audio = None if numbers or plan else synthetic_question()
    rendered = []

    def record(*, seconds, stop_requested, write):
        write('ready')
        deadline = monotonic() + seconds
        while not stop_requested() and monotonic() < deadline:
            Event().wait(.02)
        return audio

    class SilentEngine(VoiceEngine):
        def speak(self, text, **kwargs):
            if any('\u0900' <= ch <= '\u097f' for ch in text):
                raise RuntimeError('Synthetic English check requires SAPI')
            stream = Dispatch('SAPI.SpMemoryStream')
            self.speaker = Dispatch('SAPI.SpVoice')
            self.speaker.AudioOutputStream = stream
            super().speak(text, **kwargs)
            rendered.append(len(stream.GetData()))

    with patch('jarvis.voice.record_audio', record), patch('jarvis.voice.VoiceEngine', SilentEngine):
        if plan:
            audio = synthetic_question('Preview plan, scroll down then scroll up.')
            demo.voice_button.invoke()
            yield lambda: demo.voice_phase == 'recording' or not demo.guide_job_running
            assert demo.voice_phase == 'recording', demo.status.get()
            demo.voice_button.invoke()
            yield lambda: not demo.guide_job_running
            print('Plan draft', demo.guide_question.get(), flush=True)
            assert demo.guide_question.get().casefold() == 'plan scroll down then scroll up'
            assert not demo.sequence and not demo.control_preview and not rendered
            demo.dry_run_button.invoke()
            yield lambda: not demo.guide_job_running
            assert demo.sequence.steps == ('scroll down', 'scroll up')
            assert demo.control_preview.confirmed_at is None
            demo.cancel_preview_button.invoke()
            assert not demo.sequence and not demo.control_preview
            assert demo.source_state.get() == 'STATE: READY'
            print('Synthetic plan stayed editable until manual review and cancellation', flush=True)
            return
        if numbers:
            for phrase in ('Show numbers', 'Preview number two'):
                audio = synthetic_question(phrase)
                demo.voice_button.invoke()
                yield lambda: demo.voice_phase == 'recording' or not demo.guide_job_running
                assert demo.voice_phase == 'recording', demo.status.get()
                demo.voice_button.invoke()
                yield lambda: not demo.guide_job_running
                print('Synthetic transcription', demo.guide_question.get(), flush=True)
                if phrase == 'Show numbers':
                    assert len(demo.badges) == 3, demo.guide_answer.get()
            assert demo.control_preview and not demo.badges, demo.guide_answer.get()
            assert demo.control_preview.control.title == 'Show completed state'
            assert demo.control_preview.confirmed_at is None and not rendered
            assert demo.source_state.get() == 'STATE: READY'
            print('Voice selected button two without execution', flush=True)
            return
        demo.voice_button.invoke()
        yield lambda: demo.voice_phase == 'recording' or not demo.guide_job_running
        assert demo.voice_phase == 'recording'
        demo.quick_capture_button.invoke()
        yield lambda: not demo.guide_job_running and not demo.stopping
        assert not rendered and not demo.guide_question.get()
        demo.quick_capture_button.invoke()
        yield lambda: demo.latest_observation is not None
        assert demo.latest_observation.state == 'ERROR'
        demo.voice_button.invoke()
        yield lambda: demo.voice_phase == 'recording' or not demo.guide_job_running
        assert demo.voice_phase == 'recording'
        demo.voice_button.invoke()
        yield lambda: not demo.guide_job_running
        print('Synthetic transcription', demo.guide_question.get(), flush=True)
        assert 'state' in demo.guide_question.get().lower(), demo.guide_answer.get()[:140]
        assert rendered and rendered[0] > 0, demo.guide_answer.get()[:140]
        assert 'error' in demo.guide_answer.get().lower(), demo.guide_answer.get()[:140]
        print('Local voice response rendered to memory', rendered[0], 'bytes', flush=True)


class TestGuide:
    def __init__(self):
        self.started = Event()
        self.release = Event()

    def answer(self, question, text, **kwargs):
        if question == 'error':
            raise ScreenGuideError('Synthetic connection failure')
        self.started.set()
        self.release.wait(10)
        return 'STALE ANSWER'


def check_states(demo):
    for state in ('LOADING', 'COMPLETED', 'ERROR'):
        demo.source_state.set('STATE: ' + state)
        yield lambda: demo.latest_observation is not None and demo.latest_observation.state == state
        assert 'to ' + state in demo.guide_answer.get()
    print('Loading, completion and error transitions passed', flush=True)


def check(demo):
    guide = demo.screen_guide
    root = demo.root
    yield lambda: root.winfo_ismapped() and demo.source.winfo_ismapped()
    x, y = root.winfo_x(), root.winfo_y()
    demo._begin_drag(SimpleNamespace(x_root=x+5, y_root=y+5))
    demo._drag_window(SimpleNamespace(x_root=105, y_root=95))
    yield lambda: (root.winfo_x(), root.winfo_y()) == (100, 90)
    demo.expand_button.invoke()
    yield lambda: demo.guide_entry.winfo_ismapped()
    assert demo.target_choice.get() == SYNTHETIC_TARGET_LABEL
    demo.start_button.invoke()
    yield lambda: demo.latest_observation is not None or not demo.capturing
    assert demo.latest_observation is not None, demo.status.get()
    obs = demo.latest_observation
    print('Synthetic OCR', obs.ocr_engine, obs.state, 'UIA controls', len(obs.elements) if obs.elements is not None else None, flush=True)
    assert obs.state == 'READY' or ('--numbers' in sys.argv and obs.state == OCR_BLOCKED)
    if '--routes' in sys.argv:
        for route, command, expected in [
            ('Background preview', 'Click Show error state', 'mouse 0x0201'),
            ('Background preview', 'Shortcut Ctrl+F', 'No other mode'),
            ('Drive preview', 'Shortcut Ctrl+F', 'key_down'),
        ]:
            demo.route_picker.set(route)
            demo.route_picker.event_generate('<<ComboboxSelected>>')
            yield lambda: demo.preview_route == route
            demo.guide_question.set(command)
            demo.dry_run_button.invoke()
            assert route in demo.guide_answer.get()
            demo.dry_run_button.invoke()
            yield lambda: demo.control_preview is None
            assert expected in demo.guide_answer.get(), demo.guide_answer.get()
            assert demo.source_state.get() == 'STATE: READY'
            print(route, command, 'checked', flush=True)
        demo.guide_question.set('Scroll down')
        demo.dry_run_button.invoke()
        assert demo.control_preview
        demo.route_picker.current(0)
        demo.route_picker.event_generate('<<ComboboxSelected>>')
        yield lambda: demo.control_preview is None
        assert demo.preview_route == 'Dry-run'
        demo.stop_button.invoke()
        yield lambda: not demo.stopping
        assert not demo.capturing and demo.latest_observation is None
        print('Mode change discarded proposal and Stop cleared capture', flush=True)
        return
    if '--sequence' in sys.argv:
        demo.guide_question.set('Plan click Show loading state then scroll down then click Show completed state')
        demo.dry_run_button.invoke()
        yield lambda: not demo.guide_job_running
        assert demo.sequence, demo.guide_answer.get()
        for index in range(3):
            assert demo.sequence_index == index
            assert demo.control_preview.confirmed_at is None
            demo.dry_run_button.invoke()
            yield lambda: demo.control_preview is None or demo.sequence_index != index
            assert demo.source_state.get() == 'STATE: READY'
        assert 'Simulated 3 steps' in demo.guide_answer.get(), demo.guide_answer.get()
        print(demo.guide_answer.get().splitlines()[0], flush=True)
        demo.guide_question.set('Plan scroll down then scroll up')
        demo.dry_run_button.invoke()
        yield lambda: not demo.guide_job_running
        assert demo.sequence
        demo.cancel_preview_button.invoke()
        assert not demo.sequence and not demo.control_preview
        print('Sequence cancelled and source unchanged', flush=True)
        return
    if '--voice-plan' in sys.argv:
        yield from check_voice(demo, plan=True)
        return
    if '--voice-numbers' in sys.argv:
        yield from check_voice(demo, numbers=True)
        return
    if '--ocr' in sys.argv:
        yield from check_states(demo)
        return
    demo.expand_button.invoke()
    yield lambda: not demo.detail_panel.winfo_ismapped()
    assert demo.capturing
    demo.expand_button.invoke()
    yield lambda: demo.guide_entry.winfo_ismapped()
    demo.number_button.invoke()
    assert len(demo.badges) == 3, (demo.guide_answer.get(), demo.preview.winfo_height(), demo.preview_scale)
    yield lambda: all(b.winfo_ismapped() for b in demo.badges)
    for badge in demo.badges:
        assert 0 <= badge.winfo_y() <= demo.preview.winfo_height() - badge.winfo_height()
    demo.badges[1].invoke()
    assert not demo.badges and demo.control_preview.control.title == 'Show completed state'
    assert demo.control_preview.confirmed_at is None
    demo.dry_run_button.invoke()
    yield lambda: demo.control_preview is None
    assert 'NOTHING EXECUTED' in demo.guide_answer.get(), demo.guide_answer.get()
    assert demo.source_state.get() == 'STATE: READY'
    demo.guide_question.set('Show numbers')
    demo.guide_button.invoke()
    assert demo.numbers
    demo.numbers.deadline = 0
    yield lambda: not demo.badges
    print('Numbered preview and expiry passed', flush=True)
    if '--numbers' in sys.argv:
        return
    demo.guide_question.set('Click Show loading state')
    demo.dry_run_button.invoke()
    assert demo.control_preview is not None, (demo.guide_answer.get(), obs.elements.lines() if obs.elements else [])
    demo.guide_question.set('Click Show error state')
    assert demo.control_preview is None
    demo.dry_run_button.invoke()
    demo.dry_run_button.invoke()
    yield lambda: demo.control_preview is None
    assert 'NOTHING EXECUTED' in demo.guide_answer.get(), demo.guide_answer.get()
    assert demo.source_state.get() == 'STATE: READY'
    print('Preview takeover and confirmed simulated click passed', flush=True)
    for request in ('Type "Hello" into Notes', 'Scroll down', 'Scroll up'):
        demo.guide_question.set(request)
        demo.dry_run_button.invoke()
        assert demo.control_preview is not None, demo.guide_answer.get()
        demo.dry_run_button.invoke()
        yield lambda: demo.control_preview is None
        assert 'NOTHING EXECUTED' in demo.guide_answer.get(), demo.guide_answer.get()
        assert demo.test_notes.get() == ''
        print(request, 'simulation passed', flush=True)
    yield from check_states(demo)
    demo.guide_question.set('error')
    demo.guide_button.invoke()
    yield lambda: demo.guide_answer.get().startswith('Guide error:')
    assert 'Synthetic connection failure' in demo.guide_answer.get()
    demo.guide_question.set('hold')
    demo.guide_button.invoke()
    yield guide.started.is_set
    demo.quick_capture_button.invoke()
    guide.release.set()
    yield lambda: not demo.guide_job_running and not demo.stopping
    assert not demo.capturing and demo.latest_observation is None
    assert 'STALE ANSWER' not in demo.guide_answer.get()
    print('Drag, collapse, error and Stop discard passed', flush=True)
    demo.screen_guide = ScreenGuide(ChatSession(model='qwen2.5-coder:3b', gpu_layers=0))
    demo.quick_capture_button.invoke()
    yield lambda: demo.latest_observation is not None
    demo.guide_question.set('Suggest one step to check the current status on this test window.')
    demo.dry_run_button.invoke()
    yield lambda: not demo.guide_job_running
    answer = demo.guide_answer.get()
    assert answer.startswith('DRY-RUN PREVIEW'), 'Dry-run unavailable'
    print('Local preview received', len(answer), 'characters', flush=True)
    yield from check_voice(demo)
    demo.stop()
    yield lambda: not demo.stopping
    demo.recognized_text.set('Test line of recognized text. ' * 34)
    demo.guide_answer.set('A long test answer. ' * 50)
    yield lambda: True
    for widget in (demo.guide_entry, demo.stop_button, demo.target_picker):
        print(widget.winfo_class(), widget.winfo_ismapped(), widget.winfo_rooty()-root.winfo_rooty(), flush=True)
        assert widget.winfo_ismapped() and widget.winfo_rooty()+widget.winfo_height() <= root.winfo_rooty()+root.winfo_height()


def takeover(demo):
    """User-triggered smoke test with a real Windows input timestamp."""
    yield lambda: demo.root.winfo_ismapped() and demo.source.winfo_ismapped()
    demo.expand_button.invoke()
    yield lambda: demo.guide_entry.winfo_ismapped()
    demo.start_button.invoke()
    yield lambda: demo.latest_observation is not None
    demo.guide_question.set('Click Show error state')
    # Hold simulation completion while the real HUD input check runs.
    with patch.object(demo, '_advance_preview'):
        demo.guide_answer.set('Click Preview steps, then Confirm simulation, then move your mouse.')
        print('Ready for mouse takeover', flush=True)
        yield lambda: 'New input detected' in demo.guide_answer.get()
        assert demo.control_preview is None
        assert demo.source_state.get() == 'STATE: READY'
        print('Windows input cancelled the confirmed preview. Source stayed READY.', flush=True)


def main():
    root = tk.Tk()
    demo = ScreenObservationDemo(root, TestGuide())
    steps = takeover(demo) if '--takeover' in sys.argv else check(demo)
    condition = lambda: True
    deadline = monotonic()+10
    failure = []

    def tick():
        nonlocal condition, deadline
        try:
            if condition():
                condition = next(steps)
                deadline = monotonic() + (240 if '--takeover' in sys.argv else 75)
            elif monotonic() > deadline:
                raise TimeoutError('Timed out at line ' + str(steps.gi_frame.f_lineno))
            root.after(100, tick)
        except StopIteration:
            demo.close()
        except Exception as exc:
            failure.append(exc)
            demo.close()
    root.after(500, tick)
    root.mainloop()
    if failure:
        raise failure[0]
    if steps.gi_frame is not None:
        raise RuntimeError('Window closed early')


if __name__ == '__main__':
    main()
