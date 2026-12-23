import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.code_review import CodeReview


class CodeReviewTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'jarvis').mkdir()
        self.file = self.root / 'jarvis' / 'sample.py'
        self.before = b'value = 1\r\n'
        self.file.write_bytes(self.before)
        self.client = Mock()
        self.client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content=json.dumps({'source': 'value = 2\n'})))
        session = SimpleNamespace(client=self.client, model='test', inference_options=lambda: {})
        self.review = CodeReview(session, self.root)

    def test_cache_warning_in_proposal_and_reopened_review(self):
        self.client.chat.return_value.message.content = json.dumps({'source': [
            'from functools import cache', '@cache', 'def cost(key): return 0', 'cost([])']})
        reply = self.review.command('propose jarvis/sample.py | cache costs')
        ident = next(iter(self.review.proposals))
        reopened = CodeReview(self.review.session, self.root)
        for text in (reply, reopened.command('show ' + ident)):
            self.assertIn('Review warning: Line 4: cached cost argument 1 is an unhashable list', text)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_local_read_warning_after_reopening(self):
        self.client.chat.return_value.message.content = json.dumps({'source': [
            'def f():', '    value = value + 1', '    return value']})
        reply = self.review.command('propose jarvis/sample.py | update')
        ident = next(iter(self.review.proposals))
        reopened = CodeReview(self.review.session, self.root)
        for text in (reply, reopened.command('show ' + ident)):
            self.assertIn("Review warning: Line 2: f reads local 'value'", text)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_code_mode(self):
        self.assertIn('offline', self.review.command('mode offline'))
        self.assertEqual((self.root / 'data' / 'code-mode').read_bytes(), b'offline')
        self.assertIn('offline', CodeReview(self.review.session, self.root).command('mode'))
        with self.assertRaises(ValueError):
            self.review.command('mode hybrid')
        self.client.chat.assert_not_called()

    def propose(self):
        answer = self.review.command('propose jarvis/sample.py | change value to two')
        ident = next(iter(self.review.proposals))
        (self.root / 'tests').mkdir(exist_ok=True)
        (self.root / 'tests/test_sample.py').write_text('import unittest\nclass Check(unittest.TestCase):\n def test_fixture(self): self.assertTrue(True)\n')
        with patch('jarvis.review_execution.run_script', return_value={'status': 'passed', 'cleanup_ok': True}):
            self.review.command(f'test {ident} | tests/test_sample.py')
            self.review.execution.thread.join(5)
        return ident, answer

    def test_windows_selected_test_uses_vm_and_binds_result(self):
        ident, _ = self.propose()
        with patch('jarvis.windows_runner.ask_password', return_value=b'fixture'), patch(
            'jarvis.windows_runner.run_script',
            return_value={'status': 'passed', 'cleanup_ok': True},
        ) as guest, patch('jarvis.review_execution.run_script') as linux:
            self.review.command(f'test --windows {ident} | tests/test_sample.py')
            self.review.execution.thread.join(5)
            guest.assert_called_once()
            linux.assert_not_called()
        self.assertIn('Windows VM', self.review.command('result ' + ident))
        self.assertEqual(self.file.read_bytes(), self.before)
        (self.root / 'tests/test_sample.py').write_text('# changed')
        with self.assertRaises(ValueError):
            self.review.command('approve ' + ident)

    def test_line_array_proposal_preserves_literal_escape_and_indentation(self):
        lines = ['def example():', r'    return "a\nb"']
        self.client.chat.return_value.message.content = json.dumps({'source': lines})
        self.review.command('propose jarvis/sample.py | add example')
        proposal = next(iter(self.review.proposals.values()))
        self.assertEqual(proposal.after, ('\n'.join(lines) + '\n').encode())
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_line_array_rejects_embedded_newline(self):
        self.client.chat.return_value.message.content = json.dumps({'source': ['a = 1\nb = 2']})
        with self.assertRaisesRegex(ValueError, 'physical source line'):
            self.review.command('propose jarvis/sample.py | update')
        self.assertFalse(self.review.proposals)

    def test_review_approve_rollback_preserves_original_bytes(self):
        ident, answer = self.propose()
        self.assertEqual(self.file.read_bytes(), self.before)
        self.assertIn('-value = 1', answer)
        self.assertIn('behavioral tests NOT run', answer)
        self.review.command('approve '+ident)
        self.assertEqual(self.file.read_text(), 'value = 2\n')
        self.review.command('rollback '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_invalid_syntax_never_queues_or_writes(self):
        self.client.chat.return_value.message.content = json.dumps({'source': 'def broken('})
        with self.assertRaises(SyntaxError):
            self.propose()
        self.assertEqual(self.review.proposals, {})
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_top_level_candidate_is_not_executed(self):
        self.client.chat.return_value.message.content = json.dumps({'source': 'raise RuntimeError("must not execute")\n'})
        self.propose()
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_stale_approval_and_rollback_refuse_user_edits(self):
        ident, _ = self.propose()
        self.file.write_text('value = 3\n')
        with self.assertRaises(ValueError):
            self.review.command('approve '+ident)
        self.file.write_bytes(self.before)
        self.review.command('approve '+ident)
        self.file.write_text('value = 4\n')
        with self.assertRaises(ValueError):
            self.review.command('rollback '+ident)
        self.assertEqual(self.file.read_text(), 'value = 4\n')

    def test_paths_restricted_before_model_call(self):
        for name in ('../secret.py', 'data/passwords.py', 'jarvis/../sample.py', 'C:/a.py', 'jarvis/sample.py:stream', '.env'):
            with self.assertRaises(ValueError):
                self.review.propose(name, 'edit')
        self.client.chat.assert_not_called()

    def test_artifact_tampering_does_not_change_approved_candidate(self):
        ident, _ = self.propose()
        (self.root / '.cache/code-proposals' / ident / 'candidate.py').write_text('value = 999\n')
        with self.assertRaises(ValueError):
            self.review.command('approve '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_discard_and_unknown_approval_do_nothing(self):
        ident, _ = self.propose()
        self.review.command('discard '+ident)
        with self.assertRaises(ValueError):
            self.review.command('approve '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_restart_requires_review_and_can_rollback(self):
        ident, _ = self.propose()
        restarted = CodeReview(self.review.session, self.root)
        self.assertIn(ident, restarted.command('list'))
        with self.assertRaises(ValueError):
            restarted.command('approve '+ident)
        self.assertIn('value = 2', restarted.command('show '+ident))
        restarted.command('approve '+ident)
        again = CodeReview(self.review.session, self.root)
        again.command('show '+ident)
        again.command('rollback '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_recover_interrupted_apply_after_file_replacement(self):
        ident, _ = self.propose()
        data, before, after = self.review.store.load(ident)
        data['state'] = 'applying'
        self.review.store.save(data, 'approval_requested')
        self.file.write_bytes(after)
        restarted = CodeReview(self.review.session, self.root)
        self.assertIn('[applied]', restarted.command('show '+ident))
        restarted.command('rollback '+ident)
        self.assertEqual(self.file.read_bytes(), before)

    def test_interrupted_operation_never_overwrites_conflicting_source(self):
        ident, _ = self.propose()
        data, _, _ = self.review.store.load(ident)
        data['state'] = 'applying'
        self.review.store.save(data, 'approval_requested')
        self.file.write_text('user_change = True')
        with self.assertRaises(ValueError):
            CodeReview(self.review.session, self.root).command('show '+ident)
        self.assertEqual(self.file.read_text(), 'user_change = True')

    def test_discard_survives_restart_and_applied_records_retained(self):
        ident, _ = self.propose()
        self.review.command('approve '+ident)
        with self.assertRaises(ValueError):
            self.review.command('discard '+ident)
        self.review.command('rollback '+ident)
        self.review.command('discard '+ident)
        with self.assertRaises(ValueError):
            CodeReview(self.review.session, self.root).command('show '+ident)

    def test_restart_detects_corrupt_snapshot(self):
        ident, _ = self.propose()
        (self.root / '.cache/code-proposals' / ident / 'before.py').write_text('tampered')
        with self.assertRaises(ValueError):
            CodeReview(self.review.session, self.root).command('show '+ident)

    def prepare_test(self):
        (self.root / 'tests').mkdir()
        path = self.root / 'tests/test_sample.py'
        path.write_text('import unittest\nfrom jarvis.sample import value\nclass Check(unittest.TestCase):\n def test_value(self): self.assertEqual(value, 2)\n')
        ident, _ = self.propose()
        return ident, path

    def test_syntax_only_approval_is_rejected(self):
        self.review.command('propose jarvis/sample.py | change value')
        ident = next(iter(self.review.proposals))
        with self.assertRaisesRegex(ValueError, 'Syntax alone'):
            self.review.command('approve '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_test_report_bound_to_candidate_and_test_after_restart(self):
        ident, test_path = self.prepare_test()
        with patch('jarvis.review_execution.run_script', return_value={'status': 'passed', 'cleanup_ok': True, 'output': 'ok'}):
            self.review.command(f'test {ident} | tests/test_sample.py')
            self.review.execution.thread.join(5)
        restarted = CodeReview(self.review.session, self.root)
        self.assertIn('passed', restarted.command('result '+ident))
        test_path.write_text('# changed tests')
        restarted.command('show '+ident)
        with self.assertRaises(ValueError):
            restarted.command('approve '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_failed_or_unclean_test_prevents_approval(self):
        ident, _ = self.prepare_test()
        for result in ({'status': 'failed', 'cleanup_ok': True}, {'status': 'passed', 'cleanup_ok': False}):
            with patch('jarvis.review_execution.run_script', return_value=result):
                self.review.command(f'test {ident} | tests/test_sample.py')
                self.review.execution.thread.join(5)
            with self.assertRaises(ValueError):
                self.review.command('approve '+ident)

    def test_passing_test_apply_and_rollback(self):
        ident, _ = self.prepare_test()
        with patch('jarvis.review_execution.run_script', return_value={'status': 'passed', 'cleanup_ok': True}):
            self.review.command(f'test {ident} | tests/test_sample.py')
            self.review.execution.thread.join(5)
        self.review.command('approve '+ident)
        self.review.command('rollback '+ident)
        self.assertEqual(self.file.read_bytes(), self.before)

    def test_interrupted_test_is_not_a_pass(self):
        ident, _ = self.prepare_test()
        data, _, _ = self.review.store.load(ident)
        data['test_report'] = {'status': 'running'}
        self.review.store.save(data, 'test_started')
        restarted = CodeReview(self.review.session, self.root)
        self.assertIn('interrupted', restarted.command('show '+ident))
        with self.assertRaises(ValueError):
            restarted.command('approve '+ident)


