"""Opt-in Windows sign-in startup. Never enabled by importing this module."""

from pathlib import Path
import subprocess
import sys

RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
VALUE_NAME = 'JarvisHandsFree'


def startup_command():
    project = Path(__file__).resolve().parents[1]
    pythonw = project / '.venv' / 'Scripts' / 'pythonw.exe'
    launcher = project / 'scripts' / 'run_handsfree.py'
    if not pythonw.is_file() or not launcher.is_file():
        raise OSError('Project pythonw or hands-free launcher is missing.')
    return subprocess.list2cmdline([str(pythonw), str(launcher)])


def configure_startup(action):
    if sys.platform != 'win32':
        return 'Sign-in startup is supported only on Windows.'
    import winreg
    try:
        expected = startup_command()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                current, _ = winreg.QueryValueEx(key, VALUE_NAME)
        except FileNotFoundError:
            current = None
        if action == 'status':
            return ('Sign-in startup enabled for this project; microphone listening starts at sign-in.' if current == expected
                    else 'Sign-in startup disabled.' if current is None
                    else 'A different JarvisHandsFree startup entry exists; left unchanged.')
        if action not in {'enable', 'disable'}:
            return 'Use --startup status, enable, or disable.'
        if current is not None and current != expected:
            return 'A different JarvisHandsFree startup entry exists; refusing to overwrite or remove it.'
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if action == 'enable':
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, expected)
            elif current is not None:
                winreg.DeleteValue(key, VALUE_NAME)
        return ('Enabled: JARVIS will open its listening window and activate the microphone at your next Windows sign-in.'
                if action == 'enable' else 'Sign-in startup disabled. An already running listener must be stopped in its window.')
    except OSError as exc:
        return f'Cannot configure sign-in startup: {exc}'
