"""Guided SGF sequence and tree trials with isolated replay of dependencies."""
from pathlib import Path

import check_sgf_node as node
from check_sgf_property import program, trial

SEQUENCE = """Implement only def read_sequence(text, i): in Python. JSON source array of indented lines.
Require 0 <= i < len(text) and text[i] == ';' else raise ValueError().
While in bounds and the current character is ';', call exactly node, i = read_node(text, i)
and append node unchanged to a list, including empty dictionaries. Keep order.
Return (nodes, i) without consuming parentheses. Propagate errors. No imports, comments or tests."""


TREE = """Implement only def read_tree(text, i): in Python. JSON source array of indented lines.
Require 0 <= i < len(text) and text[i] == '(' else raise ValueError().
Call exactly nodes, i = read_sequence(text, i + 1). This gives a nonempty list of dictionaries.
Start with children = []. While in bounds and text[i] == '(' call child, i = read_tree(text, i)
recursively and append child to children in order. Require a closing ')' at i else raise ValueError().
Build the chain backwards. For each props in reversed(nodes), set root = (props, children)
then rebind children = [root]. Return (root, i + 1). Ignore suffix. Propagate errors.
No imports, comments or tests. Use bare ValueError()."""


def sequences():
    for prefix in ('', '(', '(;P[0]('):
        for raw, nodes in [
            (';', [{}]), (';;;', [{}, {}, {}]),
            (';A[1];A[2];A[1]', [{'A': ['1']}, {'A': ['2']}, {'A': ['1']}]),
            (';;AB[x][y];', [{}, {'AB': ['x', 'y']}, {}]),
            (';C[;()];Z[a\\]b]', [{'C': [';()']}, {'Z': ['a]b']}]),
            (';FF[4]GM[1];B[aa];W[]', [{'FF': ['4'], 'GM': ['1']}, {'B': ['aa']}, {'W': ['']}]),
        ]:
            head = prefix + raw
            for suffix in ('', ')', ');bad', '(;B[x])', '(;)(;)', '(;broken'):
                yield head + suffix, len(prefix), (nodes, len(head))
        for bad in ('', '(', ')', 'A[1]', ' ;', ';a[]', ';;B', ';A[1];A[', ';;;[]',
                    ';Z[];A[]A[1]', ';A[];B[x][', ';A[1];B[2];C[x\\]'):
            yield prefix + bad, len(prefix), None
    for index in (-1, 1, 2):
        yield ';', index, None


def trees():
    empty = ({}, [])
    black = ({'B': ['aa']}, [])
    white = ({'W': ['bb']}, [])
    for prefix in ('', '(;P[0]', '(;A[](;)'):
        for raw, root in [
            ('(;)', empty),
            ('(;;;)', ({}, [({}, [empty])])),
            ('(;B[aa];W[bb])', (black[0], [white])),
            ('(;AB[x][y](;B[aa])(;W[bb]))', ({'AB': ['x', 'y']}, [black, white])),
            ('(;P[0];(;)(;W[bb])(;B[aa]))', ({'P': ['0']}, [({}, [empty, white, black])])),
            ('(;C[;()](;B[aa](;W[bb])(;))(;))', ({'C': [';()']}, [(black[0], [white, empty]), empty])),
            ('(;C[a\\]b](;;B[aa]))', ({'C': ['a]b']}, [({}, [black])])),
        ]:
            head = prefix + raw
            for suffix in ('', ')', '(;)', '(;bad', ';A[]'):
                yield head + suffix, len(prefix), (root, len(head))
        for bad in ('', ';', '()', '(', '(;', '(;A[]', '(;a[])', '(;())', '(;(;)',
                    '(;(;);)', '(;A[](;B[])(;C[))', '(;A[](;)(;b[]))', '(;(;);C[])'):
            yield prefix + bad, len(prefix), None
    for index in (-3, 3, 4):
        yield '(;)', index, None


def extend(data, receipt, part, cases, prompt, seed):
    trial(data, receipt, part, cases)
    if not data['passed'] or not data.get('verified'):
        raise ValueError(f'{part} failed replay')
    source = data['source'] + '\n' + program(data['reply']['raw'], f'read_{part}(text, i)')
    return dict(dependency=str(receipt), source=source, prompt=prompt, model_digest=data['model_digest'],
                options=dict(data['options'], seed=seed), limit=90, standalone=True, passed=False)


def tree_trial(args):
    data = extend(node.node_trial(args), args.node_receipt, 'node', node.cases, SEQUENCE, 105)
    if args.sequence:
        return extend(data, args.sequence, 'sequence', sequences, TREE, 106)
    return data


def arguments():
    parser = node.arguments()
    parser.description = __doc__
    parser.add_argument('node_receipt', type=Path)
    parser.add_argument('--sequence', type=Path, help='Replay this sequence receipt and test branching trees')
    return parser


def main():
    args = arguments().parse_args()
    data = tree_trial(args)
    if args.sequence:
        trial(data, args.replay, 'tree', trees)
    else:
        trial(data, args.replay, 'sequence', sequences)
    return int(not data['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
