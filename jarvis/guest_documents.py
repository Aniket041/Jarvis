"""Fixed, offline Notepad fixture for the disposable JarvisTest guest only."""
import ctypes as ct
from contextlib import redirect_stdout
from ctypes import wintypes as wt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import uuid

from .freefall import ElementTable, KillSwitch
from .screen_plan import ControlPreview

PROMPT = 'In the VM, sign in as JarvisTest and double-click Check Notepad on the desktop'
STAGES = ('Guest Python started', 'Package staged', PROMPT,
          'Notepad launched', 'Unique draft verified', 'Typing preview passed',
          'Scroll preview passed', 'Draft unchanged')
INVENTORY = ('Excel and Calc absent from standard locations', 'Excel found', 'Calc found',
             'Excel and Calc found')
CONTENT = 'JARVIS disposable draft'
FAILURES = ('Notepad exited before a draft window appeared',
            'No visible Notepad window in the guest session',
            'No unique enabled window for the temporary draft',
            'No unique visible editor control',
            'Could not verify temporary draft text',
            'Draft unavailable after confirmation',
            'Probe is outside the active console session and cannot see Notepad',
            'Guest desktop launcher timed out',
            'Guest desktop check failed')


def outside_console():
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    session = wt.DWORD()
    if not kernel.ProcessIdToSessionId(os.getpid(), ct.byref(session)):
        return True
    kernel.WTSGetActiveConsoleSessionId.restype = wt.DWORD
    console = kernel.WTSGetActiveConsoleSessionId()
    return console == 0xFFFFFFFF or session.value != console


def inventory():
    roots = [Path(os.environ[k]) for k in ('ProgramFiles', 'ProgramFiles(x86)') if k in os.environ]
    excel = any((root / 'Microsoft Office' / folder / 'EXCEL.EXE').is_file()
                for root in roots for folder in ('root/Office16', 'Office16', 'Office15'))
    calc = any((root / 'LibreOffice/program/scalc.exe').is_file() for root in roots)
    return INVENTORY[int(excel) + 2 * int(calc)]


def observe(marker, diagnose, *, calc=False):
    user = ct.WinDLL('user32', use_last_error=True)
    callback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def windows(parent=None):
        handles = []
        def collect(hwnd, _):
            handles.append(hwnd)
            return True
        if parent:
            user.EnumChildWindows(wt.HWND(parent), callback(collect), 0)
        else:
            user.EnumWindows(callback(collect), 0)
        return handles

    def name(hwnd, getter):
        buf = ct.create_unicode_buffer(512)
        getter(wt.HWND(hwnd), buf, len(buf))
        return buf.value

    def pid(hwnd):
        value = wt.DWORD()
        user.GetWindowThreadProcessId(wt.HWND(hwnd), ct.byref(value))
        return value.value

    def rect(hwnd):
        box = wt.RECT()
        if not user.GetWindowRect(wt.HWND(hwnd), ct.byref(box)):
            raise RuntimeError('Window unavailable')
        return box.left, box.top, box.right-box.left, box.bottom-box.top

    def visible(hwnd):
        return user.IsWindowVisible(wt.HWND(hwnd)) and user.IsWindowEnabled(wt.HWND(hwnd))

    if calc:
        matches = [h for h in windows() if visible(h) and not user.IsIconic(wt.HWND(h))
                   and name(h, user.GetClassNameW).lower() == 'salframe'
                   and marker in name(h, user.GetWindowTextW)
                   and 'LibreOffice Calc' in name(h, user.GetWindowTextW)]
        if len(matches) != 1:
            return None
        hwnd = matches[0]
        left, top, width, height = rect(hwnd)
        frame = SimpleNamespace(width=width, height=height, origin=(left, top),
                                dpi=user.GetDpiForWindow(wt.HWND(hwnd)), captured_at=time.time())
        table = ElementTable('guest', 1, width, height, {})
        return (hwnd, pid(hwnd), marker), SimpleNamespace(frame=frame, elements=table)

    editors = [h for h in windows() if name(h, user.GetClassNameW).lower() == 'notepad'
               and user.IsWindowVisible(wt.HWND(h))]
    matches = [h for h in editors if visible(h) and marker in name(h, user.GetWindowTextW)
               and not user.IsIconic(wt.HWND(h))]
    if len(matches) != 1:
        diagnose(2 if editors else 1)
        return None
    hwnd = matches[0]
    fields = [h for h in windows(hwnd) if visible(h) and pid(h) == pid(hwnd)
              and name(h, user.GetClassNameW).lower() in ('edit', 'richeditd2dpt', 'richedit50w')]
    if len(fields) != 1:
        diagnose(3)
        return None
    edit = fields[0]
    buf = ct.create_unicode_buffer(128)
    result = ct.c_size_t()
    wm_gettext = 0x000D
    if not user.SendMessageTimeoutW(wt.HWND(edit), wm_gettext, len(buf), ct.byref(buf),
                                    2, 250, ct.byref(result)) or buf.value != CONTENT:
        diagnose(4)
        return None
    left, top, width, height = rect(hwnd)
    x, y, w, h = rect(edit)
    frame = SimpleNamespace(width=width, height=height, origin=(left, top),
                            dpi=user.GetDpiForWindow(wt.HWND(hwnd)), captured_at=time.time())
    field = dict(title='Draft', role='field', x=x-left, y=y-top, w=w, h=h, enabled=True)
    table = ElementTable('guest', 1, width, height, {1: field})
    return (hwnd, pid(hwnd), edit, marker), SimpleNamespace(frame=frame, elements=table)


def run(*, calc=False, sales=False, selection=False):
    if (calc and selection) or (sales and not calc):
        raise RuntimeError('Choose one guest test')
    if (Path(sys.executable) != Path(r'D:\runtime\python.exe')
            or os.environ.get('USERNAME', '').casefold() != 'jarvistest'):
        raise RuntimeError('Guest runtime required')
    profile = Path(os.environ['USERPROFILE'])
    if calc:
        from . import guest_calc
    if len(sys.argv) == 3 and sys.argv[1] == '--desktop':
        token = uuid.UUID(sys.argv[2]).hex
        result = profile / (token + '.result')
        temp = result.with_suffix('.tmp')
        with temp.open('x', encoding='ascii') as stream, redirect_stdout(stream):
            try:
                if outside_console() or ct.windll.shell32.IsUserAnAdmin():
                    raise RuntimeError('Expected standard user on console')
                if sales:
                    guest_calc.check_report(profile)
                elif calc:
                    # UI Automation reports physical pixels, including on scaled displays.
                    if not ct.windll.user32.SetThreadDpiAwarenessContext(ct.c_void_p(-4)):
                        raise RuntimeError('DPI awareness unavailable')
                    guest_calc.check(profile)
                elif selection:
                    check_draft(selection=True)
                else:
                    check_draft()
            except Exception:
                print(FAILURES[8])
        temp.rename(result)
        return
    desktop = ct.create_unicode_buffer(1024)
    if ct.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, desktop) != 0 or not desktop.value:
        raise RuntimeError('Guest desktop unavailable')
    if calc:
        guest_calc.prepare(profile)
        relay(Path(desktop.value), profile, calc=True, sales=sales)
    else:
        relay(Path(desktop.value), profile, selection=selection)


def relay(desktop, profile, *, calc=False, sales=False, selection=False):
    stages = STAGES
    if calc:
        from . import guest_calc
        stages = guest_calc.SALES_STAGES if sales else guest_calc.STAGES
    elif selection:
        from . import guest_selection
        stages = guest_selection.STAGES
    token = uuid.uuid4().hex
    result = profile / (token + '.result')
    name = 'Sales' if sales else 'Calc' if calc else 'Selection' if selection else 'Notepad'
    launcher = desktop / f'Check {name}.cmd'
    command = (r'@D:\runtime\python.exe -I -B C:\Users\Public\jarvis-selected-test.py '
               f'--desktop {token}\n')
    with launcher.open('x', encoding='ascii') as stream:
        stream.write(command)
    try:
        print(stages[2], flush=True)
        if not calc:
            print(inventory(), flush=True)
        deadline = time.monotonic() + (90 if calc else 145)
        acknowledged = False
        while not result.is_file():
            now = time.monotonic()
            if now >= deadline:
                if acknowledged:
                    print(guest_calc.DESKTOP_TIMEOUT, flush=True)
                    raise RuntimeError('Desktop processing timed out')
                print(FAILURES[7], flush=True)
                raise RuntimeError('No desktop report')
            # The child creates this file exclusively at entry, then renames it
            # on completion. Never read its unverified contents while it is open.
            if calc and not acknowledged and result.with_suffix('.tmp').is_file():
                print(guest_calc.LAUNCH_ACK, flush=True)
                acknowledged = True
                deadline = now + 120
            time.sleep(.5)
        if calc and not acknowledged:
            print(guest_calc.LAUNCH_ACK, flush=True)
        with result.open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise RuntimeError('Oversized desktop report')
        lines = raw.decode('ascii').splitlines()
        allowed = {*stages[3:], *FAILURES, *('Waiting - ' + item for item in FAILURES)}
        if calc:
            from .guest_grid import FAILURES as grid_failures
            allowed.update(guest_calc.REPORT_ERRORS if sales else grid_failures)
        elif selection:
            allowed.update(guest_selection.FAILURES)
        if any(line not in allowed for line in lines):
            raise RuntimeError('Invalid desktop report')
        for line in lines:
            print(line, flush=True)
        if len(lines) > 1 and lines[1].startswith('Waiting - '):
            lines.pop(1)
        if lines != list(stages[3:]):
            raise RuntimeError('Incomplete desktop report')
    finally:
        launcher.unlink(missing_ok=True)
        result.unlink(missing_ok=True)


def check_draft(*, selection=False):
    marker = 'JarvisDraft' + uuid.uuid4().hex
    folder = Path(tempfile.mkdtemp(prefix='jarvis-check-'))
    draft = folder / (marker + '.txt')
    draft.write_bytes(CONTENT.encode())
    # The runner resets the entire disposable clone after this test.
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 1  # SW_SHOWNORMAL in the guest session
    process = subprocess.Popen([r'C:\Windows\System32\notepad.exe', str(draft)],
                               startupinfo=startup, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(STAGES[3], flush=True)
    target, obs = wait_for_draft(marker, process)
    print(STAGES[4], flush=True)
    if selection:
        from . import guest_selection
        try:
            guest_selection.run(draft, target)
        except guest_selection.SelectionError as exc:
            if str(exc) in guest_selection.FAILURES:
                print(str(exc), flush=True)
            raise
    else:
        verify_previews(marker, draft, target, obs)


def wait_for_draft(marker, process):
    reason = 1

    def diagnose(code):
        nonlocal reason
        reason = code

    start = time.monotonic()
    reported = False
    while time.monotonic() - start < 25:
        current = observe(marker, diagnose)
        if current:
            return current
        if not reported and time.monotonic() - start >= 5:
            status = 6 if reason == 1 and outside_console() else reason
            print('Waiting - ' + FAILURES[status], flush=True)
            reported = True
        time.sleep(.25)
    if reason == 1:
        if outside_console():
            reason = 6
        elif process.poll() is not None:
            reason = 0
    print(FAILURES[reason], flush=True)
    raise RuntimeError('No unique Notepad draft in this guest session')


def verify_previews(marker, draft, target, obs):
    def diagnose(code):
        print(FAILURES[code], flush=True)

    for stage, request in zip(STAGES[5:7], ('Type "Sample" into Draft', 'Scroll down')):
        plan = ControlPreview(target, obs, request, KillSwitch())
        plan.confirm()
        time.sleep(.25)
        fresh = observe(marker, diagnose)
        if not fresh or fresh[0] != target:
            print(FAILURES[5], flush=True)
            raise RuntimeError('Editor changed')
        obs = fresh[1]
        result = plan.advance(target, obs, lambda candidate: candidate != target)
        if not result or not result.posted_events:
            raise RuntimeError('Preview failed')
        print(stage, flush=True)
    final = observe(marker, diagnose)
    if not final or final[0] != target or draft.read_bytes() != CONTENT.encode():
        raise RuntimeError('Draft changed')
    print(STAGES[7], flush=True)
