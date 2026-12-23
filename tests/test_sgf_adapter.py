import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_sgf_adapter as adapter
    from check_sgf_integrated import ADAPTER


class AdapterTests(TestCase):
    def test_handler_retry_rechecks_results_and_charges_elapsed_time(self):
        data = dict(original='body', limit=120, prompt='diagnose', handler_model='test')
        result = dict(score=17, extra='11100000', results={}, passed=False,
                      report=dict(output='UnboundLocalError'))
        prior = dict(data, **result, reply={}, seconds=30)
        with patch.object(adapter, 'evaluate', side_effect=lambda row, *_: row.update(result)):
            for changes in (dict(seconds=120), dict(score=23), dict(handler_model='changed')):
                with self.assertRaises(ValueError):
                    adapter.retry_handler(data.copy(), prior | changes, {}, ())
            adapter.retry_handler(data, prior, {}, ())
        self.assertEqual(data['limit'], 90)
        self.assertEqual(data['handler_seconds'], 30)

    def test_handler_preserves_reader_cursor_and_conversion(self):
        before = ['try:', '    root, end = read_tree(input_string, 0)', 'except ValueError as e:']
        after = ['if end != len(input_string):', '    raise ValueError("tree missing")',
                 'return SgfTree(root[0], [])']
        old = json.dumps(dict(source=before + ['    if e.args:', '        raise', '    raise ValueError()'] + after))
        lines = ['if input_string == "()":', '    raise ValueError("tree with no nodes")',
                 'raise ValueError("tree missing")']
        raw = adapter.replace_handler(old, json.dumps(dict(source=lines)))
        self.assertEqual(json.loads(raw)['source'], before + ['    ' + line for line in lines] + after)
        adapter.body_program(raw)

    def test_handler_rejects_scope_changes(self):
        old = json.dumps(dict(source=['try:', '    root, end = read_tree(input_string, 0)',
                                      'except ValueError:', '    raise', 'return SgfTree(root[0], [])']))
        for lines in ([], ['pass'], ['return None', 'raise'], ['yield 1', 'raise'],
                      ['def change():', '    pass', 'raise'], ['pass\nreturn None']):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                adapter.replace_handler(old, json.dumps(dict(source=lines)))

    def test_cursor_retry_reproduces_failure_and_charges_first_attempt(self):
        base = dict(prompt=adapter.BODY_PROMPT, body_only=True, limit=120)
        lines = ['root, i = read_tree(input_string, 0)', 'return SgfTree(root, end)']
        prior = dict(base, seconds=35, reply=dict(reason='stop', raw=json.dumps(dict(source=lines))))
        report = dict(status='failed', cleanup_ok=True,
                      output=self.lines.replace('... ok', '... ERROR') +
                      "NameError: name 'end' is not defined\nADAPTER 00000000\n")
        run = Mock(return_value=(report, 0))
        adapter.evaluate(prior, self.reader, self.exercise, run)
        retry = base.copy()
        adapter.prepare_retry(retry, prior, self.reader, self.exercise, run)
        self.assertEqual(retry['limit'], 85)
        self.assertEqual(run.call_count, 2)
        retry.update(seconds=86, reply=prior['reply'])
        adapter.evaluate(retry, self.reader, self.exercise, run)
        self.assertEqual(retry['rejected'], 'incomplete generation')
        self.assertEqual(run.call_count, 2)
        with self.assertRaises(ValueError):
            adapter.prepare_retry(base, prior | dict(score=1), self.reader, self.exercise, run)

    def setUp(self):
        contract = ('Implement this Python module using the standard library:\n'
                    'class SgfTree:\n    pass\n\ndef parse(input_string):\n    pass')
        self.exercise = ('sgf-parsing', 'sgf.py', contract, {}, None)
        self.reader = dict(verified=True, passed=True, source='',
                           reply=dict(raw=json.dumps(dict(source=[
                               'def read_tree(text, i):', '    return ({}, []), i']))))
        self.data = dict(seconds=1, reply=dict(reason='stop', raw=json.dumps(dict(source=[
            'def parse(input_string):', '    return read_tree(input_string, 0)']))))
        self.lines = ''.join(f'test_{i} (sgf.Test.test_{i}) ... ok\n' for i in range(23))

    def run_trial(self, bits, count=23):
        report = dict(status='passed', cleanup_ok=True, output=self.lines + 'ADAPTER ' + bits)
        run = Mock(return_value=(report, count))
        adapter.evaluate(self.data, self.reader, self.exercise, run)
        return run.call_args.args[1]

    def test_body_wrapper_preserves_nested_indentation(self):
        lines = ['def convert(node):', '    return SgfTree(node[0], [])',
                 'root, end = read_tree(input_string, 0)', 'return convert(root)']
        self.data.update(body_only=True)
        self.data['reply']['raw'] = json.dumps(dict(source=lines))
        source = self.run_trial('11111111')
        self.assertIn('def parse(input_string):\n    def convert(node):\n        return SgfTree', source)
        self.assertNotIn(ADAPTER, source)
        self.assertNotIn(ADAPTER, adapter.BODY_PROMPT)

    def test_body_rejects_redefinitions_and_missing_calls(self):
        run = Mock()
        valid = ['root, end = read_tree(input_string, 0)', 'return SgfTree(root[0], [])']
        for lines in (['read_tree = None'] + valid, ['def SgfTree(a, b):', '    pass'] + valid,
                      ['def parse(input_string):', '    pass'] + valid, ['return None'],
                      ['pass\nreturn None'], [], [None]):
            with self.subTest(lines=lines):
                data = dict(seconds=3, body_only=True, reply=dict(reason='stop', raw=json.dumps(dict(source=lines))))
                adapter.evaluate(data, self.reader, self.exercise, run)
                self.assertIn('rejected', data)
        run.assert_not_called()

    def test_only_candidate_assembled(self):
        source = self.run_trial('11111111')
        self.assertTrue(self.data['passed'])
        self.assertNotIn(ADAPTER, source)
        self.assertNotIn(ADAPTER, adapter.PROMPT)
        self.assertIn('return read_tree(input_string, 0)', source)

    def test_extra_failure_and_missing_marker(self):
        self.run_trial('11111110')
        self.assertEqual(self.data['score'], 23)
        self.assertFalse(self.data['passed'])
        self.run_trial('11111111', count=0)
        self.assertFalse(self.data['passed'])
        with self.assertRaises(ValueError):
            self.run_trial('1111')

    def test_recursive_redefinitions_never_run(self):
        run = Mock()
        for extra in ([], ['def SgfTree(p, c):', '    return SgfTree(p, c)']):
            lines = ['def parse(input_string):', '    def read_tree(text, i):',
                     '        return read_tree(text, i)', '    return read_tree(input_string, 0)']
            data = dict(seconds=10, reply=dict(reason='stop', raw=json.dumps(dict(source=lines + extra))))
            adapter.evaluate(data, self.reader, self.exercise, run)
            self.assertEqual(data['rejected'], 'Expected only parse(input_string)' if extra
                             else 'Redefined supplied name read_tree')
        run.assert_not_called()

    def test_invalid_candidate_never_runs(self):
        run = Mock()
        for change in (dict(seconds=121), dict(reply=dict(reason='timeout')),
                       dict(reply=dict(reason='stop', raw='{}'))):
            data = self.data | change
            adapter.evaluate(data, self.reader, self.exercise, run)
            self.assertFalse(data['passed'])
            self.assertIn('rejected', data)
        run.assert_not_called()
