"""Windows-only integration check. Capture only a unique offline test page in a disposable profile."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import uuid

import win32con
import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.screen_demo import (CaptureWorker, CaptureTarget, CaptureObservation, CaptureFailure, ScreenObservationDemo,
                                capture_selected_window, validate_capture_target, read_target_controls_safe)
from jarvis.screen_plan import ButtonPreview, ControlPreview, PlanError
from jarvis.freefall.killswitch import KillSwitch


def owned(hwnd, pid):
    return win32gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == pid


def describe_change(before, after):
    """Report only changed properties and roles of disposable controls."""
    if before is None or after is None:
        print('Missing control table')
        return
    from collections import Counter
    differences = Counter()
    for key in before.elements.keys() | after.elements.keys():
        left = before.elements.get(key, {})
        right = after.elements.get(key, {})
        role = (left or right).get('role')
        fields = sorted(name for name in left.keys() | right.keys() if left.get(name) != right.get(name))
        if (before.native_tokens or {}).get(key) != (after.native_tokens or {}).get(key):
            fields.append('identity')
        if fields:
            differences[(role, tuple(fields))] += 1
    print('Changed controls', sum(differences.values()), differences.most_common(3), flush=True)


def check_numbers(target, obs):
    root = tk.Tk()
    try:
        demo = ScreenObservationDemo(root)
        root.update()
        demo.expand_button.invoke()
        root.update()
        demo.active_target = target
        demo.capturing = True
        demo._show_observation(obs)
        demo._numbers('show')
        root.update_idletasks()
        assert demo.badges, demo.guide_answer.get()
        choices = [i for i, b in enumerate(demo.numbers.buttons) if b.title == 'Test status']
        assert len(choices) == 1
        badge = demo.badges[choices[0]]
        assert badge.winfo_ismapped()
        badge.invoke()
        assert not demo.badges and demo.control_preview, demo.guide_answer.get()
        assert demo.control_preview.control.title == 'Test status'
        assert demo.control_preview.confirmed_at is None
        print('Chrome numbered preview passed', choices[0] + 1)
    finally:
        root.destroy()


def main():
    chrome = Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    with tempfile.TemporaryDirectory(prefix='jarvis-chrome-') as tmp:
        marker = 'JARVIS-' + uuid.uuid4().hex
        page = Path(tmp) / 'status.html'
        page.write_text(f'<title>{marker}</title><style>body{{font:44px Arial;text-align:center}}</style>'
                        '<p>STATE: COMPLETED</p><button onclick="document.title=1">Test status</button>'
                        '<input aria-label="Notes" oninput="document.title=2">'
                        '<div style="height:2000px"></div><script>onscroll=()=>document.title=3</script>',
                        encoding='ascii')
        proc = subprocess.Popen([str(chrome), '--user-data-dir='+str(Path(tmp)/'profile'),
                                 '--no-first-run', '--no-default-browser-check', '--disable-sync',
                                 '--disable-background-networking', '--disable-extensions',
                                 '--proxy-server=127.0.0.1:9', '--window-size=820,580',
                                 '--force-renderer-accessibility', '--new-window', page.as_uri()])
        hwnd = None
        worker = None
        try:
            windows = []
            def collect(h, _):
                if owned(h, proc.pid) and win32gui.IsWindowVisible(h) and marker in win32gui.GetWindowText(h):
                    windows.append(h)
            for _ in range(100):
                win32gui.EnumWindows(collect, None)
                if windows:
                    break
                time.sleep(.2)
            if len(windows) != 1:
                raise RuntimeError('Expected exactly one owned test page')
            hwnd = windows[0]
            original_rect = win32gui.GetWindowRect(hwnd)
            target = CaptureTarget(hwnd, marker, proc.pid, str(chrome), 'chrome')
            def guard(t):
                invalid = validate_capture_target(t)
                if invalid:
                    return invalid
                if marker not in win32gui.GetWindowText(t.hwnd):
                    return 'Test page changed'
            for action in ('hidden', 'closed'):
                worker = CaptureWorker(capture=capture_selected_window, validate=guard, interval=.3,
                                       read_controls=read_target_controls_safe)
                worker.start(target)
                deadline = time.monotonic() + 25
                stable = None
                stable_since = None
                while time.monotonic() < deadline:
                    obs = worker.messages.get(timeout=10)
                    assert isinstance(obs, CaptureObservation), getattr(obs, 'message', 'no observation')
                    if obs.state == 'COMPLETED' and obs.elements and not obs.elements.truncated and any(
                            el.get('title') == 'Test status' for el in obs.elements.elements.values()):
                        if action == 'closed':
                            break
                        # An offline first-run profile can change its toolbar as it
                        # settles. Require a stable tree before the first proposal.
                        # Never retry a confirmed preview against a changed tree.
                        identity = (obs.elements.elements, obs.elements.native_tokens, obs.elements.overlays,
                                    obs.frame.width, obs.frame.height, obs.frame.origin, obs.frame.dpi)
                        if stable != identity or obs.skipped:
                            stable = identity
                            stable_since = time.monotonic()
                        elif time.monotonic() - stable_since >= 4:
                            break
                    else:
                        stable = None
                else:
                    raise AssertionError(f'Chrome fixture unavailable before {action}: '
                                         f'{obs.ocr_engine} state={obs.state} '
                                         f'controls={len(obs.elements) if obs.elements else 0}')
                print('State', obs.state, 'controls', len(obs.elements) if obs.elements is not None else None)
                assert guard(target) is None
                if obs.elements.overlays or any(el.get('layer') for el in obs.elements.elements.values()):
                    try:
                        ButtonPreview(target, obs, 'Test status', KillSwitch())
                    except PlanError as exc:
                        assert 'menu or dialog' in str(exc), str(exc)
                        print('Browser overlay correctly blocked the preview')
                        if action == 'hidden':
                            raise AssertionError('Overlay prevented required Chrome checks') from exc
                    else:
                        raise AssertionError('Preview allowed behind a browser overlay')
                elif action == 'hidden':
                    check_numbers(target, obs)
                    assert guard(target) is None
                    for request in ('Click Test status', 'Type "Hello" into Notes', 'Scroll down'):
                        original = obs
                        plan = ControlPreview(target, obs, request, KillSwitch())
                        plan.confirm()
                        result = None
                        while result is None:
                            obs = worker.messages.get(timeout=10)
                            assert isinstance(obs, CaptureObservation)
                            try:
                                result = plan.advance(target, obs, guard)
                            except PlanError:
                                describe_change(original.elements, obs.elements)
                                raise
                        assert result.posted_events and guard(target) is None
                        print('Chrome simulation passed', request)
                    plan = ButtonPreview(target, obs, 'Test status', KillSwitch())
                    plan.confirm()
                    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                    win32gui.SetWindowPos(hwnd, 0, left, top, right-left-120, bottom-top,
                                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
                    for _ in range(12):
                        fresh = worker.messages.get(timeout=10)
                        assert isinstance(fresh, CaptureObservation)
                        if (fresh.frame.width != obs.frame.width and fresh.elements and any(
                                el.get('title') == 'Test status' and
                                el['x'] + el['w']//2 != plan.control.center[0]
                                for el in fresh.elements.elements.values())):
                            break
                    else:
                        raise AssertionError('Test button did not move')
                    try:
                        plan.advance(target, fresh, guard)
                    except PlanError as exc:
                        assert 'moved' in str(exc), str(exc)
                        print('Moved Chrome button rejected')
                    else:
                        raise AssertionError('Moved button accepted')
                if action == 'hidden':
                    win32gui.ShowWindow(hwnd, win32con.SW_HIDE)
                else:
                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                failure = worker.messages.get(timeout=15)
                assert isinstance(failure, CaptureFailure), 'Expected capture to stop'
                print(action, failure.message)
                for _ in range(100):
                    if not worker.is_alive:
                        break
                    time.sleep(.02)
                assert not worker.is_alive
                if action == 'hidden':
                    assert 'hidden' in failure.message and owned(hwnd,proc.pid)
                    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
                    # Return the disposable window to its original layout. Some
                    # Chromium builds leave the resized surface blank after hide/show.
                    x, y, right, bottom = original_rect
                    win32gui.SetWindowPos(hwnd, 0, x, y, right-x, bottom-y,
                                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
                    time.sleep(.8)
                else:
                    proc.wait(timeout=15)
                    assert not win32gui.IsWindow(hwnd)
        finally:
            if worker:
                worker.stop()
            if proc.poll() is None:
                if hwnd and owned(hwnd,proc.pid):
                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                else:
                    proc.terminate()
                proc.wait(timeout=15)


if __name__ == '__main__':
    main()
