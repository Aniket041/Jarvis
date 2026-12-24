import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis import sandbox_monitor as monitor
from jarvis import windows_runner as runner


class MonitorTests(TestCase):
    def test_idle_request_restored_on_success_and_error(self):
        for error in (False, True):
            state = Mock(return_value=0x80000000)
            notify = Mock()
            def work():
                with monitor.awake_for_test(notify, state):
                    state.assert_called_once_with(0x80000001)
                    if error:
                        raise RuntimeError('cancelled')
            if error:
                with self.assertRaises(RuntimeError):
                    work()
            else:
                work()
            self.assertEqual(state.call_count, 2)
            state.assert_called_with(0x80000000)
            notify.assert_not_called()

    def test_unavailable_idle_request_does_not_modify_previous_state(self):
        state, notify = Mock(return_value=0), Mock()
        with monitor.awake_for_test(notify, state):
            self.assertIn('unavailable', notify.call_args.args[0])
        state.assert_called_once_with(0x80000001)

    def test_deferred_review_needs_stable_readiness_and_expires(self):
        wait = monitor.ReviewWait(30)
        self.assertEqual(wait.observe([], 31), 'checking')
        self.assertEqual(wait.observe([], 35), 'checking')
        self.assertEqual(wait.observe(['Low RAM. Free 1 MB more'], 36), 'waiting')
        self.assertEqual(wait.observe([], 50), 'checking')
        self.assertEqual(wait.observe([], 55), 'ready')
        self.assertEqual(wait.observe([], 630), 'expired')
        self.assertEqual(wait.observe(['Low RAM. Free 1 MB more'], 635), 'expired')
        for issues in (['Low RAM.', 'Requires recovery'], ['Check VirtualBox']):
            self.assertEqual(monitor.ReviewWait(0).observe(issues, 1), 'blocked')

    def test_late_green_reading_does_not_extend_approval(self):
        cancel = threading.Event()
        with (patch.object(monitor, 'inspect_guest', return_value=('', [])),
              patch.object(monitor.time, 'monotonic', side_effect=[100, 161])):
            with self.assertRaisesRegex(monitor.StartupBlocked, 'expired'):
                monitor.require_ready(cancel)

    def test_review_can_open_when_only_memory_is_low(self):
        low = 'Low RAM. Free 402 MB more (4608 MB required)'
        state, message = monitor.review_state([low])
        self.assertEqual(state, 'normal')
        self.assertIn('402 MB', message)
        self.assertIn('60 seconds', message)
        self.assertEqual(monitor.review_state([])[0], 'normal')
        for issue in ('Recovery required', 'Runtime media missing', 'Invalid VM memory allocation',
                      'Requires powered-off isolated baseline', 'Unknown error'):
            for issues in ([issue], [low, issue], [issue, low]):
                self.assertEqual(monitor.review_state(issues)[0], 'disabled')

    def test_ram_wait_after_approval_rechecks_all_conditions(self):
        low = ('', ['Low RAM. Free 397 MB more (4608 MB required)'])
        cancel = Mock()
        cancel.wait.return_value = False
        with patch.object(monitor, 'inspect_guest', side_effect=[low, ('', [])]):
            monitor.require_ready(cancel, Mock())
            cancel.wait.assert_called_once_with(3)
        with patch.object(monitor, 'inspect_guest', side_effect=[low, ('', ['Recovery required'])]):
            with self.assertRaisesRegex(monitor.StartupBlocked, 'Recovery required'):
                monitor.require_ready(cancel, Mock())
        with patch.object(monitor, 'inspect_guest', return_value=low):
            cancel.wait.return_value = True
            with self.assertRaisesRegex(monitor.StartupBlocked, 'Cancelled'):
                monitor.require_ready(cancel)
            with patch.object(monitor.time, 'monotonic', side_effect=[0, 61]):
                with self.assertRaisesRegex(monitor.StartupBlocked, '397 MB'):
                    monitor.require_ready(cancel)

    def test_guest_transfer_can_finish_after_old_limit(self):
        with (patch.object(runner.subprocess, 'Popen') as launch,
              patch.object(runner.time, 'monotonic', side_effect=[0, 21, 31])):
            proc = launch.return_value.__enter__.return_value
            proc.poll.side_effect = [None, None, 0, 0]
            proc.returncode = 0
            notify = Mock()
            cancel = Mock()
            cancel.is_set.return_value = cancel.wait.return_value = False
            self.assertEqual(runner.stage_test('src', 'dst', [], b'fixture', cancel, notify), 'staged')
            notify.assert_called_once()
            proc.kill.assert_not_called()
            proc.stdin.write.assert_called_once_with(b'fixture')
            self.assertNotIn(b'fixture', launch.call_args.args[0])

    def test_guest_transfer_stops_on_timeout_or_cancel(self):
        for stop, expected in [(True, 'cancelled'), (False, 'stage_timeout')]:
            with (patch.object(runner.subprocess, 'Popen') as launch,
                  patch.object(runner.time, 'monotonic', side_effect=[0, 90])):
                proc = launch.return_value.__enter__.return_value
                proc.poll.return_value = None
                cancel = Mock()
                cancel.is_set.return_value = False
                cancel.wait.return_value = stop
                self.assertEqual(runner.stage_test('src', 'dst', [], b'', cancel, Mock()), expected)
                proc.kill.assert_called_once()

    def test_transfer_error_requires_verified_reset(self):
        report = dict(status='failed', cleanup_ok=True, failure_stage='stage_timeout')
        with (patch.object(runner, 'run_script', return_value=report),
              patch.object(monitor, 'guest_source', return_value='fixture')):
            def check():
                return monitor.run_check(b'', threading.Event(), Mock(),
                                         request=monitor.SimulationRequest(True, documents=True))
            self.assertIn('before test started', check())
            report['cleanup_ok'] = False
            self.assertEqual(check(), 'Recovery required')

    def test_document_failure_reports_only_known_diagnostic(self):
        doc = monitor.guest_documents
        lines = [*doc.STAGES[:3], doc.INVENTORY[0], doc.STAGES[3], doc.FAILURES[0], 'private data']
        with (patch.object(monitor, 'guest_source', return_value='fixture'),
              patch.object(runner, 'run_script', return_value=dict(
                  status='failed', cleanup_ok=True, output='\n'.join(lines)))):
            result = monitor.run_check(b'', threading.Event(), Mock(),
                                       request=monitor.SimulationRequest(True, documents=True))
        self.assertIn(doc.FAILURES[0], result)
        self.assertNotIn('private data', result)

    def test_document_bundle_is_opt_in_and_rejects_host_runtime(self):
        with self.assertRaises(ValueError):
            monitor.SimulationRequest(False, documents=True)
        source = monitor.guest_source(documents=True)
        self.assertLess(len(source.encode()), 200000)
        self.assertNotIn('jarvis.guest_documents', monitor.guest_source())
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-'], input=source,
                                capture_output=True, text=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Guest runtime required', result.stderr)
        self.assertNotIn('Notepad launched', result.stdout)

    def test_document_report_requires_all_stages_and_known_inventory(self):
        stages = monitor.guest_documents.STAGES
        output = [*stages[:3], monitor.guest_documents.INVENTORY[0], *stages[3:], monitor.PASS]
        with (patch.object(monitor, 'guest_source', return_value='fixture'),
              patch.object(runner, 'run_script') as run):
            waiting = 'Waiting - ' + monitor.guest_documents.FAILURES[1]
            delayed = output[:5] + [waiting] + output[5:]
            for lines, passed in [(output, True), (delayed, True), (output[:-2] + [monitor.PASS], False),
                                  ([*stages, monitor.PASS], False), ([*monitor.STAGES, monitor.PASS], False)]:
                run.return_value = dict(status='passed', cleanup_ok=True, output='\n'.join(lines))
                result = monitor.run_check(b'', threading.Event(), Mock(),
                    request=monitor.SimulationRequest(True, documents=True))
                self.assertEqual('passed' in result, passed)

    def test_pinned_snapshot_name_must_belong_to_same_node(self):
        for suffix in ('', '-1', '-1-2'):
            node = f'SnapshotUUID{suffix}="{runner.SNAPSHOT_UUID}"\n'
            name = f'SnapshotName{suffix}="{runner.SNAPSHOT_NAME}"\n'
            with patch.object(runner, 'vbox', return_value=node + name) as listing:
                self.assertEqual(runner.baseline(), runner.SNAPSHOT_UUID)
                for invalid in (node + node + name, node + name.replace('Name', 'Name-3'), name):
                    listing.return_value = invalid
                    with self.assertRaises(ValueError):
                        runner.baseline()

    def test_bundle_is_single_use_and_cancellation_is_final(self):
        with patch.object(monitor, 'guest_source', return_value='fixed'):
            request = monitor.SimulationRequest(True)
            self.assertEqual(request.consume(), ('fixed', True))
            cancelled = monitor.SimulationRequest(False)
            cancelled.discard()
            modified = monitor.SimulationRequest(True)
            modified._source = 'changed'
            with patch.object(runner, 'run_script') as run:
                for invalid in (request, cancelled, modified):
                    with self.assertRaises(ValueError):
                        monitor.run_check(b'', threading.Event(), Mock(), request=invalid)
                run.assert_not_called()

    def test_emergency_requires_owned_running_clone(self):
        current = (f'UUID="{runner.VM}"\nCurrentSnapshotUUID="{runner.SNAPSHOT_UUID}"\n'
                   'VMState="running"')
        request = threading.Event()
        request.set()
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp)/'marker'
            for state, record, allowed in (
                (current, runner.SNAPSHOT_UUID, True),
                (current, 'other', False),
                (current.replace('running', 'poweroff'), runner.SNAPSHOT_UUID, False),
                (current.replace(runner.VM, 'other'), runner.SNAPSHOT_UUID, False),
                (current.replace(runner.SNAPSHOT_UUID, 'other'), runner.SNAPSHOT_UUID, False),
            ):
                marker.write_text(record)
                cancel = threading.Event()
                with patch.object(runner, 'vbox', return_value=state) as vbox:
                    runner.emergency_watch(request, threading.Event(), marker, cancel, Mock())
                    self.assertTrue(cancel.is_set())
                    self.assertEqual(vbox.call_count, 2 if allowed else 1)
                    if allowed:
                        vbox.assert_called_with('controlvm', runner.VM, 'poweroff', timeout=20)

    def test_login_failure_is_sanitized_and_blocks_test(self):
        account = b'guest\\JarvisTest'
        notify = Mock()
        runner.verify_guest_identity(Mock(returncode=0, stdout=account), notify)
        notify.assert_not_called()
        for code, output, error, expected in [
            (1, b'', b'private VERR_AUTHENTICATION_FAILURE', 'authentication failed'),
            (1, b'', b'Logon failure: unknown user name or bad password', 'authentication failed'),
            (1, b'', b'private connection error', 'Guest Control'),
            (0, account + b' S-1-5-32-544', b'', 'administrator'),
            (0, b'other', b'', 'Unexpected'),
        ]:
            with self.assertRaises(RuntimeError):
                runner.verify_guest_identity(Mock(returncode=code, stdout=output, stderr=error), notify)
            message = notify.call_args.args[0]
            self.assertIn(expected, message)
            self.assertNotIn('private', message)

    def test_visible_and_headless_use_same_guest_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'.cache/execution').mkdir(parents=True)
            media = root/'empty'
            media.touch()
            with (patch.object(runner, 'ROOT', root),
                  patch.object(runner, 'ExecutionJournal'),
                  patch.object(runner, 'MEDIA', media),
                  patch.object(runner, 'MEDIA_HASH', runner.hashlib.sha256(b'').hexdigest()),
                  patch.object(runner, 'baseline', return_value='fixture'),
                  patch.object(runner, 'restore') as reset,
                  patch.object(monitor, 'require_ready') as ready,
                  patch.object(monitor, 'guest_source', return_value='fixture'),
                  patch.object(runner, 'wait_for_service', return_value=None),
                  patch.object(runner, 'vbox') as vbox):
                for options, mode in [({}, 'headless'), ({'visible': True}, 'gui')]:
                    result = monitor.run_check(b'', threading.Event(), Mock(), request=monitor.SimulationRequest(options.get('visible', False)))
                    self.assertEqual(result, 'Cancelled and reset')
                    vbox.assert_any_call('startvm', runner.VM, '--type', mode, timeout=180)
                    ready.assert_called_once()
                    self.assertEqual(reset.call_count, 2)
                    vbox.reset_mock()
                    ready.reset_mock()
                    reset.reset_mock()
                with self.assertRaises(ValueError):
                    monitor.run_check(b'', threading.Event(), Mock(), request=monitor.SimulationRequest('false'))
                vbox.assert_not_called()

    def test_status_retry_is_bounded_and_cancellable(self):
        cancel = Mock()
        cancel.is_set.return_value = False
        ready = 'GuestAdditionsFacility_VirtualBox System Service=50,'
        error = RuntimeError('The object is not ready')
        with patch.object(runner, 'vbox', side_effect=[error, ready]):
            self.assertEqual(runner.wait_for_service(cancel, Mock()), ready)
        for fault, attempts in ((error, 4), (RuntimeError('Unknown guest'), 1)):
            with patch.object(runner, 'vbox', side_effect=fault) as read:
                with self.assertRaises(RuntimeError):
                    runner.wait_for_service(cancel, Mock())
                self.assertEqual(read.call_count, attempts)
        cancel.is_set.side_effect = [False, True, True]
        with patch.object(runner, 'vbox', side_effect=error) as read:
            self.assertIsNone(runner.wait_for_service(cancel, Mock()))
            self.assertEqual(read.call_count, 1)

    def test_retry_reset_only_on_same_stopped_guest(self):
        for state, snapshot, allowed in [('aborted', 'fixture', True),
                                         ('running', 'fixture', False),
                                         ('poweroff', 'changed', False)]:
            info = f'UUID="{runner.VM}"\nCurrentSnapshotUUID="{snapshot}"\nVMState="{state}"'
            with (self.subTest(state=state), patch.object(runner.time, 'sleep'),
                  patch.object(runner, 'info', return_value=info),
                  patch.object(runner, 'baseline', return_value='fixture'),
                  patch.object(runner, 'restore', side_effect=[RuntimeError(), None]) as reset):
                if allowed:
                    runner.reset_after_run('fixture', Mock())
                    self.assertEqual(reset.call_count, 2)
                else:
                    with self.assertRaises(RuntimeError):
                        runner.reset_after_run('fixture', Mock())
                    self.assertEqual(reset.call_count, 1)

    def test_packaged_simulation_without_site_packages(self):
        source = monitor.guest_source()
        self.assertLess(len(source.encode()), 200000)
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-'], input=source,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [*monitor.STAGES, monitor.PASS])

    def test_preflight_blocks_low_memory_or_unsafe_guest(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp)/'fixture'
            media.touch()
            raw = 'memory=4096\ncpus=3\nVMState="poweroff"'
            with (patch.object(runner, 'vbox', return_value=raw),
                  patch.object(runner, 'MEDIA', media),
                  patch.object(monitor, 'MARKER', Path(tmp)/'pending'),
                  patch.object(monitor, 'memory_mb', return_value=4608) as ram,
                  patch.object(monitor, 'isolation_issues', return_value=[]) as issues):
                monitor.require_ready()
                ram.return_value = 4096
                with self.assertRaises(ValueError):
                    monitor.require_ready()
                ram.return_value = 5000
                issues.return_value = ['network']
                with self.assertRaises(ValueError):
                    monitor.require_ready()
                issues.return_value = []
                monitor.MARKER.touch()
                with self.assertRaises(ValueError):
                    monitor.require_ready()

    def test_success_requires_result_and_reset(self):
        report = dict(status='passed', output='\n'.join((*monitor.STAGES, monitor.PASS)), cleanup_ok=True)
        with (patch.object(runner, 'run_script', return_value=report),
              patch.object(monitor, 'guest_source', return_value='fixture')):
            def check():
                return monitor.run_check(b'', threading.Event(), Mock(), request=monitor.SimulationRequest(False))
            self.assertIn('passed', check())
            report['output'] = monitor.PASS
            self.assertIn('failed', check())
            report.update(output=monitor.PASS, cleanup_ok=False)
            self.assertIn('Recovery', check())

    def test_cancel_during_restore_prevents_boot_and_resets(self):
        cancel = threading.Event()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'.cache/execution').mkdir(parents=True)
            media = root/'empty'
            media.touch()
            with (patch.object(runner, 'ROOT', root),
                  patch.object(runner, 'ExecutionJournal'),
                  patch.object(runner, 'MEDIA', media),
                  patch.object(runner, 'MEDIA_HASH', runner.hashlib.sha256(b'').hexdigest()),
                  patch.object(runner, 'baseline', return_value='fixture'),
                  patch.object(runner, 'restore', side_effect=lambda _: cancel.set()) as reset,
                  patch.object(runner, 'vbox') as vbox):
                result = runner.run_script('', cancel=cancel, password=b'', preflight=Mock())
                self.assertEqual(result['status'], 'cancelled')
                self.assertTrue(result['cleanup_ok'])
                self.assertEqual(reset.call_count, 2)
                vbox.assert_not_called()
                self.assertFalse((root/'.cache/execution/windows-active').exists())
