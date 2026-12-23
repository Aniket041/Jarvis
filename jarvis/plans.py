"""Small explicit sequences, validated before any action and advanced one step at a time."""
from dataclasses import dataclass
import re
import time

from .tools import ToolRequest, proposal_blocked
from .app_catalog import foreground_identity, resolve
from .multilingual import app_command


SEPARATOR = re.compile(
    r',?\s+(?:and\s+then|then|aur\s+phir|और\s+फिर|आणि\s+मग|ani\s+mag)\s+', re.I
)


def is_sequence(text):
    return bool(re.search(r'\S\s+then\b', text, re.I) or SEPARATOR.search(text.strip() + ' '))


@dataclass
class Plan:
    steps: tuple
    created: float
    index: int = 0

    def preview(self):
        return 'Plan: ' + '; '.join(f'{i+1}. {s.describe()}' for i, s in enumerate(self.steps)) + '. Nothing has run yet. ' + self.prompt()

    def prompt(self):
        return f'Say confirm action to run step {self.index+1}: {self.steps[self.index].describe()}, or cancel to discard remaining steps.'


def parse_plan(text):
    if proposal_blocked(text):
        raise ValueError('Give a separate positive request for each step.')
    parts = SEPARATOR.split(text)
    if not 2 <= len(parts) <= 3:
        raise ValueError('Use two or three steps separated by then.')
    steps = []
    for part in parts:
        part = part.strip(' .!?')
        localized = app_command(part)
        if localized:
            verb, app, _ = localized
            steps.append(ToolRequest.validate(verb + '_app', {'name': app}))
            continue
        part = re.sub(r'^(?:please |(?:can|could|would) you )', '', part, flags=re.I)
        match = re.fullmatch(r'(open|close|find file|calculate)\s+(.+)', part, re.I)
        if not match:
            raise ValueError('Each step needs open APP, close APP, find file NAME, or calculate EXPRESSION.')
        verb, value = match[1].lower(), match[2]
        if value.lower() in {'it', 'that', 'this', 'the app', 'that app'}:
            raise ValueError('Name each app explicitly in a plan.')
        name, key = {'open': ('open_app', 'name'), 'close': ('close_app', 'name'),
                     'find file': ('find_file', 'query'), 'calculate': ('calculate', 'expression')}[verb]
        if name == 'find_file' and value.lower() == 'read me':
            value = 'README'
        steps.append(ToolRequest.validate(name, {key: value}))
    return Plan(tuple(steps), time.monotonic())


def verify_launch(name, cancelled, *, timeout=3.0):
    """Require two consecutive matching observations. Never retry the launch."""
    try:
        app = resolve(name)
        deadline = time.monotonic() + timeout
        previous = None
        while not cancelled() and time.monotonic() < deadline:
            current = foreground_identity(app)
            if current and current == previous:
                return not cancelled() and time.monotonic() < deadline
            previous = current
            time.sleep(.1)
    except Exception:
        # A vanished window or inaccessible process is not evidence of success.
        return False
    return False


def step_succeeded(step, answer, *, verified=False):
    if step.name == 'calculate':
        return ' = ' in answer
    if step.name == 'open_app':
        return verified and answer.startswith('Launch requested for ')
    if step.name == 'close_app':
        return answer.startswith('Close requested for ') and not answer.startswith('Close requested for 0 ')
    return answer.startswith(('Files in ', 'No matching filenames found in ')) and 'Search incomplete:' not in answer
