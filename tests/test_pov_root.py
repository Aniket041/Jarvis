import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_pov_root import decode_root, evaluate, replay, run
    from check_pov_map import function, map_scores, replay_map, run_map
    from check_pov_path import accepted, compose, replay as replay_path, run as run_path


SOURCE = ('class Tree:\n    def from_pov(self, from_node):\n        pass\n'
          '    def path_to(self, from_node, to_node):\n        return []\n')


def reply(body):
    return dict(reason='stop', raw=json.dumps({'source': ['def from_pov(self, from_node):', body]}))


def report(public=8, correct=153, intact=153):
    rows = []
    for i in range(15):
        name = ('test_can_reroot_' if i < 8 else 'test_path_') + str(i)
        rows.append(f"{name} (pov.C.{name}) ... {'ok' if i < public else 'FAIL'}")
    rows += [f'TREE_CHECK root {correct} {intact} 153', 'TREE_CHECK path 153 719 719']
    return dict(status='failed', cleanup_ok=True, output='\n'.join(rows)), 0


class RootTrialTests(TestCase):
    def test_path_scope_and_acceptance(self):
        raw = json.dumps({'source': ['def find_labels(root, target):', '    return [root.label]']})
        candidate = compose(SOURCE, raw)
        self.assertTrue(candidate.startswith(SOURCE.split('        return []')[0]))
        self.assertIn('return find_labels(self.from_pov(from_node), to_node)', candidate)
        with self.assertRaises(ValueError):
            compose(SOURCE, raw.replace('find_labels', 'from_pov'))
        passing = dict(public=15, root_passed=True, path=719, path_intact=719)
        self.assertTrue(accepted(passing))
        for change in [dict(public=14), dict(root_passed=False), dict(path=718), dict(path_intact=718)]:
            self.assertFalse(accepted(passing | change))

    def test_path_budget_replay_and_invalid_first_answer(self):
        base = dict(root='fixture', root_verified=True, model_digest='local', prior_seconds=90, options={})
        data = base.copy()
        success, _ = report(public=15)
        success.update(status='passed', output=success['output'].replace('path 153', 'path 719'))
        execute = Mock(return_value=(success, 15))
        raw = json.dumps({'source': ['def find_labels(root, target):', '    return [root.label]']})
        generate = Mock(side_effect=[dict(reason='stop', raw='bad'), dict(reason='stop', raw=raw)])
        self.assertTrue(run_path(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 50, 60, 100])))
        execute.assert_called_once()
        self.assertEqual(generate.call_args.args[2], 40)
        result = base.copy()
        replay_path(data, result, SOURCE, execute, Mock())
        self.assertTrue(result['verified'])
        data['attempts'][-1]['scores']['path'] = 0
        with self.assertRaises(ValueError):
            replay_path(data, base.copy(), SOURCE, execute, Mock())
        with self.assertRaises(ValueError):
            run_path(base | dict(root_verified=False), SOURCE, execute, Mock(), generate)
        late = Mock()
        self.assertFalse(run_path(base.copy(), SOURCE, late, Mock(), Mock(return_value=dict(reason='stop', raw=raw)),
                                  Mock(side_effect=[0, 91])))
        late.assert_not_called()

    def test_map_validation_blocks_bad_or_incomplete_maps(self):
        raw = json.dumps({'source': ['def edge_map(root):', '    return {}']})
        for totals in ('155 156 156', '156 155 156'):
            generate = Mock(return_value=dict(reason='stop', raw=raw))
            execute = Mock()
            record = dict(status='passed', cleanup_ok=True, exit_code=0, output='EDGE_MAP ' + totals)
            data = dict(prior_seconds=40, options={})
            self.assertFalse(run_map(data, SOURCE, execute, Mock(), generate, isolate=Mock(return_value=record)))
            generate.assert_called_once()
            execute.assert_not_called()
        for bad in ('', 'EDGE_MAP 156 156 155', 'EDGE_MAP 157 156 156', 'EDGE_MAP 156 156 156\n' * 2):
            with self.assertRaises(ValueError):
                map_scores(record | dict(output=bad))
        with self.assertRaises(ValueError):
            map_scores(record | dict(cleanup_ok=False))
        with self.assertRaises(ValueError):
            function('rebuild', raw)

    def test_map_and_rebuild_share_budget_and_replay(self):
        record = dict(status='passed', cleanup_ok=True, exit_code=0, output='EDGE_MAP 156 156 156')
        isolate = Mock(return_value=record)
        execute = Mock(return_value=report())
        generate = Mock(side_effect=[dict(reason='stop', raw=json.dumps({'source': lines})) for lines in [
            ['def edge_map(root):', '    return {root.label: []}'],
            ['def rebuild(graph, target):', '    return Tree(target, [])']]])
        data = dict(prior_seconds=40, options={})
        self.assertTrue(run_map(data, SOURCE, execute, Mock(), generate,
                                Mock(side_effect=[0, 60, 70, 150]), isolate))
        self.assertEqual(generate.call_args.args[2], 80)
        self.assertIn('return rebuild(edge_map(root), target)', execute.call_args.args[0])
        self.assertIn('def path_to(self, from_node, to_node):\n        return []', execute.call_args.args[0])
        copy = dict(prior_seconds=40, options={})
        replay_map(data, copy, SOURCE, execute, Mock(), isolate)
        self.assertTrue(copy['verified'])
        data['attempts'][0]['scores']['correct'] = 0
        with self.assertRaises(ValueError):
            replay_map(data, dict(prior_seconds=40, options={}), SOURCE, execute, Mock(), isolate)

    def test_standalone_scope(self):
        header = 'def reroot(root, target):'
        def decode(*lines):
            return decode_root(SOURCE, json.dumps({'source': lines}), True)[1]
        candidate = decode(header, '    def copy(node):', '        return Tree(node.label, [])',
                           '    return copy(root)')
        self.assertIn('        def reroot(root, target):', candidate)
        self.assertIn('        return reroot(self, from_node)', candidate)
        self.assertTrue(candidate.endswith(SOURCE[SOURCE.index('    def path_to'):]))
        for invalid in [[header, '    return root', 'other = 1'],
                        ['@classmethod', header, '    return root'],
                        ['def reroot(root, target=None):', '    return root'],
                        [header, '    return root.descendants()'],
                        [header, '    return self.label'],
                        [header, '    global other', '    other = root']]:
            with self.subTest(lines=invalid):
                self.assertIsNone(decode(*invalid))

    def test_standalone_retry_and_replay(self):
        data = dict(prior_seconds=40, options={}, standalone=True)
        generate = Mock(side_effect=[reply('    return self'), dict(reason='stop', raw=json.dumps({
            'source': ['def reroot(root, target):', '    return Tree(root.label, [])']}))])
        execute = Mock(return_value=report())
        self.assertTrue(run(data, SOURCE, execute, Mock(), generate))
        execute.assert_called_once()
        self.assertIn('Nest helpers inside reroot.', generate.call_args.args[0])
        self.assertEqual(len(replay(data, SOURCE, execute)), 1)
        self.assertEqual(execute.call_args_list[0], execute.call_args_list[1])
        data['attempts'][0]['source_status'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'Scope decision changed'):
            replay(data, SOURCE, execute)

    def test_replay_verifies_standalone_scope_rejections(self):
        data = dict(prior_seconds=40, options={}, standalone=True)
        execute = Mock()
        generate = Mock(side_effect=[reply('    return self'), reply('    return self.label')])
        self.assertFalse(run(data, SOURCE, execute, Mock(), generate))
        self.assertEqual(replay(data, SOURCE, execute), [])
        execute.assert_not_called()

    def test_replay_checks_both_field_rejections_without_running_them(self):
        source = SOURCE.replace('class Tree:', 'class Tree:\n    def __init__(self): self.label = 0')
        data = dict(prior_seconds=40, options={}, check_fields=True)
        generate = Mock(side_effect=[reply('    return self._labels'), reply('    return self._edges')])
        execute = Mock()
        self.assertFalse(run(data, source, execute, Mock(), generate))
        self.assertEqual(replay(data, source, execute), [])
        for invalid in [dict(unsupported_fields=[]), dict(report={}), dict(wall_seconds=-1)]:
            attempts = [data['attempts'][0] | invalid, data['attempts'][1]]
            with self.assertRaises(ValueError):
                replay(data | dict(attempts=attempts), source, execute)
        with self.assertRaises(ValueError):
            replay(data | dict(root_passed=True), source, execute)
        execute.assert_not_called()

    def test_unknown_field_blocks_execution_and_informs_retry(self):
        source = SOURCE.replace('class Tree:', 'class Tree:\n    def __init__(self, label):\n'
                                '        self.label = label\n        self.children = []')
        data = dict(prior_seconds=40, options={}, check_fields=True)
        generate = Mock(side_effect=[reply('    return self._labels'),
                                     reply('    return Tree(self.label)')])
        execute = Mock(return_value=report())
        self.assertTrue(run(data, source, execute, Mock(), generate))
        execute.assert_called_once()
        self.assertIn('_labels', generate.call_args.args[0])
        self.assertEqual(data['attempts'][1]['unsupported_fields'], [])
        self.assertEqual(len(replay(data, source, execute)), 1)
        with self.assertRaises(ValueError):
            replay(data, source, Mock(return_value=report(correct=0)))

    def test_root_pass_requires_public_generated_and_intact(self):
        self.assertTrue(evaluate(*report())['root_passed'])
        for bad in [report(public=7), report(correct=152), report(intact=152)]:
            self.assertFalse(evaluate(*bad)['root_passed'])

    def test_shared_budget_and_root_scope(self):
        data = dict(prior_seconds=40, options={})
        generate = Mock(side_effect=[reply('    return self'), reply('    return Tree(from_node)')])
        execute = Mock(side_effect=[report(correct=0), report()])
        self.assertTrue(run(data, SOURCE, execute, Mock(), generate, Mock(side_effect=[0, 80, 90, 150])))
        self.assertEqual(generate.call_args.args[2], 60)
        self.assertIn('Correct roots 0/153', generate.call_args.args[0])
        self.assertIn('adjacency', generate.call_args.args[0])
        self.assertNotIn('adjacency', generate.call_args_list[0].args[0])
        self.assertEqual(execute.call_args.args[0], SOURCE.replace('pass', 'return Tree(from_node)'))

    def test_duplicate_late_and_out_of_scope_retries_never_run(self):
        wrong = dict(reason='stop', raw=json.dumps({'source': [
            'def path_to(self, from_node, to_node):', '    return self']}))
        for second, end in [(wrong, 145), (reply('    return self'), 145),
                            (reply('    return Tree(from_node)'), 151)]:
            generate = Mock(side_effect=[reply('    return self'), second])
            execute = Mock(return_value=report(intact=0))
            self.assertFalse(run(dict(prior_seconds=40, options={}), SOURCE, execute, Mock(),
                                 generate, Mock(side_effect=[0, 80, 90, end])))
            execute.assert_called_once()
