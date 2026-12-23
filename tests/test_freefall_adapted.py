import asyncio
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.freefall import (
    AgentActing,
    Delta,
    DryRunBackend,
    Executor,
    Frame,
    KillSwitch,
    SafetyGate,
    SessionClock,
    StreamGuard,
    UserInputMonitor,
    WindowsBackgroundBackend,
    acting,
    parse_all,
    parse_line,
    plan_background_messages,
    plan_events,
)
from jarvis.freefall.events import HeldState
from jarvis.freefall.uia_win import (
    CONTROL_BUTTON,
    CONTROL_EDIT,
    CONTROL_MENU,
    CONTROL_MENU_ITEM,
    CONTROL_TEXT,
    CONTROL_WINDOW,
    Patterns,
    UiaElement,
    flatten_uia_elements,
    frame_rect,
    locate,
    plan_act,
)
from jarvis.freefall.windows_backend import WindowsBackend, normalize_absolute
from jarvis.screen_demo import GuideResult, ScreenObservationDemo
from jarvis.screen_guide import ScreenGuide, ScreenSessionController, evaluate_dry_run_commands


class FreefallAdaptedTests(TestCase):
    def test_title_bar_is_not_a_document_target_and_overlays_still_block(self):
        from jarvis.freefall.uia_win import CONTROL_TITLE_BAR, CONTROL_MENU
        caption_item = UiaElement(control_type=CONTROL_MENU_ITEM, process_id=1,
                                  name='System', rect=[0, 0, 25, 16], native_token=b'a')
        caption = UiaElement(control_type=CONTROL_TITLE_BAR, process_id=1, children=[caption_item])
        button = UiaElement(control_type=CONTROL_BUTTON, process_id=1, name='Review',
                            is_enabled=True, rect=[5, 50, 40, 21], native_token=b'b')
        def read():
            return flatten_uia_elements([caption, button], target_pid=1, frame_size=(150, 120))
        first = read()
        caption_item.native_token = b'c'
        second = read()
        self.assertEqual(list(first.native_tokens.values()), [b'b'])
        self.assertEqual(first.native_tokens, second.native_tokens)
        self.assertEqual([row['title'] for row in second.elements.values()], ['Review'])
        caption.children.append(UiaElement(control_type=CONTROL_MENU, process_id=1,
                                           rect=[3, 4, 50, 50], native_token=b'popup'))
        self.assertEqual(read().overlays, (('menu', b'popup'),))

    def test_popup_roots_are_local_and_empty_dialog_blocks_underlying_controls(self):
        dialog = UiaElement(control_type=CONTROL_WINDOW, is_modal=True, process_id=1,
                            native_token=b'root-id', rect=[0, 0, 100, 100])
        button = UiaElement(control_type=CONTROL_BUTTON, is_enabled=True, process_id=1,
                            name='Cancel', native_token=b'button-id', rect=[1, 2, 30, 12])
        dialog.children = [
            UiaElement(control_type=CONTROL_TEXT, name='private', process_id=1, is_password=True),
            UiaElement(control_type=CONTROL_TEXT, name='foreign', process_id=2),
            UiaElement(control_type=CONTROL_TEXT, name='invisible', process_id=1, is_offscreen=True),
            button,
        ]
        def read():
            return flatten_uia_elements([dialog], target_pid=1, frame_size=(100,100))
        table = read()
        self.assertEqual(table.overlays, (('dialog', b'root-id'),))
        self.assertEqual(table.elements[1]['layer'], 'dialog')
        self.assertNotIn('dialog', table.elements[1])
        self.assertNotIn('root-id', str(table.lines()))
        button.is_offscreen = True
        self.assertFalse(read().elements)
        self.assertTrue(read().overlays)
        button.is_offscreen = False
        button.control_type = CONTROL_MENU_ITEM
        dialog.control_type, dialog.is_modal = CONTROL_MENU, False
        self.assertEqual(read().elements[1]['layer'], 'menu')

    def test_windows_text_decisions_include_benign_controls(self):
        from jarvis.freefall.safety_gate import windows_deny
        for text in ('notes.txt', 'Save report', 'Delete draft?', 'Press Start to continue',
                     'start here', 'start the project', 'Open calculator', 'data.csv',
                     'meeting notes', 'set color=blue', 'archive.zip', 'README.md',
                     'New-Customer', 'copy notes.txt backup.txt'):
            with self.subTest(text=text):
                self.assertFalse(windows_deny(text))
        for text in ('cmd /c del example.txt', 'del example.txt', 'powershell Remove-Item draft.txt',
                     'rd /s project', 'cmd/c del draft.txt', 'remove-item report.txt',
                     'format C:', 'cmd /c call del draft.txt'):
            with self.subTest(text=text):
                self.assertTrue(windows_deny(text))
                result = evaluate_dry_run_commands('type "' + text + '"')
                self.assertEqual(result.steps[0].verdict, 'deny')
                self.assertFalse(result.posted_events)

    def test_windows_safety_gate_denies_destructive_shell_and_agent_bypass(self):
        gate = SafetyGate(live=False, platform='windows')

        for raw in (
            'type "cmd /c del C:\\temp\\a.txt"',
            'type "powershell -EncodedCommand ZQBjAGgAbwA="',
            'type "python -m jarvis run --yes-live"',
        ):
            with self.subTest(raw=raw):
                cmd = parse_line(raw)
                verdict = asyncio.run(gate.check(cmd))
                self.assertEqual(verdict.action, 'deny')

    def test_typed_line_catches_split_destructive_command_on_return(self):
        gate = SafetyGate(live=False, platform='windows')

        v1 = asyncio.run(gate.check(parse_line('type "su"')))
        v2 = asyncio.run(gate.check(parse_line('type "do"')))
        v3 = asyncio.run(gate.check(parse_line('press return')))

        self.assertEqual(v1.action, 'allow')
        self.assertEqual(v2.action, 'allow')
        self.assertEqual(v3.action, 'deny')
        self.assertIn('whole typed line', v3.reason)

    def test_windows_combos_require_confirmation(self):
        gate = SafetyGate(live=False, platform='windows')
        for combo in ('press shift+del', 'press alt+f4', 'press win+r'):
            with self.subTest(combo=combo):
                verdict = asyncio.run(gate.check(parse_line(combo)))
                self.assertEqual(verdict.action, 'confirm')

    def test_killswitch_and_user_input_monitor_ignore_tagged_events(self):
        ks = KillSwitch(window_s=1.0)
        takeovers = []
        monitor = UserInputMonitor(
            ks,
            on_user_input=lambda kind, keycode, _now: takeovers.append((kind, keycode)),
        )

        monitor.handle('key_down', 0x1B, tagged=True, now=1.0)
        monitor.handle('key_down', 0x1B, tagged=True, now=1.2)
        self.assertFalse(ks.stopped)
        self.assertEqual(monitor.user_events, 0)

        monitor.handle('mouse_down', None, tagged=False, now=2.0)
        self.assertEqual(monitor.user_events, 1)
        self.assertEqual(takeovers, [('mouse_down', None)])

        monitor.handle('key_down', 0x1B, tagged=False, now=3.0)
        self.assertFalse(ks.stopped)
        monitor.handle('key_down', 0x1B, tagged=False, now=3.5)
        self.assertTrue(ks.stopped)

    def test_acting_lock_blocks_concurrent_session(self):
        with TemporaryDirectory() as tmpdir:
            lock_file = Path(tmpdir) / 'acting.lock'
            with patch('jarvis.freefall.acting.lock_path', return_value=lock_file):
                with acting():
                    with self.assertRaises(AgentActing):
                        with acting():
                            pass

    def test_dry_run_executor_records_events_and_stops_on_killswitch(self):
        backend = DryRunBackend()
        ks = KillSwitch()
        executor = Executor(backend, SessionClock(), ks, live=False)
        frame = Frame(jpeg=b'', width=1000, height=500, t=0.0)

        result = asyncio.run(executor.execute(parse_line('click 500 250', width=1000, height=500), frame))
        self.assertIsNone(result.error)
        self.assertFalse(result.injected)
        self.assertEqual(len(backend.posted), 3)

        ks.trigger('Esc pressed twice')
        stopped = asyncio.run(executor.execute(parse_line('type "hello"'), frame))
        self.assertEqual(stopped.error, 'stopped by kill switch')

    def test_normalize_absolute_scales_virtual_screen_bounds(self):
        self.assertEqual(normalize_absolute(0, 0, 0, 0, 1920, 1080), (0, 0))
        self.assertEqual(normalize_absolute(1919, 1079, 0, 0, 1920, 1080), (65535, 65535))
        self.assertEqual(WindowsBackend.max_type_chars, 1000)

    def test_evaluate_dry_run_commands_never_executes_and_flags_risks(self):
        report = evaluate_dry_run_commands(
            'click 100 100\npress alt+f4\ntype "cmd /c del C:\\x"\nbadcmd 1 2 3',
            frame_width=1280,
            frame_height=720,
        )
        text = report.summary()
        self.assertIn('DRY-RUN PREVIEW - NOTHING EXECUTED', text)
        self.assertIn('[would ask] press alt+f4', text)
        self.assertIn('[deny] type "cmd /c del C:\\x"', text)
        self.assertGreater(len(report.posted_events), 0)

    def test_screen_session_controller_enforces_guide_and_live_boundaries(self):
        guide = ScreenSessionController('guide')
        click_cmd = parse_line('click 10 10', width=100, height=100)
        point_cmd = parse_line('point 10 10 "Button"', width=100, height=100)

        verdict_click, events_click = asyncio.run(guide.handle_command(click_cmd))
        self.assertEqual(verdict_click.action, 'deny')
        self.assertIn('Guide mode never acts', verdict_click.reason)
        self.assertEqual(events_click, ())

        verdict_point, _ = asyncio.run(guide.handle_command(point_cmd))
        self.assertEqual(verdict_point.action, 'allow')

        drive = ScreenSessionController('drive')
        unentered, _ = asyncio.run(drive.handle_command(click_cmd))
        self.assertEqual(unentered.action, 'deny')
        self.assertIn('acting lock', unentered.reason)

        cmds = parse_all('say "ok"\ndone "finished"')
        self.assertEqual([c.verb for c in cmds], ['say', 'done'])

    def test_uia_strips_password_and_foreign_process_and_tracks_dialogs(self):
        pw = UiaElement(
            handle=1,
            control_type=CONTROL_EDIT,
            name='Password',
            value='secret123',
            is_enabled=True,
            is_password=True,
            process_id=10,
            rect=[10, 40, 120, 24],
        )
        foreign = UiaElement(
            handle=2,
            control_type=CONTROL_BUTTON,
            name='Foreign',
            is_enabled=True,
            process_id=99,
            rect=[10, 80, 80, 24],
        )
        dialog = UiaElement(
            handle=3,
            control_type=CONTROL_WINDOW,
            name='Delete report?',
            is_enabled=True,
            is_dialog=True,
            process_id=10,
            rect=[20, 20, 260, 160],
            children=[
                UiaElement(
                    handle=4,
                    control_type=CONTROL_TEXT,
                    name='This cannot be undone.',
                    is_enabled=True,
                    process_id=10,
                    rect=[30, 50, 200, 20],
                ),
                UiaElement(
                    handle=5,
                    control_type=CONTROL_BUTTON,
                    name='OK',
                    is_enabled=True,
                    process_id=10,
                    rect=[40, 120, 60, 28],
                    patterns=Patterns(invoke=True),
                ),
            ],
        )
        root = UiaElement(
            handle=0,
            control_type=CONTROL_WINDOW,
            name='App',
            is_enabled=True,
            process_id=10,
            rect=[0, 0, 400, 300],
            children=[
                UiaElement(
                    handle=6,
                    control_type=CONTROL_EDIT,
                    name='User',
                    value='alex',
                    is_enabled=True,
                    process_id=10,
                    rect=[10, 10, 120, 24],
                    patterns=Patterns(value=True),
                ),
                pw,
                foreign,
                dialog,
            ],
        )

        table = flatten_uia_elements([root], target_pid=10, frame_size=(400, 300))
        titles = [el.get('title') for el in table.elements.values()]
        self.assertEqual(titles, ['OK', 'User'])
        ok_el = next(el for el in table.elements.values() if el.get('title') == 'OK')
        self.assertIn('Delete report?', ok_el['dialog'])
        self.assertEqual(ok_el['layer'], 'dialog')

        found = locate([root], ok_el, target_pid=10)
        self.assertIsNotNone(found)
        self.assertEqual(found.handle, 5)
        moved = dict(ok_el, y=ok_el['y'] + 10)
        self.assertIsNone(locate([root], moved, target_pid=10))

        self.assertEqual(frame_rect((300, 200, 100, 40), (100, 100, 2560, 1600), (1280, 800)), [100, 50, 50, 20])

        with self.assertRaisesRegex(ValueError, 'secure text fields'):
            plan_act(pw, 'press')
        with self.assertRaisesRegex(ValueError, 'background_focus'):
            plan_act(root.children[0], 'press', background=True)
        self.assertEqual(plan_act(dialog.children[1], 'press', background=True), ('invoke', None))

    def test_background_messages_refuse_modifiers_and_plan_click_and_type(self):
        from jarvis.freefall.mapping import Mapping
        mapping = Mapping(200, 200, 0.0, 0.0, 200.0, 200.0)
        evs = plan_events(parse_line('click 50 60', width=200, height=200), mapping, HeldState())
        msgs = plan_background_messages(evs)
        self.assertEqual([m.kind for m in msgs], ['mouse', 'mouse'])

        ctrl_evs = plan_events(parse_line('press ctrl+s'), None, HeldState())
        with self.assertRaisesRegex(ValueError, 'drive mode'):
            plan_background_messages(ctrl_evs)

        ctrl = ScreenSessionController('background', target_hwnd=123, target_pid=456)
        self.assertIsInstance(ctrl.backend, WindowsBackgroundBackend)

    def test_stream_guard_deduplicates_reorders_and_stops_on_divergence(self):
        guard = StreamGuard()
        self.assertEqual(guard.feed(Delta('click ', offset=0, attempt=0)), 'click ')
        self.assertEqual(guard.feed(Delta('click ', offset=0, attempt=0)), '')
        self.assertEqual(guard.feed(Delta('20', offset=9, attempt=0)), '')
        self.assertEqual(guard.feed(Delta('10 ', offset=6, attempt=0)), '10 20')
        self.assertEqual(guard.feed(Delta('type "x"', offset=0, attempt=1)), '')
        self.assertIsNotNone(guard.diverged)

    def test_guide_includes_controls_when_provided_and_hud_shows_error_or_discards_on_stop(self):
        session = Mock()
        session.model = 'local-test-model'
        session.inference_options.return_value = {'num_predict': 64}
        session.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content='Click the OK button.', tool_calls=None)
        )
        guide = ScreenGuide(session)
        guide.answer('What buttons exist?', 'Dialog text', elements_text='#1 button "OK" @70,134')
        payload = json.loads(session.client.chat.call_args.kwargs['messages'][1]['content'])
        self.assertEqual(payload['controls'], '#1 button "OK" @70,134')

        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.worker = None
        demo.guide_messages = Queue()
        demo.guide_request_id = 3
        demo.guide_job_running = True
        demo.guide_thread = None
        demo.guide_thread_request_id = 3
        demo.capturing = True
        demo.latest_observation = Mock()
        demo.guide_answer = Mock()
        demo.guide_entry = Mock()
        demo.guide_button = Mock()
        demo.dry_run_button = Mock()
        demo.root = Mock()

        demo._handle_guide_result(GuideResult(3, error='Cannot reach local Ollama'))
        demo.guide_answer.set.assert_called_once_with('Guide error: Cannot reach local Ollama')

        demo.guide_answer.reset_mock()
        demo.capturing = False
        demo.guide_request_id = 4
        demo._handle_guide_result(GuideResult(3, answer='Stale reply'))
        demo.guide_answer.set.assert_not_called()
