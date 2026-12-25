"""Explicit capabilities and validated local tool requests; no shell/code tool."""
from dataclasses import dataclass
import re

APPS = {'notepad': 'notepad.exe', 'calculator': 'calc.exe', 'microsoft edge': 'msedge.exe'}
APP_ALIASES = {'edge': 'microsoft edge', 'browser': 'microsoft edge', 'the browser': 'microsoft edge'}


def normalize_app(name):
    name = ' '.join(name.casefold().split())
    return APP_ALIASES.get(name, name)
TOOL_SPECS = [
    {'type': 'function', 'function': {'name': 'open_app',
     'description': 'Request opening one supported app. Only for a current user request, never a hypothetical or quoted example.',
     'parameters': {'type': 'object', 'properties': {'name': {'type': 'string', 'description': 'Installed app display name; never a path, script or command line.'}}, 'required': ['name'], 'additionalProperties': False}}},
    {'type': 'function', 'function': {'name': 'find_file',
     'description': 'Search filenames within the approved Jarvis project folder, without reading or opening files.',
     'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query'], 'additionalProperties': False}}},
]
TOOL_SPECS.append({'type': 'function', 'function': {
    'name': 'close_app', 'description': 'Request normal closure of visible windows of one named installed app; never force-kill. Only for an explicit current user request.',
    'parameters': {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name'], 'additionalProperties': False}}})
TOOL_SPECS.append({'type': 'function', 'function': {
    'name': 'calculate', 'description': 'Compute arithmetic using decimal numbers, + - * / and parentheses. No powers or functions. Use for arithmetic rather than estimating. Read-only; no confirmation needed.',
    'parameters': {'type': 'object', 'properties': {'expression': {'type': 'string', 'maxLength': 200}}, 'required': ['expression'], 'additionalProperties': False}}})


def capability_prompt():
    names = ', '.join(APPS)
    return (f'JARVIS can open {names} and other installed apps discovered from Windows. '
            'It can request normal closure of named installed app windows, and search filenames in the approved project folder. '
            'For arithmetic use the calculate tool, not mental estimation. It supports + - * /, decimals, parentheses and simple percent-of expressions, with bounded 28-digit precision. '
            'App names are resolved locally; unknown or ambiguous targets are not executed. Never invent an installed app list. '
            'Use tool calls for current requests requiring these tools. Proposed model tool calls require user confirmation; never claim they ran before a result. '
            'Do not call tools for negated, quoted, hypothetical requests or capability questions. Ask for clarification when ambiguous. '
            'Browser means Microsoft Edge. Users can explicitly say Open Chrome and search TOPIC to preview an online Google search. Confirmation is required. You cannot read results or control the page. '
            'No web search or general file editing tool is available to this conversation. A separate text/desktop /code workflow can propose edits to one existing project Python file, show a diff, apply only after explicit approval, and roll back if the source is unchanged. Proposals check syntax; /code test can optionally run one selected existing test in an isolated Linux container with only standard-library dependencies. This does not verify Windows behavior or the full project. Voice and model tool calls cannot edit source or approve changes. Hands-free mode separately supports Close Jarvis to minimize, Quit completely to stop the listener, and Shut down my PC followed by Confirm shutdown, with a cancellable60-second countdown. These are explicit user controls, not model tools. '
            'Voice uses local openWakeWord Hey Jarvis detection, Whisper recognition with a Windows offline fallback, and Windows SAPI speech. '
            'Conversation follows a wake phrase with 20-second follow-up windows. Do not invent other capabilities.')


def proposal_blocked(text):
    """Conservative English guard, not a general intent classifier.

    For mixed requests, ask for a separate positive command. Quoted filenames
    alone are not blocked; explanation/quotation framing is.
    """
    text = text.casefold().replace('\u2019', "'")
    return bool(re.search(
        r"\b(?:do not|don't|never|without|instead of|what if|what would|"
        r"if i|if you|hypothetically|explain|example|quoted|he said|she said)\b", text))


def capability_answer(text, model):
    """Answer common self-description questions from implementation facts."""
    key = ' '.join(text.casefold().split()).rstrip('.!?')
    if re.search(r'\b(?:edit|modify|rewrite|update|change)\b.{0,60}\byour (?:own )?(?:python )?source (?:code|files)\b', key):
        return ('JARVIS has Python source files. In text or desktop mode, /code can propose a single-file change, '
                'show its diff, and apply it only after your explicit approval, with guarded rollback. '
                'Proposals check syntax; /code test runs a selected test in an isolated Linux container. Windows and full-project verification remain separate. '
                'I cannot change my source autonomously or approve edits through voice. Type /code for instructions.')
    if key in {'what can you do', 'what can you actually do on my computer',
               'what are your capabilities', 'what can you do on my computer'}:
        return (f'I can open {", ".join(APPS)} and other discovered installed apps, request normal app-window closure, search filenames within the Jarvis project folder, '
                'and chat using a local model. Say Open Chrome and search TOPIC for a confirmed online search. I cannot read the results. I can save preferences through the explicit memory commands. '
                'Model-proposed actions need confirm action; cancel discards them. '
                'Opening Calculator does not let me enter calculations into it. '
                'I can calculate supported arithmetic directly with my separate calculation tool. '
                'Source changes use a separate text/desktop /code review and approval workflow with optional isolated Linux tests, not autonomous self-updates or voice approval. In hands-free mode, Close Jarvis minimizes to wake standby; Quit completely stops the listener; Shut down my PC requires Confirm shutdown and offers a60-second cancel window.')
    if key in {'which technologies handle your wake word, speech recognition and spoken replies',
               'what technology do you use', 'what technologies do you use',
               'what is your tech stack'}:
        return (f'My chat model is {model}, served locally by Ollama. '
                'openWakeWord detects Hey Jarvis. Local Whisper transcribes speech; '
                'Windows offline English recognition is the fallback when Application Control blocks Whisper. '
                'Windows SAPI produces spoken replies. Python and Tkinter run the app. '
                'These describe the configured components, not a live check of which recognition backend is active.')
    return None


@dataclass(frozen=True)
class ToolRequest:
    name: str
    value: str

    @classmethod
    def validate(cls, name, arguments):
        key = {'open_app': 'name', 'close_app': 'name', 'find_file': 'query', 'calculate': 'expression'}.get(name)
        if key is None or not isinstance(arguments, dict) or set(arguments) != {key}:
            raise ValueError('Unsupported tool or unexpected arguments.')
        value = arguments[key]
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Tool argument must be nonempty text.')
        value = value.strip()
        if name == 'calculate':
            from .calculator import calculate
            calculate(value)
        elif name in {'open_app', 'close_app'}:
            value = normalize_app(value)
            if value not in APPS or name == 'close_app':
                from .app_catalog import resolve
                value = resolve(value).name
        elif len(value) > 200 or any(c in value for c in '/\\:*?"<>|\r\n'):
            raise ValueError('Use a filename fragment, not a path or wildcard.')
        return cls(name, value)

    def describe(self):
        if self.name == 'calculate':
            return f'calculate {self.value}'
        if self.name in {'open_app', 'close_app'}:
            return f'{"open" if self.name == "open_app" else "request normal closure of"} {self.value}'
        return f'search filenames for {self.value!r} in the project folder'

    def execute(self):
        # Revalidate at execution too. Model text never becomes a command line.
        key = 'expression' if self.name == 'calculate' else 'name' if self.name in {'open_app', 'close_app'} else 'query'
        request = self.validate(self.name, {key: self.value})
        if request.name == 'calculate':
            from .calculator import calculate
            return calculate(request.value).reply()
        from .actions import open_app
        from .search import search_files
        if request.name == 'close_app':
            from .app_catalog import close_app
            return close_app(request.value)
        return open_app(request.value) if request.name == 'open_app' else search_files(request.value)
