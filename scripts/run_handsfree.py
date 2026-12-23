"""Absolute-path entry point for Windows sign-in startup."""

from pathlib import Path
import sys
import json
import os
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def record_startup(state, error=None):
    """Keep only the latest launcher status; no conversations or recordings."""
    path = Path(__file__).resolve().parents[1] / 'data' / 'startup-status.json'
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'time_utc': datetime.now(timezone.utc).isoformat(),
                                    'pid': os.getpid(), 'state': state,
                                    'error_type': type(error).__name__ if error else None}), encoding='utf-8')
    except OSError:
        pass  # Diagnostics must not prevent launch.

if __name__ == '__main__':
    sys.argv = [sys.argv[0], '--hands-free', '--listen', '--minimized']
    try:
        record_startup('starting')
        from jarvis.__main__ import main
        result = main()
        record_startup('exited')
        raise SystemExit(result)
    except Exception as exc:
        record_startup('failed', exc)
        # pythonw has no console; make startup failures visible without audio.
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f'JARVIS could not start: {exc}', 'JARVIS startup', 0x10)
