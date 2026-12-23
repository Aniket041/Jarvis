"""Exercise the selection state machine on hidden EDIT controls owned by this process."""
import argparse
from contextlib import redirect_stdout
import ctypes as ct
from ctypes import wintypes as wt
import io
import os
from pathlib import Path
import sys
import time

import win32api
import win32con
import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.guest_selection import Observation, Trial, SelectionError, STAGES, doc


def exercise(user, window_class, scale, case):
    instance = win32api.GetModuleHandle(None)
    width = int(480*scale)
    height = int(120*scale)
    # No WS_VISIBLE. This handle is never obtained from desktop enumeration.
    edit = win32gui.CreateWindow(window_class, doc.CONTENT, win32con.WS_POPUP | win32con.ES_MULTILINE,
                                 0, 0, width, height, 0, 0, instance, None)
    try:
        def message(code, start=0, end=0):
            if win32process.GetWindowThreadProcessId(edit)[1] != os.getpid() or win32gui.IsWindowVisible(edit):
                raise RuntimeError('Fixture identity changed')
            result = ct.c_size_t()
            if not user.SendMessageTimeoutW(wt.HWND(edit), code, start, end, 0x22, 250, ct.byref(result)):
                raise RuntimeError('Fixture message failed')
            return result.value

        def observe():
            span = message(0xB0)
            if win32gui.GetWindowText(edit) != doc.CONTENT:
                raise RuntimeError('Text changed')
            return Observation((edit, os.getpid()), win32gui.GetWindowRect(edit), window_class,
                               (span & 65535, span >> 16), 7)

        message(0xB1, 4, 4)
        before = observe()
        if before.span != (4, 4):
            raise RuntimeError('Unable to read initial caret')
        trial = Trial(before)
        writes = []

        def select(span):
            writes.append(span)
            if case == 'ignored':
                return
            message(0xB1, *span)
            if case == 'move':
                win32gui.MoveWindow(edit, 12, 8, width, height, False)

        log = io.StringIO()
        try:
            with redirect_stdout(log):
                trial.run(observe, select)
        except SelectionError:
            if case == 'normal' or writes != [(0, 6)] or log.getvalue():
                raise
        else:
            if (case != 'normal' or writes != [(0, 6), (4, 4)] or observe() != before
                    or log.getvalue().splitlines() != list(STAGES[5:])):
                raise RuntimeError('Unexpected selection outcome')
    finally:
        win32gui.DestroyWindow(edit)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cycles', type=int, default=1, choices=range(1, 101), metavar='1-100')
    args = parser.parse_args()
    rich = ct.WinDLL('Msftedit.dll')
    user = ct.WinDLL('user32', use_last_error=True)
    process = win32api.GetCurrentProcess()
    started = time.monotonic()
    for cycle in range(args.cycles):
        for name in ('EDIT', 'RICHEDIT50W'):
            for scale in (1, 1.25, 1.5):
                for case in ('normal', 'move', 'ignored'):
                    exercise(user, name, scale, case)
        handles = tuple(user.GetGuiResources(wt.HANDLE(int(process)), kind) for kind in (0, 1))
        if not cycle:
            initial = handles
    if any(final > base for base, final in zip(initial, handles)):
        raise RuntimeError('GUI handle count increased')
    print(args.cycles * 18, 'hidden control trials passed in', round(time.monotonic()-started, 3),
          'seconds. GDI and USER handles', initial, 'to', handles)


if __name__ == '__main__':
    main()
