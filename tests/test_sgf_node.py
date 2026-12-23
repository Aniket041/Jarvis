import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_sgf_node import cases
    from check_sgf_property import check, score


class NodeTests(TestCase):
    def test_boundaries_and_duplicate_names(self):
        nodes = {(text, i): expected for text, i, expected in cases()}
        self.assertEqual(len(nodes), 255)
        self.assertEqual(nodes['(;P[0];;bad', 6], ({}, 7))
        self.assertEqual(nodes[';FF[4]GM[1](;A[2])', 0], ({'FF': ['4'], 'GM': ['1']}, 11))
        self.assertIsNone(nodes[';A[]B[]A[]', 0])
        self.assertIsNone(nodes[';', -1])

    def test_node_probe_uses_reader_and_validates_cursor(self):
        raw = json.dumps(dict(source=['def read_node(text, i):', '    return {}, i']))
        data = dict(limit=90, seconds=1, reply=dict(reason='stop', raw=raw))
        report = dict(status='passed', exit_code=0, cleanup_ok=True, output='NODE ' + '1' * 255)
        isolate = Mock(return_value=report)
        check(data, '# reader', isolate, cases=cases, part='node')
        self.assertTrue(data['passed'])
        code = isolate.call_args.args[0]
        self.assertTrue(code.startswith('# reader'))
        self.assertIn('result = read_node(text, i)', code)
        self.assertIn('type(result[-1]) is int', code)
        with self.assertRaises(ValueError):
            score(report | dict(output='PROPERTY ' + '1' * 255), cases, 'node')
