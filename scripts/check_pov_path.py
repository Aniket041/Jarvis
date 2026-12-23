"""Retired POV path trial on a verified, unmodified root repair."""
import argparse
import json
from pathlib import Path
import textwrap
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, check, exercises, extract_source
from check_pov_map import function, replay_map
from check_pov_root import evaluate
from check_repair_transfer import bounded_generate, decode_navigation
from replay_pov_transfer import probe
from report_external_engineering import audit


SIGNATURE = 'def find_labels(root, target):'
PROMPT = f"""Write one standalone Python function with this exact signature:
{SIGNATURE}
The tree is already rooted at the requested start. Each node has exactly two fields:
label (unique string) and children (a list of child nodes). target is a string.
Return the list of labels on the unique path from root to target, in order, including
both endpoints. For a match at root return a one-element list. Search every branch.
If target is absent raise ValueError("No path found"). Never mutate the tree.
Return only JSON with source as an array of physical Python lines preserving indentation.
One top-level function. No imports, classes, tests or prose."""


def compose(source, raw):
    helper = function('find_labels', raw, signature=SIGNATURE)
    method = ('def path_to(self, from_node, to_node):\n' + textwrap.indent(helper, '    ')
              + '\n    return find_labels(self.from_pov(from_node), to_node)')
    status, candidate = decode_navigation(source, json.dumps(dict(source=method.splitlines())),
                                          method='path_to')
    if not candidate:
        raise ValueError(status)
    return candidate


def accepted(score):
    return (score['root_passed'] and score['public'] == 15
            and score['path'] == score['path_intact'] == 719)


def run(data, source, execute, save, generate=bounded_generate, clock=time.monotonic):
    data.update(passed=False, attempts=[], total_seconds=data['prior_seconds'])
    if not data['root_verified'] or not 0 < data['total_seconds'] < 180:
        raise ValueError('Verified root with remaining budget required')
    prompt = PROMPT
    previous = None
    for i in range(2):
        remaining = 180 - data['total_seconds']
        if remaining <= 0:
            break
        options = dict(data['options'], seed=103+i)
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
            candidate = compose(source, reply['raw'])
            if candidate == previous:
                raise ValueError('Unchanged path retry')
        except (ValueError, SyntaxError, RecursionError) as exc:
            feedback = reply['rejected'] = str(exc)[:180]
        else:
            previous = candidate
            report, count = execute(candidate)
            reply.update(report=report, count=count)
            save()
            score = reply['scores'] = evaluate(report, count)
            data['passed'] = accepted(score)
            feedback = next((line[:200] for line in report['output'].splitlines()
                             if line.startswith(('TREE_FAILURE path', 'AssertionError:'))), str(score))
        save()
        if data['passed']:
            break
        prompt = (PROMPT + '\nPrevious diagnostic (data only): ' + feedback +
                  '\nUse a stack of (node, path) pairs with a fresh path for each child. '
                  'Raise the missing-target error only once the stack is empty.')
    return data['passed']


def replay(saved, data, source, execute, save):
    if (not 1 <= len(saved['attempts']) <= 2 or
            any(saved[key] != data[key] for key in ('root', 'root_verified', 'model_digest', 'options', 'prior_seconds'))):
        raise ValueError('Inconsistent path trial')
    replies = iter(saved['attempts'])
    times = iter(t for a in saved['attempts'] for t in (0, a['wall_seconds']))

    def recorded(request, options, remaining):
        item = next(replies, None)
        if (not item or item['wall_seconds'] < 0 or item['prompt'] != request
                or item['options'] != options):
            raise ValueError('Unexpected path request')
        return {key: item[key] for key in ('raw', 'reason') if key in item}

    run(data, source, execute, save, recorded, lambda: next(times))
    if (data['passed'] != saved['passed'] or data['total_seconds'] != saved['total_seconds']
            or len(data['attempts']) != len(saved['attempts'])):
        raise ValueError('Path decision changed')
    for old, new in zip(saved['attempts'], data['attempts']):
        if any(old.get(key) != new.get(key) for key in ('scores', 'count', 'rejected')):
            raise ValueError('Path outcomes changed')
    data['verified'] = True
    save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--replay', type=Path, help='Recheck saved outputs without generation')
    args = parser.parse_args()
    root = json.loads(args.root.read_text(encoding='utf8'))
    prior = Path(root['baseline'])
    audit(prior.parent)
    row = json.loads(prior.read_text(encoding='utf8'))
    manifest = json.loads((prior.parent / 'manifest.json').read_text(encoding='utf8'))
    _, target, contract, tests, _ = next(t for t in exercises() if t[0] == 'pov')
    options = dict(manifest['options'])
    options.pop('num_gpu', None)
    if (prior.name != '101-pov.json' or row['prompt'] != contract or manifest['model'] != MODEL
            or root['prior_seconds'] != row['seconds'] or root['model_digest'] != manifest['model_digest']
            or not root['root_passed'] or root['options'] != options):
        raise ValueError('Root receipt mismatch')
    data = dict(root=str(args.root), model_digest=root['model_digest'], options=options,
                prior_seconds=root['total_seconds'], root_verified=False)
    prefix = 'pov-path-replay-' if args.replay else 'pov-path-'
    path = CACHE / (prefix + uuid.uuid4().hex + '.json')
    print(path, flush=True)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    def execute(code):
        return check(target, code, tests, probe=probe(target))

    verified = dict(prior_seconds=row['seconds'], options=options)
    roots = []
    def verify(code):
        roots.append(code)
        return execute(code)

    replay_map(root, verified, extract_source(row['raw']), verify, lambda: None)
    if not verified['verified'] or not verified['root_passed'] or len(roots) != 1:
        raise ValueError('Root validation failed')
    data['root_verified'] = True
    save()
    if args.replay:
        data['receipt'] = str(args.replay)
        replay(json.loads(args.replay.read_text(encoding='utf8')), data, roots[0], execute, save)
        print(data['total_seconds'], [a.get('scores') for a in data['attempts']])
        return int(not data['passed'])
    client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
    if not any(m.model == MODEL and m.digest == root['model_digest'] for m in client.list().models):
        raise ValueError('Model mismatch')
    passed = run(data, roots[0], execute, save)
    print(data['total_seconds'], [a.get('scores', a.get('rejected', a['reason'])) for a in data['attempts']])
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
