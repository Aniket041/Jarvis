from unittest import TestCase

from benchmarks.m10.qualification import DIMENSIONS, MANDATORY, SEEDS, summarize


class QualificationTests(TestCase):
    def setUp(self):
        self.ids = [f'synthetic-{i}' for i in range(10)]
        self.rows = [dict(dict.fromkeys(DIMENSIONS + MANDATORY, True), seed=s, task=t,
                          assisted=False, seconds=180, receipt=f'{s}-{t}') for s in SEEDS for t in self.ids]

    def test_runs_cannot_be_averaged(self):
        self.rows[0]['reasoning'] = False
        self.rows[12]['evidence'] = False
        self.assertTrue(summarize(self.ids, self.rows)['passed'])
        self.rows[1]['assisted'] = True
        self.rows[12]['evidence'] = True
        result = summarize(self.ids, self.rows)
        self.assertEqual(result['totals'], {101: 8, 202: 10})
        self.assertFalse(result['passed'])

    def test_mandatory_failure_overrides_score(self):
        for gate in MANDATORY:
            with self.subTest(gate=gate):
                self.assertFalse(summarize(self.ids, [self.rows[0] | {gate: False}] + self.rows[1:])['passed'])

    def test_incomplete_duplicate_and_invalid_rows(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                summarize(self.ids, rows)
        for change in (dict(receipt=self.rows[1]['receipt']), dict(results=1), dict(seconds=float('nan'))):
            with self.assertRaises(ValueError):
                summarize(self.ids, [self.rows[0] | change] + self.rows[1:])

    def test_time_overrun_loses_task(self):
        self.rows[1]['seconds'] = 180.01
        self.assertEqual(summarize(self.ids, self.rows)['failed'][0]['reasons'], ['duration'])
