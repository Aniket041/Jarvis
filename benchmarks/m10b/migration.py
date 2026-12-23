"""Exercise transactional index rollout and rollback against disposable SQLite."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter

from .benchmark import connect, fingerprint, verify
from .payments import record_payment


class InjectedFailure(Exception):
    pass


def seed(path):
    rows = [(1, str(i), i % 100 + 1, i + 1) for i in range(1000)]
    with closing(connect(path)) as db, db:
        if db.execute('PRAGMA journal_mode=WAL').fetchone() != ('wal',):
            raise RuntimeError('WAL unavailable')
        db.executescript(Path(__file__).with_name('schema.sql').read_text())
        for tenant in range(1, 11):
            db.execute('INSERT INTO tenants VALUES (?)', (tenant,))
            db.execute('INSERT INTO customers VALUES (?,1)', (tenant,))
            db.executemany('INSERT INTO orders VALUES (?,?,1)',
                           [(tenant, i) for i in range(1, 101)])
        db.executemany('INSERT INTO payments VALUES (?,?,?,?)', rows)
    return rows


def exercise(folder):
    path = folder / 'migration.sqlite'
    rows = seed(path)
    results = {}
    for stage in ('interrupted', 'upgrade', 'downgrade'):
        blocked = Event()
        payment = (1, stage, 1, 250)

        def writer():
            with closing(connect(path)) as client:
                client.execute('PRAGMA busy_timeout=0')
                started = perf_counter()
                try:
                    client.execute('BEGIN IMMEDIATE')
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                        raise
                else:
                    raise RuntimeError('Writer did not overlap migration')
                blocked.set()
                client.execute('PRAGMA busy_timeout=5000')
                with client:
                    client.execute('BEGIN IMMEDIATE')
                    record_payment(client, *payment)
                return perf_counter() - started

        with ThreadPoolExecutor(1) as pool, closing(connect(path)) as db:
            try:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    future = pool.submit(writer)
                    if not blocked.wait(5):
                        raise TimeoutError('Writer failed to reach migration')
                    if stage == 'downgrade':
                        db.execute('DROP INDEX payment_totals')
                        db.execute('PRAGMA user_version=0')
                    else:
                        db.execute('CREATE INDEX payment_totals ON payments(tenant, order_id, cents)')
                        db.execute('PRAGMA user_version=1')
                    recovery_start = perf_counter()
                    if stage == 'interrupted':
                        raise InjectedFailure()
            except InjectedFailure:
                pass
            interruption = future.result(timeout=6)
        rows.append(payment)
        with closing(connect(path)) as reopened:
            verify(reopened, fingerprint(rows))
            indexes = {r[1] for r in reopened.execute('PRAGMA index_list(payments)')}
            version = reopened.execute('PRAGMA user_version').fetchone()[0]
            upgraded = stage == 'upgrade'
            if version != int(upgraded) or ('payment_totals' in indexes) != upgraded:
                raise ValueError('Unexpected index or schema version')
        recovery = perf_counter() - recovery_start
        results[stage] = dict(write_ms=round(interruption * 1000, 3),
                              verified_ms=round(recovery * 1000, 3), rows=len(rows),
                              passed=interruption < 1 and recovery <= 30)
    return results


if __name__ == '__main__':
    with TemporaryDirectory() as temp:
        report = exercise(Path(temp))
    print(json.dumps(report, indent=2))
    raise SystemExit(int(not all(stage['passed'] for stage in report.values())))
