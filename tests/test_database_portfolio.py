import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.m10b import backfill
from benchmarks.m10b.benchmark import connect, fingerprint, verify
from benchmarks.m10b.ledger import Ledger, recover
from benchmarks.m10b.migration import seed
from benchmarks.m10b.playbook import CONTROLS, INDICATORS, diagnose
from benchmarks.m10b.review import review


class LedgerChecks(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'stage.db'
        self.base = seed(self.path)
        self.db = self.open(self.path)

    def open(self, path):
        db = connect(path)
        self.addCleanup(db.close)
        return db

    def test_identity_is_not_request_data(self):
        reader = Ledger(self.db, 2, 'reader')
        post = dict(key='1', order_id=1, cents=99)
        for operation, params in [('post', post), ('totals', {'tenant': 1}),
                                  ('balances', {'role': 'cashier'}), ('sql', {'query': 'SELECT 1'})]:
            with self.assertRaises(PermissionError):
                reader.request(operation, **params)
        for tenant, role in [(True, 'reader'), (11, 'cashier'), (1, 'admin')]:
            with self.assertRaises(PermissionError):
                Ledger(self.db, tenant, role)
        writer = Ledger(self.db, 2, 'cashier')
        with self.assertRaises(PermissionError):
            writer.request('post', tenant=1, **post)
        self.assertEqual(reader.request('totals'), [])
        for _ in range(2):
            writer.request('post', **post)
        self.assertEqual(reader.request('totals'), [(1, 99)])
        self.assertEqual(reader.request('balances')[0], (1, -99))
        with self.assertRaises(ValueError):
            writer.request('post', key='1', order_id=1, cents=98)
        verify(self.db, fingerprint(self.base + [(2, '1', 1, 99)]))

    def test_stale_upgrade_must_restart(self):
        reader = Ledger(self.db, 2, 'reader')
        self.db.execute('BEGIN')
        self.assertEqual(reader.request('totals'), [])
        peer = self.open(self.path)
        Ledger(peer, 2, 'cashier').request('post', key='fresh', order_id=1, cents=100)
        self.assertEqual(reader.request('balances')[0], (1, 0))
        with self.assertRaises(sqlite3.OperationalError) as busy:
            self.db.execute("INSERT INTO payments VALUES(2,'stale',1,50)")
        self.assertEqual(busy.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY_SNAPSHOT)
        self.db.rollback()
        self.assertEqual(reader.request('balances')[0], (1, -100))
        Ledger(self.db, 2, 'cashier').request('post', key='recalculated', order_id=1, cents=25)
        self.assertEqual(reader.request('totals'), [(1, 125)])

    def test_invalid_request_never_starts_a_transaction(self):
        writer = Ledger(self.db, 1, 'cashier')
        for key, amount in [('x', True), ('x', 1.5), ('x', 2**63), ('\t', 1), ('a\x00b', 5)]:
            with self.assertRaises(ValueError):
                writer.request('post', key=key, order_id=1, cents=amount)
            self.assertFalse(self.db.in_transaction)
        verify(self.db, fingerprint(self.base))

    def test_contract_blocks_partial_and_invalid_rows(self):
        db = self.db
        backfill.expand(db)
        with self.assertRaises(ValueError), db:
            db.execute('BEGIN IMMEDIATE')
            backfill.contract(db)
        backfill.resume(db)
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE INDEX payment_totals ON payments(tenant,order_id,cents)')
            backfill.contract(db)
        self.assertIn('payment_totals', [r[1] for r in db.execute('PRAGMA index_list(payments)')])
        self.assertFalse(db.execute("SELECT 1 FROM sqlite_schema WHERE name IN "
                                    "('legacy_currency','missing_currency')").fetchone())
        with db:
            db.execute('UPDATE orders SET order_id=101 WHERE tenant=2 AND order_id=100')
        for order, amount, currency in [(1, 5, None), (1, 5, 'EUR'), (1, 0, 'USD'), (100, 5, 'USD')]:
            with self.assertRaises(sqlite3.IntegrityError), db:
                db.execute("INSERT INTO payments VALUES(2,'bad',?,?,?)", (order, amount, currency))
        verify(db, fingerprint(self.base))

    def test_recovery_rejects_gap_corruption_truncation_and_live_target(self):
        payment = (2, 'new', 1, 6)
        expected = self.base + [payment]
        for journal in [[], [(2, payment)], [(1, (2, 'new', 1, 7))]]:
            destination = self.open(':memory:')
            with self.assertRaises(ValueError):
                recover(self.db, destination, journal, 1, expected)
            verify(destination, fingerprint(self.base))
        with self.assertRaises(ValueError):
            recover(self.db, self.db, [], 0, self.base)
        with self.db:
            self.db.execute('UPDATE orders SET order_id=999 WHERE tenant=2 AND order_id=1')
        with self.assertRaisesRegex(ValueError, 'Reference data'):
            recover(self.db, self.open(':memory:'), [], 0, self.base)

    def test_cancel_import_preserves_previous_commit(self):
        db = self.db
        with self.assertRaises(sqlite3.OperationalError) as cancelled, db:
            db.execute("INSERT INTO payments VALUES(2,'pending',1,1)")
            db.set_progress_handler(lambda: 1, 10)
            try:
                db.execute("UPDATE payments SET cents=cents+1")
            finally:
                db.set_progress_handler(None, 0)
        self.assertEqual(cancelled.exception.sqlite_errorcode, sqlite3.SQLITE_INTERRUPT)
        verify(db, fingerprint(self.base))


class PlaybookChecks(TestCase):
    def test_review_all_receipts(self):
        self.assertEqual(CONTROLS.keys(), INDICATORS.keys())
        for cases in review()['guide_pairs'].values():
            self.assertGreaterEqual(len(cases), 9)

    def test_abstention_and_no_request_echo(self):
        for text in ('', 'drop table', 'permission', 'permission starvation backfill', 'x'*2001):
            self.assertEqual(diagnose(text), [])
        plan = diagnose('read-only permission and backfill synthetic-canary')
        self.assertEqual(len(plan), 2)
        self.assertNotIn('synthetic-canary', str(plan))
