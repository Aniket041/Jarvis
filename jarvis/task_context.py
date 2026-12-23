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
