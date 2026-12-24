"""Compound incident oracles. Only fixed SQL on fresh disposable databases."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
from random import Random
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from .backfill import contract, expand, resume
from .benchmark import connect, fingerprint, verify
from .ledger import Ledger, recover
from .migration import seed
from .playbook import diagnose
from .review import read


def require(condition):
    if not condition:
        raise ValueError('Contract mismatch')


@contextmanager
def rejected(error):
    try:
        yield
    except error:
        return
    raise ValueError('Expected rejection')


def run_case(folder, case, rng):
    path = folder / 'stage.db'
    baseline = seed(path)
    order = rng.randrange(1, 101)
    amount = rng.randrange(1, 100000)
    key = str(rng.getrandbits(64))
    payment = (2, key, order, amount)
    post = dict(key=key, order_id=order, cents=amount)
    with closing(connect(path)) as db, closing(connect(path)) as peer:
        reader = Ledger(db, 2, 'reader')
        writer = Ledger(peer, 2, 'cashier')

        def commit():
            require(writer.request('post', **post) == (order, amount))
            baseline.append(payment)

        def fanout():
            with db:
                db.executemany('INSERT INTO items VALUES(2,?,?,?,?)',
                               [(order, i, i, amount) for i in range(1, 5)])
            for i in range(1, 4):
                writer.request('post', key=f'a{i}', order_id=order, cents=i)
                baseline.append((2, f'a{i}', order, i))
            require(dict(reader.request('balances'))[order] == 10 * amount - 6)

        def stale():
            db.execute('BEGIN')
            require(reader.request('totals') == [])
            commit()
            require(reader.request('totals') == [])
            try:
                db.execute('UPDATE payments SET cents=1 WHERE tenant=2')
            except sqlite3.OperationalError as exc:
                require(exc.sqlite_errorcode == sqlite3.SQLITE_BUSY_SNAPSHOT)
            else:
                raise ValueError('Stale promotion succeeded')
            db.rollback()
            require(reader.request('totals') == [(order, amount)])

        def foreign():
            with db:
                db.execute('UPDATE orders SET order_id=101 WHERE tenant=2 AND order_id=?', (order,))
            with rejected(sqlite3.IntegrityError):
                writer.request('post', **post)
            with db:
                db.execute('UPDATE orders SET order_id=? WHERE tenant=2 AND order_id=101', (order,))

        def retry():
            require(writer.request('post', **post) == (order, amount))
            with rejected(ValueError):
                writer.request('post', key=key, order_id=order, cents=amount+1)

        if case == 'licensing':
            foreign()
            commit()
            retry()
        elif case in ('fiscal', 'outage'):
            # Reproduce lock pressure. Four-writer fairness is measured separately.
            peer.execute('PRAGMA busy_timeout=0')
            db.execute('BEGIN IMMEDIATE')
            with rejected(sqlite3.OperationalError):
                writer.request('post', **post)
            db.rollback()
            if case == 'fiscal':
                fanout()
            else:
                commit()
                retry()
        elif case == 'retirement':
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE INDEX payment_totals ON payments(tenant,order_id,cents)')
                db.execute('PRAGMA user_version=1')
            commit()
            with rejected(PermissionError):
                reader.request('post', **post)
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('DROP INDEX payment_totals')
                db.execute('PRAGMA user_version=0')
            require(db.execute('PRAGMA user_version').fetchone() == (0,))
            require(not db.execute("SELECT 1 FROM sqlite_schema WHERE name='payment_totals'").fetchone())
        elif case == 'conversion':
            expand(db)
            db.execute('BEGIN')
            require(reader.request('totals') == [])
            commit()
            require(resume(peer) == 1000)
            require(dict(reader.request('balances'))[order] == 0)
            db.rollback()
            require(dict(reader.request('balances'))[order] == -amount)
        elif case == 'quarantine':
            commit()
            with closing(connect(':memory:')) as backup, closing(connect(':memory:')) as target:
                db.backup(backup)
                with db:
                    db.execute('UPDATE payments SET cents=1')
                with rejected(ValueError):
                    verify(db, fingerprint(baseline))
                recover(backup, target, [], 0, baseline)
                target.execute("INSERT INTO payments VALUES(2,'bad',1,1)")
                target.rollback()
                verify(target, fingerprint(baseline))
                return fingerprint(baseline)
        elif case == 'inventory':
            stale()
            db.execute('CREATE INDEX payment_totals ON payments(tenant,order_id,cents)')
            require(reader.request('totals') == [(order, amount)])
        elif case == 'archive':
            with closing(connect(':memory:')) as backup, closing(connect(':memory:')) as target:
                db.backup(backup)
                events = [(3, str(i), order, amount+i) for i in range(736)]
                with db:
                    db.executemany('INSERT INTO payments VALUES (?,?,?,?)', events)
                recover(backup, target, enumerate(events, 1), 735, baseline+events[:735])
                baseline.extend(events)
            fanout()
        elif case == 'closing':
            expand(db)
            resume(db)
            with db:
                db.execute('BEGIN IMMEDIATE')
                contract(db)
            foreign()
            with rejected(sqlite3.IntegrityError), db:
                db.execute("INSERT INTO payments VALUES(2,'bad',1,100,NULL)")
            commit()
            require(db.execute('SELECT currency FROM payments WHERE tenant=2').fetchall() == [('USD',)])
        elif case == 'scheduler':
            with rejected(PermissionError):
                reader.request('balances', tenant=1)
            stale()
            retry()
        else:
            raise ValueError('Unknown contract')
    with closing(connect(path)) as reopened:
        verify(reopened, fingerprint(baseline))
    return fingerprint(baseline)


def run():
    briefs, expected = read('fresh.json'), read('fresh_key.json')
    require(len(briefs) == 10 and briefs.keys() == expected.keys())
    for number in (101, 202):
        rng = Random(number)
        for case, brief in briefs.items():
            start = perf_counter()
            plan = diagnose(brief)
            require(sorted(p['label'] for p in plan) == sorted(expected[case]))
            with TemporaryDirectory() as temp:
                manifest = run_case(Path(temp), case, rng)
            print(json.dumps(dict(seed=number, case=case, manifest=manifest,
                                  ms=round((perf_counter()-start)*1000, 3))))


if __name__ == '__main__':
    run()
