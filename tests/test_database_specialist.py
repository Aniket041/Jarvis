import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from benchmarks.m10b.decompose import split_decision
from benchmarks.m10b.evaluate import CATALOG
from benchmarks.m10b.score_specialist import score, separate_score
from benchmarks.m10b.specialist import HERE, MODEL, select


class SpecialistChecks(TestCase):
    def test_restore_before_cancellation_preserves_original_score(self):
        rows = [json.loads(r) for r in (HERE / 'separate_results.jsonl').read_text().splitlines()]
        for misses in separate_score(rows, original=True).values():
            self.assertIn('quarantine', misses)
        for misses in separate_score(rows).values():
            self.assertNotIn('quarantine', misses)
        for row in rows:
            if row['case'] == 'quarantine':
                row['labels'].reverse()
        for misses in separate_score(rows).values():
            self.assertIn('quarantine', misses)

    def test_separate_calls_use_only_reviewed_remedies(self):
        client = Mock()
        with self.assertRaises(ValueError):
            split_decision(client, 'xy', 101)
        client.chat.assert_not_called()
        def answer(key):
            return SimpleNamespace(eval_count=2, message=SimpleNamespace(
                content=json.dumps({'option': CATALOG.get(key, key)})))
        client.chat.side_effect = [answer('scope'), answer('fifo'), answer('scope'), answer('unknown')]
        plan, tokens = split_decision(client, ['one', 'two'], 101)
        self.assertEqual([r['label'] for r in plan], ['scope', 'fifo'])
        self.assertEqual(tokens, 4)
        self.assertEqual(split_decision(client, ['one', 'two'], 101)[0], [])

    def test_only_fixed_guidance(self):
        for raw in ('null', '[]', '{}', '{"first":"scope","second":"unknown"}',
                    '{"first":"abort","second":"abort"}',
                    '{"first":"DROP TABLE","second":"scope"}',
                    '{"first":"scope","second":"abort","sql":"select 1"}'):
            self.assertEqual(select(raw), [])
        plan = select('{"first":"scope","second":"abort"}')
        self.assertEqual([p['label'] for p in plan], ['scope', 'abort'])
        self.assertTrue(all(p['evidence'] and p['recovery'] for p in plan))

    def test_replay_rejects_incomplete_or_mixed_batches(self):
        rows = [json.loads(line) for line in (HERE / 'challenge4.jsonl').read_text().splitlines()]
        self.assertEqual(set(score(rows, MODEL)), {101, 202})
        for batch in (rows[:-1], rows + rows[:1], [dict(rows[0], digest='different')] + rows[1:]):
            with self.assertRaises(ValueError):
                score(batch, MODEL)

    def test_timeout_and_invalid_output_cannot_score(self):
        rows = [json.loads(line) for line in (HERE / 'challenge4.jsonl').read_text().splitlines()]
        for row in rows:
            if row['seed'] == 101:
                row['seconds'] = 91
            else:
                row['raw'] = 'not JSON'
        self.assertEqual([s['matches'] for s in score(rows, MODEL).values()], [0, 0])
