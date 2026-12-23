"""One explicit, target-bound control proposal. This module has no live input backend."""
from dataclasses import dataclass, field
import re
import time

from .freefall.commands import element_names, element_role, quote
from .freefall.decide_local import risky
from .screen_simulation import evaluate_dry_run_commands


class PlanError(ValueError):
    pass


NAVIGATION_KEYS = frozenset(('ctrl+f', 'tab', 'shift+tab', 'ctrl+home', 'ctrl+end'))
DISMISSALS = frozenset(('cancel', 'no', 'back', 'dismiss'))


def display_geometry(frame):
    return (frame.width, frame.height, getattr(frame, 'origin', None), getattr(frame, 'dpi', None))


def last_input_tick():
    """Only the input timestamp for this Windows session, never the keys or pointer position."""
    import win32api
    return win32api.GetLastInputInfo()


@dataclass(frozen=True)
class Control:
    number: int
    title: str
    center: tuple[int, int]
    size: tuple[int, int]
    identity: tuple
    native_token: bytes | None = field(default=None, repr=False)


def resolve_control(role, label, observation, *, row=None):
    table = observation.elements
    frame = observation.frame
    if not label.strip() or not label.isprintable():
        raise PlanError('Use one exact control label.')
    if table is None or table.truncated or not table.fits(frame.width, frame.height):
        raise PlanError('A complete control list matching this window is required.')
    layers = {item['layer'] for item in table.elements.values() if item.get('layer')}
    overlay = None
    if role in ('dialog', 'menuitem'):
        if table.native_tokens is None:
            raise PlanError('Menu and dialog previews require Windows control identities.')
        if table.overlays or layers or role == 'dialog':
            layer = 'dialog' if role == 'dialog' else 'menu'
            if (len(table.overlays) != 1 or table.overlays[0][0] != layer
                    or not table.overlays[0][1] or layers != {layer}):
                raise PlanError('Cannot verify a single active menu or dialog.')
            overlay = table.overlays[0]
        if role == 'dialog' and label.strip().casefold() not in DISMISSALS:
            raise PlanError('Only dismissal buttons are eligible in a dialog.')
    elif table.overlays or layers:
        raise PlanError('Close the open menu or dialog before previewing a control.')
    if role == 'window':
        identity = tuple((n, tuple(sorted(el.items())), (table.native_tokens or {}).get(n))
                         for n, el in table.elements.items())
        return Control(0, 'window center', (frame.width//2, frame.height//2),
                       (frame.width, frame.height), identity)
    expected = 'button' if role == 'dialog' else role
    matches = [(n, el) for n, el in table.elements.items()
               if (row is None or row == n) and element_role(el) == expected
               and el.get('layer') == (overlay[0] if overlay else None)
               and el.get('title', '').casefold() == label.strip().casefold()]
    if len(matches) != 1:
        raise PlanError('No unique matching control. Check the label or choose a different window.')
    number, el = matches[0]
    token = None
    if table.native_tokens is not None:
        token = table.native_tokens.get(number)
        if not token or list(table.native_tokens.values()).count(token) != 1:
            raise PlanError('Cannot verify a unique Windows control identity.')
    if el.get('password') or el.get('is_password') or (role == 'field' and el.get('readonly')):
        raise PlanError('Protected or read-only field.')
    if role in ('menuitem', 'dialog') and any(risky(name) for name in element_names(el)):
        raise PlanError('Sensitive menu or dialog item. No simulation available.')
    if el.get('enabled', True) is not True:
        raise PlanError('That control is disabled.')
    x, y, w, h = (el[k] for k in ('x', 'y', 'w', 'h'))
    if not (0 <= x < x+w <= frame.width and 0 <= y < y+h <= frame.height):
        raise PlanError('The full control must be visible.')
    if role in ('button', 'field', 'menuitem', 'dialog'):
        for other, item in table.elements.items():
            if (other == number or item.get('layer') != el.get('layer')
                    or element_role(item) not in ('button', 'field', 'menuitem')):
                continue
            if (item['x'] <= x+w//2 < item['x']+item['w']
                    and item['y'] <= y+h//2 < item['y']+item['h']):
                raise PlanError('Another control covers the button.')
    return Control(number, el['title'], (x+w//2, y+h//2), (frame.width, frame.height),
                  (tuple(sorted(el.items())), overlay), token)


def number_command(text):
    """Exact HUD commands only. No voice command can confirm a preview."""
    value = ' '.join(text.casefold().split()).rstrip('.!?।')
    if value in ('show numbers', 'numbers dikhao', 'नंबर दिखाओ', 'नंबर दाखवा', 'क्रमांक दाखवा'):
        return 'show'
    if value in ('hide numbers', 'numbers chhupao', 'नंबर छिपाओ', 'नंबर लपवा', 'क्रमांक लपवा'):
        return 'hide'
    native = re.fullmatch(r'(?:नंबर|क्रमांक|number) ([^ ]+) (?:दिखाओ|दाखवा|dikhao)', value)
    if native:
        number = native[1]
        if re.fullmatch('[0-9०-९]{1,2}', number):
            return int(number)
        for words in ('एक दो तीन चार पांच छह सात आठ नौ दस', 'एक दोन तीन चार पाच सहा सात आठ नऊ दहा',
                      'ek do teen chaar paanch chhe saat aath nau das'):
            if number in words.split():
                return words.split().index(number) + 1
        return None
    match = re.fullmatch(r'(?:preview|click)(?: number)? ([0-9]{1,3}|[a-z]+(?: [a-z]+)?)', value)
    if not match:
        return None
    word = match[1]
    if word.isdigit():
        return int(word)
    units = 'one two three four five six seven eight nine'.split()
    words = units + 'ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split()
    for tens in ('twenty', 'thirty', 'forty'):
        words.extend([tens, *(tens + ' ' + unit for unit in units)])
    return words.index(word) + 1 if word in words else None


class NumberedButtons:
    """One short-lived selection bound to a particular observation."""
    badge_width, badge_height = 26, 24

    def __init__(self, target, observation, *, scale=1):
        if target is None:
            raise PlanError('Start capture first.')
        self.target = target
        self.geometry = display_geometry(observation.frame)
        self.deadline = time.monotonic() + 20
        self.used = False
        self._snapshot = self._buttons(observation)
        if not self._snapshot:
            raise PlanError('No eligible visible buttons in this window.')
        # Exclude both sides of each collision before assigning voice numbers.
        centers = [(x // scale, y // scale) for x, y in (b.center for b in self._snapshot)]
        crowded = set()
        for i, (x, y) in enumerate(centers):
            for j, (a, b) in enumerate(centers[:i]):
                if abs(x-a) < self.badge_width and abs(y-b) < self.badge_height:
                    crowded.update((i, j))
        self.buttons = tuple(b for i, b in enumerate(self._snapshot) if i not in crowded)
        self.omitted = len(crowded)
        if not self.buttons:
            raise PlanError('Buttons are too close together in this preview. Use a label instead.')

    @staticmethod
    def _buttons(observation):
        resolve_control('window', 'window', observation)
        table = observation.elements
        if table.native_tokens is None and table.table != 'fixture':
            raise PlanError('Windows control identities are unavailable.')
        buttons = []
        for row, item in table.elements.items():
            if element_role(item) != 'button' or item.get('password') or item.get('is_password'):
                continue
            try:
                button = resolve_control('button', item.get('title', ''), observation, row=row)
            except PlanError:
                continue
            buttons.append(button)
            if len(buttons) == 48:
                break
        return tuple(buttons)

    def validate(self, target, observation):
        if self.used or time.monotonic() >= self.deadline:
            raise PlanError('Numbers expired. Show numbers again.')
        if (target != self.target or display_geometry(observation.frame) != self.geometry
                or self._buttons(observation) != self._snapshot):
            self.used = True
            raise PlanError('Window or buttons changed. Show numbers again.')

    def select(self, number, target, observation, stop, *, input_clock=None):
        try:
            self.validate(target, observation)
        finally:
            self.used = True
        if type(number) is not int or not 1 <= number <= len(self.buttons):
            raise PlanError('No such number. Show numbers again.')
        button = self.buttons[number - 1]
        return ControlPreview(target, observation, 'Click ' + button.title, stop,
                              input_clock=input_clock, row=button.number)


class ControlPreview:
    """Keep confirmation tied to one observation and consume it on the first fresh frame."""
    def __init__(self, target, observation, request, stop, *, input_clock=None, row=None):
        if target is None or stop.stopped:
            raise PlanError('Start capture first.')
        self.target = target
        self.geometry = display_geometry(observation.frame)
        if not request.isprintable():
            raise PlanError('Use one printable line.')
        click = re.fullmatch(r'click +(.+)', request, re.I)
        typing = re.fullmatch(r'type +"([^"]{1,200})" +into +(.+)', request, re.I)
        scroll = re.fullmatch(r'scroll +(up|down)', request, re.I)
        shortcut = re.fullmatch(r'shortcut +([^ ]+)', request, re.I)
        layer = re.fullmatch(r'(menu|dialog) +(.+)', request, re.I)
        if click:
            self.role, label = 'button', click[1]
        elif typing:
            self.role, label = 'field', typing[2]
        elif scroll:
            self.role, label = 'window', 'window center'
        elif shortcut:
            if shortcut[1].lower() not in NAVIGATION_KEYS:
                raise PlanError('Use Ctrl+F, Tab, Shift+Tab, Ctrl+Home or Ctrl+End.')
            self.role, label = 'window', 'window center'
        elif layer:
            self.role = 'menuitem' if layer[1].lower() == 'menu' else 'dialog'
            label = layer[2]
        else:
            raise PlanError('Try Click Save, Type "Hello" into Notes, Scroll up or Scroll down.')
        self.row = row
        self.control = resolve_control(self.role, label, observation, row=row)
        x, y = self.control.center
        if click or layer:
            self.command = f'click {x} {y}'
        elif shortcut:
            self.command = 'press ' + shortcut[1].lower()
        elif typing:
            self.command = 'type ' + quote(typing[1])
        else:
            delta = 120 if scroll[1].lower() == 'down' else -120
            self.command = f'scroll {x} {y} 0 {delta}'
        self.request = request
        self.stop = stop
        self.deadline = time.monotonic() + 30
        self.confirmed_at = None
        self.input_clock = input_clock
        self.confirmed_tick = None
        self.closed = False

    def cancel(self):
        self.closed = True

    def _input_tick(self):
        try:
            return self.input_clock()
        except Exception as exc:
            self.cancel()
            raise PlanError('Input monitoring unavailable. Preview cancelled.') from exc

    def check_pending(self):
        if self.closed or self.stop.stopped or time.monotonic() >= self.deadline:
            self.cancel()
            raise PlanError('Preview cancelled or expired. Start a new preview.')
        if (self.confirmed_at is not None and self.input_clock is not None
                and self._input_tick() != self.confirmed_tick):
            self.cancel()
            raise PlanError('New input detected. Preview cancelled.')

    def confirm(self):
        self.check_pending()
        if self.confirmed_at is not None:
            raise PlanError('Already confirmed.')
        if self.input_clock is not None:
            self.confirmed_tick = self._input_tick()
        self.confirmed_at = time.time()

    def advance(self, target, observation, validate, *, route='Dry-run'):
        self.check_pending()
        if self.confirmed_at is None or observation.frame.captured_at <= self.confirmed_at:
            return None
        self.closed = True
        if target != self.target or validate(target):
            raise PlanError('The selected window changed or is no longer visible.')
        if display_geometry(observation.frame) != self.geometry:
            raise PlanError('The window moved, resized or changed display scale. Start a new preview.')
        control = resolve_control(self.role, self.control.title, observation, row=self.row)
        if control != self.control:
            raise PlanError('The target moved or changed. Start a new preview.')
        if self.stop.stopped or (self.input_clock is not None and self._input_tick() != self.confirmed_tick):
            raise PlanError('Stopped or new input detected. Preview cancelled.')
        result = evaluate_dry_run_commands(self.command, frame_width=control.size[0],
                                           frame_height=control.size[1], context=control.title,
                                           route=route)
        if result.rejected and route == 'Background preview':
            raise PlanError('Background simulation unavailable. No other mode was attempted.')
        if (self.stop.stopped or result.rejected or len(result.steps) != 1
                or result.steps[0].verdict == 'deny' or not result.posted_events):
            raise PlanError('The simulator refused the step.')
        return result


class ButtonPreview(ControlPreview):
    # Keep the isolated Windows fixture's label-only interface.
    def __init__(self, target, observation, label, stop):
        super().__init__(target, observation, 'Click ' + label, stop)
