import io
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from jarvis import guest_documents as doc


class DraftWaitTests(unittest.TestCase):
    def test_desktop_handoff_requires_standard_user_on_console(self):
        for outside, admin in [(False, False), (True, False), (False, True)]:
            with self.subTest(outside=outside, admin=admin), tempfile.TemporaryDirectory() as folder, \
                    patch.dict(doc.os.environ, USERPROFILE=folder, USERNAME='JarvisTest'), \
                    patch.object(doc, 'sys', executable=r'D:\runtime\python.exe') as runtime, \
                    patch.object(doc, 'outside_console', return_value=outside), \
                    patch.object(doc, 'ct') as api, patch.object(doc, 'time') as clock, \
                    patch.object(doc, 'check_draft') as draft:
                desktop = Path(folder) / 'Desktop'
                desktop.mkdir()
                api.windll.shell32.IsUserAnAdmin.return_value = admin
                clock.monotonic.return_value = 0
                draft.side_effect = lambda: print(*doc.STAGES[3:], sep='\n')

                def launch(_):
                    command = (desktop / 'Check Notepad.cmd').read_text().split()
                    runtime.argv = command[-3:]
                    doc.run()

                clock.sleep.side_effect = launch
                with doc.redirect_stdout(io.StringIO()) as output:
                    if outside or admin:
                        with self.assertRaisesRegex(RuntimeError, 'Incomplete desktop report'):
                            doc.relay(desktop, Path(folder))
                        draft.assert_not_called()
                        self.assertIn(doc.FAILURES[8], output.getvalue())
                    else:
                        doc.relay(desktop, Path(folder))
                        draft.assert_called_once()
                        self.assertEqual(output.getvalue().splitlines()[2:], list(doc.STAGES[3:]))
                self.assertEqual(list(Path(folder).rglob('*')), [desktop])

    def test_relay_requires_ordered_guest_output_and_removes_launcher(self):
        for lines in (doc.STAGES[3:], doc.STAGES[4:], ('private info',)):
            with tempfile.TemporaryDirectory() as folder, patch.object(doc, 'time') as clock, \
                    patch('builtins.print') as log:
                desktop = Path(folder)
                launcher = desktop / 'Check Notepad.cmd'
                def desktop_reply(_):
                    command = launcher.read_text()
                    self.assertIn('python.exe -I -B', command)
                    token = command.split()[-1]
                    (desktop / (token + '.result')).write_text('\n'.join(lines))
                clock.monotonic.return_value = 0
                clock.sleep.side_effect = desktop_reply
                if lines == doc.STAGES[3:]:
                    doc.relay(desktop, desktop)
                else:
                    with self.assertRaises(RuntimeError):
                        doc.relay(desktop, desktop)
                self.assertNotIn('private info', str(log.call_args_list))
                self.assertFalse(list(desktop.iterdir()))

    def test_relay_timeout_and_existing_launcher(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(doc, 'time') as clock, \
                patch('builtins.print') as log:
            desktop = Path(folder)
            clock.monotonic.side_effect = [0, 146]
            with self.assertRaisesRegex(RuntimeError, 'No desktop report'):
                doc.relay(desktop, desktop)
            log.assert_called_with(doc.FAILURES[7], flush=True)
            launcher = desktop / 'Check Notepad.cmd'
            self.assertFalse(launcher.exists())
            launcher.write_text('existing')
            with self.assertRaises(FileExistsError):
                doc.relay(desktop, desktop)
            self.assertEqual(launcher.read_text(), 'existing')

    def test_timeout_reports_session_mismatch_once_while_waiting(self):
        with patch.object(doc, 'time') as clock, patch.object(doc, 'observe', return_value=None) as observe, \
                patch.object(doc, 'outside_console', return_value=True), patch('builtins.print') as log:
            clock.monotonic.side_effect = [0, 0, 5, 10, 25]
            with self.assertRaises(RuntimeError):
                doc.wait_for_draft('marker', Mock())
            self.assertEqual(observe.call_count, 2)
            self.assertEqual([item.args[0] for item in log.call_args_list],
                             ['Waiting - ' + doc.FAILURES[6], doc.FAILURES[6]])

    def test_delayed_verified_draft_can_still_pass(self):
        draft = ('target', object())
        with patch.object(doc, 'time') as clock, patch.object(doc, 'observe', side_effect=[None, draft]), \
                patch.object(doc, 'outside_console', return_value=False), patch('builtins.print') as log:
            clock.monotonic.side_effect = [0, 0, 6, 24]
            self.assertIs(doc.wait_for_draft('marker', Mock()), draft)
            log.assert_called_once_with('Waiting - ' + doc.FAILURES[1], flush=True)
