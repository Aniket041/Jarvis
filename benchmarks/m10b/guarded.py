"""Compare unassisted choices and verified template corrections, locally."""
import json
import re
from time import perf_counter

from jarvis.database_review import Relation, review_relation
from jarvis.resources import memory_mb
from .decompose import select_labels
from .evaluate import HERE, MODEL
from .playbook import INDICATORS, guidance
from .migration_review import rehearse


def inspect_choice(problem, choice, link=None):
    """An explicit tenant-parent requirement must survive a negative insert."""
    if link is not None:
        relation = Relation.parse(*link)
        mode = {'references': 'scoped', 'cover': 'index'}.get(choice, 'bare')
        clause, corrected = review_relation(relation, mode)
        return 'references', dict(clause=clause, proposal=mode, corrected=corrected)
    # Only unambiguous reviewed SQLite diagnostics can supersede free selection.
    if re.search(r'\b(?:sqlite_)?busy_snapshot\b', problem, re.I):
        return 'restart', dict(signal='stale WAL snapshot')
    hits = [key for key, pattern in INDICATORS.items() if re.search(pattern, problem, re.I)]
    if len(hits) == 1 and hits[0] == 'references' and choice != 'references':
        return None, dict(signal='missing relationship details')
    return choice, {}


def assess(issues, labels):
    if len(issues) != 2 or len(labels) != 2:
        raise ValueError('Expected two decisions')
    checks = []
    for issue, choice in zip(issues, labels):
        if 'missing_usd' in issue:
            if 'link' in issue:
                raise ValueError('Conflicting schema requirements')
            checks.append(rehearse(issue['missing_usd']))
        else:
            checks.append(inspect_choice(issue['problem'], choice, issue.get('link')))
    selected = [k for k, _ in checks]
    plan = guidance(selected) if None not in selected and len(set(selected)) == 2 else []
    return plan, [detail for _, detail in checks]


def run(filename='guarded_cases.json'):
    from ollama import Client
    client = Client(host='http://127.0.0.1:11434', trust_env=False, follow_redirects=False, timeout=90)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    cases = json.loads((HERE / filename).read_text())
    for seed in (101, 202):
        for case, issues in cases.items():
            row = dict(case=case, seed=seed, digest=digest, model=MODEL, free_mb=memory_mb())
            start = perf_counter()
            try:
                raw, tokens = select_labels(client, [i['problem'] for i in issues], seed)
                row.update(raw=raw, tokens=tokens)
                plan, checks = assess(issues, raw)
                row.update(labels=[p['label'] for p in plan], checks=checks)
            except Exception as exc:
                row['failure'] = type(exc).__name__
            row['seconds'] = round(perf_counter()-start, 3)
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--migration', action='store_true')
    run('migration_cases.json' if parser.parse_args().migration else 'guarded_cases.json')
