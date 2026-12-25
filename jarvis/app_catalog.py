"""Discover installed Windows apps and request normal window closure.

No user-provided executable paths, command lines, shortcut arguments, or scripts
are executed. Registered desktop executables and packaged app IDs are supported.
"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import os
import re


@dataclass(frozen=True)
class App:
    name: str
    target: str
    kind: str = 'exe'


ALIASES = {'browser': 'microsoft edge', 'the browser': 'microsoft edge',
           'edge': 'microsoft edge', 'chrome': 'google chrome', 'crome': 'google chrome',
           'vs code': 'visual studio code', 'vscode': 'visual studio code',
           'cmd': 'command prompt'}
# These entries launch scripts/maintenance rather than an ordinary app window.
SCRIPT_HOSTS = {'wscript.exe', 'cscript.exe', 'mshta.exe', 'rundll32.exe', 'msiexec.exe'}
DISPLAY_NAMES = {'chrome.exe': 'Google Chrome', 'msedge.exe': 'Microsoft Edge',
                 'code.exe': 'Visual Studio Code', 'cmd.exe': 'Command Prompt'}


def key(text):
    return ' '.join(text.casefold().split())


def valid_name(text):
    return (isinstance(text, str) and 0 < len(text.strip()) <= 100
            and not re.search(r'[\\/:*?"<>|&;\r\n]|--', text)
            and not text.casefold().endswith('.exe'))


def desktop_app(name, target):
    path = Path(os.path.expandvars(target.strip().strip('"')))
    if (not valid_name(name) or not path.is_absolute() or path.suffix.lower() != '.exe'
            or path.name.lower() in SCRIPT_HOSTS or not path.is_file()
            or re.search(r'\b(?:uninstall|uninstaller)\b', name, re.I)):
        return None
    return App(name, str(path))


@lru_cache(maxsize=1)
def catalog():
    """Cache discovery per process. Explicit refresh is available via /apps refresh."""
    import pythoncom
    import win32com.client
    import winreg
    apps = []
    system = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
    for name, exe in [('Notepad', 'notepad.exe'), ('Calculator', 'calc.exe')]:
        app = desktop_app(name, str(system / exe))
        if app:
            apps.append(app)
    pythoncom.CoInitialize()
    shell = folder = item = shortcuts = shortcut = None
    try:
        shortcuts = win32com.client.Dispatch('WScript.Shell')
        for variable in ('APPDATA', 'ProgramData'):
            if not os.environ.get(variable):
                continue
            root = Path(os.environ[variable]) / 'Microsoft/Windows/Start Menu/Programs'
            for path in list(root.rglob('*.lnk'))[:2000]:
                try:
                    shortcut = shortcuts.CreateShortcut(str(path))
                    # Argument-bearing shortcuts can be automation/maintenance jobs.
                    # Registered App Paths can still expose the underlying app.
                    if shortcut.Arguments:
                        continue
                    app = desktop_app(path.stem, shortcut.TargetPath)
                    if app:
                        apps.append(app)
                except Exception:
                    continue
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(hive, r'Software\Microsoft\Windows\CurrentVersion\App Paths', 0, winreg.KEY_READ | view) as root:
                        for i in range(winreg.QueryInfoKey(root)[0]):
                            try:
                                name = winreg.EnumKey(root, i)
                                with winreg.OpenKey(root, name) as entry:
                                    target = winreg.QueryValueEx(entry, '')[0]
                                app = desktop_app(DISPLAY_NAMES.get(name.lower(), Path(name).stem), target)
                                if app:
                                    apps.append(app)
                            except (OSError, TypeError, ValueError):
                                continue
                except OSError:
                    continue
        shell = win32com.client.Dispatch('Shell.Application')
        folder = shell.NameSpace('shell:AppsFolder')
        if folder is not None:
            for item in folder.Items():
                aid = item.ExtendedProperty('System.AppUserModel.ID')
                if valid_name(item.Name) and isinstance(aid, str) and re.fullmatch(r'[\w.\-]+![\w.\-]+', aid):
                    apps.append(App(item.Name, aid, 'package'))
    finally:
        shortcut = shortcuts = item = folder = shell = None
        pythoncom.CoUninitialize()
    # Prefer a packaged variant over its same-name legacy launch stub (Calculator).
    packaged = {key(a.name) for a in apps if a.kind == 'package'}
    unique = {(key(a.name), a.kind, a.target.casefold()): a for a in apps
              if a.kind == 'package' or key(a.name) not in packaged}
    return tuple(sorted(unique.values(), key=lambda a: (key(a.name), a.target)))


def resolve(name):
    if not valid_name(name):
        raise ValueError('Use an installed app name, without paths or command arguments.')
    query = ALIASES.get(key(name), key(name))
    try:
        apps = catalog()
    except Exception as exc:
        raise ValueError(f'Cannot discover installed apps: {exc}') from exc
    matches = [a for a in apps if key(a.name) == query]
    if not matches and query != key(name):
        matches = [a for a in apps if key(a.name) == key(name)]
    if not matches:
        tokens = set(query.split())
        matches = [a for a in apps if tokens <= set(key(a.name).split())]
    # Multiple labels for the same executable are the same app.
    matches = list({(a.kind, a.target.casefold()): a for a in matches}.values())
    if not matches:
        raise ValueError(f'No installed app matched {name!r}. Say "list apps" to see available names.')
    if len(matches) > 1:
        raise ValueError('More than one app matches: ' + ', '.join(a.name for a in matches[:8]) + '. Use the full app name; nothing was executed.')
    return matches[0]


def list_apps(refresh=False):
    if refresh:
        catalog.cache_clear()
    try:
        names = sorted({a.name for a in catalog()}, key=str.casefold)
        return f'{len(names)} discovered apps: ' + ', '.join(names) if names else 'No registered apps found.'
    except Exception as exc:
        return f'Could not discover installed apps: {exc}'


def process_identity(pid):
    """Executable + package AUMID, queried with limited process rights."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetApplicationUserModelId.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return '', ''
    try:
        size = wintypes.DWORD(32768)
        path = ctypes.create_unicode_buffer(size.value)
        exe = path.value if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)) else ''
        length = wintypes.UINT(512)
        aid = ctypes.create_unicode_buffer(length.value)
        appid = aid.value if kernel.GetApplicationUserModelId(handle, ctypes.byref(length), aid) == 0 else ''
        return exe, appid
    finally:
        kernel.CloseHandle(handle)


def foreground_identity(app):
    """Return the matching foreground window and owning process, without reading captions."""
    import win32gui
    import win32process
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        return None
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if not pid or pid == os.getpid():
        return None
    exe, aid = process_identity(pid)
    if app.kind == 'exe':
        if exe.casefold() != app.target.casefold():
            return None
    elif app.kind == 'package':
        if aid.casefold() != app.target.casefold():
            # Some Store apps use a shared top-level window. Check its visible content.
            if win32gui.GetClassName(hwnd) != 'ApplicationFrameWindow':
                return None
            children = set()
            def collect(child, _):
                if win32gui.IsWindowVisible(child):
                    children.add(win32process.GetWindowThreadProcessId(child)[1])
            win32gui.EnumChildWindows(hwnd, collect, None)
            owners = [child for child in children - {pid, os.getpid(), 0}
                      if process_identity(child)[1].casefold() == app.target.casefold()]
            if len(owners) != 1:
                return None
            pid = owners[0]
    else:
        return None
    if win32gui.GetForegroundWindow() == hwnd:
        return hwnd, pid
    return None


def matching_windows(app):
    import win32gui
    import win32process
    matches = []
    def visit(hwnd, _):
        if (not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd)
                or win32gui.GetClassName(hwnd) in {'Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'}):
            return
        pids = {win32process.GetWindowThreadProcessId(hwnd)[1]}
        if app.kind == 'package':
            win32gui.EnumChildWindows(hwnd, lambda child, _: pids.add(win32process.GetWindowThreadProcessId(child)[1]), None)
        for pid in pids:
            if pid == os.getpid():
                continue
            exe, aid = process_identity(pid)
            if ((app.kind == 'exe' and exe.casefold() == app.target.casefold())
                    or (app.kind == 'package' and aid.casefold() == app.target.casefold())):
                matches.append(hwnd)
                break
    win32gui.EnumWindows(visit, None)
    return matches


def close_app(name):
    import win32gui
    import win32con
    try:
        app = resolve(name)
        windows = matching_windows(app)
        if not windows:
            return f'No accessible open windows found for {app.name}.'
        sent = 0
        for hwnd in windows:
            # Recheck ownership immediately before sending; do not use window titles.
            if hwnd in matching_windows(app):
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                sent += 1
        return (f'Close requested for {sent} {app.name} window(s). '
                'If a save dialog appears, please handle it in the app. No process was force-stopped.')
    except Exception as exc:
        return f'Could not close app: {exc}'
