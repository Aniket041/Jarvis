"""Score retained outputs separately from generation and re-run compound checks."""
from collections import Counter
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from .contracts import run_case
from .evaluate import HERE, MODEL
from .guarded import assess
from .review import read


def receipts(name):
    return [json.loads(line) for line in (HERE / name).read_text().splitlines()]


def score(rows, cases_file='guarded_cases.json'):
    cases = read(cases_file)
    keys = read('fresh_key.json')
    expected = Counter((seed, case) for seed in (101, 202) for case in keys)
    if (len(keys) != 10 or keys.keys() != cases.keys()
            or Counter((r['seed'], r['case']) for r in rows) != expected
            or any(r['model'] != MODEL for r in rows) or len({r['digest'] for r in rows}) != 1):
        raise ValueError('Unexpected trial identities')
    manifest = {(r['seed'], r['case']): r['manifest'] for r in receipts('execution.jsonl')}
    report = {}
    for seed in (101, 202):
        rng = Random(seed)
        raw_misses, misses, repairs = [], [], []
        for case in read('fresh.json'):
            with TemporaryDirectory() as folder:
                observed = run_case(Path(folder), case, rng)
            if list(observed) != manifest[seed, case]:
                raise ValueError('Execution mismatch: ' + case)
            row = next(r for r in rows if r['seed'] == seed and r['case'] == case)
            if row.get('failure') or not 0 <= row['seconds'] <= 90:
                raw_misses.append(case)
                misses.append(case)
                continue
            plan, checks = assess(cases[case], row['raw'])
            labels = [p['label'] for p in plan]
            if labels != row['labels'] or checks != row['checks']:
                raise ValueError('Decision replay mismatch: ' + case)
            if row['raw'] != keys[case]:
                raw_misses.append(case)
            if labels != keys[case] or not all(
                    p['reason'] and p['evidence'] and p['recovery'] and p['drill'] for p in plan):
                misses.append(case)
            elif labels != row['raw']:
                repairs.append(case)
        report[seed] = dict(raw_misses=raw_misses, verified_misses=misses, repaired=repairs,
                            matches=len(keys)-len(misses))
    return report


if __name__ == '__main__':
    print(json.dumps(score(receipts('guarded_results.jsonl')), indent=2))
    print(json.dumps(score(receipts('migration_results.jsonl'), 'migration_cases.json'), indent=2))
