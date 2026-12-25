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
    from .browser_search import COMMAND
    if is_sequence(text) or COMMAND.match(text.strip()):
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


def execute_nlu_step(step, *, task_context=None, cancelled=lambda: False):
    """Execute one validated ActionStep using existing deterministic JARVIS executors."""
    from .app_catalog import resolve as resolve_app, close_app as close_app_fn
    from .plans import verify_launch
    from .search import search_files
    from .nlu.entities import get_default_registry

    intent = step.intent
    target = step.target
    params = step.parameters or {}

    if intent == 'application.discover':
        app_name = params.get('application') or target.replace('_', ' ')
        try:
            app = resolve_app(app_name)
            return True, f'Discovered {app.name} at {app.target}.'
        except ValueError as exc:
            return False, str(exc)

    if intent == 'application.launch':
        app_name = params.get('application') or target.replace('_', ' ')
        res = open_app(app_name)
        if not res.startswith('Launch requested for '):
            return False, res
        verified = verify_launch(app_name, cancelled, timeout=2.0)
        if task_context is not None:
            task_context.update_from_verified_result('application.launch', app_name, verified=verified)
        if not verified:
            return False, res + ' Window could not be verified in foreground.'
        return True, res + ' Window verified.'

    if intent == 'application.close':
        app_name = params.get('application') or target.replace('_', ' ')
        res = close_app_fn(app_name)
        ok = res.startswith('Close requested for ') and not res.startswith('Close requested for 0 ')
        if ok and task_context is not None:
            task_context.update_from_verified_result('application.close', app_name, verified=True)
        return ok, res

    if intent in {'browser.navigate', 'browser.search'}:
        from .browser_search import chrome_path
        from urllib.parse import urlencode
        registry = get_default_registry()
        site_id = params.get('website') or target
        query = params.get('query', '')
        url = params.get('url') or registry.website_url(site_id, query=query or None)
        if not url:
            return False, f'Could not resolve destination URL for {target!r}.'
        try:
            exe = chrome_path()
            subprocess.Popen([str(exe), url], shell=False)
            if task_context is not None:
                task_context.update_from_verified_result(intent, site_id, verified=True, query=query or None, website=site_id)
            return True, f'Navigation requested to {url}. Results not read.'
        except (ValueError, OSError) as exc:
            return False, f'Could not open browser destination: {exc}'

    if intent == 'file.open':
        query = params.get('query') or params.get('file') or target
        res = search_files(query)
        ok = res.startswith('Files in ')
        if ok and task_context is not None:
            task_context.update_from_verified_result('file.open', query, verified=True)
        return ok, res

    if intent == 'folder.open':
        folder_map = {
            'downloads': Path.home() / 'Downloads',
            'documents': Path.home() / 'Documents',
            'desktop': Path.home() / 'Desktop',
            'project': Path(r'C:\Git Projects\Jarvis'),
        }
        folder_path = folder_map.get(target.casefold())
        if folder_path is None or not folder_path.is_dir():
            return False, f'Folder {target!r} is not an approved or available folder.'
        if task_context is not None:
            task_context.update_from_verified_result('folder.open', str(folder_path), verified=True)
        return True, f'Verified folder path: {folder_path}.'

    return False, f'Intent {intent} is not executable in this mode.'


