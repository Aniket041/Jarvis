"""Explicit hands-free lifecycle controls, separate from model tools."""
import os
from pathlib import Path
import re
import subprocess
import threading
import time


def shutdown_windows():
    executable = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'shutdown.exe'
    if not executable.is_absolute():
        raise ValueError('Windows directory must be absolute.')
    # Countdown is owned by JARVIS. Windows /t > 0 implies force-close;
    # use /t 0 without /f so apps may block shutdown for unsaved work.
    result = subprocess.run([str(executable), '/s', '/t', '0'], shell=False,
                            capture_output=True, text=True, timeout=5,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f'Windows returned {result.returncode}')
    return 'Shutdown requested from Windows. Applications may still block it.'


class Lifecycle:
    def __init__(self, clock=time.monotonic, shutdown=shutdown_windows):
        self.clock, self.shutdown = clock, shutdown
        self.pending = None
        self.deadline = None
        self.exit_requested = False
        self.background_requested = False
        self.lock = threading.RLock()

    def cancel(self):
        with self.lock:
            had_request = self.pending is not None or self.deadline is not None
            self.pending = self.deadline = None
            return 'Shutdown cancelled.' if had_request else 'No pending shutdown to cancel.'

    def handle(self, text):
        key = ' '.join(text.casefold().split()).rstrip('.!?')
        key = re.sub(r'^(?:please |(?:can|could|would) you (?:please )?)', '', key)
        key = re.sub(r'(?: for me)?(?: please)?$', '', key)
        with self.lock:
            if key in {'close jarvis', 'hide jarvis'}:
                self.cancel()
                self.background_requested = True
                return 'I will stay in the background. Say Jarvis or Hey Jarvis when you need me.'
            if key in {'quit completely', 'quit jarvis completely', 'exit jarvis', 'quit jarvis'}:
                self.cancel()
                self.exit_requested = True
                return 'Quitting JARVIS completely. Wake listening will stop. The computer will stay on.'
            if key == 'cancel shutdown' or (key in {'cancel', 'never mind', 'no'} and (self.pending is not None or self.deadline is not None)):
                return self.cancel()
            if self.deadline is not None:
                return 'PC shutdown is counting down. Say cancel shutdown or click Cancel shutdown to stop it.'
            if key == 'confirm shutdown':
                pending, self.pending = self.pending, None
                if pending is None or self.clock() - pending > 30:
                    return 'No current shutdown request to confirm. Please request shutdown again.'
                self.deadline = self.clock() + 60
                return 'PC shutdown in 60 seconds. Save your work. Say cancel shutdown or use the Cancel shutdown button to stop it.'
            self.pending = None
            if key in {'shut down my pc', 'shutdown my pc', 'shut down the computer', 'shut down my computer', 'shut down this pc'}:
                self.pending = self.clock()
                return 'This will shut down your computer. Save your work, then say confirm shutdown within 30 seconds, or cancel. Nothing has been scheduled yet.'
            return None

    def expire_proposal(self):
        with self.lock:
            self.pending = None

    def remaining(self):
        with self.lock:
            return None if self.deadline is None else max(0, int(self.deadline-self.clock()+.999))

    def tick(self):
        with self.lock:
            if self.deadline is None or self.clock() < self.deadline:
                return None
            self.deadline = None
            try:
                return self.shutdown()
            except Exception as exc:
                return f'Could not request shutdown: {exc}. It will not be retried automatically.'
