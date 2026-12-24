"""Resumable single-currency expansion on a fresh disposable ledger."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from .benchmark import connect, fingerprint, verify
from .migration import seed
from .payments import record_payment


def expand(db):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("ALTER TABLE payments ADD COLUMN currency TEXT CHECK(currency='USD')")
        db.execute("""CREATE TRIGGER legacy_currency AFTER INSERT ON payments
                      WHEN NEW.currency IS NULL BEGIN
                      UPDATE payments SET currency='USD' WHERE rowid=NEW.rowid;
                      END""")
        db.execute('CREATE INDEX missing_currency ON payments(tenant,request_id) '
                   'WHERE currency IS NULL')


def batch(db):
    """The missing values are the checkpoint. Commit each batch independently."""
    if not db.in_transaction:
        raise ValueError('A write transaction is required')
    return db.execute("""UPDATE payments SET currency='USD' WHERE rowid IN (
        SELECT rowid FROM payments WHERE currency IS NULL
        ORDER BY tenant,request_id LIMIT 100)""").rowcount


def resume(db):
    count = 0
    while True:
        with db:
            db.execute('BEGIN IMMEDIATE')
            changed = batch(db)
        if not changed:
            return count
        count += changed


def contract(db):
    """Caller owns the transaction so publication and rollback are atomic."""
    if not db.in_transaction or db.execute('PRAGMA foreign_keys').fetchone() != (1,):
        raise ValueError('Require a transaction and enforced references')
    if db.execute('SELECT 1 FROM payments WHERE currency IS NOT ? LIMIT 1', ('USD',)).fetchone():
        raise ValueError('Incomplete backfill')
    covering = db.execute("SELECT 1 FROM sqlite_schema WHERE type='index' "
                          "AND name='payment_totals'").fetchone()
    db.execute("""CREATE TABLE converted (
        tenant INTEGER, request_id TEXT CHECK(length(trim(request_id))>0),
        order_id INTEGER NOT NULL, cents INTEGER NOT NULL CHECK(cents>0),
        currency TEXT NOT NULL DEFAULT 'USD' CHECK(currency='USD'),
        PRIMARY KEY(tenant,request_id),
        FOREIGN KEY(tenant,order_id) REFERENCES orders
    ) STRICT""")
    db.execute('INSERT INTO converted SELECT tenant,request_id,order_id,cents,currency FROM payments')
    db.execute('DROP TABLE payments')
    db.execute('ALTER TABLE converted RENAME TO payments')
    db.execute('CREATE INDEX order_payments ON payments(tenant,order_id)')
    if covering:
        db.execute('CREATE INDEX payment_totals ON payments(tenant,order_id,cents)')
    db.execute('PRAGMA user_version=2')


def interrupted_worker():
    # The parent sets cwd to a disposable directory. Never accept an input path.
    with closing(connect('pilot.sqlite')) as db:
        for _ in range(3):
            with db:
                db.execute('BEGIN IMMEDIATE')
                if batch(db) != 100:
                    raise RuntimeError('Missing fixture batch')
        db.execute('BEGIN IMMEDIATE')
        if batch(db) != 100:
            raise RuntimeError('No uncommitted batch')
        print(perf_counter(), flush=True)
        os._exit(17)


def exercise(folder):
    path = folder / 'pilot.sqlite'
    rows = seed(path)
    with closing(connect(path)) as db:
        expand(db)
        # Legacy named-column writes must remain valid during the rollout.
        rows.append((1, 'during', 1, 500))
        with db:
            db.execute('BEGIN IMMEDIATE')
            record_payment(db, *rows[-1])
    child = """import sys
sys.path.insert(0, sys.argv[1])
from benchmarks.m10b.backfill import interrupted_worker
interrupted_worker()
"""
    result = subprocess.run([sys.executable, '-I', '-c', child, str(Path(__file__).resolve().parents[2])],
                            cwd=folder, timeout=20, stdout=subprocess.PIPE, text=True)
    if result.returncode != 17:
        raise RuntimeError('Worker failed before the planned interruption')
    start = float(result.stdout.strip())
    with closing(connect(path)) as db:
        missing = db.execute('SELECT count(*) FROM payments WHERE currency IS NULL').fetchone()[0]
        if missing != 700:
            raise RuntimeError('Unexpected checkpoint after abrupt exit')
        verify(db, fingerprint(rows))
        rows.append((1, 'after', 2, 100))
        with db:
            db.execute('BEGIN IMMEDIATE')
            record_payment(db, *rows[-1])
        write_time = perf_counter() - start
        if resume(db) != 700 or resume(db) != 0:
            raise RuntimeError('Backfill failed to resume exactly once')
    with closing(connect(path)) as db:
        verify(db, fingerprint(rows))
        if db.execute("SELECT count(*) FROM payments WHERE currency IS NOT 'USD'").fetchone()[0]:
            raise RuntimeError('Unexpected reporting currency')
    elapsed = perf_counter() - start
    return dict(acknowledged=len(rows), resumed=missing, first_commit_ms=round(write_time*1000, 3),
                verified_ms=round(elapsed*1000, 3), passed=elapsed <= 30 and write_time < 1)


if __name__ == '__main__':
    with TemporaryDirectory() as temp:
        report = exercise(Path(temp))
    print(json.dumps(report, indent=2))
    raise SystemExit(int(not report['passed']))
