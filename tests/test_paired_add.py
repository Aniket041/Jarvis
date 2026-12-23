from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from benchmarks.paired_add import MODEL, check, compare


class PairedAddTests(TestCase):
    @patch('benchmarks.paired_add.run_script')
    def test_reject_extra_statements_before_running(self, runner):
        with self.assertRaises(ValueError):
            check(b'import sys\ndef add(a,b): return a+b')
        runner.assert_not_called()

    @patch('benchmarks.paired_add.run_script')
    def test_failed_cleanup_stops_pair(self, runner):
        runner.return_value = dict(cleanup_ok=False)
        with self.assertRaises(RuntimeError):
            check(b'def add(a,b): return a+b')

    @patch('benchmarks.paired_add.run_script')
    def test_fixture_cannot_mask_local_failure(self, runner):
        session = Mock(model=MODEL)
        session.inference_options.return_value = {}
        session.client.chat.return_value.message.content = '{"source":["def add(a,b): return a-b"]}'
        runner.side_effect = [dict(cleanup_ok=True, status='failed', output=''),
                              dict(cleanup_ok=True, status='passed', output='all cases passed')]
        with TemporaryDirectory() as temp:
            report = compare(session, Path(temp) / 'ledger.db')
        self.assertFalse(report[MODEL]['passed'])
        self.assertTrue(report['static fixture']['passed'])
        self.assertTrue(report['accounting']['passed'])
        self.assertEqual(runner.call_count, 2)
