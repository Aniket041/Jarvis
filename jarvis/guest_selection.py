"""One opt-in reversible Notepad selection in the disposable Windows guest.

The only changes are selection of the six-letter fixture prefix and restoration
of the caret. No clipboard, global input, arbitrary keys, focus or save commands.
"""
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
import time

from . import guest_documents as doc
from .screen_plan import display_geometry, resolve_control


PROMPT = 'Sign in as JarvisTest and double-click Check Selection in the guest. Then leave input idle'
STAGES = (*doc.STAGES[:2], PROMPT, *doc.STAGES[3:5], 'Six characters selected and verified',
          'Original caret restored and verified', 'Draft unchanged')
TARGET = 'Draft identity or geometry changed'
INTERRUPTED = 'Selection stopped for user input, focus loss or expiry'
UNAVAILABLE = 'Draft selection unavailable'
MISMATCH = 'Selection result did not match'
FAILURES = (TARGET, INTERRUPTED, UNAVAILABLE, MISMATCH)
PREFIX = (0, 6)


class SelectionError(RuntimeError):
    pass


@dataclass(frozen=True)
class Observation:
    target: tuple
    geometry: tuple
    control: object
    span: tuple
    tick: int


class Trial:
    """Validate before and after each operation. Never retry a timed-out message."""
    def __init__(self, before):
        self.before = before
        self.used = False
        self.deadline = time.monotonic() + 10

    def verify(self, current, span):
        if time.monotonic() >= self.deadline or current.tick != self.before.tick:
            raise SelectionError(INTERRUPTED)
        if (current.target != self.before.target or current.geometry != self.before.geometry
                or current.control != self.before.control):
            raise SelectionError(TARGET)
        if current.span != span:
            raise SelectionError(MISMATCH)

    def run(self, observe, select):
        if self.used:
            raise SelectionError(INTERRUPTED)
        self.used = True
        original = self.before.span
        if (len(original) != 2 or any(type(i) is not int for i in original)
                or original[0] != original[1] or not 0 <= original[0] <= len(doc.CONTENT)):
            raise SelectionError(UNAVAILABLE)
        for source, destination, stage in ((original, PREFIX, STAGES[5]), (PREFIX, original, STAGES[6])):
            self.verify(observe(), source)
            select(destination)
            self.verify(observe(), destination)
            print(stage, flush=True)
        self.verify(observe(), original)
        print(STAGES[7], flush=True)


class LastInput(ct.Structure):
    _fields_ = [('size', wt.UINT), ('time', wt.DWORD)]


def input_tick(user):
    stamp = LastInput()
    stamp.size = ct.sizeof(stamp)
    if not user.GetLastInputInfo(ct.byref(stamp)):
        raise SelectionError(UNAVAILABLE)
    return stamp.time


def notepad_image(image):
    return bool(re.fullmatch(
        r'C:\\(?:Windows\\System32|Program Files\\WindowsApps\\Microsoft\.WindowsNotepad_'
        r'[0-9.]+_(?:x64|arm64|x86)__8wekyb3d8bbwe\\Notepad)\\notepad\.exe', image, re.I))


def check_process(pid):
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wt.HANDLE
    handle = kernel.OpenProcess(0x1000, False, wt.DWORD(pid))
    if not handle:
        raise SelectionError(UNAVAILABLE)
    try:
        size = wt.DWORD(1024)
        name = ct.create_unicode_buffer(size.value)
        if (not kernel.QueryFullProcessImageNameW(wt.HANDLE(handle), 0, name, ct.byref(size))
                or not notepad_image(name.value)):
            raise SelectionError(TARGET)
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def run(draft, target):
    if (Path(sys.executable) != Path(r'D:\runtime\python.exe')
            or os.environ.get('USERNAME', '').casefold() != 'jarvistest'
            or len(sys.argv) != 3 or sys.argv[1] != '--desktop'
            or not re.fullmatch('[0-9a-f]{32}', sys.argv[2])
            or doc.outside_console() or ct.windll.shell32.IsUserAnAdmin()):
        raise SelectionError(UNAVAILABLE)
    hwnd, pid, edit, marker = target
    if (not re.fullmatch(r'JarvisDraft[0-9a-f]{32}', marker)
            or draft.name != marker + '.txt' or draft.is_symlink()
            or any(type(n) is not int or n <= 0 for n in (hwnd, pid, edit))):
        raise SelectionError(TARGET)
    user = ct.WinDLL('user32', use_last_error=True)
    user.GetForegroundWindow.restype = wt.HWND
    tick = input_tick(user)

    def guard():
        if (user.GetForegroundWindow() != hwnd or input_tick(user) != tick
                or not user.IsChild(wt.HWND(hwnd), wt.HWND(edit)) or doc.outside_console()):
            raise SelectionError(INTERRUPTED)
        owner = wt.DWORD()
        user.GetWindowThreadProcessId(wt.HWND(edit), ct.byref(owner))
        style = user.GetWindowLongW(wt.HWND(edit), -16)
        if owner.value != pid or not style or style & (0x20 | 0x800):  # ES_PASSWORD, ES_READONLY
            raise SelectionError(TARGET)

    def message(code, start=0, end=0):
        guard()
        result = ct.c_size_t()
        if not user.SendMessageTimeoutW(wt.HWND(edit), code, start, end, 0x22, 250, ct.byref(result)):
            raise SelectionError(UNAVAILABLE)
        return result.value

    def observe():
        guard()
        check_process(pid)
        current = doc.observe(marker, lambda _: None)
        if not current or current[0] != target or draft.read_bytes() != doc.CONTENT.encode():
            raise SelectionError(TARGET)
        obs = current[1]
        control = resolve_control('field', 'Draft', obs)
        value = message(0xB0)  # EM_GETSEL, short ASCII fixture fits both 16-bit offsets
        return Observation(target, display_geometry(obs.frame), control,
                           (value & 65535, (value >> 16) & 65535), tick)

    trial = Trial(observe())
    time.sleep(.5)
    trial.run(observe, lambda span: message(0xB1, *span))  # EM_SETSEL
