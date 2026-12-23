"""Recheck a saved retired repair using generated binary tree shapes."""
import argparse
from functools import cache
import hashlib
import json
from pathlib import Path
import uuid

from check_external_engineering import CACHE, check, exercises, extract_source
from jarvis.expression_repair import apply_edits


@cache
def shapes(size):
    if size == 0:
        return (None,)
    return tuple((left, right) for k in range(size)
                 for left in shapes(k) for right in shapes(size - k - 1))


def example(shape):
    labels = iter('QWERTY')
    preorder, inorder = [], []

    def visit(node):
        if node is None:
            return {}
        value = next(labels)
        preorder.append(value)
        left = visit(node[0])
        inorder.append(value)
        return {'v': value, 'l': left, 'r': visit(node[1])}

    expected = visit(shape)
    return preorder, inorder, expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    record = json.loads(args.receipt.read_text(encoding='utf8'))
    if record['task'] != 'satellite' or not record['passed']:
        raise ValueError('Expected passing Satellite receipt')
    attempt = record['attempts'][-1]
    baseline = json.loads(Path(record['baseline']).read_text(encoding='utf8'))
    candidate = apply_edits(extract_source(baseline['raw']), attempt['raw'],
                            allowed=record['focused'] or None)
    if candidate != attempt['candidate']:
        raise ValueError('Saved edit mismatch')
    _, target, _, tests, _ = next(row for row in exercises() if row[0] == 'satellite')
    cases = [example(shape) for size in range(7) for shape in shapes(size)]
    if len(cases) != 197:
        raise ValueError('Incomplete shape set')
    probe = f"""
from {Path(target).stem} import tree_from_traversals
for pre, ino, expected in {cases!r}:
    actual = tree_from_traversals(pre, ino)
    assert actual == expected, (pre, ino, expected, actual)
print('checked 197 shapes')
"""
    report, count = check(target, candidate, tests, probe=probe)
    passed = (report['cleanup_ok'] and report['status'] == 'passed' and count == 9
              and 'checked 197 shapes' in report['output'].splitlines())
    path = CACHE / ('satellite-shapes-' + uuid.uuid4().hex + '.json')
    path.write_text(json.dumps(dict(receipt=str(args.receipt), passed=passed, report=report,
                                  sha256=hashlib.sha256(candidate.encode()).hexdigest()), indent=2),
                    encoding='utf8')
    print(path, report['status'], count, report['cleanup_ok'], passed)
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
