"""Assistant-written interface for the retired guided SGF parser. No fresh credit."""
import json
from pathlib import Path
import uuid

from check_external_engineering import CACHE, REVISION, check, exercises
from check_repair_transfer import outcomes
from check_sgf_property import program, trial
from check_sgf_tree import arguments, tree_trial, trees

ADAPTER = '''
_property = read_property
_tree = read_tree


def read_property(text, i):
    try:
        return _property(text, i)
    except ValueError:
        end = i
        while end < len(text) and 'A' <= text[end] <= 'Z':
            end += 1
        if end < len(text) and text[end].islower():
            raise ValueError("property must be in uppercase") from None
        raise ValueError("properties without delimiter") from None


def read_tree(text, i):
    if text.startswith("()", i):
        raise ValueError("tree with no nodes")
    return _tree(text, i)


def parse(input_string):
    try:
        root, end = read_tree(input_string, 0)
    except ValueError as error:
        if error.args:
            raise
        raise ValueError("tree missing") from None
    if end != len(input_string):
        raise ValueError("tree missing")

    def convert(node):
        properties, children = node
        return SgfTree(properties, [convert(child) for child in children])

    return convert(root)
'''

INVALID = {
    '(;)junk': 'tree missing', '(;)(;)': 'tree missing', '(;))': 'tree missing',
    '(;': 'tree missing', '(;(;)': 'tree missing', '(;())': 'tree with no nodes',
    '(;A[x];Ab[y])': 'property must be in uppercase',
    '(;B[1](;C))': 'properties without delimiter',
}


def assemble(contract, verified, adapter=ADAPTER):
    if not verified.get('verified') or not verified['passed']:
        raise ValueError('Tree replay required')
    stub = contract.split('Implement this Python module using the standard library:\n', 1)[1]
    interface, separator, _ = stub.partition('def parse(input_string):')
    if not separator or not interface.startswith('class SgfTree:'):
        raise ValueError('Unexpected exercise interface')
    tree = program(verified['reply']['raw'], 'read_tree(text, i)')
    return interface + verified['source'] + '\n' + tree + '\n' + adapter


def extra_checks(target):
    return f"""
parse = importlib.import_module({Path(target).stem!r}).parse
for text, expected in {INVALID!r}.items():
    try:
        parse(text)
    except ValueError as error:
        if error.args != (expected,):
            raise
    else:
        raise AssertionError(text)
print('SGF_EXTRA', {len(INVALID)})
"""


def main():
    parser = arguments()
    parser.description = __doc__
    args = parser.parse_args()
    if not args.sequence or not args.replay:
        parser.error('Supply --sequence and --replay with the saved sequence and tree receipts')
    data = tree_trial(args)
    trial(data, args.replay, 'tree', trees)
    _, target, contract, tests, _ = next(t for t in exercises() if t[0] == 'sgf-parsing')
    source = assemble(contract, data)
    report, count = check(target, source, tests, probe=extra_checks(target))
    path = CACHE / ('sgf-integrated-' + uuid.uuid4().hex + '.json')
    result = dict(revision=REVISION, tree=str(args.replay), source=source, report=report,
                  assisted=True, passed=False)
    path.write_text(json.dumps(result, indent=2), encoding='utf8')
    print(path, flush=True)
    score = list(outcomes(report, 23).values()).count('ok')
    extra = report['output'].splitlines().count(f'SGF_EXTRA {len(INVALID)}') == 1
    result.update(score=score, extra=extra, passed=extra and score == count == 23)
    path.write_text(json.dumps(result, indent=2), encoding='utf8')
    print('Original', score, 'of 23. Extra checks passed', extra)
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
