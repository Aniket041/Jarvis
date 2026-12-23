from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.m10b.backfill import batch, exercise, expand, resume
from benchmarks.m10b.benchmark import connect
from benchmarks.m10b.migration import seed
from benchmarks.m10b.payments import record_payment


class BackfillTests(TestCase):
    def test_abrupt_exit_preserves_acknowledged_rows(self):
        with TemporaryDirectory() as temp:
            report = exercise(Path(temp))
        self.assertEqual((report['acknowledged'], report['resumed']), (1002, 700))

    def test_tenant_scope_and_legacy_replay(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'orders.db'
            seed(path)
            with closing(connect(path)) as db:
                expand(db)
                with self.assertRaises(ValueError):
                    batch(db)
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    record_payment(db, 2, '0', 1, 200)
                    record_payment(db, 2, '0', 1, 200)
                self.assertEqual(db.execute("SELECT tenant,currency FROM payments "
                    "WHERE request_id='0' ORDER BY tenant").fetchall(), [(1, None), (2, 'USD')])
                with self.assertRaises(sqlite3.IntegrityError), db:
                    db.execute("INSERT INTO payments VALUES(1,'other',1,100,'EUR')")
                self.assertEqual(resume(db), 1000)
                self.assertEqual(resume(db), 0)
