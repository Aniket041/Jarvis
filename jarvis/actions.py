"""Explicit local actions; model replies never enter this dispatcher."""

from pathlib import Path
import os
import re
import subprocess
from .search import search_files
from .tools import APPS, normalize_app, proposal_blocked
from .app_catalog import resolve, close_app, list_apps
from .calculator import handle_calculation
from .multilingual import app_command


def handle_spoken_action(text):
    """Recognize spoken app/search requests; never interpret model output."""
    from .plans import is_sequence
    if is_sequence(text):
        return None
    if proposal_blocked(text):
        return None
    command = app_command(text)
    if command:
        verb, app, _ = command
        return close_app(app) if verb == 'close' else open_app(app)
    calculation = handle_calculation(text)
    if calculation is not None:
        return calculation
    normalized = " ".join(text.lower().split()).rstrip(".!?")
    if normalized in {'list apps', 'list applications', 'show my apps', 'what apps can you open'}:
        return list_apps()
    if normalized in {'refresh apps', 'refresh applications'}:
        return list_apps(refresh=True)
    # Remove only a complete, known conversational lead-in, not arbitrary
    # text before a command (which could be a quote or a negation).
    normalized = re.sub(r'^(?:one more thing|another thing)[.,] +', '', normalized)
    prefix = r"(?:hey jarvis[, ]+|jarvis[, ]+)?(?:please )?(?:(?:can|could|would) you (?:please )?)?"
    search = re.fullmatch(prefix + r"find (?:file[,:]?\s+)?(.+?)(?:,? please)?", normalized)
    if search is not None:
        query = search.group(1).strip()
        # A narrow spoken alias, not a global removal of spaces in filenames.
        if query == 'read me':
            query = 'readme'
        return search_files(query)
    app_prefix = r"(?:hey jarvis[, ]+|jarvis[, ]+)?(?:please )?(?:(?:(?:can|could|would) )?you (?:please )?)?"
    app_suffix = r"(?:,? please)?(?: for me)?(?:,? please)?"
    match = re.fullmatch(app_prefix + r"(open|launch|start|close|quit) (.+?)" + app_suffix, normalized)
    if match is None:
        return None
    if match.group(2) in {'it', 'that', 'this', 'that app', 'the app', 'an app', 'something'}:
        return None  # Session resolves explicit references or asks for a target.
    return close_app(match.group(2)) if match.group(1) in {'close', 'quit'} else open_app(match.group(2))


def open_app(name):
    apps = APPS
    name = normalize_app(name)
    if name not in apps:
        try:
            app = resolve(name)
            if app.kind == 'package':
                os.startfile('shell:AppsFolder\\' + app.target)
            else:
                subprocess.Popen([app.target], shell=False)
            return f'Launch requested for {app.name}.'
        except Exception as exc:
            return f'Could not open app: {exc} Supported apps can be listed with /apps.'
    try:
        if name == 'microsoft edge':
            # Fixed installation locations only; never search PATH or accept a
            # user-supplied executable, URL, profile, or command-line arguments.
            candidates = [Path(root) / 'Microsoft/Edge/Application/msedge.exe'
                          for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA')
                          if (root := os.environ.get(key)) and Path(root).is_absolute()]
            executable = next((path for path in candidates if path.is_file()), None)
            if executable is None:
                return 'Could not open Microsoft Edge: installation not found in the standard Windows locations.'
        else:
            executable = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / apps[name]
        subprocess.Popen([str(executable)], shell=False)
    except OSError as exc:
        return f"Could not open {name}: {exc}"
    return f"Launch requested for {name}."

