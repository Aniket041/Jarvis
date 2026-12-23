"""Smoke-test dry runs against disposable native Windows editor and sheet controls."""
from pathlib import Path
import ctypes
import multiprocessing
import os
import sys
import time
import uuid

import win32api
import win32con as wc
import win32event
import win32gui as gui
import win32process


def set_dpi_context(context):
    change = ctypes.WinDLL('user32', use_last_error=True).SetThreadDpiAwarenessContext
    change.argtypes = (ctypes.c_void_p,)
    change.restype = ctypes.c_void_p
    previous = change(context)
    if not previous:
        raise ctypes.WinError(ctypes.get_last_error())
    return previous


def fixture(kind, title, ready, context):
    """Own every control in a separate process, without opening any user files."""
    set_dpi_context(context)
    instance = win32api.GetModuleHandle(None)
    cls = gui.WNDCLASS()
    cls.hInstance = instance
    cls.lpszClassName = title
    cls.hbrBackground = wc.COLOR_WINDOW + 1
    def destroy(*_):
        gui.PostQuitMessage(0)
        return 0
    cls.lpfnWndProc = {wc.WM_DESTROY: destroy}
    gui.RegisterClass(cls)
    hwnd = gui.CreateWindow(cls.lpszClassName, title, wc.WS_OVERLAPPEDWINDOW,
                            50, 70, 600, 395, 0, 0, instance, None)
    children = []

    def add(role, label, x, y, w, h, style=0):
        handle = gui.CreateWindow(role, label, wc.WS_CHILD | wc.WS_VISIBLE | style,
                                  x, y, w, h, hwnd, len(children)+1, instance, None)
        children.append(handle)
        return handle

    add('STATIC', 'STATE: READY', 20, 12, 220, 26)
    fields = []
    def field(name, value, x, y, w, h, style=0):
        add('STATIC', name, x, y, w, 21, wc.WS_GROUP)
        edit = add('EDIT', value, x, y+22, w, h, wc.WS_BORDER | wc.WS_TABSTOP | style)
        fields.append((edit, value))

    if kind == 'editor':
        field('Draft', 'Sample draft', 20, 45, 510, 200, wc.ES_MULTILINE | wc.WS_VSCROLL)
    else:
        for i, values in enumerate((('Item', 'Qty', 'Price'), ('Pen', '5', '10'), ('Book', '3', '20'))):
            for j, value in enumerate(values):
                field(f'{chr(65+j)}{i+1}', value, 20+j*170, 45+i*76, 150, 30)
    add('BUTTON', 'Review', 20, 289, 120, 30, wc.WS_TABSTOP)
    gui.ShowWindow(hwnd, wc.SW_SHOWNOACTIVATE)
    gui.UpdateWindow(hwnd)
    ready.send((os.getpid(), hwnd))
    ready.close()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if any(gui.GetWindowText(edit) != value for edit, value in fields):
            raise RuntimeError('A fixture field changed during simulation')
        if gui.PumpWaitingMessages():
            return
        win32event.MsgWaitForMultipleObjects((), False, 50, wc.QS_ALLINPUT)
    raise RuntimeError('Fixture timed out')


def check(kind, context):
    from jarvis.screen_demo import (CaptureObservation, CaptureTarget, capture_window_pixels,
                                    read_target_controls_safe)
    from jarvis.freefall import KillSwitch
    from jarvis.screen_plan import ControlPreview, PlanError

    title = 'JARVIS ' + kind + ' ' + uuid.uuid4().hex
    parent, child = multiprocessing.Pipe(duplex=False)
    proc = multiprocessing.Process(target=fixture, args=(kind, title, child, context))
    proc.start()
    child.close()
    hwnd = None

    def owned():
        return (proc.is_alive() and hwnd and gui.IsWindow(hwnd)
                and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid
                and gui.GetWindowText(hwnd) == title)

    def invalid(candidate):
        return (candidate != target or not owned() or not gui.IsWindowVisible(hwnd)
                or gui.IsIconic(hwnd))

    def observe():
        if invalid(target):
            raise RuntimeError('Fixture unavailable')
        frame = capture_window_pixels(hwnd)
        table = read_target_controls_safe(target, frame)
        if invalid(target) or not table:
            raise RuntimeError('Fixture controls unavailable')
        return CaptureObservation(frame, '', 'READY', table)

    try:
        if not parent.poll(12):
            raise RuntimeError('Test window failed to open')
        pid, hwnd = parent.recv()
        if pid != proc.pid or not owned():
            raise RuntimeError('Unexpected fixture identity')
        target = CaptureTarget(hwnd, title, proc.pid, sys.executable, kind)
        obs = observe()
        expected = 96 if context == -1 else ctypes.windll.user32.GetDpiForWindow(hwnd)
        assert obs.frame.dpi == expected
        print(kind, 'DPI', obs.frame.dpi, 'controls', len(obs.elements), flush=True)
        request = 'Type "Edited draft" into Draft' if kind == 'editor' else 'Type "12" into B2'
        for action in (request, 'Scroll down', 'Click Review'):
            plan = ControlPreview(target, obs, action, KillSwitch())
            plan.confirm()
            obs = observe()
            result = plan.advance(target, obs, invalid)
            assert result.posted_events and len(result.steps) == 1
        plan = ControlPreview(target, obs, request, KillSwitch())
        plan.confirm()
        assert owned()
        gui.SetWindowPos(hwnd, 0, 125, 105, 0, 0, wc.SWP_NOSIZE | wc.SWP_NOZORDER | wc.SWP_NOACTIVATE)
        moved = observe()
        assert moved.frame.origin != obs.frame.origin
        try:
            plan.advance(target, moved, invalid)
        except PlanError as exc:
            assert 'moved' in str(exc)
        else:
            raise AssertionError('Old coordinates accepted after moving window')
        assert [(e.get('title'), e.get('value')) for e in moved.elements.elements.values()] == [
            (e.get('title'), e.get('value')) for e in obs.elements.elements.values()]
        print(kind, 'typing, scroll, button and move checks passed')
    finally:
        parent.close()
        if owned():
            gui.PostMessage(hwnd, wc.WM_CLOSE, 0, 0)
        proc.join(timeout=4)
        if proc.is_alive():
            proc.terminate()
            proc.join(timeout=5)
    assert proc.exitcode == 0


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    # Exercise DPI virtualization and per-monitor v2 without changing Windows settings.
    for context in (-1, -4):
        previous = set_dpi_context(context)
        try:
            for kind in ('editor', 'sheet'):
                check(kind, context)
        finally:
            set_dpi_context(previous)
