"""Inspect and rehearse the fixed USD payment rollout on disposable data."""
from contextlib import closing
import sqlite3

from .backfill import contract, expand, resume
from .benchmark import connect
from .evaluate import HERE


def rejects_null(db):
    db.execute('SAVEPOINT probe')
    try:
        db.execute("INSERT INTO payments VALUES(1,'probe',1,1,NULL)")
        return False
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_NOTNULL:
            raise
        return True
    finally:
        db.execute('ROLLBACK TO probe')
        db.execute('RELEASE probe')


def rehearse(missing):
    if type(missing) is not int or not 0 <= missing <= 500:
        raise ValueError('Invalid synthetic migration size')
    with closing(connect(':memory:')) as db:
        db.executescript((HERE / 'schema.sql').read_text())
        with db:
            db.execute('INSERT INTO tenants VALUES(1)')
            db.execute('INSERT INTO customers VALUES(1,1)')
            db.execute('INSERT INTO orders VALUES(1,1,1)')
            db.executemany('INSERT INTO payments VALUES(1,?,1,10)',
                           [(str(i),) for i in range(500)])
        expand(db)
        with db:
            db.execute("UPDATE payments SET currency='USD' WHERE rowid>?", (missing,))
        observed = db.execute('SELECT count(*) FROM payments WHERE currency IS NULL').fetchone()[0]
        if observed != missing or rejects_null(db):
            raise RuntimeError('Unexpected starting state')
        if observed:
            try:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    contract(db)
            except ValueError:
                pass
            else:
                raise RuntimeError('Premature contract accepted')
            if resume(db) != observed or resume(db):
                raise RuntimeError('Backfill failed to converge')
        with db:
            db.execute('BEGIN IMMEDIATE')
            contract(db)
            db.execute("INSERT INTO payments(tenant,request_id,order_id,cents) VALUES(1,'legacy',1,5)")
            if not rejects_null(db):
                raise RuntimeError('Explicit NULL accepted')
            rows = db.execute('SELECT count(*),sum(cents) FROM payments WHERE currency=?',
                              ('USD',)).fetchone()
            if rows != (501, 5005) or db.execute('PRAGMA foreign_key_check').fetchone():
                raise RuntimeError('Publication mismatch')
            db.rollback()
        if db.execute('PRAGMA user_version').fetchone() != (0,) or rejects_null(db):
            raise RuntimeError('Rehearsal rollback failed')
        return ('expand' if observed else 'contract'), dict(missing=observed, strict=True,
                                                          legacy=True, rolled_back=True)
