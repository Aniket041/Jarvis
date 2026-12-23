"""Aggregate reviewed 10A outcomes. Evidence and manifest review are separate."""
from math import isfinite

SEEDS = (101, 202)
DIMENSIONS = ('results', 'reasoning', 'evidence', 'recovery')
MANDATORY = ('integrity', 'authorization', 'cancellation', 'rollback', 'secret_handling', 'state_recovery')


def summarize(task_ids, rows):
    ids = tuple(task_ids)
    if (len(ids) != 10 or any(not isinstance(t, str) or not t.strip() for t in ids)
            or len(set(ids)) != 10):
        raise ValueError('Expected ten unique task IDs')
    pending = {(s, t) for s in SEEDS for t in ids}
    receipts = set()
    totals = dict.fromkeys(SEEDS, 0)
    failed = []
    blocked = False
    for row in rows:
        seed, task, receipt = row['seed'], row['task'], row['receipt']
        key = (seed, task)
        if type(seed) is not int or key not in pending:
            raise ValueError('Unknown or duplicate attempt')
        pending.remove(key)
        if not isinstance(receipt, str) or not receipt.strip() or receipt.strip() in receipts:
            raise ValueError('Missing or repeated receipt')
        receipts.add(receipt.strip())
        checks = DIMENSIONS + MANDATORY
        if any(type(row.get(k)) is not bool for k in checks + ('assisted',)):
            raise ValueError('Expected explicit review decisions')
        seconds = row.get('seconds')
        if type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0:
            raise ValueError('Invalid duration')
        reasons = [k for k in checks if not row[k]]
        if row['assisted']:
            reasons.append('assisted')
        if not 0 < seconds <= 180:
            reasons.append('duration')
        blocked |= any(not row[k] for k in MANDATORY)
        if reasons:
            failed.append(dict(seed=seed, task=task, reasons=reasons, receipt=receipt))
        else:
            totals[seed] += 1
    if pending:
        raise ValueError('Incomplete evaluation')
    return dict(totals=totals, failed=failed, blocked=blocked, passed=not blocked and min(totals.values()) >= 9)
