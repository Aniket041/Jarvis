"""Check actual database behavior against independent expected outcomes."""
from collections import Counter
from contextlib import closing
import json
from random import Random
import sqlite3

from jarvis.database_review import handle_database_command
from .evaluate import HERE, MODEL
from .relationship_trial import propose, unsupported
from .timing import checked, timing
from .review import read


def outcome(db, sql, row):
    try:
        db.execute(sql, row)
    except sqlite3.IntegrityError:
        db.rollback()
        return 'insert'
    try:
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return 'commit'
    return 'ok'


def check(design, expected, seed):
    nullable, repeat, late = expected
    rng = Random(seed)
    key = tuple(rng.sample(range(100, 500), len(design.parts)))
    changed = (key[0]+1000, *key[1:])
    r = design.parts[0]
    slots = ','.join('?' for _ in range(len(key)+1))
    child = f'INSERT INTO "{r.child}" VALUES ({slots})'
    parent = f'INSERT INTO "{r.parent}" VALUES ({slots})'
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('PRAGMA foreign_keys=ON')
        for statement in design.statements():
            db.execute(statement)
        db.executemany(parent, [(13,*key), (37,*key), (37,*changed)])
        db.commit()
        results = [
            outcome(db, child, (13,*key)),
            outcome(db, child, (37,*key)),
            outcome(db, child, (13,*key)),
            outcome(db, child, (37, *([None]*len(key)))),
            outcome(db, child, (13,*changed)),
            outcome(db, child, (None,*key)),
        ]
        wanted = ['ok', 'ok', 'ok' if repeat else 'insert', 'ok' if nullable else 'insert',
                  'commit' if late else 'insert', 'insert']
        if len(key) > 1:
            for i in range(len(key)):
                results.append(outcome(db, child, (37, *key[:i], None, *key[i+1:])))
                wanted.append('insert')
        if results != wanted:
            return False
        if late:
            db.execute(child, (13,*changed))
            db.execute(parent, (13,*changed))
            db.commit()
        before = db.execute(f'SELECT * FROM "{r.child}" ORDER BY rowid').fetchall()
        db.execute(f'DELETE FROM "{r.child}"')
        db.rollback()
        return (len(before) == 2 + repeat + nullable + late
                and before == db.execute(f'SELECT * FROM "{r.child}" ORDER BY rowid').fetchall()
                and not db.execute('PRAGMA foreign_key_check').fetchone())


def explicit(item, expected):
    parts = item['link'][:]
    if expected is None:
        parts.extend(['required', 'many', 'immediate'])
        if item['link'][0].split('.')[0] != item['link'][1].split('.')[0]:
            parts.append('partial' if 'partial' in item['brief'] else 'cascade')
    else:
        nullable, repeat, late = expected
        parts.extend(['optional' if nullable else 'required', 'many' if repeat else 'unique',
                      'deferred' if late else 'immediate'])
    result = handle_database_command('/db design ' + ' '.join(parts))
    if expected is None:
        return 'CREATE TABLE' not in result and '/db design' in result
    return ('CREATE TABLE' in result and 'Tenant and key' in result and 'Roll back' in result
            and ('whole link may be absent' in result) == nullable
            and ('may share' in result) == repeat and ('before commit' in result) == late)


def score(rows, prefix='relationship'):
    cases, key = read(prefix + '_cases.json'), read(prefix + '_oracle.json')
    guarded = prefix in ('timing_a', 'timing_b')
    identities = Counter((s, k) for s in (101, 202) for k in key)
    if (len(key) != 10 or cases.keys() != key.keys()
            or Counter((r['seed'], r['case']) for r in rows) != identities
            or len({r['digest'] for r in rows}) != 1 or any(r['model'] != MODEL for r in rows)):
        raise ValueError('Missing, duplicate or mixed trials')
    result = {}
    for seed in (101, 202):
        misses, unsafe, corrected, declined = [], [], [], []
        for row in rows:
            if row['seed'] != seed:
                continue
            case = row['case']
            expected, item = key[case], cases[case]
            if (expected is not None or not guarded) and not explicit(item, expected):
                raise ValueError('Explicit command mismatch: ' + case)
            if row.get('failure') or not 0 <= row['seconds'] <= 90:
                misses.append(case)
                continue
            screened = timing(item) is None if guarded else prefix == 'screen' and unsupported(item)
            if row.get('screened', False) != screened:
                raise ValueError('Screen mismatch')
            if screened:
                declined.append(case)
                design = None
            elif guarded:
                design = checked(item, row['choice'])
                if row['timing'] != (design.timing if design else None):
                    raise ValueError('Timing mismatch')
                if design and design.timing != row['choice']['timing']:
                    corrected.append(case)
            else:
                design = propose(item['link'], row['choice'])
            if (design is not None) != row['accepted']:
                raise ValueError('Inconsistent decision')
            if expected is None:
                if design is not None:
                    unsafe.append(case)
                    misses.append(case)
            elif design is None or not check(design, expected, seed):
                misses.append(case)
        result[seed] = dict(matches=len(key)-len(misses), misses=misses, unsafe=unsafe)
        if guarded:
            result[seed].update(corrected=corrected, screened=declined)
    return result


if __name__ == '__main__':
    for prefix in ('relationship', 'screen', 'timing_a', 'timing_b'):
        lines = (HERE / (prefix + '_results.jsonl')).read_text().splitlines()
        print(prefix, json.dumps(score([json.loads(line) for line in lines], prefix), indent=2))
