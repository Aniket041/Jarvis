import json
import unittest
from unittest.mock import patch

from jarvis.engineering_response import decode


class EngineeringResponseTests(unittest.TestCase):
    starter = 'from db import get\nclass API:\n    def read(self, key): ...'
    source = starter.replace('...', 'return get(key)')

    def response(self, source=None, **changes):
        fields = dict(source=(source or self.source).splitlines(), invariant='unchanged keys',
                      tradeoff='one lookup per call', example='read(1) returns get(1)')
        return json.dumps({**fields, **changes})

    def test_valid_without_importing_supplied_module(self):
        self.assertEqual(decode(self.response(), self.starter)['source'], self.source + '\n')

    def test_preserves_entry_points(self):
        for source in (self.source.replace('key):', 'name):'), self.source.replace('def', 'async def'),
                       self.source.replace('API', 'Client'), self.source.split('\n', 1)[1],
                       self.source + '\n    def read(self, key): pass'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                decode(self.response(source), self.starter)

    def test_metadata_and_raw_limits(self):
        for raw in ('{}', '[]', self.response(example=' '), self.response(example='x' * 251), self.response(extra=42),
                    self.response(tradeoff=False), '{"source":"old",' + self.response()[1:],
                    self.response() + ' ' * 32768, self.response() + ' prose'):
            with self.assertRaises(ValueError):
                decode(raw, self.starter)

    def test_no_demo_or_candidate_execution(self):
        with patch('builtins.print') as output:
            for suffix in ('\nprint(1)', '\nx = print(1)'):
                with self.assertRaises(ValueError):
                    decode(self.response(self.source + suffix), self.starter)
            output.assert_not_called()

    def test_phase_plan_only_indexes_supplied_requirements(self):
        from jarvis.engineering_response import phase_plan
        contract = 'Validate before I/O. Call send(x). On failure undo everything.'
        plan = phase_plan(contract)
        self.assertIn('1. Validate before I/O.', plan)
        self.assertIn('2. Call send(x).', plan)
        self.assertIn('3. On failure undo everything.', plan)
        self.assertIn('Validation checks: 1', plan)
        self.assertIn('Effects checks: 2', plan)
        self.assertIn('Recovery checks: 3', plan)

    def test_one_physical_line_per_item(self):
        obj = json.loads(self.response())
        for source in (self.source, [self.source], [], [1]):
            obj['source'] = source
            with self.assertRaises(ValueError):
                decode(json.dumps(obj), self.starter)

    def test_all_retired_starters_parse_with_matching_controls(self):
        from benchmarks.m10.heldout.contracts import TASKS
        from benchmarks.m10.heldout.private import CHECKS
        for name, (starter, _) in TASKS.items():
            with self.subTest(task=name):
                source = CHECKS[name][0]
                self.assertEqual(decode(self.response(source), starter)['source'].strip(), source.strip())

    def test_compile_invalid_return(self):
        with self.assertRaises(SyntaxError):
            decode(self.response(self.source + '\nreturn 42'), self.starter)
