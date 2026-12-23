import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.function_repair import replace_function

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_domino_function import (PATH_HINT, assess, cases, check_loop_calls, link_feedback,
                                       patch_loop, probe, run)
    from replay_domino_function import latest_execution, scores


SOURCE = 'import math\n\ndef can_chain(dominoes):\n    return None\n\nother = 1\n'


def response(line):
    return dict(reason='stop', raw=json.dumps({'source': ['def can_chain(dominoes):', line]}))


def result(ok=False, hits=0):
    return dict(status='passed' if ok else 'failed', cleanup_ok=True, exit_code=int(not ok),
                output='test_a (m.C.test_a) ... ' + ('ok' if ok else 'FAIL')
                       + f'\nCHAIN_CHECKS {hits} 462\n'), int(ok)


class FunctionTests(TestCase):
    def test_trim_only_exact_duplicate_fallback(self):
        header = 'for i, tile in enumerate(remaining):'
        function = ('def can_chain(dominoes):\n    def search(path, remaining):\n'
                    '        ' + header + '\n            return tile\n\n        return None\n')
        def raw(*tail):
            return json.dumps({'source': [header, '    return [tile]', *tail]})
        duplicate = raw('return None')
        with self.assertRaises(ValueError):
            patch_loop(function, duplicate)
        self.assertEqual(patch_loop(function, duplicate, trim_duplicate=True),
                         function.replace('return tile', 'return [tile]'))
        for bad in [raw('return []'), raw('remaining.pop()', 'return None'),
                    raw('return None', 'return None'), raw('return None # comment')]:
            with self.assertRaises(ValueError):
                patch_loop(function, bad, trim_duplicate=True)
        for other in ['return []', 'pass', '']:
            with self.assertRaises(ValueError):
                patch_loop(function.replace('return None', other), duplicate, trim_duplicate=True)

    def test_header_retry_call_checks(self):
        prefix = ('def can_chain(dominoes):\n    def search(path, remaining):\n'
                  '        for i, tile in enumerate(remaining):\n            ')
        check_loop_calls(prefix + 'return search(path + [tile], remaining[:i] + remaining[i+1:])')
        for bad in ['recursive_search(path, remaining)', 'remaining.pop(i)', 'remaining.clear()']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_loop_calls(prefix + bad)

    def test_header_only_retry_hides_failed_body_and_keeps_budget(self):
        header = 'for i, tile in enumerate(remaining):'
        lines = ['def can_chain(dominoes):', '    def search(path, remaining):',
                 '        ' + header, '            return tile', '    return search([], dominoes)']
        prompts = []
        for hide, helper in [(False, False), (True, False), (True, True)]:
            data = dict(expected_tests=1, prior_seconds=30, options={}, link_feedback=True,
                        loop_retry=True, header_only=hide, helper_hint=helper)
            report, count = result()
            report['output'] += 'BROKEN_LINK 1 1 2 1\n'
            execute = Mock(side_effect=[result(), (report, count), result(True, 462)])
            generate = Mock(side_effect=[
                dict(reason='stop', raw=json.dumps({'source': lines})),
                dict(reason='stop', raw=json.dumps({'source': [header, '    return [tile]']}))])
            self.assertTrue(run(data, SOURCE, 'task', execute, Mock(), generate,
                                Mock(side_effect=[0, 65, 70, 155])))
            self.assertEqual(generate.call_count, 2)
            self.assertEqual(generate.call_args.args[2], 85)
            self.assertEqual(data['total_seconds'], 180)
            prompts.append([a['prompt'] for a in data['attempts']])
        self.assertEqual(prompts[0][0], prompts[1][0])
        self.assertTrue(prompts[1][1].endswith(header))
        self.assertEqual(prompts[0][1], prompts[1][1] + '\n    return tile')
        self.assertEqual(prompts[1][0], prompts[2][0])
        self.assertTrue(prompts[2][1].endswith(header))
        self.assertNotIn('return tile', prompts[2][1])
        call = 'search(path + [orientation], remaining[:i] + remaining[i + 1:])'
        self.assertNotIn(call, prompts[1][1])
        self.assertIn(call, prompts[2][1])
        self.assertIn('Keep path and remaining unchanged', prompts[2][1])

    def test_helper_hint_still_rejects_mutation_before_execution(self):
        header = 'for i, tile in enumerate(remaining):'
        lines = ['def can_chain(dominoes):', '    def search(path, remaining):',
                 '        ' + header, '            return tile', '    return search([], dominoes)']
        data = dict(expected_tests=1, prior_seconds=30, options={}, link_feedback=True,
                    loop_retry=True, header_only=True, helper_hint=True)
        report, count = result()
        report['output'] += 'BROKEN_LINK 1 1 2 1\n'
        execute = Mock(side_effect=[result(), (report, count)])
        generate = Mock(side_effect=[
            dict(reason='stop', raw=json.dumps({'source': lines})),
            dict(reason='stop', raw=json.dumps({'source': [header, '    remaining.pop(i)']}))])
        self.assertFalse(run(data, SOURCE, 'task', execute, Mock(), generate))
        self.assertIn('remaining.pop', data['attempts'][1]['rejected'])
        self.assertEqual(execute.call_count, 2)

    def test_header_only_never_falls_back_to_failed_source(self):
        data = dict(expected_tests=1, prior_seconds=30, options={}, link_feedback=True,
                    loop_retry=True, header_only=True)
        execute = Mock(side_effect=[result(), result()])
        generate = Mock(return_value=response('    return []'))
        self.assertFalse(run(data, SOURCE, 'task', execute, Mock(), generate))
        generate.assert_called_once()
        self.assertIn('No broken link', data['attempts'][0]['loop_unavailable'])

    def test_loop_scope_and_repetition(self):
        function = ('def can_chain(dominoes):\n    def search(path, remaining):\n'
                    '        for i, tile in enumerate(remaining):\n            return tile\n'
                    '        return None\n    return search([], dominoes)\n')
        header = 'for i, tile in enumerate(remaining):'
        def raw(*lines):
            return json.dumps({'source': lines})
        for invalid in [raw(header, '    return (tile) # repeated'),
                        raw(header, '    pass', 'other = 1'),
                        raw('for tile in remaining:', '    pass'),
                        raw('while True:', '    pass')]:
            with self.assertRaises(ValueError):
                patch_loop(function, invalid)
        edit = raw(header, '    return [tile]')
        expected = function.replace('return tile', 'return [tile]')
        self.assertEqual(patch_loop(function, edit), expected)
        data = dict(expected_tests=1, prior_seconds=30, options={}, link_feedback=True, loop_retry=True)
        report, count = result()
        report['output'] += 'BROKEN_LINK 1 1 2 1\n'
        execute = Mock(side_effect=[result(), (report, count), result(True, 462)])
        generate = Mock(side_effect=[dict(reason='stop', raw=raw(*function.splitlines())),
                                     dict(reason='stop', raw=edit)])
        self.assertTrue(run(data, SOURCE, 'task', execute, Mock(), generate))
        self.assertEqual(data['attempts'][1]['scope'], 'search_loop')
        self.assertIn('return [tile]', execute.call_args.args[0])

    def test_unchanged_function_retry_skips_execution(self):
        data = dict(expected_tests=1, prior_seconds=30, options={})
        execute = Mock(side_effect=[result(), result()])
        generate = Mock(side_effect=[response('    return []'), response('    return ([])')])
        self.assertFalse(run(data, SOURCE, 'task', execute, Mock(), generate))
        self.assertEqual(data['attempts'][1]['rejected'], 'Retry unchanged')
        self.assertEqual(execute.call_count, 2)

    def test_replay_selects_last_executed_when_retry_succeeds_or_times_out(self):
        first = dict(execution=result()[0])
        second = dict(execution=result(True, 462)[0])
        timeout = dict(reason='timeout')
        self.assertIs(latest_execution(dict(attempts=[first, second])), second)
        self.assertIs(latest_execution(dict(attempts=[first, timeout])), first)
        with self.assertRaises(ValueError):
            latest_execution(dict(attempts=[timeout]))

    def test_path_guidance_only_in_separate_trial(self):
        for guided in (False, True):
            data = dict(expected_tests=1, prior_seconds=30, options={}, guided_path=guided)
            generate = Mock(side_effect=[response('    return []'), response('    return dominoes')])
            execute = Mock(side_effect=[result(), result(), result(True, 462)])
            self.assertTrue(run(data, SOURCE, 'contract', execute, Mock(), generate,
                                Mock(side_effect=[0, 60, 65, 155])))
            self.assertEqual(data['total_seconds'], 180)
            for attempt in data['attempts']:
                self.assertEqual(PATH_HINT in attempt['prompt'], guided)
            self.assertEqual(generate.call_args.args[2], 90)

    def test_probe_reports_only_first_mismatch_including_closure(self):
        from types import SimpleNamespace
        with patch.dict(sys.modules, {'fixture': SimpleNamespace(can_chain=list)}):
            # Only the fixed test fixture and probe run here.
            plain, ns = {'print': Mock()}, {'print': Mock()}
            exec(probe('fixture.py'), plain)
            exec(probe('fixture.py', diagnose=True), ns)
        self.assertEqual(plain['hits'], ns['hits'])
        self.assertIsNone(plain['broken'])
        self.assertIsNotNone(ns['broken'])
        for tiles, expected in [
            ([(1, 2), (2, 3)], (2, 3, 1, 2)),
            ([(1, 2), (3, 1), (3, 2)], (1, 2, 3, 1)),
            ([(1, 2), (2, 1)], None),
        ]:
            ns['broken'] = None
            self.assertEqual(ns['valid_chain'](tiles, True), expected is None)
            self.assertEqual(ns['broken'], expected)

    def test_feedback_is_opt_in_and_only_reaches_retry(self):
        marker = 'BROKEN_LINK 1 2 3 1\n'
        for invalid in [marker * 2, 'BROKEN_LINK 1 2 2 3', marker.strip() + ' extra']:
            self.assertEqual(link_feedback({'output': invalid}), '')
        for enabled in (False, True):
            data = dict(expected_tests=1, prior_seconds=30, options={}, link_feedback=enabled)
            report, count = result()
            report['output'] += marker
            execute = Mock(side_effect=[result(), (report, count), result(True, 462)])
            generate = Mock(side_effect=[response('    return []'), response('    return dominoes')])
            self.assertTrue(run(data, SOURCE, 'task', execute, Mock(), generate))
            self.assertNotIn('Broken link', data['attempts'][0]['prompt'])
            self.assertEqual('2 != 3' in data['attempts'][1]['prompt'], enabled)

    def test_replay_keeps_category_counts_separate(self):
        report, count = result(False, 401)
        report['output'] = ''.join(f'test_{i} (m.C.test_{i}) ... FAIL\n' for i in range(13))
        report['output'] += 'CHAIN_CHECKS 401 462\nCATEGORY True 19 80\nCATEGORY False 382 382\n'
        self.assertEqual(scores(report, count)['possible'], 19)
        for invalid in ['20 80', '19 81', '19 80\nCATEGORY True 19 80']:
            with self.assertRaises(ValueError):
                scores(report | {'output': report['output'].replace('19 80', invalid)}, count)

    def test_preserves_module_and_comments(self):
        source = 'prefix = 1\r\ndef f(x): return "é"  # keep\r\nsuffix = 2\r\n'
        self.assertEqual(replace_function(source, 'f', 'def f(x): return x'),
                         source.replace('"é"', 'x'))

    def test_reject_scope_signature_and_local_read_errors(self):
        for candidate in ['def f(x): return x', 'def can_chain(x): return x',
                          'def can_chain(dominoes): return None', '@cache\ndef can_chain(dominoes): return []',
                          'def can_chain(dominoes): return []\nother = 2',
                          'def can_chain(dominoes):\n    x = x + 1\n    return x']:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                replace_function(SOURCE, 'can_chain', candidate)

    def test_chain_oracle_against_exhaustive_search(self):
        def search(tiles, first=None, last=None):
            if not tiles:
                return first == last
            for i, tile in enumerate(tiles):
                for a, b in (tile, tile[::-1]):
                    if last is None or a == last:
                        if search(tiles[:i] + tiles[i+1:], a if first is None else first, b):
                            return True
            return False

        examples = list(cases())
        self.assertEqual(len({tuple(tiles) for tiles, _ in examples}), 462)
        for tiles, expected in examples:
            self.assertEqual(search(tiles), expected, tiles)

    def test_public_success_alone_is_insufficient(self):
        self.assertFalse(assess(*result(True, 461), 1)[2])
        self.assertFalse(assess(*result(False, 462), 1)[2])
        self.assertTrue(assess(*result(True, 462), 1)[2])
        for bad in ['CHAIN_CHECKS 462 462\nCHAIN_CHECKS 462 462', '', 'CHAIN_CHECKS 463 462']:
            report, count = result(True, 462)
            report['output'] = report['output'].replace('CHAIN_CHECKS 462 462', bad)
            with self.assertRaises(ValueError):
                assess(report, count, 1)

    def test_local_warning_retries_without_running_first_candidate(self):
        data = dict(expected_tests=1, prior_seconds=30, options={})
        generate = Mock(side_effect=[response('    x = x + 1'), response('    return []')])
        execute = Mock(side_effect=[result(), result(True, 462)])
        self.assertTrue(run(data, SOURCE, 'task', execute, Mock(), generate,
                            Mock(side_effect=[0, 55, 60, 155])))
        self.assertEqual(data['total_seconds'], 180)
        self.assertEqual(generate.call_args.args[2], 95)
        self.assertIn('first assignment', generate.call_args.args[0])
        self.assertEqual(execute.call_count, 2)

    def test_late_retry_not_executed(self):
        data = dict(expected_tests=1, prior_seconds=30, options={})
        generate = Mock(side_effect=[response('    return []'), response('    return dominoes')])
        execute = Mock(side_effect=[result(), result()])
        self.assertFalse(run(data, SOURCE, 'task', execute, Mock(), generate,
                             Mock(side_effect=[0, 55, 60, 156])))
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(generate.call_count, 2)

    def test_failed_cleanup_blocks_retry(self):
        data = dict(expected_tests=1, prior_seconds=30, options={})
        report, count = result()
        report['cleanup_ok'] = False
        generate = Mock(return_value=response('    return []'))
        with self.assertRaises(ValueError):
            run(data, SOURCE, 'task', Mock(side_effect=[result(), (report, count)]), Mock(), generate)
        generate.assert_called_once()
