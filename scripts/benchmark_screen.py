"""Compare local screen pipelines using only a window owned by this process."""
from pathlib import Path
import os
import statistics
import subprocess
import sys
import time
import tkinter as tk

import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import screen_demo as screen


def timed(function, *args):
    start = time.perf_counter()
    value = function(*args)
    return value, round(1000 * (time.perf_counter() - start), 2)


def read(frame, mode):
    result = subprocess.run(
        [str(screen.TESSERACT), 'stdin', 'stdout', '--tessdata-dir',
         str(screen.TESSERACT.parent / 'tessdata'), '-l', 'eng', '--psm', mode],
        input=frame.png(), capture_output=True, timeout=5, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW, env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
    return result.stdout.decode('utf-8')


def measure(root):
    root.overrideredirect(True)
    root.geometry('800x450+20+20')
    canvas = tk.Canvas(root, highlightthickness=0)
    canvas.pack(fill='both', expand=True)
    root.update()
    hwnd = win32gui.GetAncestor(root.winfo_id(), 2)

    def capture():
        if not win32gui.IsWindowVisible(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1] != os.getpid():
            raise RuntimeError('Fixture lost')
        return screen.capture_window_pixels(hwnd)

    samples = []
    for dark in (False, True):
        canvas.configure(bg='#191728' if dark else '#ffffff')
        ink = '#ffffff' if dark else '#121122'
        for index, state in enumerate(('READY', 'LOADING', 'COMPLETED', 'ERROR')):
            canvas.delete('all')
            for x, y, text, size in [(30, 25, 'Review orders', 22), (30, 125, 'STATE: ' + state, 28),
                                     (30, 250, 'Invoice ' + str(4820 + index), 17),
                                     (480, 250, 'Amount 375', 17), (30, 375, 'Save draft', 15)]:
                canvas.create_text(x, y, text=text, anchor='nw', fill=ink, font=('Segoe UI', -size))
            root.update()
            frame = capture()
            samples.append((frame, state, str(4820 + index)))
    for width, height in ((800, 450), (1280, 720)):
        root.geometry(f'{width}x{height}+20+20')
        root.update()
        frame = capture()
        gate = screen.FrameChangeGate()
        gate.should_interpret(frame, now=0)
        times = []
        for _ in range(7):
            current, ms = timed(capture)
            assert current.rgb == frame.rgb
            _, gate_ms = timed(gate.should_interpret, current, 1)
            times.append((ms, gate_ms))
        print('size, median capture ms, median stable gate ms', width, height,
              *(statistics.median(col) for col in zip(*times)), flush=True)
    root.withdraw()
    root.update()
    try:
        screen.recognize_text_local(samples[0][0])
    except screen.ScreenInterpretationError as exc:
        print('Windows OCR unavailable', str(exc)[:160])
    else:
        print('Windows OCR available')
    for mode in ('3', '6', '11'):
        durations = []
        scores = []
        for frame, state, invoice in samples:
            text, ms = timed(read, frame, mode)
            durations.append(ms)
            normalized = ' '.join(text.lower().split())
            scores.append([screen.classify_screen_state(text) == state,
                           'review orders' in normalized, 'invoice ' + invoice in normalized,
                           'amount 375' in normalized, 'save draft' in normalized])
        print('PSM', mode, 'states', sum(row[0] for row in scores), '/8, checks',
              sum(map(sum, scores)), '/40, median ms', round(statistics.median(durations), 2), flush=True)


if __name__ == '__main__':
    root = tk.Tk()
    try:
        measure(root)
    finally:
        root.destroy()
