"""Short-lived references from actual local results, never model prose."""
from dataclasses import dataclass
import re
import time

from .calculator import calculate


@dataclass(frozen=True)
class TaskReference:
    kind: str
    value: str
    created: float


def reference_from_result(answer):
    if answer.startswith('Launch requested for ') and answer.endswith('.'):
        return TaskReference('app', answer[len('Launch requested for '):-1], time.monotonic())
    expression, separator, _ = answer.partition(' = ')
    if separator:
        try:
            if calculate(expression).reply() == answer:
                return TaskReference('calculation', expression, time.monotonic())
        except ValueError:
            pass
    return None


def followup_request(text, reference):
    """Return (resolved command, clarification); (None, None) means ordinary input."""
    text = ' '.join(text.casefold().split()).rstrip('.!?')
    text = re.sub(r'^(?:one more thing|another thing)[.,] +', '', text)
    text = re.sub(r'^(?:hey jarvis[, ]+|jarvis[, ]+)', '', text)
    text = re.sub(r'^(?:now[, ]+|then[, ]+)', '', text)
    text = re.sub(r'^(?:please )?(?:(?:(?:can|could|would) )?you (?:please )?)?', '', text)
    text = re.sub(r'(?:,? please)?(?: for me)?(?:,? please)?$', '', text)
    app = re.fullmatch(r'(open|launch|start|close|quit) (it|that|this|that app|the app|an app|something)', text)
    ref_word = r'(?:that result|the result|it|that)'
    math = re.fullmatch(r'(multiply|divide) ' + ref_word + r' by (.+)', text)
    add = re.fullmatch(r'(add) (.+) to ' + ref_word, text) or re.fullmatch(r'(subtract) (.+) from ' + ref_word, text)
    if not (app or math or add):
        return None, None
    expected = 'app' if app else 'calculation'
    if reference is None or reference.kind != expected or time.monotonic() - reference.created > 120:
        return None, ('Which app do you mean? Please say its name.' if app
                      else 'Which result do you mean? Please give a calculation first.')
    if app and app[2] in {'an app', 'something'}:
        return None, 'Which app do you mean? Please say its name.'
    if app:
        verb = 'close' if app[1] in {'close', 'quit'} else 'open'
        return f'{verb} {reference.value}', None
    if math:
        operator = '*' if math[1] == 'multiply' else '/'
        operand = math[2]
    else:
        operator = '+' if add[1] == 'add' else '-'
        operand = add[2]
    return f'calculate ({reference.value}) {operator} ({operand})', None


class TaskContext:
    """Phase 11D.6: Short-lived structured context from verified local execution only."""

    def __init__(self, ttl_seconds: float = 120.0) -> None:
        self.ttl_seconds = ttl_seconds
        self.last_verified_app: str | None = None
        self.last_verified_browser: str | None = None
        self.last_verified_website: str | None = None
        self.last_selected_file: str | None = None
        self.last_selected_folder: str | None = None
        self.last_search_query: str | None = None
        self.active_task: str | None = None
        self.previous_successful_action: str | None = None
        self.pending_confirmation: dict[str, dict] = {}  # isolated by source: 'typed' | 'voice'
        self._timestamps: dict[str, float] = {}

    def clear(self, source: str | None = None) -> None:
        """Clear context on cancellation or reset. Preserves typed/voice isolation if source is given."""
        if source is not None:
            self.pending_confirmation.pop(source, None)
            return
        self.last_verified_app = None
        self.last_verified_browser = None
        self.last_verified_website = None
        self.last_selected_file = None
        self.last_selected_folder = None
        self.last_search_query = None
        self.active_task = None
        self.previous_successful_action = None
        self.pending_confirmation.clear()
        self._timestamps.clear()

    def expire_stale(self, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        expired = [k for k, ts in self._timestamps.items() if current - ts > self.ttl_seconds]
        for key in expired:
            self._timestamps.pop(key, None)
            if hasattr(self, key):
                setattr(self, key, None)
        for src in list(self.pending_confirmation.keys()):
            if current - self.pending_confirmation[src].get('created', 0.0) > self.ttl_seconds:
                self.pending_confirmation.pop(src, None)

    def set_pending_confirmation(self, source: str, action: object, description: str) -> None:
        self.pending_confirmation[source] = {
            'action': action,
            'description': description,
            'created': time.monotonic(),
        }

    def pop_pending_confirmation(self, source: str) -> dict | None:
        self.expire_stale()
        return self.pending_confirmation.pop(source, None)

    def update_from_verified_result(
        self,
        intent: str,
        target: str,
        *,
        verified: bool = True,
        query: str | None = None,
        website: str | None = None,
    ) -> None:
        """Record only verified local execution results; never model claims."""
        if not verified or not target:
            return
        now = time.monotonic()
        if intent == 'application.launch':
            self.last_verified_app = target
            self._timestamps['last_verified_app'] = now
            if target.casefold() in {'google chrome', 'google_chrome', 'microsoft edge', 'microsoft_edge'}:
                self.last_verified_browser = target
                self._timestamps['last_verified_browser'] = now
        elif intent == 'application.close':
            if self.last_verified_app and self.last_verified_app.casefold() == target.casefold():
                self.last_verified_app = None
                self._timestamps.pop('last_verified_app', None)
        elif intent == 'browser.navigate':
            self.last_verified_website = website or target
            self._timestamps['last_verified_website'] = now
        elif intent == 'browser.search':
            self.last_verified_website = website or target
            self._timestamps['last_verified_website'] = now
            if query:
                self.last_search_query = query
                self._timestamps['last_search_query'] = now
        elif intent == 'file.open':
            self.last_selected_file = target
            self._timestamps['last_selected_file'] = now
        elif intent == 'folder.open':
            self.last_selected_folder = target
            self._timestamps['last_selected_folder'] = now
        self.previous_successful_action = f'{intent}:{target}'
        self._timestamps['previous_successful_action'] = now

    def resolve_target(self, intent: str, reference: str) -> str | None:
        self.expire_stale()
        ref = reference.casefold().strip()
        if intent in {'application.launch', 'application.close', 'application.switch'}:
            if ref in {'it', 'that', 'this', 'that one', 'this one', 'the app', 'that app',
                       'previous application', 'the previous application', 'last app', 'the last app',
                       'previous app', 'the previous app'}:
                return self.last_verified_app
        if intent in {'browser.search', 'browser.navigate'}:
            return self.last_verified_website or self.last_verified_browser
        if intent == 'file.open':
            return self.last_selected_file
        if intent == 'folder.open':
            return self.last_selected_folder
        return None

