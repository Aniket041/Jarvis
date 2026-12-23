"""One agent acts on this computer at a time, adapted from Freefall (MIT).

Holds an exclusive lock on a file at a fixed path in the user's home
(`~/.jarvis/acting.lock`) whenever a live action session runs.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

FILE_NAME = "acting.lock"
MESSAGE = (
    "Another JARVIS GUI action session is active on this computer. "
    "Stop it first (Esc twice, or Stop in the HUD), then try again."
)


class AgentActing(ValueError):
    """Another run holds the acting lock."""

    def __init__(self, message: str = MESSAGE):
        super().__init__(message)


class LockUnavailable(AgentActing):
    """The lock file cannot be created or opened: refuse rather than double-act."""

    def __init__(self, exc: OSError):
        why = exc.strerror or type(exc).__name__
        super().__init__(
            f"JARVIS cannot create its acting lock ({why}), so it will not act. "
            "Check that your home folder is writable, then try again."
        )


def lock_path() -> Path:
    """Fixed per user."""
    return Path.home() / ".jarvis" / FILE_NAME


def _try_lock(fd: int) -> bool:
    if fcntl is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True
    if msvcrt is not None:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True
    return True


@contextmanager
def acting() -> Iterator[None]:
    """Hold the acting lock for the block; raise AgentActing if held."""
    path = lock_path()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError as exc:
        raise LockUnavailable(exc) from None
    try:
        if not _try_lock(fd):
            raise AgentActing()
        try:
            yield
        finally:
            if fcntl is None and msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(fd)
