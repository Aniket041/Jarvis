"""Choose the OS input backend: dry-run records events, live posts via Windows SendInput.

Adapted from Freefall (MIT) for Windows-first JARVIS.
"""

from __future__ import annotations

import sys

from .events import DryRunBackend


def live_backend():
    if sys.platform != "win32":
        raise RuntimeError("Live GUI input injection is only supported on Windows.")
    from .windows_backend import WindowsBackend

    return WindowsBackend()


def make_input_backend(live: bool):
    return live_backend() if live else DryRunBackend()
