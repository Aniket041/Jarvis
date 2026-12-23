import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_sgf_property import cases, check, score


class PropertyTests(TestCase):
    def test_cursor_and_malformed_values(self):
        items = {(text, i): expected for text, i, expected in cases()}
        self.assertEqual(len(items), 216)
        self.assertEqual(items['(;ZZ[one][two][]B[more]', 2], ('ZZ', ['one', 'two', ''], 16))
        self.assertIsNone(items['A[x][', 0])
        self.assertIsNone(items['Az[]', 0])
        self.assertIsNone(items['A[]', -3])

    def test_scores_require_complete_clean_output(self):
        row = 'PROPERTY ' + '1' * 215 + '0'
        report = dict(status='passed', cleanup_ok=True, exit_code=0, output=row)
        self.assertEqual(score(report)['first_failure'], 215)
        for change in (dict(output=row[:-1]), dict(output=row + '\n' + row), dict(cleanup_ok=False)):
            with self.assertRaises(ValueError):
                score(report | change)

    def test_skip_invalid_or_late_generation(self):
        source = json.dumps(dict(source=['def read_property(text, i):', '    return i']))
        isolate = Mock()
        for reason, seconds, raw in [('timeout', 35, ''), ('stop', 36, source), ('stop', 30, 'bad')]:
            data = dict(limit=35, seconds=seconds, reply=dict(reason=reason, raw=raw), passed=False)
            check(data, '', isolate)
            self.assertFalse(data['passed'])
        isolate.assert_not_called()
