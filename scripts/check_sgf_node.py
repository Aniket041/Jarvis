"""Independent guided node trial using the replayed SGF property parser."""
import argparse
from pathlib import Path

from check_sgf_property import program, property_trial, trial

PROMPT = """Implement only def read_node(text, i): in Python. JSON source array of indented lines.
Require 0 <= i < len(text) and text[i] == ';' else raise ValueError(). Advance past it.
Start with an empty dictionary. While i < len(text) and text[i] not in ';()',
call exactly name, values, i = read_property(text, i) using the provided function.
Reject duplicate names with ValueError(). Store values unchanged under name.
Return (dictionary, i) even for empty nodes. Leave delimiters untouched.
No imports, comments or tests. Use bare ValueError()."""


def cases():
    for prefix in ('', '(', '(;P[0]', '(;P[0]('):
        for raw, props in [
            ('', {}), ('A[]', {'A': ['']}), ('FF[4]GM[1]', {'FF': ['4'], 'GM': ['1']}),
            ('AB[a][b][]C[;()]', {'AB': ['a', 'b', ''], 'C': [';()']}),
            ('C[a\\]b]Z[x\\\ny]', {'C': ['a]b'], 'Z': ['xy']}),
            ('A[1]AA[2]AAA[3]', {'A': ['1'], 'AA': ['2'], 'AAA': ['3']}),
        ]:
            head = prefix + ';' + raw
            for suffix in ('', ';', ';B[1]', '(;A[2])', ')', ');', ';bad', '(;'):
                yield head + suffix, len(prefix), (props, len(head))
        for bad in ('', 'A[]', '(;)', ';a[]', ';[]', ';A', ';B[', ';B[x][', ';A[]A[2]',
                    ';A[]B[]A[]', ';A[]?', ';A[]b[]', ';A[x\\]', ';A[1]B', '; A[]'):
            yield prefix + bad, len(prefix), None
    for i in (-1, 1, 2):
        yield ';', i, None


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('reader', type=Path)
    parser.add_argument('property_receipt', type=Path)
    parser.add_argument('--retry-order', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.set_defaults(standalone=True)
    return parser


def node_trial(args):
    verified = property_trial(args)
    trial(verified, args.property_receipt)
    if not verified['passed']:
        raise ValueError('Property parser failed replay')
    source = verified['source'] + '\n' + program(verified['reply']['raw'], 'read_property(text, i)')
    return dict(property_receipt=str(args.property_receipt), source=source, prompt=PROMPT,
                model_digest=verified['model_digest'], options=dict(verified['options'], seed=104),
                limit=90, standalone=True, passed=False)


def main():
    args = arguments().parse_args()
    data = node_trial(args)
    trial(data, args.replay, 'node', cases)
    return int(not data['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
