"""Guided, independently checked scanner and decoder for the retired SGF task."""
import argparse
import json
from pathlib import Path
import re
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, run_script
from check_repair_transfer import bounded_generate
from check_sgf_value import examples, probe, program, scores
from report_external_engineering import audit


PARTS = {
    'scan': ('scan(text, i)', """Return the integer index of the closing ']' itself.
Require 0 <= i < len(text) and text[i] == '[' else raise ValueError().
Start scanning at i+1. While in bounds, if current character equals chr(92)
advance by two to skip the escaped character. Else if it equals ']' return
the current index. Otherwise advance by one. If exhausted raise ValueError()."""),
    'decode': ('decode(raw)', """Return the decoded string. Input is the content without brackets.
Use a while loop. Consume one character. If it equals chr(92), consume one more
character instead and skip it if it equals chr(10). Preserve unescaped chr(10).
Replace each other whitespace character with a single space, even when escaped.
Append the resulting character once. An escaped letter n is just the letter n.
Raise ValueError() for a dangling escape."""),
}
SHORT_DECODE = """Implement def decode(raw): in under 16 Python lines. JSON source array of indented lines.
Use a boolean escape flag in a for loop over raw. Unescaped chr(92) sets the flag and skips output.
If flagged, clear it and discard only chr(10). Otherwise preserve chr(10).
Map each other whitespace to one space. Keep repeated spaces. Return the joined string.
If still flagged at end raise ValueError(). No backslash literals or comments."""
NUMERIC = """Write def decode(raw): as executable Python. JSON source array of indented lines.
Use only integer comparisons via ord(c). No backslash literals. Iterate for c in raw.
Start with escaped=False and an empty output list. If escaped, clear it and continue
only when ord(c)==10. Else if ord(c)==92 set escaped=True and continue.
Then append chr(32) if c.isspace() and ord(c)!=10 else append c.
After loop if escaped raise ValueError(). Return joined output. No split, strip or comments."""
PAIR_PROMPT = """Implement def decode(raw): in Python. Return JSON with source as an array of indented code lines.
Use an empty output list and it=iter(raw). For each c in it, if ord(c)==92 consume the next
character into c using next(it, None). Raise ValueError() if c is None. Only inside this
escape branch, if ord(c)==10 continue without appending. Never erase earlier output.
Outside that branch append every remaining c, including escaped characters, replacing c
with chr(32) if c.isspace() and ord(c)!=10. Return the joined string with no separator.
No split, strip, backslash literals, imports or comments."""
WRAPPER = """
def read_value(text, i):
    end = scan(text, i)
    return decode(text[i+1:end]), end + 1
"""


def cases(part):
    tests = {}
    for text, i, expected in examples():
        if part == 'scan':
            tests[text, i] = None if expected is None else expected[1] - 1
        elif expected is not None:
            value, end = expected
            tests[text[i+1:end-1],] = value
    if part == 'scan':
        tests['[]', -2] = None
        tests['[]', 2] = None
    else:
        tests['x\\',] = None
    return list(tests.items())


def part_probe(part, code):
    return code + f"""
hits = []
for args, expected in {cases(part)!r}:
    try:
        actual = {part}(*args)
        ok = expected is not None and type(actual) is type(expected) and actual == expected
    except ValueError:
        ok = expected is None
    except Exception:
        ok = False
    hits.append('1' if ok else '0')
print('PART', ''.join(hits))
"""


def assess(part, report):
    tests = cases(part)
    rows = re.findall(r'^PART ([01]+)$', report['output'], re.M)
    if (not report['cleanup_ok'] or report['status'] != 'passed' or report['exit_code'] != 0
            or len(rows) != 1 or len(rows[0]) != len(tests)):
        raise ValueError('Incomplete part checks')
    bits = rows[0]
    return dict(correct=bits.count('1'), total=len(tests), passed='0' not in bits,
                first_failure=bits.find('0'))


def run(data, save, generate=bounded_generate, clock=time.monotonic, isolate=run_script):
    data.update(attempts=[], total_seconds=data['prior_seconds'], passed=False)
    if not 0 < data['total_seconds'] < 180:
        raise ValueError('Invalid baseline duration')
    parts = []
    for idx, (part, (signature, instructions)) in enumerate(PARTS.items()):
        if idx == 1 and data.get('retry_seconds'):
            data['total_seconds'] += data['retry_seconds']
        remaining = 180 - data['total_seconds']
        if remaining <= 0:
            break
        if data.get('explicit'):
            instructions += '\nFor every error use exactly raise ValueError() with no message or arguments.'
            if part == 'decode':
                instructions += (
                    '\nUse an output list. Never use split or strip. Preserve leading, repeated and '
                    'trailing spaces. Two tabs produce two spaces. A single chr(10) remains chr(10). '
                    'The pair chr(92) + chr(10) produces an empty string. The pair chr(92) + chr(9) '
                    'produces one space. Consume the escaped character even when skipping it. '
                    'Convert whitespace one character at a time, excluding chr(10).')
        request = ('Implement exactly one executable Python function def ' + signature + ':\n'
                   + instructions + '\nUse chr(92) and chr(10), no backslashes in code. '
                   'Return only JSON with source as an array of Python code lines including indentation. '
                   'No comments, imports, prose or tests.')
        if part == 'decode' and data.get('short_decode'):
            request = NUMERIC if data.get('retry_seconds') else SHORT_DECODE
            if data.get('escape_pairs'):
                request = PAIR_PROMPT
                if data.get('retry_seconds'):
                    request += (
                        '\nPrevious attempt reversed whitespace handling. Use a separate if statement '
                        'with condition c.isspace() and ord(c) != 10 to assign chr(32) to c. '
                        'Then append c unconditionally. No ternary expressions.')
        options = dict(data['options'], seed=101 + idx)
        start = clock()
        reply = generate(request, options, remaining)
        elapsed = clock() - start
        data['total_seconds'] += elapsed
        reply.update(part=part, prompt=request, options=options, wall_seconds=elapsed)
        data['attempts'].append(reply)
        save()
        if reply['reason'] != 'stop' or data['total_seconds'] > 180:
            break
        try:
            code = program(reply['raw'], signature)
        except (ValueError, SyntaxError, RecursionError) as exc:
            reply['rejected'] = str(exc)[:160]
            save()
            continue
        reply['report'] = isolate(part_probe(part, code))
        save()
        reply['scores'] = assess(part, reply['report'])
        if reply['scores']['passed']:
            parts.append(code)
        save()
    if len(parts) == 2:
        data['report'] = isolate(probe('\n'.join(parts) + WRAPPER))
        save()
        data['scores'] = scores(data['report'])
        data['passed'] = data['scores']['passed']
        save()
    return data['passed']


def replay(saved, data, save, isolate=run_script):
    if 'retry_seconds' in saved:
        prior = load_failed_decoder(saved['retry_receipt'], data)
        if (saved['retry_seconds'] != data['retry_seconds']
                or not same_scan(prior, saved)):
            raise ValueError('Inconsistent retry cost')
    data['explicit'] = saved.get('explicit', False)
    data['short_decode'] = saved.get('short_decode', False)
    if 'retry_seconds' in saved and data['escape_pairs'] != saved.get('escape_pairs', False):
        raise ValueError('Decoder retry mode changed')
    data['escape_pairs'] = saved.get('escape_pairs', False)
    if (not 1 <= len(saved['attempts']) <= 2 or any(saved[k] != data[k] for k in
            ('baseline', 'model_digest', 'prior_seconds', 'options'))):
        raise ValueError('Mismatched split trial')
    attempts = iter(saved['attempts'])
    times = iter(t for a in saved['attempts'] for t in (0, a['wall_seconds']))

    def recorded(prompt, options, remaining):
        item = next(attempts, None)
        if (not item or item['prompt'] != prompt or item['options'] != options
                or not 0 <= item['wall_seconds'] or item['part'] != tuple(PARTS)[len(data['attempts'])]):
            raise ValueError('Invalid generation record')
        return {key: item[key] for key in ('raw', 'reason') if key in item}

    run(data, save, recorded, lambda: next(times), isolate)
    if (len(data['attempts']) != len(saved['attempts']) or data['passed'] != saved['passed']
            or data['total_seconds'] != saved['total_seconds']):
        raise ValueError('Trial decision changed')
    for old, new in zip(saved['attempts'] + [saved], data['attempts'] + [data]):
        if (old.get('scores') != new.get('scores') or old.get('rejected') != new.get('rejected')
                or old.get('report', {}).get('output') != new.get('report', {}).get('output')):
            raise ValueError('Trial results changed')
    data['verified'] = True
    save()


def assisted(saved, data, save, isolate=run_script):
    """Review-specific edits for the two saved defects. Preserve the raw trial."""
    replay(saved, data, save, isolate)
    scan, decode = data['attempts']
    if scan.get('rejected') != 'invalid_source' or decode['scores']['correct'] != 74:
        raise ValueError('Unexpected trial for assisted comparison')
    changes = {
        'scan': {"raise ValueError('Unmatched '['')": "raise ValueError('Unmatched bracket')"},
        'decode': {'decoded.append(chr(10))': 'pass',
                   "result = ' '.join(result.split())":
                   "result = ''.join(' ' if c.isspace() and c != chr(10) else c for c in result)"},
    }
    control = data['assistant_control'] = dict(changes=changes, passed=False)
    parts = []
    for attempt in (scan, decode):
        name = attempt['part']
        lines = json.loads(attempt['raw'])['source']
        for old, new in changes[name].items():
            index, = [i for i, line in enumerate(lines) if line.strip() == old]
            lines[index] = lines[index].replace(old, new)
        code = program(json.dumps(dict(source=lines)), PARTS[name][0])
        report = isolate(part_probe(name, code))
        control[name] = dict(report=report, scores=assess(name, report))
        save()
        if not control[name]['scores']['passed']:
            return
        parts.append(code)
    control['report'] = isolate(probe('\n'.join(parts) + WRAPPER))
    control['scores'] = scores(control['report'])
    control['passed'] = control['scores']['passed']
    save()


def reuse_scan(saved, data, save, generate=bounded_generate, clock=time.monotonic, isolate=run_script):
    if (not saved.get('explicit') or saved.get('short_decode') or
            any(saved[k] != data[k] for k in ('baseline', 'model_digest', 'prior_seconds', 'options'))):
        raise ValueError('Expected matching explicit trial')
    scan = saved['attempts'][0]
    if (scan['part'] != 'scan' or scan['reason'] != 'stop' or not scan['scores']['passed']
            or not 0 < scan['wall_seconds'] < 180 - data['prior_seconds']):
        raise ValueError('Missing successful scanner')
    data.update(explicit=True, short_decode=True)
    times = iter((0, scan['wall_seconds']))

    def timed():
        return clock() if data['attempts'] else next(times)

    def request(prompt, options, remaining):
        if not data['attempts']:
            if scan['prompt'] != prompt or scan['options'] != options:
                raise ValueError('Scanner prompt changed')
            return dict(raw=scan['raw'], reason='stop')
        return generate(prompt, options, remaining)

    return run(data, save, request, timed, isolate)


def same_scan(first, second):
    return all(first['attempts'][0][key] == second['attempts'][0][key]
               for key in ('prompt', 'options', 'raw', 'wall_seconds', 'scores'))


def load_failed_decoder(path, data):
    prior = json.loads(Path(path).read_text(encoding='utf8'))
    scan, failed = prior['attempts']
    pairs = prior.get('escape_pairs', False)
    if pairs:
        result = assess('decode', failed['report'])
        bits = re.search(r'^PART ([01]+)$', failed['report']['output'], re.M).group(1)
        misses = {args for (args, _), bit in zip(cases('decode'), bits) if bit == '0'}
        valid_failure = (failed['prompt'] == PAIR_PROMPT
                         and failed['scores'] == result and {('\n',), ('\t',)} <= misses)
    else:
        valid_failure = failed.get('rejected') == 'invalid_source' and failed['prompt'] == SHORT_DECODE
    if (not prior.get('short_decode') or 'retry_seconds' in prior or not valid_failure
            or failed['reason'] != 'stop' or not 0 < failed['wall_seconds']
            or any(data[k] != prior[k] for k in ('baseline', 'model_digest', 'options', 'prior_seconds'))
            or prior['total_seconds'] != data['prior_seconds'] + scan['wall_seconds'] + failed['wall_seconds']):
        raise ValueError('Expected a failed short decoder')
    data.update(retry_receipt=str(path), retry_seconds=failed['wall_seconds'], escape_pairs=pairs)
    return prior


def baseline_data(baseline):
    audit(baseline)
    manifest = json.loads((baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = baseline / '101-sgf-parsing.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    if manifest['model'] != MODEL or row['passed'] or row['expected_tests'] != 23:
        raise ValueError('Invalid baseline')
    options = dict(manifest['options'], num_gpu=0, num_ctx=2048, num_predict=500)
    return dict(baseline=str(prior), model_digest=manifest['model_digest'], options=options,
                prior_seconds=row['seconds'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--replay', type=Path)
    parser.add_argument('--assistant-control', action='store_true')
    parser.add_argument('--explicit', action='store_true', help='Specify bare exceptions and whitespace examples')
    parser.add_argument('--reuse-scan', type=Path, help='Charge the saved scanner time and try a compact decoder')
    parser.add_argument('--retry-decoder', type=Path)
    parser.add_argument('--escape-pairs', action='store_true', help='Use an iterator to consume escape pairs')
    args = parser.parse_args()
    if args.retry_decoder and (args.replay or args.reuse_scan or args.explicit):
        parser.error('Choose only one trial mode')
    if args.reuse_scan and (args.replay or args.explicit):
        parser.error('--reuse-scan is a separate development trial')
    if args.replay and args.explicit:
        parser.error('Replay uses the prompt settings saved in the receipt')
    if args.assistant_control and not args.replay:
        parser.error('--assistant-control requires --replay')
    if args.escape_pairs and not args.reuse_scan:
        parser.error('--escape-pairs requires --reuse-scan')
    data = baseline_data(args.baseline)
    path = CACHE / ('sgf-parts-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    if args.replay:
        data['receipt'] = str(args.replay)
        saved = json.loads(args.replay.read_text(encoding='utf8'))
        if args.assistant_control:
            assisted(saved, data, save)
            control = data['assistant_control']
            print('Assistant', {name: control[name]['scores'] for name in PARTS if name in control},
                  control.get('scores'))
            return int(not control['passed'])
        replay(saved, data, save)
        passed = data['passed']
    else:
        client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
        if not any(m.model == MODEL and m.digest == data['model_digest'] for m in client.list().models):
            raise ValueError('Model mismatch')
        data['explicit'] = args.explicit
        save()
        if args.retry_decoder:
            prior = load_failed_decoder(args.retry_decoder, data)
            original = json.loads(Path(prior['scanner_receipt']).read_text(encoding='utf8'))
            if not same_scan(original, prior):
                raise ValueError('Scanner changed')
            passed = reuse_scan(original, data, save)
        elif args.reuse_scan:
            data['escape_pairs'] = args.escape_pairs
            data['scanner_receipt'] = str(args.reuse_scan)
            passed = reuse_scan(json.loads(args.reuse_scan.read_text(encoding='utf8')), data, save)
        else:
            passed = run(data, save)
    print(data['total_seconds'], [a.get('scores', a.get('rejected', a['reason'])) for a in data['attempts']])
    print(data.get('scores'))
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
