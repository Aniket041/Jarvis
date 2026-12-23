"""Replay saved tree candidates in isolation and compare the same public tests."""
import argparse
import json
from pathlib import Path
import re
import uuid

from check_external_engineering import CACHE, check, exercises, extract_source


# Runs only inside the isolated exercise container, after the public suite.
PROBE = """
import json, types
from zipper import Zipper
def inspect_tree():
    root = dict(value=1, left=dict(value=2, left=None, right=None), right=None)
    tree = Zipper.from_tree(root).left().set_value(8).to_tree()
    pending = [('root', tree)]
    seen = set()
    methods = []
    while pending:
        path, node = pending.pop()
        if isinstance(node, types.MethodType):
            methods.append(path + ' contains bound method ' + node.__func__.__name__)
        elif isinstance(node, dict) and id(node) not in seen:
            seen.add(id(node))
            pending.extend((path + '.' + str(k), v) for k, v in node.items())
    if tree != dict(value=1, left=dict(value=8, left=None, right=None), right=None):
        methods.append('Child edit did not produce the expected tree')
    return methods
try:
    issues = inspect_tree()
except Exception as exc:
    issues = ['Probe failed with ' + type(exc).__name__]
def siblings():
    return dict(value=1, left=dict(value=2, left=None, right=None),
                right=dict(value=2, left=None, right=None))
def state(focus, base):
    fields = vars(focus)
    tree = fields.get('tree')
    return dict(value=tree.get('value') if isinstance(tree, dict) else None,
                parent_is_root=fields.get('parent') is base,
                child_identity=next((k for k in ('left', 'right')
                                     if tree is not None and tree is vars(base).get('tree', {}).get(k)), None),
                flags={k: v if type(v) in (int, bool, type(None)) else type(v).__name__
                       for k, v in fields.items() if k in ('_left', '_right')})
def child_values(tree):
    def value(child):
        return child.get('value') if isinstance(child, dict) else type(child).__name__
    return [value(tree[k]) for k in ('left', 'right')]
traces = {}
for side in ('left', 'right'):
    try:
        original = siblings()
        base = Zipper.from_tree(original)
        focus = getattr(base, side)()
        trace = traces[side] = dict(before=state(focus, base))
        updated = focus.set_value(9)
        trace['after'] = state(updated, base)
        expected = siblings()
        expected[side]['value'] = 9
        trace['expected'] = child_values(expected)
        rebuilt = updated.to_tree()
        trace['actual'] = child_values(rebuilt)
        if rebuilt != expected or updated.up().to_tree() != expected:
            issues.append('Wrong branch after editing ' + side + ' with identical siblings')
        if original != siblings() or base.to_tree() != siblings():
            issues.append('Original changed after editing ' + side)
    except Exception as exc:
        issues.append(side + ' sibling check failed with ' + type(exc).__name__)
def deep_edit():
    def node(value, left=None, right=None):
        return dict(value=value, left=left, right=right)
    original = node(1, node(2, right=node(4)), node(3))
    base = Zipper.from_tree(original)
    parent = base.left()
    edited = parent.right().set_value(8)
    checks = {
        'missing_child': lambda: parent.left() is None,
        'missing_parent': lambda: base.up() is None,
        'parent_value': lambda: edited.up().value() == 2,
        'updated_child': lambda: edited.up().right().value() == 8,
        'original_child': lambda: parent.right().value() == 4,
        'full_root': lambda: edited.to_tree() == node(1, node(2, right=node(8)), node(3)),
        'original_tree': lambda: original == base.to_tree() == node(1, node(2, right=node(4)), node(3)),
    }
    for name, check in checks.items():
        try:
            if not check():
                issues.append('Deep edit failed: ' + name)
        except Exception as exc:
            issues.append('Deep edit failed: ' + name + ' ' + type(exc).__name__)
try:
    deep_edit()
except Exception as exc:
    issues.append('Deep edit setup failed with ' + type(exc).__name__)
print(PROBE_ID, json.dumps(dict(issues=issues, traces=traces)))
"""


def evaluate(target, source, tests):
    token = uuid.uuid4().hex
    report, count = check(target, source, tests, probe=f'PROBE_ID = {token!r}\n' + PROBE)
    output = report['output']
    lines = re.findall(rf'^{token} (.*)$', output, re.M)
    if len(lines) == 1:
        data = json.loads(lines[0])
        report['issues'] = data['issues']
        report['traces'] = data['traces']
        report['output'] = output.replace(token + ' ' + lines[0] + '\n', '')
    pairs = re.findall(r'^(\w+) \(([\w.]+)\) \.\.\. (ok|FAIL|ERROR)$', output, re.M)
    outcomes = {identity: state for _, identity, state in pairs}
    if len(outcomes) == len(pairs):
        report['outcomes'] = outcomes
    return report, count


def compare(before, after, expected):
    for report in (before, after):
        cases = report.get('outcomes', {})
        if (not report['cleanup_ok'] or report['status'] not in ('passed', 'failed')
                or not isinstance(report.get('issues'), list) or len(cases) != expected
                or not set(cases.values()) <= {'ok', 'FAIL', 'ERROR'}):
            raise ValueError('Incomplete or invalid execution')
    if before['outcomes'].keys() != after['outcomes'].keys():
        raise ValueError('Test identities changed')
    old, new = ({key for key, status in r['outcomes'].items() if status == 'ok'}
                for r in (before, after))
    return dict(score=len(new), lost=sorted(old - new), gained=sorted(new - old),
                issues=after['issues'], improved=bool(old < new and not after['issues']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path, help='Baseline first, followed by candidates')
    args = parser.parse_args()
    _, target, _, tests, _ = next(case for case in exercises() if case[0] == 'zipper')
    folder = CACHE / ('tree-regression-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    for index, path in enumerate(args.files):
        row = json.loads(path.read_text(encoding='utf8'))
        source = row['source'] if 'source' in row else extract_source(row['raw'])
        report, count = evaluate(target, source, tests)
        record = dict(path=str(path), execution=report, passed_count=count)
        dest = folder / f'{index}.json'
        dest.write_text(json.dumps(record, indent=2), encoding='utf8')
        if index == 0:
            baseline = report
        record['comparison'] = compare(baseline, report, 14)
        dest.write_text(json.dumps(record, indent=2), encoding='utf8')
        print(index, record['comparison'], flush=True)


if __name__ == '__main__':
    main()
