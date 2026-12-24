from unittest import TestCase
from unittest.mock import Mock, patch

from benchmarks.m10b.guarded import assess
from benchmarks.m10b.migration_review import rehearse
from jarvis.__main__ import run_chat
from jarvis.database_review import HELP, Relation, handle_database_command, review_relation
from jarvis.desktop import respond


class DatabaseReviewTests(TestCase):
    def test_publication_requires_complete_backfill(self):
        for missing in (0, 1, 99, 100, 101, 500):
            with self.subTest(missing=missing):
                choice, detail = rehearse(missing)
                self.assertEqual(choice, 'contract' if missing == 0 else 'expand')
                self.assertEqual(detail, dict(missing=missing, strict=True, legacy=True,
                                               rolled_back=True))
        for missing in (-1, True, 1.5, 501):
            with self.assertRaises(ValueError):
                rehearse(missing)

    def test_schema_state_overrides_both_wrong_decisions(self):
        issues = [{'problem': 'finish', 'missing_usd': 0},
                  {'problem': 'link', 'link': ['orders.customer', 'customers.id', 'tenant']}]
        plan, _ = assess(issues, ['expand', 'scope'])
        self.assertEqual([p['label'] for p in plan], ['contract', 'references'])
        issues[0]['missing_usd'] = 1
        plan, _ = assess(issues, ['contract', 'cover'])
        self.assertEqual([p['label'] for p in plan], ['expand', 'references'])
        issues[1]['missing_usd'] = 0
        with self.assertRaises(ValueError):
            assess(issues, ['contract', 'cover'])

    def test_rehearsal_rejects_invalid_rollout(self):
        with patch('benchmarks.m10b.migration_review.contract'):
            with self.assertRaises(RuntimeError):
                rehearse(0)
            with self.assertRaises(RuntimeError):
                rehearse(1)

    def test_text_and_desktop_do_not_call_model_or_memory(self):
        session = Mock(model='local')
        command = '/db check sales.client_id clients.id branch index'
        expected = respond(session, command, Mock())
        self.assertIn('FOREIGN KEY ("branch", "client_id") REFERENCES "clients" ("branch", "id")', expected)
        self.assertIn('corrected', expected)
        output = Mock()
        run_chat(session, read=Mock(side_effect=[command, 'exit']), write=output)
        output.assert_any_call(expected)
        self.assertEqual(session.method_calls, [])

    def test_identifiers_and_untrusted_input(self):
        for arg in ['db', 'db check a.f a.id', 'db check a.t b.id t',
                    'db check a.id b.id id', 'db check a.col sqlite_master.name',
                    'db check a.id b.id t arbitrary', 'db check a.id b.id;DROP',
                    'db check a.id b.id t scoped extra', 'db check x.y z.k ' + 'a'*49]:
            with self.subTest(arg=arg), patch('jarvis.database_review.sqlite3.connect') as connect:
                self.assertEqual(handle_database_command('/' + arg), HELP)
                connect.assert_not_called()
        self.assertIsNone(handle_database_command('/other'))

    def test_valid_scoped_key_is_not_repaired(self):
        relation = Relation.parse('order.select', 'group.id')
        self.assertFalse(review_relation(relation, 'scoped')[1])
        for mode in ('bare', 'index'):
            self.assertTrue(review_relation(relation, mode)[1])

    def test_verification_failure_does_not_publish(self):
        with patch('jarvis.database_review._probe', return_value=None) as probe:
            reply = handle_database_command('/db check a.link b.id')
        self.assertEqual(probe.call_count, 2)
        self.assertIn('Could not verify', reply)
        self.assertNotIn('FOREIGN KEY', reply)

    def test_model_index_mistake_is_repaired_and_verified(self):
        issues = [{'problem': 'new field'}, {'problem': 'enforce client link',
                                            'link': ['orders.client', 'clients.id', 'shop']}]
        plan, details = assess(issues, ['contract', 'cover'])
        self.assertEqual([p['label'] for p in plan], ['contract', 'references'])
        self.assertTrue(details[1]['corrected'])
        self.assertIn('"shop"', details[1]['clause'])
        with patch('jarvis.database_review._probe', return_value=None):
            with self.assertRaises(RuntimeError):
                assess(issues, ['contract', 'cover'])

    def test_no_blind_repair_without_structure(self):
        plan, _ = assess([{'problem': 'wrong parent key'}, {'problem': 'charge'}],
                         ['cover', 'replay'])
        self.assertEqual(plan, [])
        plan, _ = assess([{'problem': 'SQLITE_BUSY_SNAPSHOT'}, {'problem': 'charge'}],
                         ['snapshot', 'replay'])
        self.assertEqual([p['label'] for p in plan], ['restart', 'replay'])
