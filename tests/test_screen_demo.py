import os
from queue import Queue
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.app_catalog import App
from jarvis.screen_demo import (
    DEMO_WINDOW_TITLE,
    CaptureFailure,
    CaptureFrame,
    CaptureObservation,
    CaptureTarget,
    CaptureWorker,
    FrameChangeGate,
    FRAME_GATE_COLUMNS,
    FRAME_GATE_ROWS,
    sample_frame_luma,
    GuideResult,
    ScreenObservationDemo,
    ScreenCaptureError,
    ScreenInterpretationError,
    OCR_BLOCKED,
    bgra_bitmap_to_rgb,
    classify_screen_state,
    list_chrome_targets,
    validate_capture_target,
    validate_demo_window,
)


class FrameChangeGateTests(TestCase):
    @staticmethod
    def frame(value, width=1, height=1):
        return CaptureFrame(width, height, bytes((value, value, value)) * width * height, 0)

    def test_interprets_first_frame_and_uses_heartbeat_for_stable_frames(self):
        gate = FrameChangeGate()
        frame = self.frame(80)

        self.assertTrue(gate.should_interpret(frame, now=0))
        self.assertFalse(gate.should_interpret(frame, now=1))
        self.assertTrue(gate.should_interpret(frame, now=2))
        self.assertFalse(gate.should_interpret(frame, now=2.5))

    def test_accumulates_gradual_changes_until_threshold_is_crossed(self):
        gate = FrameChangeGate(threshold=6, heartbeat=10)

        self.assertTrue(gate.should_interpret(self.frame(80), now=0))
        self.assertFalse(gate.should_interpret(self.frame(84), now=1))
        self.assertTrue(gate.should_interpret(self.frame(88), now=1.5))

    def test_interprets_when_window_dimensions_change(self):
        gate = FrameChangeGate()

        self.assertTrue(gate.should_interpret(self.frame(80), now=0))
        self.assertTrue(gate.should_interpret(self.frame(80, width=2), now=0.1))

    def test_position_and_dpi_changes_are_never_deferred_by_heartbeat(self):
        gate = FrameChangeGate()
        for i, (origin, dpi) in enumerate((((0, 0), 96), ((-120, 40), 96), ((-120, 40), 120))):
            self.assertTrue(gate.should_interpret(CaptureFrame(1, 1, b'abc', i, origin, dpi), now=i*.1))

    def test_rejects_incomplete_frame_data(self):
        gate = FrameChangeGate()
        frame = CaptureFrame(2, 1, b'\x00\x00\x00', 0)

        with self.assertRaises(ScreenCaptureError):
            gate.should_interpret(frame, now=0)


class ScreenHudTests(TestCase):
    def test_new_observation_discards_old_answer_in_same_window(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.latest_observation = CaptureObservation(Mock(), 'Loading', 'LOADING')
        demo.guide_answer = Mock()
        demo.guide_request_id = 2
        demo.capturing = True
        demo._update_guide_controls = Mock()
        demo._accept_observation(CaptureObservation(Mock(), 'Loading', 'LOADING'))
        self.assertEqual(demo.guide_request_id, 2)
        demo.guide_answer.set.assert_not_called()
        demo._accept_observation(CaptureObservation(Mock(), 'Done', 'COMPLETED'))
        demo._handle_guide_result(GuideResult(2, answer='Stale preview', mode='dry_run'))
        demo.guide_answer.set.assert_called_once_with(
            'OCR state changed from LOADING to COMPLETED. Ask again for the current view.')
        controls = Mock()
        controls.lines.return_value = ['New button']
        demo._accept_observation(CaptureObservation(Mock(), 'Done', 'COMPLETED', controls))
        self.assertEqual(demo.guide_request_id, 4)

    def test_poll_displays_current_guide_answer(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.worker = None
        demo.guide_messages = Queue()
        demo.guide_messages.put(GuideResult(2, answer='The page is ready.'))
        demo.guide_request_id = 2
        demo.guide_job_running = True
        demo.guide_thread = None
        demo.guide_thread_request_id = 2
        demo.capturing = True
        demo.latest_observation = Mock()
        demo.guide_answer = Mock()
        demo.guide_entry = Mock()
        demo.guide_button = Mock()
        demo.dry_run_button = Mock()
        demo.root = Mock()

        demo._poll()

        demo.guide_answer.set.assert_called_once_with('The page is ready.')
        self.assertFalse(demo.guide_job_running)
        demo.root.after.assert_called_once_with(100, demo._poll)
        demo.dry_run_button.configure.assert_called_once_with(state='normal')

    def test_screen_worker_dispatches_dry_run_to_preview_only(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.screen_guide = Mock()
        demo.screen_guide.preview.return_value = 'A proposed step.'
        demo.guide_messages = Queue()

        demo._run_screen_guide(8, 'dry_run', 'Open the menu', 'Menu')

        demo.screen_guide.preview.assert_called_once_with('Open the menu', 'Menu')
        demo.screen_guide.answer.assert_not_called()
        self.assertEqual(
            demo.guide_messages.get_nowait(),
            GuideResult(8, answer='A proposed step.', mode='dry_run'),
        )

    def test_discards_guide_answer_after_screen_context_is_invalidated(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.guide_request_id = 4
        demo.guide_job_running = True
        demo.guide_thread = object()
        demo.guide_thread_request_id = 3
        demo.capturing = False
        demo.latest_observation = None
        demo.guide_answer = Mock()
        demo.guide_entry = Mock()
        demo.guide_button = Mock()
        demo.dry_run_button = Mock()

        demo._handle_guide_result(GuideResult(3, answer='Old window answer'))

        demo.guide_answer.set.assert_not_called()
        demo.guide_entry.configure.assert_called_once_with(state='disabled')
        demo.guide_button.configure.assert_called_once_with(state='disabled')
        self.assertFalse(demo.guide_job_running)
        self.assertIsNone(demo.guide_thread)
        self.assertIsNone(demo.guide_thread_request_id)

    def test_labels_dry_run_output_as_a_non_executed_preview(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.guide_request_id = 5
        demo.guide_job_running = True
        demo.guide_thread = object()
        demo.guide_thread_request_id = 5
        demo.capturing = True
        demo.latest_observation = Mock()
        demo.guide_answer = Mock()
        demo.guide_entry = Mock()
        demo.guide_button = Mock()
        demo.dry_run_button = Mock()

        demo._handle_guide_result(
            GuideResult(5, answer='Open the visible menu.', mode='dry_run')
        )

        demo.guide_answer.set.assert_called_once_with(
            'DRY-RUN PREVIEW - NOTHING EXECUTED\nOpen the visible menu.'
        )

    def test_expanding_and_collapsing_keeps_capture_state_unchanged(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.expanded = False
        demo.capturing = True
        demo.detail_panel = Mock()
        demo.expand_button = Mock()
        demo.root = Mock()
        demo.root.winfo_x.return_value = 100
        demo.root.winfo_y.return_value = 80
        demo.root.winfo_screenwidth.return_value = 1920
        demo.root.winfo_screenheight.return_value = 1080

        demo.toggle_expanded()

        self.assertTrue(demo.expanded)
        self.assertTrue(demo.capturing)
        demo.detail_panel.pack.assert_called_once_with(fill='both', expand=True, pady=(0, 8))
        demo.root.geometry.assert_called_with('760x920+100+80')
        demo.expand_button.configure.assert_called_with(text='COLLAPSE')

        demo.toggle_expanded()

        self.assertFalse(demo.expanded)
        self.assertTrue(demo.capturing)
        demo.detail_panel.pack_forget.assert_called_once_with()
        demo.root.geometry.assert_called_with('460x220+100+80')
        demo.expand_button.configure.assert_called_with(text='EXPAND')

    def test_dragging_hud_clamps_it_to_the_visible_screen(self):
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.root = Mock()
        demo.root.winfo_x.return_value = 100
        demo.root.winfo_y.return_value = 50
        demo.root.winfo_width.return_value = 460
        demo.root.winfo_height.return_value = 220
        demo.root.winfo_screenwidth.return_value = 1000
        demo.root.winfo_screenheight.return_value = 700
        press = Mock(x_root=108, y_root=58)
        move = Mock(x_root=1200, y_root=800)

        demo._begin_drag(press)
        demo._drag_window(move)

        self.assertEqual(demo._drag_offset, (8, 8))
        demo.root.geometry.assert_called_with('+540+480')


class ScreenDemoTests(TestCase):
    def test_bulk_conversion_and_grid_match_reference(self):
        for w, h in ((1, 1), (7, 3), (321, 199)):
            pixels = bytes(i % 256 for i in range(w * h * 4))
            rgb = b''.join(pixels[i:i+3][::-1] for i in range(0, len(pixels), 4))
            self.assertEqual(bgra_bitmap_to_rgb(pixels, w, h), rgb)
            expected = bytearray()
            for row in range(FRAME_GATE_ROWS):
                y = (row * h + h // 2) // FRAME_GATE_ROWS
                for col in range(FRAME_GATE_COLUMNS):
                    x = (col * w + w // 2) // FRAME_GATE_COLUMNS
                    offset = (y * w + x) * 3
                    r, g, b = rgb[offset:offset + 3]
                    expected.append((77 * r + 150 * g + 29 * b) >> 8)
            self.assertEqual(sample_frame_luma(CaptureFrame(w, h, rgb, 0)), expected)

    @patch('jarvis.screen_demo.subprocess.run')
    def test_policy_block_switches_once_and_keeps_controls(self, run):
        frame = CaptureFrame(1, 1, b'abc', 1.0)
        run.return_value.stdout = b'STATE: READY\n'
        primary = Mock(side_effect=ScreenInterpretationError('Application Control policy blocked OCR'))
        controls = object()
        repeat = CaptureFrame(1, 1, b'abc', 2.0)
        changed = CaptureFrame(1, 1, b'abd', 3.0)
        capture = Mock(side_effect=[frame, repeat, changed, ScreenCaptureError('fixture complete')])
        read = Mock(side_effect=[controls, 'updated', 'latest'])
        worker = CaptureWorker(capture=capture, validate=lambda hwnd: None,
                               interpret=primary, read_controls=read, interval=.01)
        worker.frame_gate.should_interpret = Mock(return_value=True)
        # Simulate the GUI consuming every frame while the fallback is under test.
        observed = []
        publish = worker._publish
        def consume(value):
            publish(value)
            observed.append(worker.messages.get_nowait())
        worker._publish = consume
        worker._run(123)
        primary.assert_called_once_with(frame)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.kwargs['input'], changed.png())
        self.assertEqual(run.call_args.kwargs['timeout'], 5)
        self.assertEqual(run.call_args.args[0][1:3], ['stdin', 'stdout'])
        result, reused, latest, failure = observed
        self.assertEqual(result.state, 'READY')
        self.assertIn('Tesseract', result.ocr_engine)
        self.assertIs(result.elements, controls)
        self.assertIs(reused.frame, repeat)
        self.assertEqual(reused.elements, 'updated')
        self.assertEqual(reused.text, result.text)
        self.assertEqual(latest.elements, 'latest')
        self.assertEqual(failure, CaptureFailure('fixture complete'))

    def test_slow_consumer_keeps_only_newest_and_invalidates_prior_context(self):
        worker = CaptureWorker()
        frame = CaptureFrame(1, 1, b'abc', 1.0)
        before = CaptureObservation(frame, 'Ready', 'READY')
        worker._publish(CaptureObservation(frame, 'Error', 'ERROR'))
        worker._publish(before)
        self.assertEqual(worker.messages.qsize(), 1)
        latest = worker.messages.get_nowait()
        self.assertTrue(latest.skipped)
        demo = ScreenObservationDemo.__new__(ScreenObservationDemo)
        demo.latest_observation = before
        demo.guide_request_id = 4
        demo._preview_takeover = Mock()
        demo._hide_numbers = Mock()
        demo.guide_answer = Mock()
        demo._accept_observation(latest)
        demo._preview_takeover.assert_called_once()
        demo._hide_numbers.assert_called_once()
        self.assertEqual(demo.guide_request_id, 5)
        worker._publish(before)
        worker._publish(CaptureFailure('hidden'))
        self.assertEqual(worker.messages.get_nowait(), CaptureFailure('hidden'))
        worker._publish(before)
        worker.stop()
        worker._publish(before)
        self.assertTrue(worker.messages.empty())

    @patch('jarvis.screen_demo.tesseract_capture', side_effect=ScreenInterpretationError('missing'))
    def test_blocked_ocr_preserves_only_control_evidence(self, fallback):
        frame = CaptureFrame(1, 1, b'abc', 1.0)
        blocked = ScreenInterpretationError('An Application Control policy has blocked this file.')
        controls = object()
        worker = CaptureWorker(capture=lambda hwnd: frame, validate=lambda hwnd: None,
                               interpret=Mock(side_effect=blocked), read_controls=lambda *_: controls,
                               interval=5)
        worker.start(123)
        try:
            self.assertEqual(worker.messages.get(timeout=2), CaptureObservation(frame, '', OCR_BLOCKED, controls))
            fallback.assert_called_once_with(frame)
        finally:
            worker.stop()
            worker._thread.join(1)

    def test_unexpected_ocr_error_still_stops_capture(self):
        worker = CaptureWorker(capture=lambda hwnd: CaptureFrame(1, 1, b'abc', 1.0),
                               validate=lambda hwnd: None, read_controls=Mock(),
                               interpret=Mock(side_effect=ScreenInterpretationError('unexpected')))
        worker.start(123)
        worker._thread.join(2)
        self.assertEqual(worker.messages.get_nowait(), CaptureFailure('unexpected'))
        worker.read_controls.assert_not_called()

    def test_stop_discards_in_flight_frame_and_prevents_next_capture(self):
        entered_capture = Event()
        finish_capture = Event()
        capture = Mock(side_effect=lambda _hwnd: (
            entered_capture.set(),
            finish_capture.wait(2),
            CaptureFrame(1, 1, b'\x10\x20\x30', 1.0),
        )[-1])
        worker = CaptureWorker(capture=capture, validate=lambda _hwnd: None, interval=0)

        worker.start(123)
        self.assertTrue(entered_capture.wait(1))
        worker.stop()
        finish_capture.set()
        worker._thread.join(1)

        self.assertFalse(worker.is_alive)
        capture.assert_called_once_with(123)
        self.assertTrue(worker.messages.empty())

    def test_invalid_or_hidden_target_fails_before_capture(self):
        capture = Mock()
        worker = CaptureWorker(capture=capture,
                               validate=lambda _hwnd: 'The selected test window is hidden.',
                               interval=0)

        worker.start(123)
        worker._thread.join(1)

        self.assertFalse(worker.is_alive)
        capture.assert_not_called()
        self.assertEqual(worker.messages.get_nowait(),
                         CaptureFailure('The selected test window is hidden.'))

    def test_stop_during_window_validation_prevents_capture_dispatch(self):
        validating = Event()
        finish_validation = Event()
        capture = Mock()

        def validate(_hwnd):
            validating.set()
            finish_validation.wait(2)
            return None

        worker = CaptureWorker(capture=capture, validate=validate, interval=0)
        worker.start(123)
        self.assertTrue(validating.wait(1))
        worker.stop()
        finish_validation.set()
        worker._thread.join(1)

        self.assertFalse(worker.is_alive)
        capture.assert_not_called()
        self.assertTrue(worker.messages.empty())

    def test_stop_during_local_interpretation_discards_observation(self):
        interpreting = Event()
        finish_interpretation = Event()
        frame = CaptureFrame(1, 1, b'\x10\x20\x30', 1.0)
        observation = CaptureObservation(frame, 'STATE: READY', 'READY')

        def interpret(_frame):
            interpreting.set()
            finish_interpretation.wait(2)
            return observation

        capture = Mock(return_value=frame)
        worker = CaptureWorker(capture=capture, validate=lambda _hwnd: None,
                               interpret=interpret, interval=0)
        worker.start(123)
        self.assertTrue(interpreting.wait(1))
        worker.stop()
        finish_interpretation.set()
        worker._thread.join(1)

        self.assertFalse(worker.is_alive)
        capture.assert_called_once_with(123)
        self.assertTrue(worker.messages.empty())

    def test_window_hidden_during_interpretation_discards_stale_observation(self):
        frame = CaptureFrame(1, 1, b'\x10\x20\x30', 1.0)
        observation = CaptureObservation(frame, 'STATE: READY', 'READY')
        validate = Mock(side_effect=[
            None,
            None,
            'The selected test window is hidden.',
        ])
        worker = CaptureWorker(capture=Mock(return_value=frame), validate=validate,
                               interpret=Mock(return_value=observation), interval=0)

        worker.start(123)
        worker._thread.join(1)

        self.assertFalse(worker.is_alive)
        self.assertEqual(validate.call_count, 3)
        self.assertEqual(worker.messages.get_nowait(),
                         CaptureFailure('The selected test window is hidden.'))
        self.assertTrue(worker.messages.empty())

    def test_capture_frame_encodes_rgb_as_png(self):
        frame = CaptureFrame(1, 1, b'\x10\x20\x30', 1.0)

        image = frame.png()
        self.assertEqual(image[:8], b'\x89PNG\r\n\x1a\n')
        self.assertIn(b'IHDR', image)
        self.assertIn(b'IDAT', image)

    def test_bitmap_rows_remain_top_to_bottom_after_bgra_conversion(self):
        top_red = bytes((0, 0, 255, 0))
        bottom_blue = bytes((255, 0, 0, 0))

        self.assertEqual(bgra_bitmap_to_rgb(top_red + bottom_blue, 1, 2),
                         bytes((255, 0, 0, 0, 0, 255)))

    def test_state_classifier_uses_the_explicit_state_label(self):
        self.assertEqual(classify_screen_state('Show error state\nSTATE: COMPLETED'), 'COMPLETED')
        self.assertEqual(classify_screen_state('STATE: loading'), 'LOADING')
        self.assertEqual(classify_screen_state('STATE: ERROR'), 'ERROR')
        self.assertEqual(classify_screen_state('No status marker'), 'UNKNOWN')

    def test_chrome_picker_excludes_minimized_windows(self):
        app = App('Google Chrome', r'C:\Apps\Chrome\chrome.exe')
        with patch('jarvis.app_catalog.resolve', return_value=app), \
                patch('jarvis.app_catalog.matching_windows', return_value=[10, 11]), \
                patch('win32gui.IsIconic', side_effect=[False, True]), \
                patch('win32gui.GetWindowText', return_value='Test page'), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, 42)):
            targets = list_chrome_targets()

        self.assertEqual(targets, [
            CaptureTarget(10, 'Test page', 42, app.target, 'chrome')
        ])

    def test_chrome_window_is_revalidated_by_handle_process_and_executable(self):
        target = CaptureTarget(10, 'Test page', 42,
                               r'C:\Apps\Chrome\chrome.exe', 'chrome')
        with patch('win32gui.IsWindow', return_value=True), \
                patch('win32gui.IsWindowVisible', return_value=True), \
                patch('win32gui.IsIconic', return_value=False), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, 42)), \
                patch('jarvis.app_catalog.process_identity',
                      return_value=(target.executable_path, '')):
            self.assertIsNone(validate_capture_target(target))

        with patch('win32gui.IsWindow', return_value=True), \
                patch('win32gui.IsWindowVisible', return_value=True), \
                patch('win32gui.IsIconic', return_value=False), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, 42)), \
                patch('jarvis.app_catalog.process_identity',
                      return_value=(r'C:\Other\chrome.exe', '')):
            self.assertIn('no longer Google Chrome', validate_capture_target(target))

    def test_chrome_target_rejects_process_change(self):
        target = CaptureTarget(10, 'Test page', 42,
                               r'C:\Apps\Chrome\chrome.exe', 'chrome')
        with patch('win32gui.IsWindow', return_value=True), \
                patch('win32gui.IsWindowVisible', return_value=True), \
                patch('win32gui.IsIconic', return_value=False), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, 99)), \
                patch('jarvis.app_catalog.process_identity') as identity:
            result = validate_capture_target(target)

        self.assertIn('changed processes', result)
        identity.assert_not_called()

    def test_chrome_target_rejects_hidden_or_minimized_window_before_process_lookup(self):
        target = CaptureTarget(10, 'Test page', 42,
                               r'C:\Apps\Chrome\chrome.exe', 'chrome')
        for visible, iconic, expected in [
                (False, False, 'hidden'),
                (True, True, 'minimized')]:
            with self.subTest(expected=expected), \
                    patch('win32gui.IsWindow', return_value=True), \
                    patch('win32gui.IsWindowVisible', return_value=visible), \
                    patch('win32gui.IsIconic', return_value=iconic), \
                    patch('win32process.GetWindowThreadProcessId') as process_id:
                result = validate_capture_target(target)

            self.assertIn(expected, result)
            process_id.assert_not_called()

    def test_worker_returns_capture_with_local_interpretation(self):
        frame = CaptureFrame(1, 1, b'\x10\x20\x30', 1.0)
        observation = CaptureObservation(frame, 'STATE: READY', 'READY')
        validate = Mock(return_value=None)
        worker = CaptureWorker(capture=Mock(return_value=frame), validate=validate,
                               interpret=Mock(return_value=observation), interval=10)

        worker.start(123)
        try:
            result = worker.messages.get(timeout=2)
        finally:
            worker.stop()
            worker._thread.join(1)

        self.assertEqual(result, observation)
        self.assertEqual(validate.call_count, 3)

    def test_worker_skips_ocr_for_unchanged_frames(self):
        frame = CaptureFrame(1, 1, b'\x10\x20\x30', 1.0)
        observation = CaptureObservation(frame, 'STATE: READY', 'READY')
        second_capture = Event()
        capture_count = []

        def capture(_hwnd):
            capture_count.append(1)
            if len(capture_count) == 2:
                second_capture.set()
            return frame

        interpret = Mock(return_value=observation)
        worker = CaptureWorker(capture=capture, validate=lambda _hwnd: None,
                               interpret=interpret, interval=0.01)
        worker.start(123)
        try:
            self.assertEqual(worker.messages.get(timeout=2), observation)
            self.assertTrue(second_capture.wait(1))
        finally:
            worker.stop()
            worker._thread.join(1)

        self.assertEqual(len(capture_count), 2)
        interpret.assert_called_once_with(frame)

    def test_only_visible_demo_window_owned_by_this_process_is_valid(self):
        with patch('win32gui.IsWindow', return_value=True), \
                patch('win32gui.GetWindowText', return_value=DEMO_WINDOW_TITLE), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, os.getpid())), \
                patch('win32gui.IsWindowVisible', return_value=True), \
                patch('win32gui.IsIconic', return_value=False):
            self.assertIsNone(validate_demo_window(123))

    def test_foreign_window_is_rejected_before_visibility_check(self):
        with patch('win32gui.IsWindow', return_value=True), \
                patch('win32gui.GetWindowText', return_value=DEMO_WINDOW_TITLE), \
                patch('win32process.GetWindowThreadProcessId', return_value=(1, os.getpid() + 1)), \
                patch('win32gui.IsWindowVisible') as visible:
            result = validate_demo_window(123)

        self.assertIn('another process', result)
        visible.assert_not_called()
