"""Check all retained selectors and portfolio receipts, without loading a model."""
from collections import Counter
import json

from .evaluate import HERE
from .playbook import diagnose


def read(name):
    return json.loads((HERE / name).read_text())


def score(file, keys, selector):
    expected = Counter((s, k) for s in (101, 202) for k in keys)
    rows = [json.loads(r) for r in (HERE / file).read_text().splitlines()]
    if Counter((r['seed'], r['case']) for r in rows) != expected:
        raise ValueError('Missing or duplicated trial')
    scores = {101: [], 202: []}
    for row in rows:
        case = row['case']
        if selector == 'controls':
            plan = diagnose(read('fresh.json')[case])
            if row[selector] != [p['label'] for p in plan]:
                raise ValueError('Playbook output has changed')
            elapsed = row['local_ms'] / 1000
        else:
            elapsed = row['seconds']
        labels = row.get('answer', row).get(selector, [])
        if elapsed <= 90 and sorted(labels) == sorted(keys[case]):
            scores[row['seed']].append(case)
    return scores


def check_portfolio(portfolio):
    for suite in ('direct', 'fifo', 'migration', 'currency', 'report', 'recovery'):
        if len(portfolio[suite]) != 3 or not all(r['passed'] for r in portfolio[suite]):
            raise ValueError('Failed or incomplete portfolio: ' + suite)
    if not portfolio['passed']:
        raise ValueError('Portfolio failed')
    for r in portfolio['direct'] + portfolio['fifo']:
        if r['tps'] < 100 or r['p95_ms'] > 100 or r['restore_ms'] > 5000:
            raise ValueError('Write or restore budget exceeded')
    for r in portfolio['report']:
        if r['after']['p95_ms'] > 250 or not any('COVERING INDEX' in p for p in r['after']['plan']):
            raise ValueError('Reporting gate failed')
    for r in portfolio['recovery']:
        if r['ms'] > 5000 or r['manifest'][:2] != [1417, 1633489]:
            raise ValueError('Cutoff or recovery gate failed')
    for r in portfolio['migration']:
        for stage in ('interrupted', 'upgrade', 'downgrade'):
            if r[stage]['write_ms'] >= 1000 or r[stage]['verified_ms'] > 30000:
                raise ValueError('Migration budget exceeded')
    for r in portfolio['currency']:
        if r['first_commit_ms'] >= 1000 or r['verified_ms'] > 30000 or r['resumed'] != 700:
            raise ValueError('Backfill gate failed')
        for stage in ('cancel', 'publish'):
            if r[stage]['writer_ms'] >= 1000 or r[stage]['verified_ms'] > 30000:
                raise ValueError('Contract budget exceeded')


def review():
    for receipt in ('portfolio.json', 'verified.json'):
        check_portfolio(read(receipt))
    expected = Counter((s, k) for s in (101, 202) for k in read('fresh_key.json'))
    executions = [json.loads(line) for line in (HERE / 'execution.jsonl').read_text().splitlines()]
    if len(expected) != 20 or Counter((r['seed'], r['case']) for r in executions) != expected:
        raise ValueError('Missing or duplicated execution')
    if any(r['ms'] > 90000 or len(r['manifest'][2]) != 64 for r in executions):
        raise ValueError('Missing manifest or execution timeout')
    return {
        'original_pairs': score('decisions.jsonl', read('key.json'), 'actions'),
        'qwen_pairs': score('fresh_results.jsonl', read('fresh_key.json'), 'labels'),
        'guide_pairs': score('fresh_results.jsonl', read('fresh_key.json'), 'controls'),
    }


if __name__ == '__main__':
    print(json.dumps(review(), indent=2))
