"""Separate guided two-expression study. Never use this for qualification."""
import ast
import argparse
import hashlib
import json
from pathlib import Path
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client
from check_repair_transfer import bounded_generate, decode_repair
from check_bookstore_cases import verify


PROMPT = """Generate two Python assignment lines as JSON {"source":["...", "..."]}.
No indentation, no prose. counts is a descending tuple of positive integer copy counts.
k distinct titles are selected, one copy each from the first k entries.
1. Assign group_cost the single full price of this group from prices indexed by k.
2. Assign remaining_counts a descending sorted tuple of positive counts after this removal.
Subtract one from each of the first k counts (discard ones), keep all counts from index k
unchanged. Use a list comprehension plus list(counts[k:]), then sorted and tuple.
Return exactly these two lines, without newline delimiters."""


def patch(source, raw):
    response = json.loads(raw)
    lines = response['source']
    if (set(response) != {'source'} or not isinstance(lines, list) or len(lines) not in (1, 2)
            or not all(isinstance(line, str) and len(line.splitlines()) == 1 for line in lines)):
        raise ValueError('Expected assignment lines')
    statements = ast.parse('\n'.join(line.strip() for line in lines)).body
    if len(statements) != 2:
        raise ValueError('Expected two assignments')
    for name, stmt in zip(('group_cost', 'remaining_counts'), statements):
        if (not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1
                or not isinstance(stmt.targets[0], ast.Name) or stmt.targets[0].id != name):
            raise ValueError('Unexpected target')
        matches = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Assign)
                   and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                   and node.targets[0].id == name]
        original, = matches
        if original.lineno != original.end_lineno:
            raise ValueError('Expected single line')
        parts = source.splitlines()
        parts[original.lineno - 1] = ' ' * original.col_offset + ast.unparse(stmt)
        source = '\n'.join(parts) + '\n'
    compile(source, '<study>', 'exec')
    return source


def main(receipt, previous=None, replay=None):
    data = json.loads(receipt.read_text(encoding='utf8'))
    if (not data['guided'] or not data['cache_feedback'] or data['passed']
            or not data['baseline'].endswith('101-book-store.json')
            or not data['after']['cleanup_ok'] or data['after']['status'] != 'failed'):
        raise ValueError('Expected a failed guided bookstore receipt')
    _, source = decode_repair('', data['attempts'][-1]['raw'],
                              allow_terminated=data['allow_terminated'])
    if replay:
        result = json.loads(replay.read_text(encoding='utf8'))
        if (result['prior'] != str(receipt) or result['reason'] != 'stop'
                or result['total_seconds'] > 180 or result['digest'] != data['model_digest']):
            raise ValueError('Invalid replay')
        return int(not verify(patch(source, result['raw']), str(replay), extended=True))
    client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
    if not any(m.model == MODEL and m.digest == data['model_digest'] for m in client.list().models):
        raise ValueError('Unexpected model')
    prompt = PROMPT
    prior_time = data['total_seconds']
    if previous:
        failed = json.loads(previous.read_text(encoding='utf8'))
        if failed['prompt'] != PROMPT or failed['prior'] != str(receipt) or failed['reason'] != 'stop':
            raise ValueError('Unexpected previous study')
        prior_time = failed['total_seconds']
        prompt += ('\nPrevious attempt: ' + failed['raw'] +
                   '\nFix three errors. Use TWO separate array elements without a semicolon. '
                   'Filter c > 1 in the comprehension. Use reverse=True inside sorted.')
    remaining = 180 - prior_time
    if not 0 < remaining < 180:
        raise ValueError('No remaining budget')
    path = CACHE / ('bookstore-study-' + uuid.uuid4().hex + '.json')
    options = dict(data['options'], seed=104 if previous else 103, num_predict=180)
    start = time.monotonic()
    result = bounded_generate(prompt, options, remaining)
    total = prior_time + time.monotonic() - start
    result.update(prompt=prompt, options=options, prior=str(receipt), total_seconds=total,
                  previous=str(previous) if previous else None,
                  digest=data['model_digest'], script_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    path.write_text(json.dumps(result, indent=2), encoding='utf8')
    print(path, result['reason'], total, flush=True)
    if result['reason'] != 'stop' or total > 180:
        return 1
    return int(not verify(patch(source, result['raw']), str(path)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--previous', type=Path)
    mode.add_argument('--replay', type=Path)
    raise SystemExit(main(**vars(parser.parse_args())))
