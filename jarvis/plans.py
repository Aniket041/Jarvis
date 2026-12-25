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


@dataclass
class ActionStep:
    """One structured step in a Phase 11D.5 ActionPlan."""

    id: int
    intent: str
    target: str
    parameters: dict = None
    depends_on: tuple = ()
    verification: str = 'none'
    status: str = 'pending'  # pending | completed | failed | skipped | cancelled
    result: str = ''
    error: str = ''
    timeout_seconds: float = 15.0
    max_retries: int = 1

    def __post_init__(self):
        if self.parameters is None:
            self.parameters = {}
        self.depends_on = tuple(self.depends_on)

    def to_dict(self):
        return {
            'id': self.id,
            'intent': self.intent,
            'target': self.target,
            'parameters': dict(self.parameters),
            'depends_on': list(self.depends_on),
            'verification': self.verification,
        }


class ActionPlan:
    """Structured JSON action plan with dependency, pause/resume, timeout, and verification support."""

    def __init__(self, goal: str, steps: list[ActionStep], approval_required: bool = True) -> None:
        from .nlu.schema import validate_plan_payload
        raw_payload = {
            'goal': goal,
            'steps': [s.to_dict() for s in steps],
            'approval_required': approval_required,
        }
        validated = validate_plan_payload(raw_payload)
        self.goal = validated['goal']
        self.steps = [
            ActionStep(
                id=s['id'],
                intent=s['intent'],
                target=s['target'],
                parameters=s['parameters'],
                depends_on=tuple(s['depends_on']),
                verification=s['verification'],
            )
            for s in validated['steps']
        ]
        self.approval_required = validated['approval_required']
        self.created = time.monotonic()
        self.paused = False
        self.cancelled = False
        self.index = 0

    @classmethod
    def from_dict(cls, payload: dict) -> 'ActionPlan':
        from .nlu.schema import validate_plan_payload
        validated = validate_plan_payload(payload)
        steps = [
            ActionStep(
                id=s['id'],
                intent=s['intent'],
                target=s['target'],
                parameters=s['parameters'],
                depends_on=tuple(s['depends_on']),
                verification=s['verification'],
            )
            for s in validated['steps']
        ]
        return cls(validated['goal'], steps, approval_required=validated['approval_required'])

    @classmethod
    def from_intent_result(cls, intent_result, goal: str | None = None) -> 'ActionPlan':
        if intent_result.steps:
            steps = [
                ActionStep(
                    id=s['id'],
                    intent=s['intent'],
                    target=s['target'],
                    parameters=s.get('parameters', {}),
                    depends_on=tuple(s.get('depends_on', ())),
                    verification=s.get('verification', 'none'),
                )
                for s in intent_result.steps
            ]
            return cls(goal or intent_result.original_text, steps, approval_required=True)
        step = ActionStep(
            id=1,
            intent=intent_result.intent,
            target=str(
                intent_result.entities.get('application')
                or intent_result.entities.get('website')
                or intent_result.entities.get('url')
                or intent_result.entities.get('file')
                or intent_result.entities.get('folder')
                or intent_result.entities.get('query')
                or ''
            ),
            parameters=dict(intent_result.entities),
            depends_on=(),
            verification='matching_window' if intent_result.intent == 'application.launch' else 'none',
        )
        return cls(goal or intent_result.original_text, [step], approval_required=True)

    def to_dict(self) -> dict:
        return {
            'goal': self.goal,
            'steps': [s.to_dict() for s in self.steps],
            'approval_required': self.approval_required,
        }

    def preview(self) -> str:
        items = '; '.join(f'{s.id}. {s.intent} ({s.target})' for s in self.steps)
        return f'Plan [{self.goal}]: {items}. Approval required: {self.approval_required}. Nothing has run yet.'

    def pause(self) -> None:
        self.paused = True

    def resume(self) -> None:
        self.paused = False

    def cancel(self) -> None:
        self.cancelled = True
        for step in self.steps[self.index:]:
            if step.status == 'pending':
                step.status = 'cancelled'

    def _dependencies_met(self, step: ActionStep) -> bool:
        by_id = {s.id: s for s in self.steps}
        return all(by_id[dep].status == 'completed' for dep in step.depends_on)

    def execute_all(self, executor, *, cancelled=lambda: False) -> dict:
        """Execute steps sequentially, halting dependent steps on prerequisite failure."""
        completed = 0
        failed = 0
        skipped = 0
        for step in self.steps:
            if self.cancelled or cancelled():
                self.cancel()
                break
            if self.paused:
                break
            if not self._dependencies_met(step):
                step.status = 'skipped'
                step.error = 'Prerequisite step did not complete.'
                skipped += 1
                continue
            attempts = 1 + (step.max_retries if step.intent == 'application.discover' else 0)
            ok = False
            last_err = ''
            last_res = ''
            for _ in range(attempts):
                try:
                    ok, last_res = executor(step)
                    if ok:
                        break
                    last_err = last_res
                except Exception as exc:
                    ok = False
                    last_err = str(exc)
            if ok:
                step.status = 'completed'
                step.result = last_res
                completed += 1
            else:
                step.status = 'failed'
                step.error = last_err or 'Step failed.'
                failed += 1
            self.index += 1
        return {
            'goal': self.goal,
            'completed': completed,
            'failed': failed,
            'skipped': skipped,
            'paused': self.paused,
            'cancelled': self.cancelled,
            'steps': [
                {'id': s.id, 'intent': s.intent, 'target': s.target, 'status': s.status, 'result': s.result, 'error': s.error}
                for s in self.steps
            ],
        }

