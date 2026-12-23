"""Read an answer from the terminal without typeahead, adapted from Freefall (MIT)."""

from __future__ import annotations

import sys

_MAX_DRAIN = 65536


def discard_typeahead(stream=None) -> None:
    """Discard keys waiting in stdin before opening a confirmation prompt."""
    stream = sys.stdin if stream is None else stream
    if stream is None or not stream.isatty():
        return
    if sys.platform == "win32":
        import msvcrt

        for _ in range(_MAX_DRAIN):
            if not msvcrt.kbhit():
                return
            msvcrt.getwch()
        raise OSError("console input kept arriving while discarding it")
    import termios

    termios.tcflush(stream.fileno(), termios.TCIFLUSH)


def ask_line(prompt: str) -> str:
    """`input(prompt)` that never reads keys typed before the prompt opened."""
    discard_typeahead()
    return input(prompt)
