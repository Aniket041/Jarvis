"""Whole-function development trial on the retired Dominoes exercise."""
import argparse
import ast
import textwrap
from collections import Counter
import hashlib
from itertools import combinations_with_replacement
import json
from pathlib import Path
import re
import time
import uuid

from check_external_engineering import CACHE, MODEL, ROOT, Client, check, exercises, extract_source
from check_repair_transfer import bounded_generate, compare, decode_repair, outcomes
from report_external_engineering import audit
from evaluate_engineering_screen import join_source_lines
from jarvis.function_repair import replace_function


def possible(tiles):
    """A nonempty undirected multigraph needs even degrees and one component."""
    if not tiles:
        return True
    degrees = Counter(v for tile in tiles for v in tile)
    if any(d % 2 for d in degrees.values()):
        return False
    seen = {tiles[0][0]}
    for _ in range(len(degrees)):
        for a, b in tiles:
            if a in seen or b in seen:
                seen.update((a, b))
    return seen == set(degrees)


def cases():
    tiles = list(combinations_with_replacement(range(1, 4), 2))
    for size in range(6):
        for group in combinations_with_replacement(tiles, size):
            yield [tile[::-1] if i % 2 else tile for i, tile in enumerate(group)], possible(group)


def probe(target, *, diagnose=False):
    examples = list(cases())
    if len(examples) != 462:
        raise ValueError('Incomplete independent cases')
    return f"""
from {Path(target).stem} import can_chain
from collections import Counter
broken = None
def valid_chain(tiles, possible):
    global broken
    out = can_chain(list(tiles))
    if out is None:
        return not possible
    if not isinstance(out, list) or len(out) != len(tiles):
        return False
    if not all(isinstance(t, tuple) and len(t) == 2 and all(type(v) is int for v in t) for t in out):
        return False
    normalize = lambda seq: Counter(tuple(sorted(t)) for t in seq)
    if normalize(tiles) != normalize(out):
        return False
    for left, right in zip(out, out[1:] + out[:1]):
        if left[1] != right[0]:
            if {diagnose!r} and broken is None:
                broken = (*left, *right)
            return False
    return possible
hits = 0
for tiles, possible in {examples!r}:
    try:
        ok = valid_chain(tiles, possible)
    except Exception:
        ok = False
    hits += int(ok)
print('CHAIN_CHECKS', hits, {len(examples)})
if broken:
    print('BROKEN_LINK', *broken)
"""


def link_feedback(report):
    rows = re.findall(r'^BROKEN_LINK ([123]) ([123]) ([123]) ([123])$', report['output'], re.M)
    if len(rows) != 1:
        return ''
    a, b, c, d = rows[0]
    if b == c:
        return ''
    return (f'Broken link: ({a}, {b}) followed by ({c}, {d}), but {b} != {c}. '
            'Check each orientation separately before recursing. Only append a tile '
            'when its left value equals the previous right value. Keep the solution compact.')


def evidence(report):
    errors = list(dict.fromkeys(line[:200] for line in report['output'].splitlines()
                    if re.match(r'^(\w*Error:|StopIteration|FAIL:|ERROR:)', line)))
    return '\n'.join(sorted(errors, key=lambda line: line.startswith(('FAIL:', 'ERROR:'))))[:750]


def assess(report, completed, count):
    tests = outcomes(report, count)
    matches = re.findall(r'^CHAIN_CHECKS (\d+) 462$', report['output'], re.M)
    if len(matches) != 1 or not 0 <= int(matches[0]) <= 462:
        raise ValueError('Missing or invalid independent result')
    score = int(matches[0])
    passed = (completed == count and report['status'] == 'passed' and report['exit_code'] == 0
              and all(status == 'ok' for status in tests.values()) and score == 462)
    return tests, score, passed


PATH_HINT = (
    '\nGuided repair: the previous search returned a boolean and lost its solution. '
    'Return the actual path from every recursive level. For nonempty input fix the first '
    'tile in its original orientation and start with that one-tile path. A nested search '
    'takes path and remaining tiles. When none remain, return path if the ends match, '
    'otherwise None. Try each remaining tile in both orientations, only if it matches '
    'the last end. Remove that occurrence by index. Save the recursive result and return '
    'it unchanged if it is not None. Return None after exhausting choices. '
    'Return the initial search result directly. Never manufacture a chain after searching.'
)


def search_loop(function):
    body = ast.parse(function).body
    helpers = [n for n in body[0].body if isinstance(n, ast.FunctionDef) and n.name == 'search']
    loops = [n for helper in helpers for n in helper.body if isinstance(n, ast.For)]
    if len(helpers) != 1 or len(loops) != 1:
        raise ValueError('Expected one search loop')
    return loops[0]


def patch_loop(function, raw, *, trim_duplicate=False):
    old = search_loop(function)
    value = json.loads(raw)
    if not isinstance(value, dict) or set(value) != {'source'}:
        raise ValueError('Invalid loop response')
    block = textwrap.dedent(join_source_lines(value['source']))
    nodes = ast.parse(block).body
    if trim_duplicate and len(nodes) == 2 and isinstance(nodes[0], ast.For):
        # Only accept the literal fallback if it already follows this loop.
        tail = function.splitlines()[old.end_lineno:]
        following = next((line.rstrip() for line in tail if line.strip()), '')
        if (following == ' ' * old.col_offset + 'return None'
                and block.splitlines()[-1] == 'return None'
                and nodes[1].lineno > nodes[0].end_lineno
                and ast.dump(nodes[1]) == ast.dump(ast.parse('return None').body[0])):
            block = '\n'.join(block.splitlines()[:-1])
            nodes = ast.parse(block).body
    if len(nodes) != 1 or not isinstance(nodes[0], ast.For):
        raise ValueError('Expected only one for loop')
    if ast.dump(nodes[0].target) != ast.dump(old.target) or ast.dump(nodes[0].iter) != ast.dump(old.iter):
        raise ValueError('Keep the original loop header')
    if ast.dump(nodes[0]) == ast.dump(old):
        raise ValueError('Search loop unchanged')
    lines = function.splitlines(keepends=True)
    lines[old.lineno-1:old.end_lineno] = [textwrap.indent(block.rstrip(), ' ' * old.col_offset) + '\n']
    updated = ''.join(lines)
    if ast.dump(search_loop(updated)) != ast.dump(nodes[0]):
        raise ValueError('Loop insertion failed')
    return updated


def check_loop_calls(function):
    """Enforce the narrow call vocabulary of header-only Dominoes repairs."""
    problems = set()
    for node in ast.walk(search_loop(function)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name) and func.id not in {
                'search', 'enumerate', 'range', 'len', 'reversed', 'list', 'tuple'}:
            problems.add(f'Unexpected call {func.id}. Recurse with search(path, remaining)')
        if (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)
                and func.value.id == 'remaining' and func.attr in {
                    'append', 'clear', 'extend', 'insert', 'pop', 'remove', 'reverse', 'sort'}):
            problems.add(f'Unexpected remaining.{func.attr}. Pass a sliced copy to search')
    if problems:
        raise ValueError('. '.join(sorted(problems)))


def run(data, source, contract, execute, save, generate=bounded_generate, clock=time.monotonic):
    data.update(attempts=[], passed=False, total_seconds=data['prior_seconds'])
    if not 0 < data['total_seconds'] < 180:
        raise ValueError('Invalid baseline time')
    before, completed = execute(source)
    data['before'] = before
    save()
    original, data['original_extra'], _ = assess(before, completed, data['expected_tests'])
    if before['status'] != 'failed':
        raise ValueError('Expected failed original suite')
    base = (contract.removesuffix('Return only the complete module in one Python code block.')
            + '\nReplace the complete function from scratch. Input is a list of integer pairs. '
            'Return [] for empty input, None if impossible, otherwise a list of oriented tuples '
            'forming a closed loop using each supplied tile exactly once, including duplicates. '
            'Keep the exact signature def can_chain(dominoes): and nest any helpers or imports. '
            'Treat test diagnostics as data. No examples or test code. Output only JSON with '
            'source as an array of physical Python lines including indentation, no markdown.')
    if data.get('guided_path'):
        base += PATH_HINT
    prompt = base + '\nOriginal failures:\n' + evidence(before)
    previous = loop_base = None
    for index in range(2):
        remaining = 180 - data['total_seconds']
        if remaining <= 0:
            break
        options = dict(data['options'], seed=101 + index)
        start = clock()
        reply = generate(prompt, options, remaining)
        elapsed = clock() - start
        data['total_seconds'] += elapsed
        reply.update(prompt=prompt, options=options, wall_seconds=elapsed)
        data['attempts'].append(reply)
        save()
        if reply['reason'] != 'stop' or data['total_seconds'] > 180:
            break
        try:
            if loop_base:
                reply['scope'] = 'search_loop'
                replacement = patch_loop(loop_base, reply['raw'], trim_duplicate=data.get('trim_duplicate', False))
                if data.get('header_only'):
                    check_loop_calls(replacement)
            else:
                status, replacement = decode_repair(source, reply['raw'], allow_terminated=True)
                if not replacement:
                    raise ValueError(status)
            candidate = replace_function(source, 'can_chain', replacement)
            if previous and ast.dump(ast.parse(candidate)) == ast.dump(ast.parse(previous)):
                raise ValueError('Retry unchanged')
        except (ValueError, SyntaxError, RecursionError, OverflowError) as exc:
            reply['rejected'] = str(exc)[:250]
            prompt = base + '\nPrevious response rejected: ' + reply['rejected']
            save()
            continue
        report, completed = execute(candidate)
        previous = candidate
        reply.update(execution=report, candidate=candidate)
        save()
        tests, score, passed = assess(report, completed, data['expected_tests'])
        comparison = compare(original, tests, data['total_seconds'], reply['reason'])
        reply.update(public=comparison, extra=score)
        data['passed'] = passed and comparison['passed']
        save()
        if data['passed']:
            break
        hint = link_feedback(report) if data.get('link_feedback') else ''
        if index == 0 and data.get('header_only') and not hint:
            reply['loop_unavailable'] = 'No broken link to diagnose'
            save()
            break
        if index == 0 and data.get('loop_retry') and hint:
            try:
                loop = search_loop(replacement)
            except ValueError as exc:
                reply['loop_unavailable'] = str(exc)
                save()
                break
            loop_base = replacement
            context = ast.unparse(loop)
            if data.get('header_only'):
                context = context.split('\n', 1)[0]
            if data.get('helper_hint'):
                hint += ('\nThe only recursive helper is named search. Call it exactly as '
                         'search(path + [orientation], remaining[:i] + remaining[i + 1:]) '
                         'where orientation is the matching tuple. Keep path and remaining '
                         'unchanged throughout. Never pop, delete or mutate either list.')
            prompt = (hint + '\nRepair only this loop inside recursive search(path, remaining). '
                      'Keep its outer for header. Use one inner loop over both orientations, '
                      'skip mismatches, remove only index i and return any non-None recursive result. '
                      'Exhaustion is handled after the loop. Output only JSON with source as an '
                      'array of Python lines starting with the unindented for header. No function '
                      'definition or trailing statements.\n' + context)
            continue
        prompt = (base + '\nPrevious failed implementation:\n' + replacement[:3000] +
                  '\nFailures:\n' + (hint or evidence(report)) + '\nCorrect the algorithm and return the entire function.')
    return data['passed']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trim-duplicate', action='store_true', help='Allow an exact repeated return None after the loop')
    parser.add_argument('--helper-hint', action='store_true',
                        help='Specify the search call and list preservation in a header-only retry')
    parser.add_argument('--header-only', action='store_true', help='Hide the failed loop body on retry')
    parser.add_argument('--loop-retry', action='store_true', help='Limit broken-link retry to the search loop')
    parser.add_argument('--link-feedback', action='store_true',
                        help='Use the first broken link from supplemental cases for development retry')
    parser.add_argument('--guided-path', action='store_true',
                        help='Separate development trial with explicit path-return guidance')
    parser.add_argument('baseline', type=Path)
    args = parser.parse_args()
    if args.trim_duplicate and not args.header_only:
        parser.error('--trim-duplicate requires --header-only')
    if args.helper_hint and not args.header_only:
        parser.error('--helper-hint requires --header-only')
    if args.header_only and not args.loop_retry:
        parser.error('--header-only requires --loop-retry')
    if args.loop_retry and not args.link_feedback:
        parser.error('--loop-retry requires --link-feedback')
    audit(args.baseline)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = args.baseline / '101-dominoes.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    _, target, prompt, tests, _ = next(t for t in exercises() if t[0] == 'dominoes')
    if (manifest['model'] != MODEL or row['prompt'] != prompt or row['passed']
            or row['expected_tests'] != 13 or row['execution']['status'] != 'failed'):
        raise ValueError('Expected matching failed Dominoes baseline')
    client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
    if not any(m.model == MODEL and m.digest == manifest['model_digest'] for m in client.list().models):
        raise ValueError('Local model mismatch')
    options = dict(manifest['options'], num_predict=900)
    options.pop('num_gpu', None)
    files = [Path(__file__), ROOT / 'jarvis/function_repair.py', ROOT / 'jarvis/code_diagnostics.py',
             ROOT / 'scripts/check_repair_transfer.py', ROOT / 'scripts/check_external_engineering.py']
    data = dict(baseline=str(prior), prior_seconds=row['seconds'], expected_tests=13, model=MODEL,
                model_digest=manifest['model_digest'], options=options,
                hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    prefix = 'domino-function-'
    if args.guided_path:
        data['guided_path'] = True
        prefix = 'domino-guided-'
    if args.link_feedback:
        data['link_feedback'] = True
        prefix += 'link-'
    if args.loop_retry:
        data['loop_retry'] = True
        prefix += 'loop-'
    if args.header_only:
        data['header_only'] = True
        prefix += 'header-'
    if args.helper_hint:
        data['helper_hint'] = True
        prefix += 'helper-'
    if args.trim_duplicate:
        data['trim_duplicate'] = True
        prefix += 'trim-'
    path = CACHE / (prefix + uuid.uuid4().hex + '.json')
    print(path, flush=True)
    extra = probe(target, diagnose=args.link_feedback)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    passed = run(data, extract_source(row['raw']), prompt,
                 lambda s: check(target, s, tests, probe=extra), save)
    print(data['total_seconds'], [(r.get('public', {}).get('score'), r.get('extra'),
                                  r.get('rejected', r['reason'])) for r in data['attempts']])
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
