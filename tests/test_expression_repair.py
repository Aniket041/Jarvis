import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.expression_repair import apply_edits, edit_prompt, failure_sites

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_expression_repair import run, rejected_sites
    from check_satellite_cases import example, shapes


SOURCE = "def f(a):\r\n    x = {\r\n        'k': a\r\n    }  # keep\r\n    return x\r\n"


def edits(*lines):
    return json.dumps(dict(source=lines))


def report(ok):
    return dict(status='passed' if ok else 'failed', cleanup_ok=True, exit_code=int(not ok),
                output='test_a (m.C.test_a) ... ' + ('ok' if ok else 'FAIL') + '\n')


class ExpressionTests(TestCase):
    def test_retry_preserves_unrelated_site_and_original_budget(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, check_locals=True,
                    exclude_rejected=True)
        generate = Mock(side_effect=[dict(reason='stop', raw=edits('L2 = x or a; L5 = a')),
                                     dict(reason='stop', raw=edits('L5 = a'))])
        execute = Mock(side_effect=[(report(False), 0), (report(True), 1)])
        self.assertTrue(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 12, 15, 153])))
        first = data['attempts'][0]
        self.assertEqual(first['excluded'], ['L2'])
        self.assertEqual(first['retry_allowed'], ['L5'])
        prompt, _, remaining = generate.call_args.args
        self.assertNotIn('L2', prompt)
        self.assertIn('L5 ', prompt)
        self.assertNotIn('L5 = x', prompt)
        self.assertIn('return x', prompt)
        self.assertEqual(remaining, 138)
        self.assertEqual(data['total_seconds'], 180)
        self.assertEqual(execute.call_args.args[0], SOURCE.replace('return x', 'return a'))

    def test_retry_cannot_edit_blocked_site_even_with_valid_expression(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, check_locals=True,
                    exclude_rejected=True)
        execute = Mock(return_value=(report(False), 0))
        generate = Mock(side_effect=[dict(reason='stop', raw=edits('L2 = x')),
                                     dict(reason='stop', raw=edits('L2 = a', 'L5 = a'))])
        self.assertFalse(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 3, 4, 9])))
        self.assertIn('Unknown or duplicate label', data['attempts'][1]['rejected'])
        execute.assert_called_once_with(SOURCE)

    def test_no_alternative_does_not_expand_focused_scope(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, check_locals=True,
                    exclude_rejected=True)
        source = 'def f(a):\n    x = None\n    return x\n'
        failed = report(False)
        failed['output'] += 'AssertionError: None != {}\n'
        generate = Mock(return_value=dict(reason='stop', raw=edits('L2 = x')))
        self.assertFalse(run(data, source, Mock(return_value=(failed, 0)), Mock(), generate))
        generate.assert_called_once()
        self.assertEqual(data['attempts'][0]['retry_allowed'], [])

    def test_original_labels_survive_multiline_replacement(self):
        source = SOURCE.replace('return x', 'y = a\r\n    return y')
        self.assertEqual(rejected_sites(source, edits('L2 = a', 'L5 = y')), {'L5'})

    def test_local_read_rejected_before_execution_and_retry_keeps_budget(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, check_locals=True)
        generate = Mock(side_effect=[dict(reason='stop', raw=edits('L2 = x or a')),
                                     dict(reason='stop', raw=edits('L2 = a'))])
        execute = Mock(side_effect=[(report(False), 0), (report(True), 1)])
        self.assertTrue(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 12, 15, 30])))
        self.assertEqual(execute.call_count, 2)
        self.assertNotIn('execution', data['attempts'][0])
        self.assertEqual(data['attempts'][0]['rejected'], 'uninitialized local')
        self.assertIn("reads local 'x'", generate.call_args.args[0])
        self.assertEqual(generate.call_args.args[2], 138)

    def test_two_unsafe_edits_stop_without_running_either(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, check_locals=True)
        generate = Mock(side_effect=lambda *args: dict(reason='stop', raw=edits('L2 = x')))
        execute = Mock(return_value=(report(False), 0))
        self.assertFalse(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 2, 4, 6])))
        execute.assert_called_once_with(SOURCE)
        self.assertEqual(len(data['attempts']), 2)

    def test_matching_literal_and_dict_keys(self):
        source = "def sample(x):\n    if not x: return None\n    out = {'old': x}\n    return out\n"
        output = "AssertionError: None != []\nAssertionError: {'old': 2} != {'new': 2}"
        allowed = failure_sites(source, output)
        self.assertEqual(set(allowed), {'L2', 'L3'})
        with self.assertRaises(ValueError):
            apply_edits(source, edits('L4 = []'), allowed=allowed)
        changed = apply_edits(source, edits('L2 = []', "L3 = {'new': x}"), allowed=allowed)
        self.assertIn("out = {'new': x}", changed)
        self.assertIn('return []', changed)

    def test_incomplete_ambiguous_and_executable_text_is_ignored(self):
        source = 'x = None\ny = None\n'
        for line in ['None != {}', 'None != 1/0', 'None != {...', 'None != dangerous()']:
            self.assertEqual(failure_sites(source, 'AssertionError: ' + line), {})

    def test_shape_counts_and_traversal_order(self):
        self.assertEqual([len(set(shapes(i))) for i in range(7)], [1, 1, 2, 5, 14, 42, 132])
        pre, ino, expected = example(((None, None), None))
        self.assertEqual((pre, ino), (['Q', 'W'], ['W', 'Q']))
        self.assertEqual(expected, {'v': 'Q', 'l': {'v': 'W', 'l': {}, 'r': {}}, 'r': {}})

    def test_preserve_comments_indentation_and_crlf(self):
        self.assertEqual(apply_edits(SOURCE, edits('L2 = dict(k=a); L5 = x.copy()')),
                         "def f(a):\r\n    x = dict(k=a)  # keep\r\n    return x.copy()\r\n")

    def test_unicode_byte_offsets(self):
        self.assertEqual(apply_edits('résultat = 1\n', edits('L1 = 42')), 'résultat = 42\n')

    def test_reject_ambiguous_or_unrelated_edits(self):
        for raw in [edits('L1 = 1'), edits('L3 = a'), edits('L2 = a', 'L2 = b'),
                    edits('L5 = x'), edits('L5 = (y := 4)'), edits('L5 = x; import sys'),
                    edits('L2 = L5 = 4'), edits('L5 = 1\nprint(1)'), edits('L5 = 1; pass'),
                    edits('L5 = 1; L2 = 2; L3 = 3; L4 = 4; L1 = 5')]:
            with self.subTest(raw=raw), self.assertRaises((ValueError, SyntaxError)):
                apply_edits(SOURCE, raw)
        with self.assertRaises(ValueError):
            apply_edits('x = 0; y = 1', edits('L1 = 3'))

    def test_prompt_reports_errors_without_test_module(self):
        prompt = edit_prompt(SOURCE, 'private test body\nAssertionError: 1 != 2\n')
        self.assertIn('AssertionError: 1 != 2', prompt)
        self.assertNotIn('private test body', prompt)

    def test_retry_spends_only_remaining_time_and_uses_original_source(self):
        data = dict(expected_tests=1, prior_seconds=25, options={})
        generate = Mock(side_effect=[dict(reason='stop', raw=edits('L2 = a')),
                                     dict(reason='stop', raw=edits('L5 = a'))])
        execute = Mock(side_effect=[(report(False), 0), (report(False), 0), (report(True), 1)])
        self.assertTrue(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 60, 70, 90])))
        self.assertEqual(generate.call_args_list[1].args[2], 95)
        self.assertEqual(execute.call_args.args[0], SOURCE.replace('return x', 'return a'))
        self.assertEqual(data['total_seconds'], 105)

    def test_deadline_rejects_late_candidate(self):
        data = dict(expected_tests=1, prior_seconds=25, options={})
        execute = Mock(return_value=(report(False), 0))
        generate = Mock(return_value=dict(reason='stop', raw=edits('L2 = a')))
        self.assertFalse(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 156])))
        execute.assert_called_once()

    def test_cleanup_failure_prevents_generation(self):
        data = dict(expected_tests=1, prior_seconds=25, options={})
        generate = Mock()
        with self.assertRaises(ValueError):
            run(data, SOURCE, Mock(return_value=(report(False) | dict(cleanup_ok=False), 0)),
                Mock(), generate)
        generate.assert_not_called()
