"""Run with python -m benchmarks.m10b.benchmark. See TARGETS.md."""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from contextlib import closing, contextmanager, nullcontext
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Condition
from time import perf_counter

from .payments import record_payment


def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA synchronous=FULL')
    return db


def fingerprint(rows):
    payload = json.dumps(sorted(rows), separators=(',', ':')).encode()
    return len(rows), sum(row[3] for row in rows), sha256(payload).hexdigest()


def verify(db, expected):
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or list(
            db.execute('PRAGMA foreign_key_check')):
        raise ValueError('Integrity check failed')
    rows = db.execute('SELECT tenant,request_id,order_id,cents FROM payments').fetchall()
    if fingerprint(rows) != expected:
        raise ValueError('Payment manifest mismatch')
    for table, count in [('tenants', 10), ('customers', 10), ('orders', 1000)]:
        if db.execute(f'SELECT count(*) FROM {table}').fetchone()[0] != count:
            raise ValueError('Seed count mismatch')


class WriterQueue:
    """Give each waiting connection one transaction per turn in this process."""
    def __init__(self):
        self.changed = Condition()
        self.waiters = deque()

    @contextmanager
    def turn(self):
        token = object()
        with self.changed:
            self.waiters.append(token)
            if not self.changed.wait_for(lambda: self.waiters[0] is token, timeout=5):
                self.waiters.remove(token)
                raise TimeoutError('Writer queue timed out')
        try:
            yield
        finally:
            with self.changed:
                self.waiters.popleft()
                self.changed.notify_all()


def run(folder, *, queued=False):
    source = folder / 'source.db'
    snapshot = folder / 'snapshot.db'
    manifest = [(1 if i % 5 else 2 + (i // 5) % 9, str(i), 1 + i % 100, i + 1)
                for i in range(1000)]
    expected = fingerprint(manifest)
    with closing(connect(source)) as db, db:
        if db.execute('PRAGMA journal_mode=WAL').fetchone() != ('wal',):
            raise RuntimeError('WAL unavailable')
        db.executescript(Path(__file__).with_name('schema.sql').read_text())
        for tenant in range(1, 11):
            db.execute('INSERT INTO tenants VALUES (?)', (tenant,))
            db.execute('INSERT INTO customers VALUES (?,1)', (tenant,))
            db.executemany('INSERT INTO orders VALUES (?,?,1)',
                           [(tenant, i) for i in range(1, 101)])

    start = []
    queue = WriterQueue()
    barrier = Barrier(4, action=lambda: start.append(perf_counter()), timeout=10)

    def write(batch):
        durations = []
        waits = []
        queue_waits = []
        with closing(connect(source)) as db:
            barrier.wait()
            for payment in batch:
                before = perf_counter()
                with (queue.turn() if queued else nullcontext()), db:
                    admitted = perf_counter()
                    db.execute('BEGIN IMMEDIATE')
                    acquired = perf_counter()
                    record_payment(db, *payment)
                end = perf_counter()
                durations.append((end - before) * 1000)
                waits.append((acquired - admitted) * 1000)
                queue_waits.append((admitted - before) * 1000)
        return end, durations, waits, queue_waits

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(write, [manifest[i::4] for i in range(4)]))
    elapsed = max(end for end, *_ in results) - start[0]
    times = sorted(t for _, batch, *_ in results for t in batch)
    writers = [dict(max_lock_ms=round(max(waits), 3), total_lock_ms=round(sum(waits), 3),
                    max_queue_ms=round(max(q), 3), max_transaction_ms=round(max(batch), 3))
               for _, batch, waits, q in results]
    rate = len(times) / elapsed
    p95 = times[ceil(len(times) * .95) - 1]
    with closing(connect(source)) as db, closing(connect(snapshot)) as backup:
        verify(db, expected)
        db.backup(backup)
    before = perf_counter()
    restored = folder / 'restored.db'
    with closing(connect(snapshot)) as backup, closing(connect(restored)) as target:
        backup.backup(target)
    with closing(connect(restored)) as db:
        verify(db, expected)
    recovery = perf_counter() - before
    return dict(writers=writers, tps=round(rate, 2), p95_ms=round(p95, 3), max_ms=round(max(times), 3),
                restore_ms=round(recovery * 1000, 3), manifest=expected,
                passed=rate >= 100 and p95 <= 100 and recovery <= 5)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--queued', action='store_true')
    args = parser.parse_args()
    results = []
    for _ in range(3):
        with TemporaryDirectory() as folder:
            results.append(run(Path(folder), queued=args.queued))
    print(json.dumps(results, indent=2))
    raise SystemExit(int(not all(r['passed'] for r in results)))
