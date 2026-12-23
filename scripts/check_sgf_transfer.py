"""Separate guided parser trial on a retired task. Only parse may change."""
import argparse
import json
from pathlib import Path
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, check, exercises, extract_source
from check_repair_transfer import bounded_generate, decode_repair, outcomes
from jarvis.function_repair import replace_function
from report_external_engineering import audit


PROMPT = r"""Write only def parse(input_string): for Smart Game Format. It returns an
existing SgfTree(properties, children) where properties maps uppercase keys to lists
of strings and children is a list of SgfTree objects. No imports. Nest helpers inside parse.
Use a shared cursor and recursive descent. Grammar:
tree = '(' node+ tree* ')'
node = ';' property*
property = uppercase_key ('[' text ']')+
Each node in a sequence is the sole child of its predecessor. Branches attach to the last node.
A node with no properties is valid. For example (;) returns SgfTree({}, []).
Inside brackets only an unescaped ] terminates text. A backslash escapes the next
character literally, except backslash plus actual newline is removed. Preserve other
newlines. Convert every other whitespace character to a space, even if escaped.
Use ValueError with exact messages: empty or missing tree 'tree missing', empty
parentheses 'tree with no nodes', lowercase in a key 'property must be in uppercase',
key missing bracketed values 'properties without delimiter'. Assume Unix newlines
and no whitespace outside property values. Never split on delimiters inside text.
Output JSON with only source as an array of physical Python lines, indentation preserved.
No class, markdown, tests or demonstration."""


def candidate(source, raw):
    status, code = decode_repair(source, raw, allow_terminated=True)
    if not code:
        raise ValueError(status)
    return replace_function(source, 'parse', code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--cpu', action='store_true', help='Avoid GPU buffers and reduce context for the short prompt')
    args = parser.parse_args()
    audit(args.baseline)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = args.baseline / '101-sgf-parsing.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    _, target, contract, tests, _ = next(t for t in exercises() if t[0] == 'sgf-parsing')
    if (manifest['model'] != MODEL or row['prompt'] != contract or row['passed']
            or row['expected_tests'] != 23 or not 0 < row['seconds'] < 180):
        raise ValueError('Baseline mismatch')
    client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
    if not any(m.model == MODEL and m.digest == manifest['model_digest'] for m in client.list().models):
        raise ValueError('Model mismatch')
    options = dict(manifest['options'], seed=101)
    options.pop('num_gpu', None)
    if args.cpu:
        options.update(num_gpu=0, num_ctx=2048)
    data = dict(baseline=str(prior), model_digest=manifest['model_digest'], options=options,
                prior_seconds=row['seconds'], prompt=PROMPT, passed=False)
    path = CACHE / ('sgf-guided-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    save()
    start = time.monotonic()
    reply = bounded_generate(PROMPT, options, 180 - row['seconds'])
    data.update(reply=reply, total_seconds=row['seconds'] + time.monotonic() - start)
    save()
    if reply['reason'] != 'stop' or data['total_seconds'] > 180:
        print(reply['reason'])
        return 1
    try:
        code = candidate(extract_source(row['raw']), reply['raw'])
    except (ValueError, SyntaxError, RecursionError) as exc:
        data['rejected'] = str(exc)[:200]
        save()
        print(data['rejected'])
        return 1
    data['after'], count = check(target, code, tests, probe='pass')
    save()
    score = list(outcomes(data['after'], 23).values()).count('ok')
    data.update(score=score, passed=score == count == 23)
    save()
    print(score, data['total_seconds'])
    return int(not data['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
