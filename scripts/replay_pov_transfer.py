"""Replay a retired tree repair with independent graph and input preservation checks."""
import argparse
import json
from pathlib import Path
import re
import uuid

from check_external_engineering import CACHE, check, exercises, extract_source
from check_repair_transfer import NAVIGATION_TASKS, decode_navigation, decode_repair, helper_signatures, outcomes


def replay_split(source, data):
    attempts = data['attempts']
    if not data.get('navigation_only') or len(attempts) != len(NAVIGATION_TASKS):
        raise ValueError('Incomplete navigation repair')
    elapsed = data['prior_seconds']
    if not 0 < elapsed < 180:
        raise ValueError('Invalid baseline duration')
    for name, attempt in zip(NAVIGATION_TASKS, attempts):
        if (attempt.get('method') != name or attempt['reason'] != 'stop'
                or attempt['wall_seconds'] < 0):
            raise ValueError('Unexpected method or incomplete generation')
        elapsed += attempt['wall_seconds']
        if elapsed > 180:
            raise ValueError('Shared time limit exceeded')
        status, source = decode_navigation(source, attempt['raw'], method=name,
                                           allow_terminated=data['allow_terminated'])
        if not source:
            raise ValueError(status)
    if elapsed != data['total_seconds']:
        raise ValueError('Inconsistent generation time')
    return source


def probe(target):
    return f'from {Path(target).stem} import Tree\n' + """
from itertools import product

def snapshot(node):
    return node.label, tuple(snapshot(c) for c in node.children)

def edges(node):
    for child in node.children:
        yield tuple(sorted((node.label, child.label)))
        yield from edges(child)

def build(labels, parents):
    nodes = [Tree(label, []) for label in labels]
    for i, p in enumerate(parents, 1):
        nodes[p].children.append(nodes[i])
    return nodes[0]

for kind in ('root', 'path'):
    hits = intact = total = 0
    reported = False
    first_failure = True
    for n in range(1, 6):
        labels = [str(i) for i in range(n)]
        for parents in product(*(range(i) for i in range(1, n))):
            expected = sorted((str(p), str(i)) for i, p in enumerate(parents, 1))
            for pair in product(labels, repeat=1 if kind == 'root' else 2):
                total += 1
                tree = build(labels, parents)
                before = snapshot(tree)
                try:
                    if kind == 'root':
                        new = tree.from_pov(*pair)
                        ok = new.label == pair[0] and sorted(edges(new)) == expected
                    else:
                        path = tree.path_to(*pair)
                        if not reported and path and path[0] != pair[0]:
                            print('WRONG_START', before, pair, path)
                            reported = True
                        ok = (isinstance(path, list) and (path[0], path[-1]) == pair
                              and len(set(path)) == len(path)
                              and all(tuple(sorted(edge)) in expected for edge in zip(path, path[1:])))
                    hits += int(ok)
                except Exception as exc:
                    ok = False
                    failure = type(exc).__name__
                else:
                    failure = 'incorrect_result'
                if not ok and first_failure:
                    print('TREE_FAILURE', kind, before, pair, failure)
                    first_failure = False
                try:
                    unchanged = snapshot(tree) == before
                    intact += int(unchanged)
                except Exception:
                    unchanged = False
                if kind == 'root' and not unchanged and not reported:
                    print('INPUT_CHANGED', before, pair)
                    reported = True
    print('TREE_CHECK', kind, hits, intact, total)
"""


def scores(report, count):
    tests = outcomes(report, 15)
    public = list(tests.values()).count('ok')
    if (public == 15) != (count == 15):
        raise ValueError('Public test completion mismatch')
    rows = re.findall(r'^TREE_CHECK (root|path) (\d+) (\d+) (\d+)$', report['output'], re.M)
    if [(name, int(total)) for name, _, _, total in rows] != [('root', 153), ('path', 719)]:
        raise ValueError('Incomplete tree checks')
    result = dict(public=public)
    for name, hits, intact, total in rows:
        if max(int(hits), int(intact)) > int(total):
            raise ValueError('Inconsistent tree counts')
        result[name] = int(hits)
        result[name + '_intact'] = int(intact)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--assistant-control', action='store_true',
                        help='Check separately written methods instead of model output')
    args = parser.parse_args()
    data = json.loads(args.receipt.read_text(encoding='utf8'))
    row = json.loads(Path(data['baseline']).read_text(encoding='utf8'))
    _, target, prompt, tests, reference = next(t for t in exercises() if t[0] == 'pov')
    source = extract_source(row['raw'])
    if prompt != row['prompt'] or data['signatures'] != helper_signatures(source):
        raise ValueError('Baseline mismatch')
    label_name = 'after'
    if args.assistant_control:
        label_name = 'assistant'
        control = Path(__file__).resolve().parents[1] / 'benchmarks/m10/pov_assisted.py'
        methods = control.read_text(encoding='utf8')
        raw = json.dumps({'source': methods.splitlines()})
        _, candidate = decode_navigation(source, raw)
    elif data.get('split_navigation'):
        if 'after' not in data or data['prior_seconds'] != row['seconds']:
            raise ValueError('Missing execution or incorrect baseline time')
        candidate = replay_split(source, data)
    else:
        attempt = data['attempts'][-1]
        if attempt['reason'] != 'stop' or data['total_seconds'] > 180 or 'after' not in data:
            raise ValueError('No eligible repair')
        decode = decode_navigation if data.get('navigation_only') else decode_repair
        _, candidate = decode(source, attempt['raw'], allow_terminated=data['allow_terminated'])
    if not candidate:
        raise ValueError('No eligible repair')
    path = CACHE / ('pov-replay-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)
    results = dict(receipt=str(args.receipt))
    for label, code in [('reference', reference), ('before', source), (label_name, candidate)]:
        report, count = check(target, code, tests, probe=probe(target))
        score = scores(report, count)
        results[label] = dict(report=report, scores=score)
        path.write_text(json.dumps(results, indent=2), encoding='utf8')
        print(label, score, flush=True)
        if label == 'reference':
            if score['public'] != 15 or score['root'] != 153 or score['path'] != 719:
                raise ValueError('Reference failed')
        elif label == 'assistant':
            if score != dict(public=15, root=153, path=719, root_intact=153, path_intact=719):
                raise ValueError('Assistant control failed')
        elif outcomes(report, 15) != outcomes(data[label], 15):
            raise ValueError('Public outcomes changed')


if __name__ == '__main__':
    main()
