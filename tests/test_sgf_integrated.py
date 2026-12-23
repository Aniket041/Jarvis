import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_sgf_integrated import INVALID, assemble, extra_checks


class IntegrationTests(TestCase):
    def setUp(self):
        self.contract = ('Implement this Python module using the standard library:\n'
                         'class SgfTree:\n    pass\n\ndef parse(input_string):\n    pass')
        self.record = dict(verified=True, passed=True, source='# dependencies\n',
                           reply=dict(raw=json.dumps(dict(source=[
                               'def read_tree(text, i):', '    return ({}, []), i']))))

    def test_interface_preserves_tree_and_replaces_stub(self):
        source = assemble(self.contract, self.record)
        self.assertEqual(source.count('def parse(input_string):'), 1)
        self.assertTrue(source.startswith('class SgfTree:\n    pass'))
        self.assertIn('# dependencies\n\ndef read_tree(text, i):', source)
        compile(source, 'exercise', 'exec')

    def test_require_verified_tree_and_expected_contract(self):
        for flag in ('verified', 'passed'):
            with self.assertRaises(ValueError):
                assemble(self.contract, self.record | {flag: False})
        with self.assertRaises(ValueError):
            assemble(self.contract.replace('parse(', 'parse_other('), self.record)

    def test_extra_checks_cover_suffix_and_nested_errors(self):
        self.assertEqual(INVALID['(;)(;)'], 'tree missing')
        self.assertEqual(INVALID['(;())'], 'tree with no nodes')
        self.assertEqual(len(INVALID), 8)
        compile(extra_checks('sgf_parsing.py'), 'checks', 'exec')
