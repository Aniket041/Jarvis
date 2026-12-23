"""Compare local transcriptions of one user-triggered recording without dispatch."""
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Event, Thread
import tkinter as tk
from tkinter import ttk
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.plans import parse_plan
from jarvis.voice import VoiceEngine, VoiceError, record_audio, TURBO_PATH, SAMPLE_RATE


def signal_summary(samples):
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(samples ** 2)))
    seconds = len(samples) / SAMPLE_RATE
    summary = f'{seconds:.1f} s recorded · peak {peak:.1%} · RMS {rms:.1%}'
    if seconds < 1:
        return summary + ' · Very short recording'
    if peak < .02:
        return summary + ' · Low level, try moving closer'
    if np.mean(np.abs(samples) >= .999) > .005:
        return summary + ' · Possible clipping'
    return summary


def preview(text):
    try:
        steps = parse_plan(text).steps
    except (ValueError, OSError):
        return 'No valid plan'
    return ' → '.join(step.describe() for step in steps)


def compare(engine, samples, hint, publish, cancelled, *, turbo=False):
    second = 'Turbo with language hint' if turbo else 'Temporary hint'
    for label, language in [('Current settings', None), (second, hint)]:
        if cancelled():
            return
        # The optional model belongs to this pass, never to the idle GUI.
        recognizer = VoiceEngine(TURBO_PATH) if turbo and language else engine
        try:
            text = recognizer.transcribe(samples, language_hint=language)
            result = f'{text}\n{preview(text)}'
        except VoiceError as exc:
            result = str(exc)
        publish(label, result)


def main():
    root = tk.Tk()
    turbo = '--turbo' in sys.argv
    root.title('JARVIS | Offline speech check' + (' – Turbo' if turbo else ''))
    box = ttk.Frame(root, padding=22)
    box.pack(fill='both', expand=True)
    ttk.Label(box, text='Compare spoken plans', font=('Segoe UI', 16, 'bold')).pack(anchor='w')
    ttk.Label(box, text='Preview only. No actions run. Audio stays in memory for this check.').pack(anchor='w')
    language = ttk.Combobox(box, values=['Hindi / Hinglish', 'Marathi'], state='readonly')
    language.current(0)
    language.pack(anchor='w', pady=8)
    phrase = tk.StringVar()
    def example(*_):
        phrase.set(('Notepad kholo aur phir calculator khol do',
                    'नोटपॅड उघडा आणि मग कॅल्क्युलेटर उघडा')[language.current()])
    language.bind('<<ComboboxSelected>>', example)
    example()
    ttk.Label(box, textvariable=phrase, font=('Segoe UI', 12)).pack(anchor='w')
    status = tk.StringVar(value='Microphone off. Click Record and wait for Listening.')
    ttk.Label(box, textvariable=status).pack(anchor='w', pady=8)
    signal = tk.StringVar()
    ttk.Label(box, textvariable=signal).pack(anchor='w')
    second = 'Turbo with language hint' if turbo else 'Temporary hint'
    results = {key: tk.StringVar() for key in ('Current settings', second)}
    events, finish, closed = Queue(), Event(), Event()
    engine = VoiceEngine()

    def worker(hint):
        try:
            samples = record_audio(seconds=10, stop_requested=finish.is_set,
                                   write=lambda *_a, **_kw: events.put(('ready', 'Listening for up to 10 seconds')))
            events.put(('signal', signal_summary(samples)))
            events.put(('processing', 'Microphone off. Comparing the same recording locally…'))
            compare(engine, samples, hint, lambda k, v: events.put((k, v)), closed.is_set,
                    turbo=turbo)
        except Exception as exc:
            events.put(('done', 'Microphone off. ' + str(exc)))
        else:
            events.put(('done', 'Microphone off. Comparison complete. Nothing executed.'))

    def start():
        finish.clear()
        signal.set('')
        for result in results.values():
            result.set('')
        status.set('Opening microphone…')
        record.configure(state='disabled')
        language.configure(state='disabled')
        Thread(target=worker, args=(('hi', 'mr')[language.current()],), daemon=True).start()

    buttons = ttk.Frame(box)
    buttons.pack(anchor='w')
    record = ttk.Button(buttons, text='Record', command=start)
    record.pack(side='left')
    stop = ttk.Button(buttons, text='Finish', state='disabled', command=finish.set)
    stop.pack(side='left', padx=8)
    for label, result in results.items():
        ttk.Label(box, text=label, font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(12, 0))
        ttk.Label(box, textvariable=result, width=72, wraplength=510, justify='left').pack(anchor='w')

    def poll():
        try:
            while True:
                key, value = events.get_nowait()
                if key == 'signal':
                    signal.set(value)
                    continue
                if key in results:
                    results[key].set(value)
                    continue
                status.set(value)
                stop.configure(state='normal' if key == 'ready' else 'disabled')
                if key == 'done':
                    language.configure(state='readonly')
                    record.configure(state='normal')
        except Empty:
            root.after(80, poll)

    def close():
        closed.set()
        finish.set()
        root.destroy()

    root.protocol('WM_DELETE_WINDOW', close)
    poll()
    root.mainloop()


if __name__ == '__main__':
    main()
