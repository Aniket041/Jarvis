"""Recheck an isolated Dominoes candidate and report possible/impossible cases separately."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import uuid

from check_domino_function import assess, cases, check_loop_calls, patch_loop, probe
from check_external_engineering import CACHE, check, exercises, extract_source
from check_repair_transfer import decode_repair
from jarvis.function_repair import replace_function


def split_probe(target):
    extra = probe(target)
    return extra + f"""
for category, examples in {[(flag, [tiles for tiles, ok in cases() if flag == ok]) for flag in (True, False)]!r}:
    correct = 0
    for tiles in examples:
        try:
            correct += int(valid_chain(tiles, category))
        except Exception:
            pass
    print('CATEGORY', category, correct, len(examples))
"""


def scores(report, count):
    tests, score, passed = assess(report, count, 13)
    rows = re.findall(r'^CATEGORY (True|False) (\d+) (\d+)$', report['output'], re.M)
    if len(rows) != 2 or [(label, int(n)) for label, _, n in rows] != [('True', 80), ('False', 382)]:
        raise ValueError('Missing or invalid category totals')
    valid, invalid = (int(hits) for _, hits, _ in rows)
    if valid > 80 or invalid > 382 or valid + invalid != score:
        raise ValueError('Category scores disagree with first pass')
    return dict(public=list(tests.values()).count('ok'), possible=valid,
                impossible=invalid, total=score, passed=passed)


def latest_execution(data):
    for attempt in reversed(data['attempts']):
        if 'execution' in attempt:
            return attempt
    raise ValueError('No executed candidate in this receipt')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('--test-trim', action='store_true', help='Separately assess a rejected duplicate fallback')
    parser.add_argument('--assistant-control', action='store_true',
                        help='Also verify the separate assistant-written development control')
    args = parser.parse_args()
    data = json.loads(args.receipt.read_text(encoding='utf8'))
    original = json.loads(Path(data['baseline']).read_text(encoding='utf8'))
    _, target, contract, tests, reference = next(t for t in exercises() if t[0] == 'dominoes')
    if original['prompt'] != contract:
        raise ValueError('Task changed')
    attempt = latest_execution(data)
    source = extract_source(original['raw'])
    if attempt.get('scope') == 'search_loop':
        first, second = data['attempts']
        if attempt is not second or not data.get('loop_retry'):
            raise ValueError('Unexpected loop retry')
        _, function = decode_repair(source, first['raw'], allow_terminated=True)
        if not function or replace_function(source, 'can_chain', function) != first['candidate']:
            raise ValueError('First candidate differs from receipt')
        replacement = patch_loop(function, attempt['raw'], trim_duplicate=data.get('trim_duplicate', False))
    else:
        _, replacement = decode_repair(source, attempt['raw'], allow_terminated=True)
    candidate = replace_function(source, 'can_chain', replacement)
    if candidate != attempt['candidate']:
        raise ValueError('Candidate differs from receipt')
    path = CACHE / ('domino-replay-' + uuid.uuid4().hex + '.json')
    results = dict(receipt=str(args.receipt))
    print(path, flush=True)
    runs = [('reference', reference), ('candidate', candidate)]
    if args.test_trim:
        first, retry = data['attempts']
        if (attempt is not first or retry.get('scope') != 'search_loop'
                or retry.get('rejected') != 'Expected only one for loop' or not data.get('header_only')):
            raise ValueError('Expected a rejected header-only retry')
        repaired = patch_loop(replacement, retry['raw'], trim_duplicate=True)
        check_loop_calls(repaired)
        runs.append(('trimmed', replace_function(source, 'can_chain', repaired)))
    if args.assistant_control:
        control = Path(__file__).resolve().parents[1] / 'benchmarks/m10/domino_assisted.py'
        runs.append(('assistant', control.read_text(encoding='utf8')))
    for label, code in runs:
        report, count = check(target, code, tests, probe=split_probe(target))
        result = scores(report, count)
        results[label] = dict(report=report, scores=result, digest=hashlib.sha256(code.encode()).hexdigest())
        path.write_text(json.dumps(results, indent=2), encoding='utf8')
        print(label, result, flush=True)
        if label in ('reference', 'assistant') and not result['passed']:
            raise ValueError(f'{label} control failed')
    result = results['candidate']['scores']
    if result['public'] != attempt['public']['score'] or result['total'] != attempt['extra']:
        raise ValueError('Candidate scores changed')


if __name__ == '__main__':
    main()
