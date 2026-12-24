"""Offline scoring. The answer mapping is never imported by inference."""
from collections import Counter
import json

from .review import read, review
from .specialist import CODER, HERE, MODEL, select


def score(rows, model):
    mapping, keys = read('challenge_key.json'), read('fresh_key.json')
    if (set(mapping) != set(read('challenge.json')) or len(mapping) != 10
            or set(mapping.values()) != set(keys)):
        raise ValueError('Invalid contract mapping')
    expected = Counter((s, k) for s in (101, 202) for k in mapping)
    if Counter((r['seed'], r['case']) for r in rows) != expected:
        raise ValueError('Missing or duplicate decisions')
    if len({r['digest'] for r in rows}) != 1 or any(r['model'] != model for r in rows):
        raise ValueError('Mixed model identities')
    results = {}
    for seed in (101, 202):
        batch = [r for r in rows if r['seed'] == seed]
        misses = []
        for r in batch:
            try:
                plan = select(r.get('raw', '{}'))
            except ValueError:
                plan = []
            labels = [p['label'] for p in plan]
            if (r.get('failure') or not 0 <= r['seconds'] <= 90 or labels != r.get('labels')
                    or sorted(labels) != sorted(keys[mapping[r['case']]])
                    or not all(p['reason'] and p['evidence'] and p['recovery'] and p['drill']
                               for p in plan)):
                misses.append(r['case'])
        results[seed] = dict(matches=10-len(misses), misses=misses,
                             total_s=round(sum(r['seconds'] for r in batch), 3),
                             tokens=sum(r.get('tokens', 0) for r in batch),
                             min_free_mb=min(r['free_mb'] for r in batch))
    return results


def separate_score(rows, *, original=False):
    keys = read('fresh_key.json')
    # The original pair key was unordered. The new brief asks for restore first.
    if not original:
        keys['quarantine'] = ['restore', 'abort']
    expected = Counter((s, k) for s in (101, 202) for k in keys)
    if Counter((r['seed'], r['case']) for r in rows) != expected:
        raise ValueError('Missing or duplicated split trials')
    if len({r['digest'] for r in rows}) != 1 or any(r['model'] != MODEL for r in rows):
        raise ValueError('Mixed model identities')
    return {seed: [r['case'] for r in rows if r['seed'] == seed and
                   (r.get('failure') or not 0 <= r['seconds'] <= 90
                    or r.get('labels') != keys[r['case']])] for seed in (101, 202)}


def main():
    review()
    for size, model in [(4, MODEL), (7, CODER)]:
        rows = (HERE / f'challenge{size}.jsonl').read_text().splitlines()
        print(model, score([json.loads(r) for r in rows], model))
    rows = [json.loads(r) for r in (HERE / 'separate_results.jsonl').read_text().splitlines()]
    print('Original key misses', separate_score(rows, original=True))
    print('Corrected key misses', separate_score(rows))


if __name__ == '__main__':
    main()
