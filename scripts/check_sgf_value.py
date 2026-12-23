"""Isolated, guided SGF value decoding on a retired exercise."""
import argparse
import ast
import json
from pathlib import Path
import re
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, run_script
from check_repair_transfer import bounded_generate, decode_repair
from report_external_engineering import audit


PROMPT = r"""Write exactly one short Python function def read_value(text, i):
i is the index of an opening '[' in a string. Read one bracketed value, then return
(decoded_string, index_immediately_after_closing_bracket). Ignore the suffix.
Only an unescaped ] ends the value. Inside, [ ; ( ) are ordinary characters.
Backslash escapes the next character literally, except backslash followed by an
actual newline removes both. Preserve other newlines. Convert each other whitespace
to a space even if escaped. Backslash followed by letter n gives letter n.
Raise ValueError for missing opening bracket, missing close or dangling backslash.
Return JSON with source as an array of indented Python lines. No imports or tests."""


COMPACT = """JSON source array of indented Python lines. Only def read_value(text, i):
Require '[' at i. Scan until unescaped ']' then return (decoded_string, index_after_close).
Use chr(92) to escape one character literally, dropping escaped chr(10).
Keep other chr(10). Map every other whitespace to space, escaped or not.
Check bounds before indexing. Raise ValueError for missing brackets or dangling escape."""


RETRY_COMPACT = """Implement the following algorithm in executable Python 3. Return only JSON
with a key "source" containing an array of Python code lines, preserving indentation.
Do not copy the instructions. No English, comments, imports, or tests.
Function signature: def read_value(text, i):
Validate i points to '[' then advance past it. Accumulate characters in a list.
In a while loop read a character and advance. If it is ']', return the joined string
and current i as a tuple. If it is chr(92), consume one more character, skipping
escaped chr(10). Preserve unescaped chr(10). Convert other whitespace to spaces.
Append each resulting character. For missing brackets or dangling escape raise ValueError.
Check bounds before indexing. Use chr(92) and chr(10), no backslashes in code."""


def examples():
    atoms = [('', ''), ('ab', 'ab'), ('雪', '雪'), (';([)', ';([)'), ('\\]', ']'),
             ('\\\\', '\\'), ('\\n', 'n'), ('\\t', 't'), ('\n', '\n'), ('\\\n', ''),
             ('\t', ' '), ('\\\t', ' '), ('  ', '  ')]
    for left, a in atoms:
        for right, b in atoms:
            for prefix in ('', '(;AB[x]'):
                value = prefix + '[' + left + right + ']'
                yield value + '[later])', len(prefix), (a + b, len(value))
    for invalid, pos in [('', 0), ('x]', 0), ('[', 0), ('[x\\', 0), ('[\\]', 0), ('xx[abc', 2)]:
        yield invalid, pos, None


def program(raw, signature='read_value(text, i)'):
    status, code = decode_repair('', raw, allow_terminated=True)
    if not code:
        raise ValueError(status)
    nodes = ast.parse(code).body
    expected = ast.parse(f'def {signature}: pass').body[0]
    if (len(nodes) != 1 or not isinstance(nodes[0], ast.FunctionDef) or nodes[0].name != expected.name
            or ast.dump(nodes[0].args) != ast.dump(expected.args) or nodes[0].decorator_list
            or nodes[0].returns or getattr(nodes[0], 'type_params', [])
            or any(isinstance(n, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef))
                   for n in ast.walk(nodes[0]))):
        raise ValueError('Expected only ' + signature)
    return code


def probe(code):
    return code + f"""
results = []
for text, i, expected in {list(examples())!r}:
    try:
        out = read_value(text, i)
        ok = expected is not None and out == expected and type(out[1]) is int
    except ValueError:
        ok = expected is None
    except Exception:
        ok = False
    results.append('1' if ok else '0')
print('VALUES', ''.join(results))
"""


def scores(report):
    bits = re.findall(r'^VALUES ([01]{344})$', report['output'], re.M)
    if (len(bits) != 1 or not report['cleanup_ok'] or report['status'] != 'passed'
            or report['exit_code'] != 0):
        raise ValueError('Incomplete isolated checks')
    distinct = {}
    for (text, start, _), result in zip(examples(), bits[0], strict=True):
        if distinct.setdefault((text, start), result) != result:
            raise ValueError('Inconsistent repeated input')
    return dict(valid=bits[0][:338].count('1'), invalid=bits[0][338:].count('1'),
                distinct_passed=list(distinct.values()).count('1'), distinct_total=len(distinct),
                passed='0' not in bits[0])


def retry_request(first, data):
    if (any(first.get(k) != v for k, v in data.items()) or 'previous' in first
            or first['reply']['reason'] != 'stop'
            or not data['prior_seconds'] <= first['total_seconds'] < 180
            or decode_repair('', first['reply']['raw'], allow_terminated=True)[0] != 'invalid_source'):
        raise ValueError('Expected a rejected first response with remaining budget')
    if data['prompt'] == COMPACT:
        return RETRY_COMPACT
    return data['prompt'] + ('\nPrevious syntax failed. Use chr(92) for backslash and chr(10) for newline. '
                             'Advance the cursor once per consumed character. Check bounds before indexing. '
                             'Keep it short, under 22 lines.')


def normalize_apostrophes(raw):
    """Diagnostic for invalid JSON escapes before apostrophes, preserving Python escapes."""
    try:
        json.loads(raw)
    except json.JSONDecodeError as exc:
        if exc.msg != 'Invalid \\escape' or raw[exc.pos:exc.pos+2] != "\\'":
            raise ValueError('Expected invalid JSON apostrophe escape') from exc
    else:
        raise ValueError('Expected invalid JSON')
    fixed = re.sub(r"(?<!\\)\\'", lambda _: "\\\\'", raw)
    json.loads(fixed)
    return fixed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--compact', action='store_true', help='Use a shorter prompt with numeric escape characters')
    parser.add_argument('--diagnose-apostrophes', action='store_true',
                        help='Separately test a rejected JSON response after repairing apostrophe escapes')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--replay', type=Path)
    modes.add_argument('--retry', type=Path, help='Retry rejected source within the original budget')
    args = parser.parse_args()
    if args.diagnose_apostrophes and not args.replay:
        parser.error('--diagnose-apostrophes requires --replay')
    audit(args.baseline)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = args.baseline / '101-sgf-parsing.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    if manifest['model'] != MODEL or row['passed'] or not 0 < row['seconds'] < 180:
        raise ValueError('Invalid baseline')
    options = dict(manifest['options'], seed=101, num_gpu=0, num_ctx=2048, num_predict=600)
    data = dict(baseline=str(prior), model_digest=manifest['model_digest'], prompt=COMPACT if args.compact else PROMPT,
                options=options, prior_seconds=row['seconds'])
    path = CACHE / ('sgf-value-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    if args.replay:
        old = json.loads(args.replay.read_text(encoding='utf8'))
        if any(old[k] != v for k, v in data.items()):
            raise ValueError('Mismatched value trial')
        if 'retry_prompt' in old or 'previous' in old:
            first = json.loads(Path(old['previous']).read_text(encoding='utf8'))
            if (old['retry_prompt'] != retry_request(first, data)
                    or old['total_seconds'] < first['total_seconds']):
                raise ValueError('Inconsistent retry prompt or generation time')
            data.update(retry_prompt=old['retry_prompt'], previous=old['previous'])
        data.update(receipt=str(args.replay), reply=old['reply'], total_seconds=old['total_seconds'])
    else:
        used = row['seconds']
        request = data['prompt']
        if args.retry:
            first = json.loads(args.retry.read_text(encoding='utf8'))
            request = retry_request(first, data)
            used = first['total_seconds']
            data.update(previous=str(args.retry), retry_prompt=request)
        client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
        if not any(m.model == MODEL and m.digest == data['model_digest'] for m in client.list().models):
            raise ValueError('Model mismatch')
        save()
        start = time.monotonic()
        data['reply'] = bounded_generate(request, options, 180 - used)
        data['total_seconds'] = used + (time.monotonic() - start)
    save()
    if data['reply']['reason'] != 'stop' or not row['seconds'] <= data['total_seconds'] <= 180:
        print(data['reply']['reason'])
        return 1
    try:
        raw = data['reply']['raw']
        if args.diagnose_apostrophes:
            if old.get('rejected') != 'invalid_source':
                raise ValueError('Only rejected responses are eligible')
            raw = normalize_apostrophes(raw)
            data['diagnostic_only'] = 'JSON apostrophe escape repair'
        code = program(raw)
    except (ValueError, SyntaxError, RecursionError) as exc:
        data['rejected'] = str(exc)[:160]
        save()
        print(data['rejected'])
        return 1
    data['report'] = run_script(probe(code))
    save()
    data['scores'] = scores(data['report'])
    save()
    if args.replay and not args.diagnose_apostrophes and (scores(old['report']) != data['scores']
                        or any(data['scores'][k] != v for k, v in old['scores'].items())
                        or data['report']['output'] != old['report']['output']):
        raise ValueError('Replay scores changed')
    print(data['scores'], data['total_seconds'])
    return int(not data['scores']['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
