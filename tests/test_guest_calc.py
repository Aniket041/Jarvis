import io
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jarvis import guest_calc as calc, guest_documents, sandbox_monitor as monitor
from jarvis.freefall import ElementTable
from jarvis.screen_plan import PlanError


class CalcTests(unittest.TestCase):
    def test_installer_diagnostic_only_reports_known_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'installer.log'
            self.assertEqual(calc.installer_failure(log), calc.INSTALL_ERRORS[1603])
            for encoding in ('utf-16', 'utf-8'):
                log.write_text('Action ended 10:13:04: InstallFiles. Return value 3.\n'
                               'Action ended 10:13:04: ADMIN. Return value 3.', encoding=encoding)
                self.assertEqual(calc.installer_failure(log), calc.DETAILS['InstallFiles'])
                log.write_text('Error 1309. Private content\n', encoding=encoding)
                result = calc.installer_failure(log)
                self.assertEqual(result, calc.DETAILS['1309'])
                watch = monitor.runner.CalcWatch(Mock())
                watch.checkpoint(calc.EXTRACTING)
                self.assertTrue(watch.expired(result.encode()))
                self.assertEqual(watch.failure, result)
            log.write_text('Action ended 10:13:04: Unknown. Return value 3.\nError 9999.')
            self.assertEqual(calc.installer_failure(log), calc.INSTALL_ERRORS[1603])

    def test_calc_dvd_is_checked_before_guest_boot(self):
        runner = monitor.runner
        with tempfile.TemporaryDirectory() as folder, patch.object(runner, 'vbox') as vbox:
            dvd = Path(folder) / 'calc.iso'
            dvd.write_bytes(b'wrong media')
            with patch.object(runner, 'CALC_MEDIA', dvd), self.assertRaisesRegex(ValueError, 'hash mismatch'):
                runner.run_script('', cancel=threading.Event(), password=b'', visible=True,
                                  desktop_wait=True, calc=True, preflight=Mock())
            vbox.assert_not_called()

    def test_package_mismatch_never_extracts(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(calc.subprocess, 'Popen') as run:
            package = Path(folder) / 'bad.msi'
            package.write_bytes(b'changed')
            with patch.object(calc, 'PACKAGE', package), self.assertRaises(ValueError):
                calc.prepare(Path(folder))
            run.assert_not_called()

    def test_installer_reports_timeout_before_bounded_cleanup(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(calc, 'verify'), \
                patch.object(calc.subprocess, 'Popen') as launch, redirect_stdout(io.StringIO()) as log:
            process = launch.return_value
            process.wait.side_effect = [calc.subprocess.TimeoutExpired('installer', calc.EXTRACT_SECONDS), 1]
            with self.assertRaises(calc.subprocess.TimeoutExpired):
                calc.prepare(Path(folder))
            self.assertEqual(log.getvalue().splitlines(), [calc.EXTRACTING, calc.STARTED, calc.TIMEOUT])
            process.kill.assert_called_once()
            self.assertEqual([c.kwargs['timeout'] for c in process.wait.call_args_list], [480, 5])
            for channel in ('stdin', 'stdout', 'stderr'):
                self.assertEqual(launch.call_args.kwargs[channel], calc.subprocess.DEVNULL)

    def test_installer_success_requires_executable(self):
        for code, exists, outcome in [(1625, False, calc.INSTALL_ERRORS[1625]),
                                      (0, False, calc.MISSING), (0, True, calc.EXTRACTED)]:
            with tempfile.TemporaryDirectory() as folder, patch.object(calc, 'verify'), \
                    patch.object(calc.subprocess, 'Popen') as launch, redirect_stdout(io.StringIO()) as log:
                def wait(timeout):
                    if exists:
                        program = Path(folder) / 'JarvisCalcPreview/program'
                        program.mkdir()
                        (program / 'scalc.exe').touch()
                    return code
                launch.return_value.wait.side_effect = wait
                if exists:
                    calc.prepare(Path(folder))
                else:
                    with self.assertRaises(RuntimeError):
                        calc.prepare(Path(folder))
                self.assertEqual(log.getvalue().splitlines()[-1], outcome)

    def test_host_deadline_only_applies_during_extraction(self):
        notify = Mock()
        watch = monitor.runner.CalcWatch(notify)
        with patch.object(monitor.runner.time, 'monotonic', side_effect=[100, 130, 410, 589, 590]):
            self.assertFalse(watch.expired(b''))
            watch.checkpoint(calc.EXTRACTING)
            self.assertFalse(watch.expired(b''))
            notify.assert_called_once()
            self.assertFalse(watch.expired(b''))
            self.assertFalse(watch.expired(b''))
            self.assertTrue(watch.expired(b''))
            self.assertIn('490 seconds', watch.failure)
        watch = monitor.runner.CalcWatch(notify)
        watch.checkpoint(calc.EXTRACTING)
        watch.checkpoint(calc.EXTRACTED)
        self.assertFalse(watch.expired(b''))

    def test_calc_requires_individual_visible_review(self):
        for visible, documents in [(False, False), (True, True)]:
            with self.assertRaises(ValueError):
                monitor.SimulationRequest(visible, documents=documents, calc=True)
        request = monitor.SimulationRequest(True, calc=True)
        source, visible = request.consume()
        self.assertTrue(visible)
        self.assertIn('run(calc=True)', source)
        self.assertLess(len(source.encode()), 200000)
        compile(source, 'guest', 'exec')
        with self.assertRaises(ValueError):
            request.consume()

    def test_packed_sales_workflow_without_installed_jarvis(self):
        # Load exactly the zip received by the guest, replacing the VM entry point
        # and external spreadsheet process only. Never launch an app on the host.
        source = monitor.guest_source(calc=True, sales=True)
        prelude, separator, _ = source.partition('    exec(')
        self.assertTrue(separator)
        probe = """
    from jarvis import guest_calc
    from unittest.mock import patch
    def convert(command, **kw):
        assert kw['timeout'] == 90 and kw['check']
        assert '--headless' in command
        assert Path(command[-1]).is_file()
        folder = Path(command[command.index('--outdir') + 1])
        (folder/'sales.csv').write_text('Region,Units,Revenue (INR)\\nEast,8,185.75\\nWest,9,245.25\\nTotal,17,431\\n')
    with patch.object(guest_calc.subprocess, 'run', side_effect=convert) as invoke:
        guest_calc.check_report(Path(tmp))
        invoke.assert_called_once()
"""
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / 'offline_probe.py'
            script.write_text(prelude + probe, encoding='utf-8')
            result = subprocess.run([sys.executable, '-I', '-S', str(script)], cwd=folder,
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-2:], [calc.REPORT_START, calc.REPORT_OK])

    def test_sample_export_requires_exact_rows_and_totals(self):
        csv = b'Region,Units,Revenue (INR)\nEast,8,185.75\nWest,9,245.25\nTotal,17,431\n'
        calc.verify_export(csv)
        calc.verify_export(csv.replace(b'431', b'"431,00"'))
        for invalid in (csv.replace(b'431', b'430'), csv.replace(b'East', b'West'),
                        csv.replace(b'17', b'18'), csv + b'Extra,0,0\n', b''):
            with self.assertRaises(ValueError):
                calc.verify_export(invalid)

    def test_sales_and_cell_runs_are_independent(self):
        with self.assertRaises(ValueError):
            monitor.SimulationRequest(True, sales=True)
        with patch('jarvis.sample_report.sample_page', side_effect=ValueError('changed')):
            source, _ = monitor.SimulationRequest(True, calc=True).consume()
            self.assertIn('run(calc=True)', source)
            with self.assertRaisesRegex(ValueError, 'changed'):
                monitor.SimulationRequest(True, calc=True, sales=True)
        setup = [*calc.STAGES[:2], calc.EXTRACTING, calc.STARTED, calc.EXTRACTED]
        with patch.object(monitor.runner, 'run_script') as run:
            for checks, success in (([calc.REPORT_PROMPT, calc.LAUNCH_ACK, calc.REPORT_START, calc.REPORT_OK], True),
                                    ([calc.REPORT_PROMPT, calc.REPORT_START, calc.REPORT_OK], False),
                                    ([calc.REPORT_START], False), (calc.STAGES[2:], False)):
                request = monitor.SimulationRequest(True, calc=True, sales=True)
                run.return_value = dict(status='passed', cleanup_ok=True,
                                        output='\n'.join([*setup, *checks, monitor.PASS]))
                result = monitor.run_check(b'', threading.Event(), Mock(), request=request)
                self.assertEqual('passed' in result, success)
                self.assertIn('run(calc=True, sales=True)', run.call_args.args[0])

    def test_only_full_calc_report_and_reset_pass(self):
        lines = [*calc.STAGES[:2], calc.EXTRACTING, calc.STARTED, calc.EXTRACTED,
                 calc.PROMPT, calc.LAUNCH_ACK, *calc.STAGES[3:], monitor.PASS]
        with patch.object(monitor.runner, 'run_script') as run, patch.object(monitor, 'guest_source', return_value='test'):
            for output, reset, passed in [(lines, True, True), (lines, False, False),
                                          ([*lines[:5], calc.REPORT_START, calc.REPORT_OK, monitor.PASS], True, False),
                                          (lines[:-2] + [monitor.PASS], True, False),
                                          ([*guest_documents.STAGES, monitor.PASS], True, False)]:
                run.return_value = dict(status='passed', cleanup_ok=reset, output='\n'.join(output))
                reply = monitor.run_check(b'', threading.Event(), Mock(),
                    request=monitor.SimulationRequest(True, calc=True))
                self.assertEqual('passed' in reply, passed)
                self.assertTrue(run.call_args.kwargs['calc'])

    def test_desktop_relay_distinguishes_launch_and_processing_timeouts(self):
        for opened in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch.object(guest_documents, 'time') as clock, \
                    redirect_stdout(io.StringIO()) as log:
                root = Path(tmp)
                clock.monotonic.side_effect = [0, 1, 89, 91, 210]
                def start(_):
                    if opened:
                        token = (root/'Check Calc.cmd').read_text().split()[-1]
                        (root/(token+'.tmp')).write_text('not for the monitor')
                clock.sleep.side_effect = start
                with self.assertRaises(RuntimeError):
                    guest_documents.relay(root, root, calc=True)
                expected = ([calc.LAUNCH_ACK, calc.DESKTOP_TIMEOUT] if opened
                            else [guest_documents.FAILURES[7]])
                self.assertEqual(log.getvalue().splitlines(), [calc.PROMPT, *expected])
                self.assertFalse((root/'Check Calc.cmd').exists())

    def test_sales_and_cell_relay_open_only_the_requested_check(self):
        doc = guest_documents
        for sales in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch.dict(doc.os.environ, USERPROFILE=tmp, USERNAME='JarvisTest'), \
                    patch.object(doc, 'sys', executable=r'D:\runtime\python.exe') as runtime, \
                    patch.object(doc, 'outside_console', return_value=False), patch.object(doc, 'ct') as api, \
                    patch.object(doc, 'time') as clock, patch.object(calc, 'check') as cell, \
                    patch.object(calc, 'check_report') as export, redirect_stdout(io.StringIO()) as log:
                root = Path(tmp)
                stages = calc.SALES_STAGES if sales else calc.STAGES
                api.windll.shell32.IsUserAnAdmin.return_value = False
                clock.monotonic.return_value = 0
                selected, other = (export, cell) if sales else (cell, export)
                selected.side_effect = lambda _: print(*stages[3:], sep='\n')
                def launch(_):
                    script = root/('Check Sales.cmd' if sales else 'Check Calc.cmd')
                    runtime.argv = script.read_text().split()[-3:]
                    doc.run(calc=True, sales=sales)
                clock.sleep.side_effect = launch
                doc.relay(root, root, calc=True, sales=sales)
                selected.assert_called_once_with(root)
                other.assert_not_called()
                self.assertEqual(log.getvalue().splitlines(), [stages[2], calc.LAUNCH_ACK, *stages[3:]])
                self.assertFalse(list(root.iterdir()))

    def test_conversion_failure_reports_fixed_stage_without_raw_data(self):
        sample = (Path(__file__).resolve().parents[1]/'fixtures/sample_sales.html').read_bytes()
        for reason in (1, 2, 3, 4, 5, 6, 7):
            def convert(cmd, **kwargs):
                destination = Path(cmd[cmd.index('--outdir')+1])/'sales.csv'
                if reason == 1:
                    raise FileNotFoundError('private')
                if reason in (3, 4, 7):
                    destination.write_bytes(b'Region,Units,Revenue (INR)\nEast,8,185.75\nWest,9,245.25\nTotal,17,431\n')
                if reason in (2, 4):
                    raise subprocess.TimeoutExpired('private', 90)
                if reason == 3:
                    destination.write_bytes(b'private')
                if reason == 6:
                    raise subprocess.CalledProcessError(1, 'private')
                if reason == 7:
                    Path(cmd[-1]).write_bytes(b'changed')
            with self.subTest(reason=reason), patch.object(calc.pkgutil, 'get_data', return_value=sample), \
                    patch.object(calc.subprocess, 'run', side_effect=convert), redirect_stdout(io.StringIO()) as log:
                with self.assertRaises(RuntimeError):
                    calc.check_report(Path('fake'))
                self.assertEqual(log.getvalue().splitlines(), [calc.REPORT_START, calc.REPORT_ERRORS[reason]])

    def test_disposable_preview_rejects_movement_and_changed_file(self):
        ET.fromstring(calc.WORKBOOK)
        for case in ['unchanged', 'moved', 'modified', 'after_move', 'rescaled', 'replaced', 'closed']:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder, \
                    patch.object(calc.tempfile, 'mkdtemp', return_value=folder), \
                    patch.object(calc.subprocess, 'Popen') as launch, \
                    patch.object(calc.guest_grid, 'read_cell_pair', return_value=(1, 2)), \
                    patch.object(calc.guest_grid, 'preview_cell') as simulate, \
                    patch.object(guest_documents, 'observe') as observe, redirect_stdout(io.StringIO()) as log:
                def observation(marker, diagnose, *, calc):
                    self.assertTrue(calc)
                    x = 20 if case == 'moved' and observe.call_count > 1 else 0
                    dpi, pid = 96, 2
                    if observe.call_count == 3:
                        if case == 'modified':
                            (Path(folder) / (marker + '.fods')).write_bytes(b'changed')
                        if case == 'closed':
                            return None
                        if case == 'after_move':
                            x = 20
                        if case == 'rescaled':
                            dpi = 120
                        if case == 'replaced':
                            pid = 3
                    frame = SimpleNamespace(width=800, height=600, origin=(x, 0), dpi=dpi, captured_at=time.time())
                    return (1, pid, marker), SimpleNamespace(frame=frame, elements=ElementTable('guest', 1, 800, 600, {}))
                observe.side_effect = observation
                if case == 'unchanged':
                    calc.check(Path(folder))
                    simulate.assert_called_once_with(1, 2)
                    self.assertEqual(log.getvalue().splitlines(), list(calc.STAGES[3:]))
                else:
                    with self.assertRaises(PlanError if case == 'moved' else RuntimeError):
                        calc.check(Path(folder))
                    simulate.assert_not_called()
                self.assertIn('--view', launch.call_args.args[0])
