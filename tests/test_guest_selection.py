import base64
import io
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from jarvis import guest_selection as sel, sandbox_monitor as monitor


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.start = sel.Observation((7, 8, 9, 'fixture'), (500, 320, (0, 0), 120), 'Draft', (3, 3), 7)

    def test_select_and_restore_once(self):
        current = self.start
        writes = []

        def apply(span):
            nonlocal current
            writes.append(span)
            current = replace(current, span=span)

        with redirect_stdout(io.StringIO()) as output:
            trial = sel.Trial(self.start)
            trial.run(lambda: current, apply)
            with self.assertRaises(sel.SelectionError):
                trial.run(lambda: current, apply)
        self.assertEqual(writes, [(0, 6), (3, 3)])
        self.assertEqual(current, self.start)
        self.assertEqual(output.getvalue().splitlines(), list(sel.STAGES[5:]))

    def test_interruptions_stop_without_corrective_write(self):
        chosen = replace(self.start, span=sel.PREFIX)
        expected = [self.start, chosen, chosen, self.start, self.start]
        for index in range(len(expected)):
            for field in (dict(tick=9), dict(target=(9,)), dict(geometry=(501, 320, (0, 0), 120)),
                          dict(control='Other'), dict(span=(2, 10))):
                with self.subTest(index=index, field=field), redirect_stdout(io.StringIO()) as log:
                    values = list(expected)
                    values[index] = replace(values[index], **field)
                    write = Mock()
                    with self.assertRaises(sel.SelectionError):
                        sel.Trial(self.start).run(Mock(side_effect=values), write)
                    self.assertEqual(write.call_count, (0, 1, 1, 2, 2)[index])
                    self.assertNotIn(sel.STAGES[-1], log.getvalue())

    def test_no_retry_on_timeout_or_unknown_caret(self):
        write = Mock(side_effect=TimeoutError)
        trial = sel.Trial(self.start)
        with self.assertRaises(TimeoutError):
            trial.run(lambda: self.start, write)
        with self.assertRaises(sel.SelectionError):
            trial.run(lambda: self.start, write)
        for span in ((1, 3), (65535, 65535), (-1, -1), (True, True)):
            with self.assertRaises(sel.SelectionError):
                sel.Trial(replace(self.start, span=span)).run(lambda: self.start, write)
        with patch.object(sel.time, 'monotonic', side_effect=[1, 11]):
            with self.assertRaises(sel.SelectionError):
                sel.Trial(self.start).run(lambda: self.start, write)
        write.assert_called_once_with((0, 6))

    def test_process_and_runtime_boundaries(self):
        self.assertTrue(sel.notepad_image(r'C:\Windows\System32\notepad.exe'))
        self.assertTrue(sel.notepad_image(
            r'C:\Program Files\WindowsApps\Microsoft.WindowsNotepad_11.2.0_x64__8wekyb3d8bbwe\Notepad\Notepad.exe'))
        for image in (r'D:\windows\System32\notepad.exe', r'C:\temp\notepad.exe',
                      r'C:\Windows\System32\notepad.exe.bak'):
            self.assertFalse(sel.notepad_image(image))
        with self.assertRaises(sel.SelectionError):
            sel.run(None, None)

    def test_bundle_requires_explicit_visible_selection(self):
        for documents, visible, calc in ((False, True, False), (True, False, False), (True, True, True)):
            with self.assertRaises(ValueError):
                monitor.SimulationRequest(visible, documents=documents, calc=calc, selection=True)
        for selected in (True, False):
            request = monitor.SimulationRequest(True, documents=True, selection=selected)
            source, _ = request.consume()
            self.assertLess(len(source.encode()), 200000)
            data = re.search(r"b64decode\('([^']+)'\)", source)[1]
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(data))) as archive:
                self.assertEqual('jarvis/guest_selection.py' in archive.namelist(), selected)
            self.assertEqual('run(selection=True)' in source, selected)
            if selected:
                with tempfile.TemporaryDirectory() as tmp:
                    script = Path(tmp)/'host_test.py'
                    script.write_text(source, encoding='utf-8')
                    result = subprocess.run([sys.executable, '-I', '-S', str(script)], cwd=tmp,
                                            capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Guest runtime required', result.stderr)

    def test_monitor_requires_readback_restoration_and_reset(self):
        complete = [*sel.STAGES[:3], sel.doc.INVENTORY[0], *sel.STAGES[3:], monitor.PASS]
        with patch.object(monitor.runner, 'run_script') as runner, patch.object(monitor, 'guest_source', return_value='fixture'):
            for lines, reset, ok in ((complete, True, True), (complete, False, False),
                                     (complete[:-3]+[monitor.PASS], True, False),
                                     (complete[:6]+[sel.INTERRUPTED], True, False),
                                     ([*sel.doc.STAGES, monitor.PASS], True, False)):
                request = monitor.SimulationRequest(True, documents=True, selection=True)
                runner.return_value = dict(status='passed', cleanup_ok=reset, output='\n'.join(lines))
                result = monitor.run_check(b'', threading.Event(), Mock(), request=request)
                self.assertEqual(result == 'Selection verified and guest reset', ok)
                if sel.INTERRUPTED in lines:
                    self.assertIn(sel.INTERRUPTED, result)

    def test_changed_review_settings_consume_and_reject_approval(self):
        for name in ('selection', 'documents', 'sales', 'calc', '_visible'):
            request = monitor.SimulationRequest(True, documents=True, selection=True)
            original = getattr(request, name)
            setattr(request, name, not original)
            with self.assertRaises(ValueError):
                request.consume()
            setattr(request, name, original)
            with self.assertRaises(ValueError):
                request.consume()
