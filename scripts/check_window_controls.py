"""Read only a disposable menu window and dialog owned by the fixture processes."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import win32con
import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.freefall import KillSwitch, WinUiaReader
from jarvis.screen_demo import CaptureObservation, capture_window_pixels
from jarvis.screen_plan import ControlPreview, PlanError


def fixture(mode, marker):
    print(os.getpid(), flush=True)
    if mode == 'dialog':
        ctypes.windll.user32.MessageBoxW(None, 'Disposable preview', marker, win32con.MB_OKCANCEL)
        return
    menu = win32gui.CreateMenu()
    win32gui.AppendMenu(menu, win32con.MF_STRING, 1, 'View')
    window = win32gui.CreateWindow('Static', marker, win32con.WS_OVERLAPPEDWINDOW,
                                   200, 200, 540, 280, 0, menu, 0, None)
    win32gui.ShowWindow(window, win32con.SW_SHOW)
    deadline = time.monotonic()+25
    while win32gui.IsWindow(window) and time.monotonic() < deadline:
        win32gui.PumpWaitingMessages()
        time.sleep(.02)


def check(mode, requests, per_monitor):
    marker = 'JARVIS preview ' + uuid.uuid4().hex
    flags = ['--per-monitor'] if per_monitor else []
    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), mode, marker, *flags],
                            stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    hwnd = None
    owner = None
    reader = None
    try:
        owner = int(proc.stdout.readline(32))
        proc.stdout.close()
        for _ in range(100):
            hwnd = win32gui.FindWindow(None, marker)
            if hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == owner:
                break
            if proc.poll() is not None:
                raise RuntimeError('Fixture unexpectedly exited')
            time.sleep(.1)
        else:
            raise TimeoutError('Fixture unavailable')
        time.sleep(.5)
        reader = WinUiaReader()

        def invalid(handle):
            return (not win32gui.IsWindowVisible(handle) or win32gui.GetWindowText(handle) != marker
                    or win32process.GetWindowThreadProcessId(handle)[1] != owner)

        def observe():
            if invalid(hwnd):
                raise RuntimeError('Fixture lost')
            frame = capture_window_pixels(hwnd)
            controls = reader.read_window(hwnd, owner, frame_size=(frame.width, frame.height))
            return CaptureObservation(frame, '', 'UNKNOWN', controls)

        for request in requests:
            first = observe()
            if mode == 'dialog':
                for forbidden in ('Click OK', 'Dialog OK', 'Shortcut Ctrl+F', 'Scroll up'):
                    try:
                        ControlPreview(hwnd, first, forbidden, KillSwitch())
                    except PlanError:
                        continue
                    raise AssertionError('Dialog guard failed')
            plan = ControlPreview(hwnd, first, request, KillSwitch())
            plan.confirm()
            second = observe()
            if first.elements.elements != second.elements.elements:
                print('Control labels or bounds changed')
            if first.elements.native_tokens != second.elements.native_tokens:
                print('Control identity changed')
            result = plan.advance(hwnd, second, invalid)
            assert result and result.posted_events and not invalid(hwnd)
            print(request, 'simulated at', first.frame.dpi, 'DPI')
    finally:
        if reader is not None:
            reader.close()
        if proc.poll() is None:
            if hwnd and win32gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == owner:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == '__main__':
    per_monitor = '--per-monitor' in sys.argv
    if per_monitor:
        sys.argv.remove('--per-monitor')
        if not ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)):
            raise RuntimeError('Per-monitor awareness unavailable')
    if len(sys.argv) == 3:
        fixture(*sys.argv[1:])
    else:
        check('dialog', ('Dialog Cancel',), per_monitor)
        check('menu', ('Menu View', 'Shortcut Ctrl+F', 'Shortcut Shift+Tab'), per_monitor)
