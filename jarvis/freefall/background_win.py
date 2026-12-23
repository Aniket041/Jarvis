"""Background mode for Windows: window-message planning and bounded PostMessage dispatch.

Adapted from Freefall's `clients/windows/src/background.rs` (MIT).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import time

from .events import OSEvent
from .windows_backend import EXTENDED_VKS, VK_NAMES, WHEEL_DELTA

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E

MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
MK_MBUTTON = 0x0010

MODIFIER_NAMES = frozenset(
    {
        "cmd",
        "win",
        "rightcmd",
        "shift",
        "rightshift",
        "control",
        "ctrl",
        "rightcontrol",
        "option",
        "alt",
        "rightoption",
        "fn",
    }
)


@dataclass(frozen=True)
class WindowMsg:
    kind: str  # mouse | wheel | key | char | sleep
    msg: int = 0
    x: float = 0.0
    y: float = 0.0
    wparam: int = 0
    vk: int = 0
    delta: int = 0
    unit: int = 0
    ms: int = 0


def _button_msgs(button: str) -> tuple[int, int, int]:
    return {
        "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON),
        "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON),
        "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, MK_MBUTTON),
    }[button]


def key_lparam(msg: int, scan: int, extended: bool) -> int:
    """lParam of WM_KEYDOWN or WM_KEYUP matching Windows message flags."""
    lval = 1 | ((scan & 0xFF) << 16)
    if extended:
        lval |= 1 << 24
    if msg == WM_KEYUP:
        lval |= (1 << 30) | (1 << 31)
    return lval


def point_lparam(x: int, y: int) -> int:
    """Client-coordinate lParam: x in low word, y in high word."""
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def plan_background_messages(events: list[OSEvent]) -> list[WindowMsg]:
    """Translate OSEvents into window messages, refusing modifier shortcuts."""
    out: list[WindowMsg] = []
    at: tuple[float, float] | None = None
    buttons = 0

    for ev in events:
        if ev.kind == "mouse_move":
            if ev.x is not None and ev.y is not None:
                at = (ev.x, ev.y)
        elif ev.kind in ("mouse_down", "mouse_up"):
            pos = (ev.x, ev.y) if ev.x is not None and ev.y is not None else at
            if pos is None:
                raise ValueError("bad_command: no point for the click")
            at = pos
            down_msg, up_msg, mk = _button_msgs(ev.button)
            if ev.kind == "mouse_down":
                buttons |= mk
                msg = down_msg
            else:
                buttons &= ~mk
                msg = up_msg
            out.append(WindowMsg("mouse", msg=msg, x=pos[0], y=pos[1], wparam=buttons))
        elif ev.kind == "scroll":
            pos = (ev.x, ev.y) if ev.x is not None and ev.y is not None else at
            if pos is None:
                raise ValueError("bad_command: no point for the scroll")
            for msg, delta in (
                (WM_MOUSEWHEEL, ev.dy * WHEEL_DELTA),
                (WM_MOUSEHWHEEL, -ev.dx * WHEEL_DELTA),
            ):
                if delta:
                    if not -32768 <= delta <= 32767:
                        raise ValueError("scroll distance exceeds the Windows wheel range")
                    out.append(WindowMsg("wheel", msg=msg, x=pos[0], y=pos[1], delta=delta))
        elif ev.kind in ("key_down", "key_up"):
            key_name = (ev.key or "").lower()
            if key_name in MODIFIER_NAMES:
                raise ValueError("bad_command: shortcuts with modifiers need drive mode on Windows")
            vk = VK_NAMES.get(key_name)
            if vk is None:
                raise ValueError(f"unavailable key on Windows: {ev.key!r}")
            msg = WM_KEYDOWN if ev.kind == "key_down" else WM_KEYUP
            out.append(WindowMsg("key", msg=msg, vk=vk))
        elif ev.kind == "unicode":
            text = (ev.text or "").replace("\r\n", "\n")
            for ch in text:
                if ch in ("\n", "\r"):
                    vk = VK_NAMES["return"]
                    out.append(WindowMsg("key", msg=WM_KEYDOWN, vk=vk))
                    out.append(WindowMsg("key", msg=WM_KEYUP, vk=vk))
                elif ch == "\t":
                    vk = VK_NAMES["tab"]
                    out.append(WindowMsg("key", msg=WM_KEYDOWN, vk=vk))
                    out.append(WindowMsg("key", msg=WM_KEYUP, vk=vk))
                else:
                    raw_units = ch.encode("utf-16-le")
                    for idx in range(0, len(raw_units), 2):
                        unit = raw_units[idx] | (raw_units[idx + 1] << 8)
                        out.append(WindowMsg("char", unit=unit))
        elif ev.kind == "sleep":
            out.append(WindowMsg("sleep", ms=ev.ms))
    return out


class WindowsBackgroundBackend:
    """Post background window messages only to a verified target HWND/PID."""

    name = "windows-background"
    max_type_chars = 1_000

    def __init__(self, target_hwnd: int, target_pid: int) -> None:
        self.target_hwnd = int(target_hwnd)
        self.target_pid = int(target_pid)
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)

    def _verify_hwnd(self, hwnd: int) -> None:
        import win32gui
        import win32process

        if not win32gui.IsWindow(hwnd):
            raise RuntimeError("Target window is no longer available.")
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid != self.target_pid:
            raise RuntimeError("Target window changed processes; message aborted.")

    def post(self, ev: OSEvent) -> None:
        import win32gui

        for item in plan_background_messages([ev]):
            if item.kind == "sleep":
                time.sleep(item.ms / 1000.0)
                continue
            self._verify_hwnd(self.target_hwnd)
            if item.kind == "mouse":
                cx, cy = win32gui.ScreenToClient(self.target_hwnd, (round(item.x), round(item.y)))
                self._user32.PostMessageW(
                    self.target_hwnd,
                    item.msg,
                    item.wparam,
                    point_lparam(cx, cy),
                )
            elif item.kind == "wheel":
                self._user32.PostMessageW(
                    self.target_hwnd,
                    item.msg,
                    (item.delta & 0xFFFF) << 16,
                    point_lparam(round(item.x), round(item.y)),
                )
            elif item.kind == "key":
                scan = int(self._user32.MapVirtualKeyW(item.vk, 0)) & 0xFF
                lparam = key_lparam(item.msg, scan, item.vk in EXTENDED_VKS)
                self._user32.PostMessageW(self.target_hwnd, item.msg, item.vk, lparam)
            elif item.kind == "char":
                self._user32.PostMessageW(self.target_hwnd, WM_CHAR, item.unit, 1)
