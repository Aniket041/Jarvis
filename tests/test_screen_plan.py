from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.freefall.elements import ElementTable
from jarvis.freefall.killswitch import KillSwitch
from jarvis.screen_demo import CaptureFrame, CaptureObservation, CaptureTarget
from jarvis.screen_plan import ButtonPreview, ControlPreview, NumberedButtons, PlanError, number_command
from jarvis.screen_guide import ScreenSessionController


class ButtonPreviewTests(TestCase):
    def test_background_and_drive_are_simulations_with_no_fallback(self):
        with patch('jarvis.freefall.background_win.WindowsBackgroundBackend') as backend:
            for route in ('Background preview', 'Drive preview'):
                self.plan = ControlPreview(self.target, self.obs, 'Shortcut Ctrl+F', self.stop)
                self.confirm()
                with patch('jarvis.screen_plan.time.time', return_value=3):
                    current = replace(self.obs, frame=replace(self.obs.frame, captured_at=3))
                    if route == 'Background preview':
                        with self.assertRaisesRegex(PlanError, 'No other mode'):
                            self.plan.advance(self.target, current, self.validate, route=route)
                    else:
                        result = self.plan.advance(self.target, current, self.validate, route=route)
                        self.assertEqual(result.route, route)
                        self.assertIn('NOTHING EXECUTED', result.summary())
            backend.assert_not_called()

    def test_navigation_shortcuts_use_fresh_full_window(self):
        for keys in ('Ctrl+F', 'Ctrl+Home', 'Ctrl+End', 'Tab', 'Shift+Tab'):
            self.plan = ControlPreview(self.target, self.obs, 'Shortcut ' + keys, self.stop)
            self.assertIsNone(self.advance())
            self.confirm()
            result = self.advance()
            self.assertTrue(result.posted_events)
            self.assertTrue(result.steps[0].raw.startswith('press '))
        for keys in ('Ctrl+S', 'Ctrl+V', 'Return', 'Ctrl+Alt+Delete', 'Tab\npress Return'):
            with self.assertRaises(PlanError):
                ControlPreview(self.target, self.obs, 'Shortcut ' + keys, self.stop)
        self.table.native_tokens = {1: b'one'}
        self.plan = ControlPreview(self.target, self.obs, 'Shortcut Tab', self.stop)
        self.confirm()
        self.table.native_tokens[1] = b'two'
        with self.assertRaises(PlanError):
            self.advance()

    def test_dialog_dismissal_only_and_identity_change(self):
        self.table.native_tokens = {1:b'a', 2:b'b', 3:b'c'}
        self.table.overlays = (('dialog', b'dialog-1'),)
        self.table.elements[2] = dict(self.control, layer='dialog', title='Cancel')
        self.table.elements[3] = dict(self.control, layer='dialog', title='OK', x=60)
        for request in ('Click Save', 'Click Cancel', 'Dialog OK', 'Menu Cancel', 'Shortcut Tab'):
            with self.assertRaises(PlanError):
                ControlPreview(self.target, self.obs, request, self.stop)
        self.plan = ControlPreview(self.target, self.obs, 'Dialog Cancel', self.stop)
        self.confirm()
        self.assertTrue(self.advance().posted_events)
        self.plan = ControlPreview(self.target, self.obs, 'Dialog Cancel', self.stop)
        self.confirm()
        self.table.overlays = (('dialog', b'dialog-2'),)
        with self.assertRaises(PlanError):
            self.advance()

    def test_menu_refuses_nested_or_unverifiable_layers(self):
        self.control.update(role='menuitem', title='View', layer='menu')
        self.table.native_tokens = {1:b'a'}
        for roots in ((), (('menu', None),), (('dialog', b'b'), ('menu', b'c'))):
            self.table.overlays = roots
            with self.assertRaises(PlanError):
                ControlPreview(self.target, self.obs, 'Menu View', self.stop)
        self.table.overlays = (('menu', b'b'),)
        self.plan = ControlPreview(self.target, self.obs, 'Menu View', self.stop)
        self.confirm()
        self.assertTrue(self.advance().posted_events)
        self.control.update(help='Delete account')
        with self.assertRaises(PlanError):
            ControlPreview(self.target, self.obs, 'Menu View', self.stop)

    def test_crowded_badges_are_excluded_but_still_checked(self):
        self.table.elements[2] = dict(self.control, x=30)
        self.table.elements[3] = dict(self.control, x=70, title='Submit')
        self.table.native_tokens = {1: b'a', 2: b'b', 3: b'c'}
        numbers = NumberedButtons(self.target, self.obs)
        self.assertEqual(numbers.omitted, 2)
        self.assertEqual(numbers.select(1, self.target, self.obs, self.stop).control.title, 'Submit')
        with self.assertRaisesRegex(PlanError, 'No such number'):
            NumberedButtons(self.target, self.obs).select(2, self.target, self.obs, self.stop)
        with self.assertRaisesRegex(PlanError, 'too close'):
            NumberedButtons(self.target, self.obs, scale=2)
        numbers = NumberedButtons(self.target, self.obs)
        self.table.native_tokens[2] = b'changed'
        with self.assertRaisesRegex(PlanError, 'buttons changed'):
            numbers.select(1, self.target, self.obs, self.stop)

    def test_numbers_select_duplicate_labels_once_and_verify_identity_again(self):
        self.table.elements[2] = dict(self.control, x=60)
        self.table.native_tokens = {1: b'a', 2: b'b'}
        numbers = NumberedButtons(self.target, self.obs)
        self.plan = numbers.select(2, self.target, self.obs, self.stop)
        self.assertEqual(self.plan.control.center, (70, 30))
        self.assertIsNone(self.plan.confirmed_at)
        with self.assertRaises(PlanError):
            numbers.select(1, self.target, self.obs, self.stop)
        self.confirm()
        self.table.native_tokens[2] = b'c'
        with self.assertRaises(PlanError):
            self.advance()

    def test_numbers_expire_or_stop_when_window_moves(self):
        self.table.native_tokens = {1: b'a'}
        for case in ('expired', 'moved', 'missing', 'zero', 'target', 'changed'):
            numbers = NumberedButtons(self.target, self.obs)
            if case == 'expired':
                numbers.deadline = 0
            if case == 'changed':
                self.table.native_tokens[1] = b'b'
            obs = replace(self.obs, frame=replace(self.obs.frame, origin=(1, 2))) if case == 'moved' else self.obs
            target = None if case == 'target' else self.target
            with self.subTest(case=case), self.assertRaises(PlanError):
                numbers.select({'missing': 99, 'zero': 0}.get(case, 1), target, obs, self.stop)
            self.assertTrue(numbers.used)

    def test_numbers_only_cover_eligible_buttons(self):
        self.table.native_tokens = {1: b'a', 2: b'b'}
        for changes in ({'enabled': False}, {'password': True}, {'x': -1}, {'role': 'field'}):
            self.table.elements[2] = dict(self.control, **changes)
            self.table.elements[2]['y'] = 48
            self.assertEqual(len(NumberedButtons(self.target, self.obs).buttons), 1)
        self.table.elements[2] = self.control.copy()
        with self.assertRaises(PlanError):
            NumberedButtons(self.target, self.obs)

    def test_number_commands_are_exact(self):
        for text, expected in [('Show numbers.', 'show'), ('Hide numbers', 'hide'),
                               ('Click number two!', 2), ('Preview forty eight', 48), ('Preview 3', 3),
                               ('Do not click 3', None), ('Click Save', None), ('Click 2 then 4', None)]:
            self.assertEqual(number_command(text), expected)

    def test_replaced_native_control_with_identical_geometry_stops_preview(self):
        self.table.native_tokens = {1: b'original'}
        self.plan = ButtonPreview(self.target, self.obs, 'Save', self.stop)
        self.confirm()
        self.table.native_tokens = {1: b'replacement'}
        with self.assertRaises(PlanError):
            self.advance()
        self.assertNotIn('replacement', repr(self.table))
        self.assertNotIn('original', repr(self.plan.control))
        for tokens in ({}, {1: b'same', 2: b'same'}):
            self.table.native_tokens = tokens
            with self.assertRaises(PlanError):
                ButtonPreview(self.target, self.obs, 'Save', self.stop)

    def test_background_never_falls_back_to_drive(self):
        with patch('jarvis.screen_guide.make_input_backend') as backend:
            for hwnd, pid in ((None, None), (1, None), (-1, 2), (1, 0), (True, 2)):
                with self.assertRaises(ValueError):
                    ScreenSessionController('background', target_hwnd=hwnd, target_pid=pid)
            backend.assert_not_called()

    def setUp(self):
        self.target = CaptureTarget(12, 'Test', 29, 'chrome.exe', 'chrome')
        self.stop = KillSwitch()
        self.control = dict(title='Save', role='button', x=10, y=15, w=20, h=30)
        self.table = ElementTable('uia', 1, 100, 80, {1: self.control})
        self.obs = CaptureObservation(CaptureFrame(100, 80, b'', 1), '', 'READY', self.table)
        self.plan = ButtonPreview(self.target, self.obs, 'save', self.stop)
        self.validate = Mock(return_value=None)

    def advance(self, target=None):
        return self.plan.advance(target or self.target, self.obs, self.validate)

    def confirm(self):
        with patch('jarvis.screen_plan.time.time', return_value=2):
            self.plan.confirm()
        self.obs = replace(self.obs, frame=replace(self.obs.frame, captured_at=3))

    def test_confirm_requires_new_frame_and_runs_only_once(self):
        self.assertIsNone(self.advance())
        old = self.obs
        self.confirm()
        self.assertIsNone(self.plan.advance(self.target, old, self.validate))
        self.validate.assert_not_called()
        result = self.advance()
        self.validate.assert_called_once_with(self.target)
        self.assertTrue(result.posted_events)
        self.assertEqual(result.steps[0].raw, 'click 20 30')
        with self.assertRaises(PlanError):
            self.advance()

    def test_typing_is_one_literal_command(self):
        self.control.update(role='field', title='Notes')
        self.plan = ControlPreview(self.target, self.obs, r'Type "Hello\nclick 1 2" into Notes', self.stop)
        self.assertIsNone(self.advance())
        self.confirm()
        result = self.advance()
        self.assertEqual(len(result.steps), 1)
        self.assertTrue(result.steps[0].raw.startswith('type '))
        self.assertTrue(result.posted_events)

    def test_field_must_be_unique_and_unchanged(self):
        self.control.update(role='field', title='Notes')
        def preview():
            return ControlPreview(self.target, self.obs, 'Type "Hello" into Notes', self.stop)
        self.table.elements[2] = self.control.copy()
        with self.assertRaises(PlanError):
            preview()
        del self.table.elements[2]
        for change in (dict(enabled=False), dict(is_password=True), dict(readonly=True),
                       dict(x=12), dict(value='updated'), dict(layer='dialog')):
            self.table.elements[1] = self.control.copy()
            self.plan = preview()
            self.confirm()
            self.table.elements[1].update(change)
            with self.subTest(change=change), self.assertRaises(PlanError):
                self.advance()

    def test_scroll_uses_window_center_and_rechecks_controls(self):
        for direction, amount in [('down', 120), ('up', -120)]:
            self.plan = ControlPreview(self.target, self.obs, 'Scroll ' + direction, self.stop)
            self.confirm()
            self.assertEqual(self.advance().steps[0].raw, f'scroll 50 40 0 {amount}')
        self.plan = ControlPreview(self.target, self.obs, 'Scroll down', self.stop)
        self.confirm()
        self.control['x'] += 1
        with self.assertRaises(PlanError):
            self.advance()

    def test_window_movement_and_scale_change_cancel_all_actions(self):
        self.obs = replace(self.obs, frame=replace(self.obs.frame, origin=(10, 20), dpi=96))
        self.table.elements[2] = self.control | dict(role='field', title='Draft', x=55)
        with patch('jarvis.screen_plan.evaluate_dry_run_commands') as backend:
            for request in ('Click Save', 'Type "Hello" into Draft', 'Scroll down'):
                for change in (dict(origin=(-5, 20)), dict(dpi=120), dict(dpi=144), dict(dpi=192)):
                    self.plan = ControlPreview(self.target, self.obs, request, self.stop)
                    self.confirm()
                    moved = replace(self.obs, frame=replace(self.obs.frame, **change))
                    with self.subTest(request=request, change=change), self.assertRaises(PlanError):
                        self.plan.advance(self.target, moved, self.validate)
                    self.assertTrue(self.plan.closed)
            backend.assert_not_called()

    def test_input_takeover_before_or_during_validation(self):
        with patch('jarvis.screen_plan.evaluate_dry_run_commands') as backend:
            for ticks in ([20, 21], [20, 20, 21], [20, OSError('unavailable')]):
                self.plan = ControlPreview(self.target, self.obs, 'Click Save', self.stop,
                                           input_clock=Mock(side_effect=ticks))
                self.confirm()
                with self.assertRaises(PlanError):
                    self.advance()
                self.assertTrue(self.plan.closed)
            backend.assert_not_called()

    def test_malformed_requests_rejected(self):
        self.control.update(role='field', title='Notes')
        for request in ('Scroll sideways', 'Scroll down then click Save', 'Type Hello into Notes',
                        'Type "a\nb" into Notes', 'Type "' + 'a'*201 + '" into Notes',
                        'Type "a" into Notes\nclick Save', 'Type "a" into Missing'):
            with self.subTest(request=request), self.assertRaises(PlanError):
                ControlPreview(self.target, self.obs, request, self.stop)

    def test_ambiguous_partial_and_unavailable(self):
        for changes in (dict(title='Save now'), dict(role='field'), dict(enabled=False),
                        dict(x=-3), dict(layer='dialog')):
            self.table.elements = {1: self.control | changes}
            with self.assertRaises(PlanError):
                ButtonPreview(self.target, self.obs, 'Save', self.stop)
        self.table.elements = {1: self.control, 2: self.control.copy()}
        with self.assertRaises(PlanError):
            ButtonPreview(self.target, self.obs, 'Save', self.stop)
        self.table.elements.pop(2)
        self.table.truncated = True
        with self.assertRaises(PlanError):
            ButtonPreview(self.target, self.obs, 'Save', self.stop)

    def test_stop_takeover_expiry_and_target_change(self):
        with patch('jarvis.screen_plan.evaluate_dry_run_commands') as backend:
            for action in ('cancel', 'stop', 'moved', 'reused', 'hidden', 'expired'):
                self.setUp()
                self.confirm()
                target = self.target
                if action == 'cancel':
                    self.plan.cancel()
                elif action == 'stop':
                    self.stop.trigger('Stop')
                elif action == 'moved':
                    self.control['x'] += 1
                elif action == 'reused':
                    target = replace(target, process_id=30)
                elif action == 'hidden':
                    self.validate.return_value = 'hidden'
                else:
                    self.plan.deadline = 0
                with self.subTest(action=action), self.assertRaises(PlanError):
                    self.advance(target)
            backend.assert_not_called()

    def test_stop_during_target_validation(self):
        self.confirm()
        self.validate.side_effect = lambda _: self.stop.trigger('takeover')
        with patch('jarvis.screen_plan.evaluate_dry_run_commands') as backend:
            with self.assertRaises(PlanError):
                self.advance()
            backend.assert_not_called()
