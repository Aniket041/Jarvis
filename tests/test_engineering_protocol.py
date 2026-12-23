from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import audit_10a as audit
    import diagnose_10a as diagnostic
    import qualify_10a as runner
    import calibrate_10a as calibration


class EngineeringProtocolTests(TestCase):
    def test_no_private_code_in_prompts(self):
        self.assertEqual(len(runner.TASKS), 10)
        self.assertEqual(runner.TASKS.keys(), calibration.CHECKS.keys())
        for name in runner.TASKS:
            prompt = runner.prompt(name)
            self.assertLessEqual(len(prompt.encode('ascii')), 1450)
            reference, defect, normal, fault, _ = calibration.CHECKS[name]
            self.assertNotEqual(reference, defect)
            for source in (reference, defect, normal, fault):
                self.assertNotIn(source, prompt)
            compile(calibration.script(name, reference, 'test'), name, 'exec')

    def test_preserve_format_failures(self):
        block = '```python\nx = 1\n```'
        self.assertEqual(runner.unwrap(block), 'x = 1')
        raw = block + '\nExplanation'
        self.assertEqual(runner.unwrap(raw), raw)
        self.assertEqual(diagnostic.first_module(raw), 'x = 1')
        self.assertIsNone(diagnostic.first_module('```python\nx ='))
        self.assertIsNone(diagnostic.first_module('```python\nx =\n```'))

    def test_no_duplicate_attempt(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder, patch.object(runner, 'generate', return_value={
                'reason': 'timeout', 'seconds': 181}) as generate:
            path = Path(folder) / 'test.json'
            with patch('builtins.print'):
                runner.attempt(path, 101, 'test', 'hash')
            with self.assertRaises(FileExistsError):
                runner.attempt(path, 101, 'test', 'hash')
            generate.assert_called_once()

    def test_result_requires_both_markers_and_cleanup(self):
        report = dict(cleanup_ok=True, status='passed', exit_code=0, functional=True, recovery=True)
        row = dict(state='complete', reason='stop', seconds=1, report=report)
        self.assertEqual(audit.result(row), 'checks passed')
        for key in ('functional','recovery','cleanup_ok'):
            self.assertNotEqual(audit.result(row | dict(report=report | {key: False})), 'checks passed')
