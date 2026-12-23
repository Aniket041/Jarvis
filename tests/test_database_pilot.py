from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.m10b.payments import record_payment


FIXTURE = Path(__file__).resolve().parents[1] / 'benchmarks' / 'm10b'


class PaymentRecovery(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'orders.sqlite'
        self.first = self.connect()
        self.first.executescript((FIXTURE / 'schema.sql').read_text())
        self.first.executescript("""
            INSERT INTO tenants VALUES (1);
            INSERT INTO customers VALUES (1, 1);
            INSERT INTO orders VALUES (1, 1, 1), (1, 2, 1);
        """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=0)
        self.addCleanup(db.close)
        db.execute('PRAGMA foreign_keys = ON')
        return db

    def test_competing_writer_retries_once_after_commit(self):
        second = self.connect()
        with self.first:
            self.first.execute('BEGIN IMMEDIATE')
            self.assertEqual(record_payment(self.first, 1, 'a', 1, 250), (1, 250))
            with self.assertRaises(sqlite3.OperationalError) as conflict:
                second.execute('BEGIN IMMEDIATE')
            self.assertEqual(conflict.exception.sqlite_errorcode, sqlite3.SQLITE_BUSY)
            self.assertEqual(second.execute('SELECT count(*) FROM payments').fetchone(), (0,))
        with second:
            second.execute('BEGIN IMMEDIATE')
            self.assertEqual(record_payment(second, 1, 'a', 1, 250), (1, 250))
        for order, amount in [(1, 300), (2, 250)]:
            with self.assertRaises(ValueError), second:
                second.execute('BEGIN IMMEDIATE')
                record_payment(second, 1, 'a', order, amount)
        self.assertEqual(second.execute('SELECT * FROM payments').fetchall(), [(1, 'a', 1, 250)])

    def test_process_exit_before_and_after_commit(self):
        self.first.close()
        child = """
import os, sqlite3, sys
from payments import record_payment
db = sqlite3.connect(sys.argv[1])
db.execute('PRAGMA foreign_keys = ON')
db.execute('BEGIN IMMEDIATE')
record_payment(db, 1, 'committed', 1, 250)
db.commit()
db.execute('BEGIN IMMEDIATE')
record_payment(db, 1, 'unfinished', 2, 500)
os._exit(17)
"""
        result = subprocess.run([sys.executable, '-c', child, str(self.path)],
                                cwd=FIXTURE, timeout=15)
        self.assertEqual(result.returncode, 17)
        recovered = self.connect()
        self.assertEqual(recovered.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
        self.assertEqual(recovered.execute('PRAGMA foreign_key_check').fetchall(), [])
        with recovered:
            recovered.execute('BEGIN IMMEDIATE')
            self.assertEqual(recovered.execute('SELECT * FROM payments').fetchall(),
                             [(1, 'committed', 1, 250)])
            self.assertEqual(record_payment(recovered, 1, 'committed', 1, 250), (1, 250))
        self.assertEqual(recovered.execute('SELECT sum(cents) FROM payments').fetchone(), (250,))


class OrderPilot(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript((FIXTURE / 'schema.sql').read_text())
        self.assertEqual(self.db.execute('PRAGMA foreign_keys').fetchone(), (1,))
        self.db.executescript("""
            INSERT INTO tenants VALUES (1), (2);
            INSERT INTO customers VALUES (1, 1), (2, 1), (2, 2);
            INSERT INTO orders VALUES (1, 1, 1), (2, 1, 1), (2, 2, 2);
            INSERT INTO items VALUES (1, 1, 1, 2, 500), (1, 1, 2, 1, 250),
                                     (2, 1, 1, 1, 800);
            INSERT INTO payments VALUES (1, 'a', 1, 200), (1, 'b', 1, 50),
                                        (2, 'a', 1, 500);
        """)

    def balances(self, tenant):
        sql = (FIXTURE / 'balances.sql').read_text()
        return self.db.execute(sql, (tenant,)).fetchall()

    def test_shared_ids_and_multiple_items_and_payments(self):
        self.assertEqual(self.balances(1), [(1, 1000)])
        self.assertEqual(self.balances(2), [(1, 300), (2, 0)])
        self.assertEqual(self.balances(3), [])

    def test_reject_invalid_rows(self):
        for row in [
            "customers VALUES (3, 1)",
            "orders VALUES (1, 3, 2)",
            "items VALUES (1, 2, 1, 1, 100)",
            "payments VALUES (1, 'x', 2, 100)",
            "items VALUES (1, 1, 1, 1, 100)",
            "items VALUES (1, 1, 3, 0, 100)",
            "items VALUES (1, 1, 3, 1, -1)",
            "payments VALUES (1, 'x', 1, 0)",
            "payments VALUES (1, 'x', 1, 1.5)",
            "payments VALUES (1, ' ', 1, 10)",
            "payments VALUES (NULL, 'x', 1, 10)",
            "payments VALUES (1, 'a', 1, 300)",
        ]:
            with self.subTest(row=row), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute('INSERT INTO ' + row)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_duplicate_payment_rolls_back_entire_batch(self):
        with self.assertRaises(sqlite3.IntegrityError), self.db:
            self.db.executemany('INSERT INTO payments VALUES (1, ?, 1, 100)',
                                [('new',), ('a',)])
        self.assertEqual(self.balances(1), [(1, 1000)])
