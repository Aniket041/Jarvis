"""Compare saved parser trials using structures independent of SgfTree equality."""
import argparse
import json
from pathlib import Path
import re
import uuid

from check_external_engineering import CACHE, check, exercises, extract_source
from check_repair_transfer import decode_repair, outcomes, structured_prompt
from check_sgf_transfer import PROMPT, candidate
from report_external_engineering import audit
from jarvis.function_repair import replace_function


def examples():
    for text, value in [('', ''), ('alpha', 'alpha'), (';([', ';(['),
                        ('a\\]b', 'a]b'), ('a\\\\b', 'a\\b'), ('a\nb', 'a\nb'),
                        ('a\tb', 'a b'), ('a\\\nb', 'ab'), ('\\n', 'n'), ('(A);', '(A);')]:
        prop = 'C[' + text + ']'
        leaf = ({'C': [value]}, [])
        yield '(;' + prop + ')', leaf
        yield '(;' + prop + '[x]AB[z])', ({'C': [value, 'x'], 'AB': ['z']}, [])
        yield '(;;' + prop + ')', ({}, [leaf])
        yield '(;(;' + prop + ')(;B[b]))', ({}, [leaf, ({'B': ['b']}, [])])
        yield '(;A[a](;(;' + prop + ')))', ({'A': ['a']}, [({}, [leaf])])


def probe(target):
    return f"""
from {Path(target).stem} import parse
def shape(node):
    return node.properties, [shape(c) for c in node.children]
hits = []
for text, expected in {list(examples())!r}:
    try:
        hits.append('1' if shape(parse(text)) == expected else '0')
    except Exception:
        hits.append('0')
print('SGF_SHAPES', ''.join(hits))
"""


def compare_shapes(report, control=None):
    rows = re.findall(r'^SGF_SHAPES ([01]{50})$', report['output'], re.M)
    if len(rows) != 1:
        raise ValueError('Invalid shape results')
    bits = rows[0]
    if control is None:
        control = bits
    supported = sum(a == b == '1' for a, b in zip(bits, control))
    return bits, dict(shapes=bits.count('1'), reference_supported=supported,
                      reference_disputed=bits.count('1') - supported)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('general', type=Path)
    parser.add_argument('--guided', type=Path)
    args = parser.parse_args()
    general = json.loads(args.general.read_text(encoding='utf8'))
    prior = Path(general['baseline'])
    audit(prior.parent)
    row = json.loads(prior.read_text(encoding='utf8'))
    _, target, contract, tests, reference = next(t for t in exercises() if t[0] == 'sgf-parsing')
    source = extract_source(row['raw'])
    if (contract != row['prompt'] or general['prompt'] != structured_prompt(
            contract, source, general['before']['output'], signatures=True)):
        raise ValueError('Changed general trial')
    attempt = general['attempts'][-1]
    _, repaired = decode_repair(source, attempt['raw'], allow_terminated=general['allow_terminated'])
    if not repaired or attempt['reason'] != 'stop' or general['total_seconds'] > 180:
        raise ValueError('Invalid general trial')
    control_file = Path(__file__).resolve().parents[1] / 'benchmarks/m10/sgf_control.py'
    independent = replace_function(source, 'parse', control_file.read_text(encoding='utf8'))
    runs = [('reference', reference, None), ('independent', independent, None),
            ('baseline', source, general['before']),
            ('general', repaired, general['after'])]
    if args.guided:
        guided = json.loads(args.guided.read_text(encoding='utf8'))
        if (guided['baseline'] != str(prior) or guided['prompt'] != PROMPT
                or guided['model_digest'] != general['model_digest']
                or guided['reply']['reason'] != 'stop' or guided['total_seconds'] > 180):
            raise ValueError('Invalid guided trial')
        runs.append(('guided', candidate(source, guided['reply']['raw']), guided['after']))
    path = CACHE / ('sgf-replay-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)
    data = dict(general_receipt=str(args.general), guided_receipt=str(args.guided))
    control = None
    for label, code, old in runs:
        report, count = check(target, code, tests, probe=probe(target))
        public = outcomes(report, 23)
        bits, results = compare_shapes(report, control)
        results['public'] = list(public.values()).count('ok')
        data[label] = dict(report=report, results=results)
        path.write_text(json.dumps(data, indent=2), encoding='utf8')
        print(label, results, flush=True)
        if label == 'independent':
            if count != 23 or results['public'] != 23 or results['shapes'] != 50:
                raise ValueError('Independent control failed')
        elif old is None:
            if count != 23 or results['public'] != 23:
                raise ValueError('Reference failed')
            control = bits
            print('Diagnostic only, reference disagrees:', [i for i, b in enumerate(bits) if b == '0'])
        elif public != outcomes(old, 23):
            raise ValueError('Public outcomes changed')


if __name__ == '__main__':
    main()
