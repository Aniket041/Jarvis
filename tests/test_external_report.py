from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import report_external_engineering as report
    from check_tree_contracts import repair_prompt
    from check_field_rewrite import (assertion_feedback, correct_prediction, failing_examples,
                                     predict_prompt, replace_bodies, state_errors, trace_feedback)
    from tree_regressions import compare
    from check_path_repairs import path_score
    from check_field_rewrite import path_examples
    from repair_navigation import navigation_issues, repair_scope
    from check_repair_transfer import classify_source, compare as transfer_compare, outcomes
    from check_repair_transfer import decode_repair, repair, structured_prompt
    from check_repair_transfer import decode_navigation, helper_signatures
    from replay_pov_transfer import replay_split, scores as tree_scores
    from replay_sgf_transfer import compare_shapes, examples as sgf_examples
    from check_sgf_transfer import candidate as parser_candidate
    from check_sgf_value import examples as value_examples, program as value_program, scores as value_scores
    from check_sgf_value import probe as value_probe
    from check_sgf_value import COMPACT, RETRY_COMPACT, retry_request, normalize_apostrophes
    from check_bookstore_cases import cases as bookstore_cases, expected as bookstore_price
    from check_bookstore_patch import patch as bookstore_patch


class TransferTests(unittest.TestCase):
    def test_diagnostic_preserves_python_escapes_only_for_invalid_json(self):
        import json
        raw = r"""{"source":["    raise ValueError('Expected \'[\'')"]}"""
        corrected = normalize_apostrophes(raw)
        self.assertEqual(json.loads(corrected)['source'][0], r"    raise ValueError('Expected \'[\'')")
        for invalid in [corrected, r'{"source":["\q"]}', 'broken']:
            with self.assertRaises(ValueError):
                normalize_apostrophes(invalid)

    def test_compact_retry_requires_matching_rejected_source_and_budget(self):
        base = dict(prompt=COMPACT, prior_seconds=50, model_digest='fixture')
        first = dict(base, reply=dict(reason='stop', raw='{"source":["def broken"]}'),
                     total_seconds=75)
        self.assertEqual(retry_request(first, base), RETRY_COMPACT)
        for invalid in [dict(previous='prior'), dict(model_digest='other'), dict(total_seconds=180),
                        dict(total_seconds=49), dict(prompt='other'),
                        dict(reply=dict(reason='stop', raw='{"source":["x = 1"]}'))]:
            with self.assertRaises(ValueError):
                retry_request(first | invalid, base)

    def test_value_cases_against_independent_regex_fixture(self):
        # Only this fixed fixture runs here. Model output stays in the isolated runner.
        control = r"""
import re
def read_value(text, i):
    match = re.compile(r'\[((?:\\.|[^\\\]])*)\]', re.S).match(text, i)
    if not match:
        raise ValueError
    tokens = re.findall(r'\\.|.', match[1], re.S)
    value = ''.join(t[-1] for t in tokens if t != '\\\n')
    return re.sub(r'[^\S\n]', ' ', value), match.end()
"""
        printer = Mock()
        exec(value_probe(control), {'print': printer})
        printer.assert_called_once_with('VALUES', '1' * 344)

    def test_value_cursor_cases_and_scope(self):
        import json
        cases = list(value_examples())
        self.assertEqual(len(cases), 344)
        self.assertEqual(len(set(cases)), 320)
        self.assertIn((r'(;AB[x][ab\]][later])', 7, ('ab]', 13)), cases)
        raw = ['def read_value(text, i):', '    return text, i']
        self.assertIn('return text', value_program(json.dumps(dict(source=raw))))
        for invalid in [raw + ['x = 1'], ['@staticmethod'] + raw, [raw[0], '    import os']]:
            with self.assertRaises(ValueError):
                value_program(json.dumps(dict(source=invalid)))

    def test_value_check_requires_complete_consistent_results(self):
        report = dict(output='VALUES ' + '1' * 344, cleanup_ok=True, status='passed', exit_code=0)
        self.assertEqual(value_scores(report)['distinct_passed'], 320)
        for invalid in [dict(cleanup_ok=False), dict(output='VALUES ' + '1' * 343),
                        dict(output='VALUES 110' + '1' * 341)]:
            with self.assertRaises(ValueError):
                value_scores(report | invalid)

    def test_sgf_reference_disagreements_are_reported_separately(self):
        marker = 'SGF_SHAPES ' + '10' * 25
        control, _ = compare_shapes(dict(output=marker))
        _, scores = compare_shapes(dict(output='SGF_SHAPES ' + '1' * 50), control)
        self.assertEqual(scores, dict(shapes=50, reference_supported=25, reference_disputed=25))
        for invalid in [marker[:-1], marker + '\n' + marker, marker + '1']:
            with self.assertRaises(ValueError):
                compare_shapes(dict(output=invalid))

    def test_sgf_shapes_are_distinct_and_cover_escaped_values(self):
        examples = dict(sgf_examples())
        self.assertEqual(len(examples), 50)
        self.assertEqual(examples[r'(;C[a\]b])'], ({'C': ['a]b']}, []))
        self.assertEqual(examples['(;C[a\\\nb])'], ({'C': ['ab']}, []))
        self.assertEqual(len(examples['(;(;C[])(;B[b]))'][1]), 2)

    def test_sgf_change_is_confined_to_parser(self):
        import json
        original = 'class SgfTree: pass\n\ndef parse(input_string):\n    pass\n'
        lines = ['def parse(input_string):', '    return SgfTree()']
        self.assertEqual(parser_candidate(original, json.dumps(dict(source=lines))),
                         original.replace('    pass', '    return SgfTree()'))
        for bad in [lines + ['other = 1'], ['class SgfTree: pass'] + lines]:
            with self.assertRaises(ValueError):
                parser_candidate(original, json.dumps(dict(source=bad)))

    def test_split_navigation_replays_both_methods_with_one_budget(self):
        import json
        source = ('class Tree:\n    def from_pov(self, from_node):\n        pass\n'
                  '    def path_to(self, from_node, to_node):\n        pass\n')
        def reply(signature, body):
            return dict(reason='stop', raw=json.dumps({'source': [signature, '    ' + body]}))
        first = reply('def from_pov(self, from_node):', 'return self')
        second = reply('def path_to(self, from_node, to_node):', 'return [from_node]')
        data = dict(prompt='', navigation_only=True, split_navigation=True, prior_seconds=40,
                    options={}, allow_terminated=False)
        generate = Mock(side_effect=[first, second])
        candidate = repair(data, source, Mock(), generate, Mock(side_effect=[0, 60, 70, 150]))
        self.assertEqual(generate.call_args.args[2], 80)
        self.assertEqual(candidate, source.replace('pass', 'return self', 1).replace('pass', 'return [from_node]'))
        self.assertEqual(replay_split(source, data), candidate)
        for invalid in [[first], [second, first], [first, second | dict(wall_seconds=81)],
                        [first, second | dict(raw=first['raw'])]]:
            with self.assertRaises(ValueError):
                replay_split(source, data | dict(attempts=invalid))
        for invalid in [dict(reason='timeout'), dict(reason='stop', raw=first['raw'])]:
            generate = Mock(side_effect=[first.copy(), invalid])
            self.assertIsNone(repair(data.copy(), source, Mock(), generate,
                                     Mock(side_effect=[0, 60, 70, 140])))

    def test_navigation_only_preserves_non_navigation_code(self):
        import json
        source = ('import json\nclass Tree:\n'
                  '    def from_pov(self, from_node):\n        pass\n'
                  '    def __eq__(self, other):\n        return self is other  # keep\n'
                  '    def path_to(self, from_node, to_node):\n        pass\n')
        methods = ['def path_to(self, from_node, to_node):', '    return [from_node, to_node]',
                   'def from_pov(self, from_node):', '    return self']
        def decode(lines):
            return decode_navigation(source, json.dumps({'source': lines}))[1]
        expected = source.replace('pass', 'return self', 1).replace('pass', 'return [from_node, to_node]')
        self.assertEqual(decode(methods), expected)
        for invalid in [methods[:2], methods * 2, methods + ['other = 1'],
                        methods + ['def __eq__(self, other): return True'],
                        ['@staticmethod'] + methods,
                        ['def path_to(self, x, y):'] + methods[1:],
                        [methods[0], '    pass', methods[2], '    pass']]:
            with self.subTest(lines=invalid):
                self.assertIsNone(decode(invalid))

    def test_source_signatures_do_not_copy_expressions(self):
        source = ('class Demo:\n    def f(self, x: int = costly(), *, y=None):\n'
                  '        def helper(n): return n + 1\n        return helper(x)')
        self.assertEqual(helper_signatures(source),
                         ['Demo.f(self, x=..., *, y=...)', 'Demo.f.helper(n)'])
        prompt = structured_prompt('task', source, '', signatures=True)
        self.assertIn('Demo.f.helper(n)', prompt)
        self.assertNotIn('memoize', prompt)
        self.assertNotIn('Demo.f.helper(n)', structured_prompt('task', source, ''))

    def test_tree_replay_requires_complete_counts(self):
        public = ''.join(f'test_{i} (pov.C.test_{i}) ... ok\n' for i in range(15))
        markers = 'TREE_CHECK root 153 152 153\nTREE_CHECK path 717 719 719\n'
        report = dict(status='passed', cleanup_ok=True, output=public + markers)
        self.assertEqual(tree_scores(report, 15)['root_intact'], 152)
        for bad in ['', markers * 2, markers.replace('717', '720'), markers.replace('153', '150')]:
            with self.assertRaises(ValueError):
                tree_scores(report | dict(output=public + bad), 15)

    def test_focused_patch_requires_exact_targets(self):
        import json
        source = 'def f():\n    group_cost = 0\n    remaining_counts = ()\n    return group_cost\n'
        pair = 'group_cost=prices[k]; remaining_counts=tuple(counts)'
        result = bookstore_patch(source, json.dumps({'source': [pair]}))
        self.assertIn('    group_cost = prices[k]\n    remaining_counts = tuple(counts)', result)
        self.assertTrue(result.endswith('    return group_cost\n'))
        for wrong in (pair + '; extra=1', 'x=1; y=2', 'group_cost=1', 'group_cost=1; print(2)'):
            with self.assertRaises(ValueError):
                bookstore_patch(source, json.dumps({'source': [wrong]}))

    def test_cache_feedback_rejects_bad_call_and_retry_uses_remaining_time(self):
        import json
        data = dict(prompt='test', options={}, prior_seconds=30, cache_feedback=True)
        def answer(arg):
            return dict(reason='stop', raw=json.dumps({'source': [
                'from functools import cache', '@cache', 'def cost(key): return 0', f'cost({arg})']}))
        generate = Mock(side_effect=[answer('[]'), answer('()')])
        candidate = repair(data, 'pass', Mock(), generate, Mock(side_effect=[0, 70, 72, 112]))
        self.assertIn('cost(())', candidate)
        self.assertEqual(data['attempts'][0]['source_status'], 'mutable_cache_argument')
        self.assertIn('unhashable list', generate.call_args_list[1].args[0])
        self.assertEqual(generate.call_args_list[1].args[2], 80)
        self.assertEqual(data['total_seconds'], 140)

    def test_terminated_line_experiment_is_explicit_and_preserves_literal_escapes(self):
        import json
        raw = json.dumps(dict(source=['x = "\\n"\r\n', 'y = 1\n']))
        self.assertEqual(decode_repair('', raw), ('invalid_source', None))
        self.assertEqual(decode_repair('', raw, allow_terminated=True),
                         ('changed', 'x = "\\n"\ny = 1\n'))
        for rows in (['a=1\nb=2\n'], ['x=1\n', 'y=2'], ['a=1\n\n']):
            self.assertEqual(decode_repair('', json.dumps(dict(source=rows)), allow_terminated=True),
                             ('invalid_source', None))

    def test_bookstore_oracle(self):
        self.assertEqual(len(list(bookstore_cases())), 243)
        self.assertEqual(bookstore_price((0, 0, 0, 0, 0)), 0)
        self.assertEqual(bookstore_price((2, 0, 0, 0, 0)), 1600)
        self.assertEqual(bookstore_price((1, 1, 1, 1, 1)), 3000)
        self.assertEqual(bookstore_price((2, 2, 2, 1, 1)), 5120)

    def test_structured_source_rejects_invalid_modules(self):
        for raw in ('not json', '{}', '{"source":"x=2"}', '{"source":[""]}',
                    '{"source":["return 2"]}', '{"source":["x=2\\ny=3"]}',
                    '{"source":["x=2"],"other":true}', '{"source":["invalid syntax"]}'):
            with self.subTest(raw=raw):
                self.assertEqual(decode_repair('x=1', raw), ('invalid_source', None))

    def test_repair_retries_cosmetic_or_invalid_once(self):
        for raw in ('{"source":["x = 1 # same"]}', 'invalid'):
            data = dict(prompt='task', options={}, prior_seconds=30)
            generate = Mock(side_effect=[dict(reason='stop', raw=raw),
                                         dict(reason='stop', raw='{"source":["x=2"]}')])
            save = Mock()
            candidate = repair(data, 'x=1', save, generate, Mock(side_effect=[0, 90, 91, 151]))
            self.assertEqual(candidate, 'x=2\n')
            self.assertEqual(data['total_seconds'], 180)
            self.assertEqual([c.args[2] for c in generate.call_args_list], [150, 60])
            self.assertEqual(save.call_count, 2)

    def test_repair_stops_at_budget_or_incomplete_response(self):
        for reason, elapsed in [('stop', 151), ('timeout', 20), ('length', 30)]:
            data = dict(prompt='task', options={}, prior_seconds=30)
            generate = Mock(return_value=dict(reason=reason, raw='{"source":["x=2"]}'))
            self.assertIsNone(repair(data, 'x=1', Mock(), generate, Mock(side_effect=[0, elapsed])))
            generate.assert_called_once()

    def test_unchanged_retry_cannot_loop(self):
        data = dict(prompt='task', options={}, prior_seconds=30)
        generate = Mock(side_effect=lambda *a: dict(reason='stop', raw='{"source":["x=1"]}'))
        self.assertIsNone(repair(data, 'x=1', Mock(), generate, Mock(side_effect=[0, 1, 2, 3])))
        self.assertEqual(generate.call_count, 2)

    def test_verbose_log_does_not_hide_failure(self):
        prompt = structured_prompt('task\nReturn only the complete module in one Python code block.',
                                   'x=1', 'ok\n' * 900 + 'RecursionError: depth\n')
        self.assertIn('RecursionError: depth', prompt)
        self.assertNotIn('code block', prompt)

    def test_reject_explanations_and_cosmetic_changes(self):
        self.assertEqual(classify_source('a = 1', 'Here is the solution:\na=2'), 'invalid_source')
        self.assertEqual(classify_source('a = 1', '# new comment\na=1'), 'unchanged')
        self.assertEqual(classify_source('a = 1', 'a = 2'), 'changed')
        self.assertEqual(classify_source('a =', 'a = 2'), 'changed')

    def test_one_combined_budget(self):
        before = {'a': 'ok', 'b': 'ERROR'}
        after = {'a': 'ok', 'b': 'ok'}
        self.assertTrue(transfer_compare(before, after, 180, 'stop')['passed'])
        self.assertFalse(transfer_compare(before, after, 180.1, 'stop')['passed'])
        self.assertFalse(transfer_compare(before, after, 42, 'length')['passed'])

    def test_matching_scores_can_hide_regressions(self):
        result = transfer_compare({'a': 'ok', 'b': 'FAIL'}, {'a': 'ERROR', 'b': 'ok'}, 55, 'stop')
        self.assertEqual(result['lost'], ['a'])
        self.assertEqual(result['gained'], ['b'])
        self.assertFalse(result['passed'])
        with self.assertRaises(ValueError):
            transfer_compare({'a': 'ok'}, {'b': 'ok'}, 50, 'stop')

    def test_unverified_receipts_are_rejected(self):
        report = dict(cleanup_ok=True, status='failed', output='test_a (m.C.test_a) ... ERROR\n')
        self.assertEqual(outcomes(report, 1), {'m.C.test_a': 'ERROR'})
        for change in (dict(cleanup_ok=False), dict(status='timeout'), dict(output=''),
                       dict(output=report['output'] * 2)):
            with self.assertRaises(ValueError):
                outcomes(report | change, 1)


class NavigationDiagnosticTests(unittest.TestCase):
    source = """
class Zipper:
    def left(self):
        return Zipper(self.tree['left'], self, 'left', self._right)
    def right(self):
        return Zipper(tree=self.tree['right'], parent=self, left=self._left, right='right')
    def up(self):
        if self._left == 'right':
            return self.parent['right']
    def to_tree(self):
        self.parent['left'] = self.tree
"""

    def test_flags_and_invalid_parent_reads_and_writes(self):
        messages = navigation_issues(self.source)
        self.assertEqual(len(messages), 5)
        self.assertEqual(sum('Indexing' in m for m in messages), 2)
        self.assertEqual(sum('Carrying' in m for m in messages), 2)
        self.assertTrue(any('Wrong flag for right' in m for m in messages))

    def test_valid_fields_and_nested_scope(self):
        source = (self.source.replace("self._left == 'right'", "self._right == 'right'")
                  .replace('left=self._left', 'left=None').replace("'left', self._right", "'left', None")
                  .replace("self.parent['right']", "self.parent.tree['right']")
                  .replace("self.parent['left'] = self.tree",
                           "def nested(self): return self.parent['left']"))
        self.assertEqual(navigation_issues(source), [])

    def test_unrelated_class_rejected_without_running(self):
        with self.assertRaises(ValueError):
            navigation_issues('class Other:\n    raise RuntimeError()')

    def test_mutation_and_same_focus_recursion(self):
        source = self.source.replace("self.parent['left'] = self.tree",
            "cursor = self\n        cursor.parent.tree['left'] = cursor.to_tree()")
        issues = navigation_issues(source)
        self.assertTrue(any('Mutation' in item for item in issues))
        self.assertTrue(any('recursion' in item for item in issues))
        names, prompt = repair_scope(source, [m for m in issues if m.startswith('to_tree:')])
        self.assertIn('Do not assign to any dictionary', prompt)
        self.assertEqual(names, ('up', 'to_tree'))

    def test_restrict_scope_after_descent_is_fixed(self):
        names, _ = repair_scope(self.source, navigation_issues(self.source))
        self.assertEqual(set(names), {'left', 'right', 'up', 'to_tree'})
        descent_fixed = self.source.replace('left=self._left', 'left=None').replace(
            "'left', self._right", "'left', None")
        names, prompt = repair_scope(descent_fixed, navigation_issues(descent_fixed))
        self.assertEqual(names, ('up', 'to_tree'))
        self.assertNotIn('self.parent[', prompt)
        self.assertIn("self.tree['left']", prompt)


class MultiEditTests(unittest.TestCase):
    def test_prompt_has_independent_versions(self):
        examples = path_examples()
        self.assertIn('Initial preorder remains [1, 2, 4, 2]', examples)
        self.assertEqual(examples.count('Full tree '), 3)
        self.assertIn('Missing left.left is None', examples)

    def test_suite_requires_complete_execution(self):
        report = dict(status='passed', cleanup_ok=True, output='')
        self.assertEqual(path_score(report, 30), 30)
        for count in (0, 29):
            with self.assertRaises(ValueError):
                path_score(report, count)
        with self.assertRaises(ValueError):
            path_score(report | dict(cleanup_ok=False), 30)


class TraceFeedbackTests(unittest.TestCase):
    def test_intermediate_predictions(self):
        states = dict(missing_child=True, missing_parent=True, parent_value=2, updated_child=8,
                      original_child=4, full_root=[1, 2, 8, 3])
        self.assertEqual(state_errors(states), [])
        self.assertEqual(state_errors(states | dict(missing_parent=False, parent_value=1)),
                         ['missing_parent', 'parent_value'])
        self.assertEqual(state_errors(states | dict(missing_child=1, full_root=[True, 2, 8, 3])),
                         ['full_root', 'missing_child'])
        del states['original_child']
        self.assertEqual(state_errors(states | dict(extra=None)), ['extra', 'original_child'])
        self.assertTrue(state_errors(None))

    def setUp(self):
        self.traces = {side: dict(before={'child_identity': side}, after={'value': 9},
                                  expected=values, actual=[2, 2])
                       for side, values in [('left', [9, 2]), ('right', [2, 9])]}

    def test_identifies_lost_direction_without_reference_code(self):
        prompt = trace_feedback(self.traces)
        self.assertIn('observed states are identical', prompt)
        self.assertNotIn('def ', prompt)

    def test_different_states_do_not_trigger_warning(self):
        self.traces['right']['after']['side'] = 'right'
        self.assertNotIn('observed states are identical', trace_feedback(self.traces))

    def test_missing_result_is_rejected(self):
        del self.traces['left']['actual']
        with self.assertRaises(ValueError):
            trace_feedback(self.traces)

    def test_prediction_question_excludes_expected_and_observed_results(self):
        for trace in self.traces.values():
            trace['before']['value'] = 2
        prompt = predict_prompt(self.traces)
        self.assertIn('[2, 2]', prompt)
        self.assertNotIn('[9, 2]', prompt)
        self.assertNotIn('[2, 9]', prompt)
        self.traces['left'].update(expected=[71, 73], actual=[47, 59])
        self.assertEqual(prompt, predict_prompt(self.traces))

    def test_predictions_must_be_complete_and_directional(self):
        pairs = {'left': [9, 2], 'right': [2, 9]}
        self.assertTrue(correct_prediction(pairs, self.traces))
        for invalid in (None, {}, {'left': [9, 2]}, pairs | {'left': [2, 9]},
                        pairs | {'left': [9.0, 2]}, pairs | {'extra': 0}):
            self.assertFalse(correct_prediction(invalid, self.traces))


class MethodBodyTests(unittest.TestCase):
    source = ('class A:\n    def up(self):\n        return 1\n'
              '    def keep(self):\n        return  2  # unchanged\n'
              '    def to_tree(self):\n        return 3\n')

    def test_preserves_other_source_and_ignores_unrequested_edits(self):
        response = self.source.replace('return 1', 'return 4').replace(' 2 ', ' 0 ').replace('return 3', 'return 5')
        names = ['to_tree', 'up']
        result = replace_bodies(self.source, names, response)
        self.assertEqual(result, self.source.replace('return 1', 'return 4').replace('return 3', 'return 5'))
        self.assertEqual(replace_bodies(self.source, names), replace_bodies(result, names))

    def test_missing_duplicate_or_modified_method_fails(self):
        for response in ['pass', 'def up(self, x): pass', 'def up(self): pass\ndef up(self): pass',
                         '@staticmethod\ndef up(self): pass']:
            with self.subTest(response=response), self.assertRaises(ValueError):
                replace_bodies(self.source, ['up'], response)


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.original = dict(cleanup_ok=True, status='failed', issues=['bad child'],
                             outcomes={'a': 'ok', 'b': 'FAIL', 'c': 'ERROR'})

    def test_higher_score_cannot_mask_lost_test(self):
        after = self.original | dict(issues=[], outcomes={'a': 'FAIL', 'b': 'ok', 'c': 'ok'})
        result = compare(self.original, after, 3)
        self.assertEqual(result['score'], 2)
        self.assertEqual(result['lost'], ['a'])
        self.assertFalse(result['improved'])

    def test_requires_successful_probe_and_new_pass(self):
        after = self.original | dict(status='passed', outcomes=dict.fromkeys('abc', 'ok'))
        self.assertFalse(compare(self.original, after, 3)['improved'])
        after['issues'] = []
        self.assertTrue(compare(self.original, after, 3)['improved'])
        self.assertFalse(compare(after, after, 3)['improved'])

    def test_incomplete_or_different_suites_are_invalid(self):
        for change in (dict(outcomes={}), dict(outcomes=dict.fromkeys('abd', 'ok')),
                       dict(cleanup_ok=False), dict(status='timeout'), dict(issues=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(self.original, self.original | change, 3)


class AssertionFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.report = dict(status='failed', cleanup_ok=True, output=(
            'FAIL: test_one (Suite.test_one)\nTraceback\nAssertionError: 1 != 2\n'
            'FAIL: test_two (Suite.test_two)\nAssertionError: missing\n'
            'Ran 3 tests in 0.012s\n\nFAILED (failures=2)\n'))

    def test_extracts_each_failure_without_traceback(self):
        self.assertEqual(assertion_feedback(self.report, 3), 'test_one 1 != 2\ntest_two missing')

    def test_selects_only_matching_public_tests_without_running_them(self):
        tests = {'example.py': 'raise Exception()\ndef test_one(): pass\ndef test_other(): pass'}
        examples = failing_examples(tests, assertion_feedback(self.report, 3))
        self.assertIn('test_one', examples)
        self.assertNotIn('test_other', examples)
        with self.assertRaises(ValueError):
            failing_examples(tests, 'test_unknown some failure')

    def test_rejects_incomplete_or_invalid_execution(self):
        output = self.report['output']
        for change in (dict(status='timeout'), dict(cleanup_ok=False),
                       dict(output=output.replace('Ran 3', 'Ran 2')),
                       dict(output=output.replace('failures=2', 'failures=3')),
                       dict(output=output.replace('AssertionError:', 'TypeError:'))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                assertion_feedback(self.report | change, 3)


class RepairPromptTests(unittest.TestCase):
    def test_diagnostics_are_generic_and_opt_in(self):
        self.row['raw'] = 'class Worker:\n def __init__(self): self.run = None\n def run(self): pass'
        original = repair_prompt(self.row, 'contract', self.path, 9)
        diagnostic = repair_prompt(self.row, 'contract', self.path, 9, diagnose=True)
        self.assertNotIn('hides method', original)
        self.assertIn('self.run hides method Worker.run()', diagnostic)
        self.assertNotIn('reviewer instructions', diagnostic)

    def setUp(self):
        self.path = Path('101-example.json')
        self.row = dict(baseline=str(self.path), passed=False, seed=101, expected_tests=9,
                        prompt='contract', raw='def example(): pass',
                        execution=dict(cleanup_ok=True, status='failed',
                                       output='AssertionError' + 'x' * 1400 + 'tail'))

    def test_bounds_feedback_and_includes_original_code(self):
        prompt = repair_prompt(self.row, 'contract', self.path, 9)
        self.assertIn('AssertionError', prompt)
        self.assertIn(self.row['raw'], prompt)
        self.assertNotIn('tail', prompt)

    def test_rejects_mismatched_or_unusable_feedback(self):
        for key, value in [('seed', 202), ('expected_tests', 3), ('passed', True),
                           ('prompt', 'different'), ('baseline', 'other.json'),
                           ('cleanup_ok', False), ('status', 'error'), ('output', '')]:
            target = self.row if key in self.row else self.row['execution']
            with self.subTest(key=key), patch.dict(target, {key: value}), self.assertRaises(ValueError):
                repair_prompt(self.row, 'contract', self.path, 9)


class ExternalReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = {'manifest': dict(revision=report.REVISION, seeds=list(report.SEEDS),
                                      tasks=list(report.TASKS), model='fixture', model_digest='test')}
        for seed in (None, *report.SEEDS):
            for task in report.TASKS:
                key = f'{seed or "reference"}-{task}'
                self.rows[key] = dict(seed=seed, task=task, prompt=task, seconds=12, reason='stop',
                                      expected_tests=2, passed=True, execution=dict(
                                          container=key, cleanup_ok=True, status='passed', exit_code=0,
                                          output='\nOK\n' + 'a' * 32 + ' 2\n'))

    def audit(self):
        with patch.object(report, 'read', side_effect=lambda path: self.rows[path.stem]):
            return report.audit(Path('fixture'))

    def test_requires_nine_per_run_and_counts_timeouts(self):
        for task in report.TASKS[:2]:
            row = self.rows[f'202-{task}']
            del row['execution']
            row.update(reason='timeout', passed=False, seconds=180)
        result = self.audit()
        self.assertEqual(result['reference_tests'], 20)
        self.assertEqual(result['containers_cleaned'], 28)
        self.assertEqual(result['runs'][202]['score'], 8)
        self.assertFalse(result['meets_score_target'])

    def test_rejects_missing_record(self):
        del self.rows['202-zipper']
        with self.assertRaises(KeyError):
            self.audit()

    def test_cross_checks_claimed_pass(self):
        self.assertTrue(self.audit()['meets_score_target'])
        row = self.rows['101-dominoes']
        for data, changes in [(row, dict(prompt='changed')), (row, dict(seconds=181)),
                              (row['execution'], dict(cleanup_ok=False)),
                              (row['execution'], dict(output='\nOK\n' + 'a' * 32 + ' 1\n'))]:
            with self.subTest(changes=changes), patch.dict(data, changes), self.assertRaises(ValueError):
                self.audit()
