"""Reproducible, disposable SQLite portfolio. No user paths or generated SQL."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter

from . import backfill, benchmark, migration
from .benchmark import connect, fingerprint, verify
from .ledger import Ledger, REPORT, recover


def publication(folder):
    details = backfill.exercise(folder)
    path = folder / 'pilot.sqlite'
    rows = [(1, str(i), i % 100 + 1, i + 1) for i in range(1000)]
    rows.extend([(1, 'during', 1, 500), (1, 'after', 2, 100)])
    with closing(connect(path)) as db, closing(connect(path)) as peer:
        peer.execute('PRAGMA busy_timeout=0')
        for cancel in (True, False):
            start = perf_counter()
            with db:
                db.execute('BEGIN IMMEDIATE')
                try:
                    peer.execute('BEGIN IMMEDIATE')
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                        raise
                else:
                    raise RuntimeError('Missing lock conflict')
                backfill.contract(db)
                if cancel:
                    db.rollback()
            rows.append((1, str(cancel), 1, 200))
            Ledger(peer, 1, 'cashier').request('post', key=str(cancel), order_id=1, cents=200)
            wait = perf_counter() - start
            verify(peer, fingerprint(rows))
            if peer.execute('PRAGMA user_version').fetchone()[0] != (0 if cancel else 2):
                raise ValueError('Incorrect publication state')
            if peer.execute("SELECT 1 FROM payments WHERE currency IS NOT 'USD'").fetchone():
                raise ValueError('Missing legacy default')
            elapsed = perf_counter() - start
            details['cancel' if cancel else 'publish'] = dict(
                writer_ms=round(wait*1000, 3), verified_ms=round(elapsed*1000, 3), rows=len(rows))
            details['passed'] &= wait < 1 and elapsed <= 30
    return details


def reporting(folder):
    path = folder / 'reports.db'
    migration.seed(path)
    expected = Counter()
    rows = []
    for i in range(49000):
        tenant = 1 if i % 49 < 39 else 2 + i % 9
        order = 1 + (i * 31) % 100
        cents = 1 + i % 20000
        rows.append((tenant, f'r{i}', order, cents))
        if tenant == 1:
            expected[order] += cents
    for i in range(1000):
        expected[i % 100 + 1] += i + 1
    with closing(connect(path)) as db:
        with db:
            db.executemany('INSERT INTO payments VALUES (?,?,?,?)', rows)
        reader = Ledger(db, 1, 'reader')
        result = {}
        for stage in ('before', 'after'):
            if stage == 'after':
                db.execute('CREATE INDEX payment_totals ON payments(tenant,order_id,cents)')
                db.execute('ANALYZE')
            plan = [r[-1] for r in db.execute('EXPLAIN QUERY PLAN ' + REPORT + ' ', (1,))]
            samples = []
            for _ in range(20):
                start = perf_counter()
                actual = reader.request('totals')
                samples.append(1000 * (perf_counter() - start))
                if actual != sorted(expected.items()):
                    raise ValueError('Report mismatch')
            p95 = sorted(samples)[18]
            result[stage] = dict(p95_ms=round(p95, 3), plan=plan)
        result.update(passed=p95 <= 250 and any('COVERING INDEX payment_totals' in s for s in plan),
                      hot_rows=40000, total_rows=50000)
        return result


def point_in_time(folder):
    path = folder / 'original.db'
    base = migration.seed(path)
    events = [(2, f'evt{i}', i % 100 + 1, i * 13) for i in range(1, 501)]
    journal = list(enumerate(events, 1))
    baseline = base + events[:417]
    with closing(connect(path)) as db, closing(connect(folder / 'backup.db')) as snapshot:
        db.backup(snapshot)
        with db:
            db.executemany('INSERT INTO payments VALUES (?,?,?,?)', events)
        start = perf_counter()
        with closing(connect(folder / 'candidate.db')) as target:
            recover(snapshot, target, journal, 417, baseline)
        with closing(connect(folder / 'candidate.db')) as reopened:
            verify(reopened, fingerprint(baseline))
        elapsed = perf_counter() - start
        verify(db, fingerprint(base + events))
    return dict(ms=round(elapsed*1000, 3), manifest=fingerprint(baseline), passed=elapsed <= 5)


def run():
    results = {}
    for name, check in [('direct', benchmark.run), ('fifo', lambda p: benchmark.run(p, queued=True)),
                        ('migration', migration.exercise), ('currency', publication),
                        ('report', reporting), ('recovery', point_in_time)]:
        results[name] = []
        for _ in range(3):
            with TemporaryDirectory() as temp:
                item = check(Path(temp))
            if name == 'migration':
                item['passed'] = all(r['passed'] for r in item.values())
            results[name].append(item)
    results['passed'] = all(r['passed'] for batch in results.values() for r in batch)
    return results


if __name__ == '__main__':
    results = run()
    print(json.dumps(results, indent=2))
    raise SystemExit(int(not results['passed']))
