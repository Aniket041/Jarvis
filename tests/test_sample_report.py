from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from jarvis import sample_report as sr
from jarvis.chat import ChatSession
from jarvis.actions import handle_spoken_action


class SampleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.page = self.root / 'fixtures/sample_sales.html'
        self.page.parent.mkdir()
        shutil.copyfile(sr.ROOT / 'fixtures/sample_sales.html', self.page)
        self.folder = self.root / 'data/sample-reports/region'

    def run_task(self, **kwargs):
        return sr.run_report('region', root=self.root, **kwargs)

    def test_numeric_totals_and_replay_without_writes(self):
        result = self.run_task()
        self.assertEqual(result.verified, 3)
        data = (self.folder / 'sales.fods').read_bytes()
        self.assertEqual(sr.read_workbook(data, 'region'),
                         [('East', 8, '185.75'), ('West', 9, '245.25'), ('Total', 17, '431.00')])
        self.assertIn('| East | 8 | 185.75 |', (self.folder / 'report.md').read_text())
        with patch.object(sr, '_publish', side_effect=AssertionError):
            self.assertEqual(self.run_task(), result)
        with self.assertRaises(sr.ReportError):
            sr.read_workbook(data.replace(b'value="8"', b'value="0"'), 'region')
        self.assertEqual(sr.run_report('item', root=self.root).verified, 3)
        rows = sr.read_workbook((self.folder.parent / 'item/sales.fods').read_bytes(), 'item')
        self.assertEqual(rows[0], ('Folder', 4, '81.00'))

    def test_missing_or_changed_sample_no_output(self):
        self.page.unlink()
        self.assertEqual(self.run_task().verified, 0)
        self.page.write_text('<script>unexpected</script>')
        self.assertIn('changed', self.run_task().status)
        self.assertFalse(self.folder.exists())
        with self.assertRaises(sr.ReportError):
            sr.run_report('../outside', root=self.root)

    def test_pause_resume_and_interruption(self):
        self.assertEqual(self.run_task(inspect_only=True).verified, 0)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.run_task(one_step=True).verified, 1)
        committed = []
        partial = self.run_task(checkpoint=committed.append, cancelled=lambda: bool(committed))
        self.assertEqual((partial.status, partial.verified), ('Stopped', 2))
        self.assertFalse((self.folder / 'report.md').exists())
        self.assertEqual(self.run_task(checkpoint=committed.append).verified, 3)
        self.assertEqual(committed, [2, 3])

    def test_crash_after_publication_before_receipt(self):
        publish = sr._publish
        def interrupted(path, data, cancelled):
            if path.name == 'step-2.sha256':
                raise RuntimeError('simulated loss of process')
            return publish(path, data, cancelled)
        with patch.object(sr, '_publish', interrupted), self.assertRaises(RuntimeError):
            self.run_task()
        output = self.folder / 'sales.fods'
        first = output.stat()
        self.assertEqual(self.run_task().verified, 3)
        self.assertEqual(first.st_mtime_ns, output.stat().st_mtime_ns)
        self.assertEqual(first.st_ino, output.stat().st_ino)

    def test_original_outputs_preserved(self):
        self.folder.mkdir(parents=True)
        path = self.folder / 'sales.fods'
        path.write_bytes(b'private draft')
        self.assertEqual(self.run_task().verified, 1)
        self.assertEqual(path.read_bytes(), b'private draft')
        self.assertFalse((self.folder / 'report.md').exists())

    def test_missing_completed_output_does_not_repeat(self):
        self.run_task()
        path = self.folder / 'report.md'
        path.unlink()
        self.assertEqual(self.run_task().verified, 2)
        self.assertFalse(path.exists())

    def test_invalid_receipt_and_final_change(self):
        def tamper(n):
            if n == 3:
                (self.folder / 'sales.fods').write_bytes(b'edited')
        self.assertEqual(self.run_task(checkpoint=tamper).verified, 1)
        (self.folder / 'step-1.sha256').write_bytes(b'wrong')
        self.assertEqual(self.run_task().verified, 0)

    def test_concurrent_same_content_writers(self):
        with ThreadPoolExecutor(3) as pool:
            outcomes = list(pool.map(lambda _: self.run_task(), range(3)))
        self.assertTrue(all(r.verified == 3 for r in outcomes))
        self.assertEqual(len(list(self.folder.iterdir())), 5)

    def test_chat_routing_and_correction(self):
        session = ChatSession(client=Mock())
        def turn(*args):
            return sr.report_turn(*args, root=self.root)
        with patch('jarvis.chat.report_turn', side_effect=turn):
            for text in ('Create a sample sales report', 'Group by item instead', 'Pause report',
                         'Confirm report', 'Resume report', 'Next report step', 'Report status',
                         'Confirm report'):
                self.assertIsNone(handle_spoken_action(text))
                answer = session.ask(text)
                if text == 'Resume report':
                    self.assertFalse(self.folder.parent.exists())
                    self.assertIn('item', answer)
                if text == 'Report status':
                    self.assertIn('1/3', answer)
            self.assertIn('431.00', answer)
            self.assertFalse(self.folder.exists())
            self.assertIsNone(session.pending_report)
            self.assertIn('No current', session.ask('Confirm report'))
        session.client.chat.assert_not_called()

    def test_cancel_reset_expiry_and_intervening_action(self):
        session = ChatSession(client=Mock())
        with patch('jarvis.sample_report.run_report') as run:
            for reason in ('reset', 'cancel', 'expire', 'intervene'):
                session.ask('Sample report')
                if reason == 'reset':
                    session.reset()
                if reason == 'cancel':
                    session.ask('cancel')
                if reason == 'expire':
                    session.pending_report = sr.Proposal('region', 0)
                if reason == 'intervene':
                    session.record_local_action('open notepad', 'test')
                self.assertIn('No current', session.ask('Confirm report'))
            run.assert_not_called()
