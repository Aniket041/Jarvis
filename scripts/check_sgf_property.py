"""Guided SGF property parsing with a replayed value reader, on a retired task."""
import argparse
import json
from pathlib import Path
import re
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, run_script
from check_repair_transfer import bounded_generate
from check_sgf_parts import PARTS, WRAPPER, baseline_data, replay
from check_sgf_value import program

PROMPT = """Implement only def read_property(text, i): in Python. JSON source array of indented lines.
Reject negative i. Starting exactly at i consume one or more ASCII A-Z letters as name.
Then while in bounds and current character is '[' call the provided value, i = read_value(text, i)
and append value to a list. Stop at any other character. Require a nonempty name and at least
one value, else raise ValueError(). Return (name, values, i). No imports, comments or tests."""


def cases():
    for prefix in ('', '(;', '(;A[x]'):
        for name in ('A', 'ZZ', 'BLACK'):
            for raw, values in [('[]', ['']), ('[one][two][]', ['one', 'two', '']),
                                ('[a\\]b][c\\\nd]', ['a]b', 'cd']), ('[;()]', [';()'])]:
                head = prefix + name + raw
                for rest in ('', 'B[more]', ';C[]', '(;D[])', ')'):
                    yield head + rest, len(prefix), (name, values, len(head))
    for bad in ('', '[]', 'a[x]', 'Az[]', '9[]', 'A1[]', ' A[]', 'A []', 'A', 'AB;',
                'A[', 'A[x][', 'A[x\\]', 'A[x][y\\', '\u00c9[x]', 'A_B[]'):
        for prefix in ('', '(;'):
            yield prefix + bad, len(prefix), None
    for index in (-3, -1, 3, 4):
        yield 'A[]', index, None


def probe(code, cases=cases, part='property'):
    return code + f"""
hits = []
for text, i, expected in {list(cases())!r}:
    try:
        result = read_{part}(text, i)
        ok = expected is not None and result == expected and type(result[-1]) is int
    except ValueError:
        ok = expected is None
    except Exception:
        ok = False
    hits.append('1' if ok else '0')
print('{part.upper()}', ''.join(hits))
"""


def score(report, cases=cases, part='property'):
    tests = list(cases())
    rows = re.findall(rf'^{part.upper()} ([01]+)$', report['output'], re.M)
    if (report['status'] != 'passed' or not report['cleanup_ok'] or report['exit_code'] != 0
            or len(rows) != 1 or len(rows[0]) != len(tests)):
        raise ValueError(f'Incomplete {part} checks')
    bits = rows[0]
    return dict(correct=bits.count('1'), total=len(bits), first_failure=bits.find('0'),
                passed='0' not in bits)


def check(data, reader, isolate=run_script, *, cases=cases, part='property'):
    if data['reply']['reason'] != 'stop' or not 0 < data['seconds'] <= data['limit']:
        return
    try:
        source = program(data['reply']['raw'], f'read_{part}(text, i)')
    except (SyntaxError, ValueError, RecursionError) as exc:
        data['rejected'] = str(exc)[:160]
        return
    data['report'] = isolate(probe(reader + '\n' + source, cases, part))
    data['scores'] = score(data['report'], cases, part)
    data['passed'] = data['scores']['passed']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('reader', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--retry-order', type=Path, help='Retry reversed reader outputs within standalone budget')
    parser.add_argument('--standalone', action='store_true',
                        help='Measure this component separately with a 90 second limit')
    args = parser.parse_args()
    data = property_trial(args)
    trial(data, args.replay)
    return int(not data['passed'])


def property_trial(args):
    verified = baseline_data(args.baseline)
    replay(json.loads(args.reader.read_text(encoding='utf8')), verified, lambda: None)
    if not verified['passed']:
        raise ValueError('Value reader failed replay')
    reader = '\n'.join(program(a['raw'], PARTS[a['part']][0]) for a in verified['attempts']) + WRAPPER
    data = dict(reader=str(args.reader), source=reader, prompt=PROMPT, model_digest=verified['model_digest'],
                options=dict(verified['options'], seed=103), limit=180 - verified['total_seconds'], passed=False)
    if args.standalone:
        data.update(standalone=True, limit=90)
    if args.retry_order:
        previous = json.loads(args.retry_order.read_text(encoding='utf8'))
        if not args.standalone or any(previous[k] != v for k, v in data.items()):
            raise ValueError('Expected matching failed standalone receipt')
        rerun = {key: previous[key] for key in ('reply', 'seconds', 'limit')}
        check(rerun, reader)
        if (rerun.get('scores', {}).get('correct') != 32 or rerun['scores'] != previous['scores']
                or rerun['report']['output'] != previous['report']['output']
                or 'i, value = read_value(text, i)' not in previous['reply']['raw']):
            raise ValueError('Expected reversed reader outputs')
        data['limit'] -= previous['seconds']
        data['retry_order'] = str(args.retry_order)
        data['prompt'] += (
            '\nPrevious attempt reversed the reader outputs. The first output is a string, '
            'the second is the next integer cursor. Use exactly value, i = read_value(text, i). '
            'Use bare ValueError() and name = text[start:i] for brevity.')
    if data['limit'] <= 0:
        raise ValueError('Generation budget exhausted')
    return data


def trial(data, receipt, part='property', cases=cases):
    path = CACHE / (f'sgf-{part}-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)
    if receipt:
        saved = json.loads(receipt.read_text(encoding='utf8'))
        if (saved.get('standalone', False) != data.get('standalone', False)
                or any(saved.get(k) != data[k] for k in data if k != 'passed')):
            raise ValueError(f'{part} trial changed')
        data.update(reply=saved['reply'], seconds=saved['seconds'])
    else:
        client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
        if not any(m.model == MODEL and m.digest == data['model_digest'] for m in client.list().models):
            raise ValueError('Model mismatch')
        start = time.monotonic()
        data['reply'] = bounded_generate(data['prompt'], data['options'], data['limit'])
        data['seconds'] = time.monotonic() - start
    path.write_text(json.dumps(data, indent=2), encoding='utf8')
    check(data, data['source'], cases=cases, part=part)
    if receipt:
        if (any(data.get(k) != saved.get(k) for k in ('scores', 'passed', 'rejected'))
                or data.get('report', {}).get('output') != saved.get('report', {}).get('output')):
            raise ValueError(f'{part} results changed')
        data['verified'] = True
    path.write_text(json.dumps(data, indent=2), encoding='utf8')
    print(data['seconds'], data['reply']['reason'], data.get('scores'), data.get('rejected'))


if __name__ == '__main__':
    raise SystemExit(main())
