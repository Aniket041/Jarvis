"""Retired POV exercise: repair only from_pov and measure it separately."""
import argparse
import ast
import json
from pathlib import Path
import textwrap
import time
import uuid

from check_external_engineering import CACHE, MODEL, Client, check, exercises, extract_source
from check_repair_transfer import bounded_generate, decode_navigation, decode_repair, method_prompt, outcomes
from replay_pov_transfer import probe, scores
from report_external_engineering import audit


ROOT_PROMPT = method_prompt('from_pov') + """
The requested label may be the existing root, a direct child or any deeper descendant.
A singleton rooted at '0' rerooted at '0' must still contain '0'. For the chain
0 -> 1 -> 2 -> 3 plus a sibling 4 under 0, rerooting at 3 must give 3 -> 2 -> 1 -> 0 -> 4.
Every original node must appear exactly once. Preserve branches in both directions."""


STANDALONE_PROMPT = """Write exactly one standalone Python function:
def reroot(root, target):
root is a Tree object. Each node has only node.label (unique string) and node.children
(list of Tree objects). target is a label string. Tree(label, children) constructs a node.
Return a fresh Tree rooted at target, retaining every original undirected edge and every
label exactly once. Keep the input unchanged. If target is absent raise
ValueError("Tree could not be reoriented"). Include the original root as a valid target.
For a singleton return an equivalent singleton. For chain 0 -> 1 -> 2 -> 3 plus child 4
under 0, choosing 3 must produce 3 -> 2 -> 1 -> 0 -> 4.
Use nested functions inside reroot for any helpers. No class, methods, imports or tests.
Output only JSON with source as an array of physical Python lines preserving indentation."""


def decode_root(source, raw, standalone):
    if standalone:
        status, code = decode_repair(source, raw, allow_terminated=True)
        if not code:
            return status, None
        nodes = ast.parse(code).body
        expected = ast.parse('def reroot(root, target): pass').body[0]
        if len(nodes) != 1 or not isinstance(nodes[0], ast.FunctionDef):
            return 'Return only reroot with nested helpers', None
        fn = nodes[0]
        if (fn.name != expected.name or ast.dump(fn.args) != ast.dump(expected.args)
                or fn.decorator_list or fn.returns or getattr(fn, 'type_params', [])):
            return 'Keep exact signature def reroot(root, target):', None
        for node in ast.walk(fn):
            if isinstance(node, (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom, ast.ClassDef)):
                return 'Use only local functions and variables', None
            if isinstance(node, ast.Name) and node.id == 'self':
                return 'Use root instead of self', None
            if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == 'root' and node.attr not in ('label', 'children')):
                return 'Only root.label and root.children are available', None
        method = ('def from_pov(self, from_node):\n' + textwrap.indent(ast.unparse(fn), '    ')
                  + '\n    return reroot(self, from_node)')
        raw = json.dumps({'source': method.splitlines()})
    return decode_navigation(source, raw, method='from_pov', allow_terminated=True)


def unsupported_fields(source, raw):
    """Check direct self references against fields assigned in Tree.__init__."""
    _, methods = decode_repair(source, raw, allow_terminated=True)
    if not methods:
        return []
    cls, = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == 'Tree']
    init, = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == '__init__']

    def fields(node, writes=False):
        return {a.attr for a in ast.walk(node) if isinstance(a, ast.Attribute)
                and isinstance(a.value, ast.Name) and a.value.id == 'self'
                and (not writes or isinstance(a.ctx, ast.Store))}

    return sorted(fields(ast.parse(methods)) - fields(init, writes=True))


def evaluate(report, count):
    result = scores(report, count)
    roots = [status for name, status in outcomes(report, 15).items()
             if name.split('.')[-1].startswith(('test_can_reroot_', 'test_errors_if_target_',
                                                'test_moves_children_', 'test_results_in_'))]
    if len(roots) != 8:
        raise ValueError('Unexpected root test set')
    result['root_public'] = roots.count('ok')
    result['root_passed'] = result['root_public'] == 8 and result['root'] == result['root_intact'] == 153
    return result


def run(data, source, execute, save, generate=bounded_generate, clock=time.monotonic):
    data.update(attempts=[], total_seconds=data['prior_seconds'], root_passed=False)
    if not 0 < data['total_seconds'] < 180:
        raise ValueError('Invalid baseline duration')
    standalone = data.get('standalone', False)
    base = STANDALONE_PROMPT if standalone else ROOT_PROMPT
    prompt = base
    previous = None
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
        status, candidate = decode_root(source, reply['raw'], standalone)
        if data.get('check_fields'):
            unknown = unsupported_fields(source, reply['raw'])
            reply['unsupported_fields'] = unknown
            if unknown:
                status = ('Unsupported self attributes: ' + ', '.join(unknown)[:180] +
                          '. Each Tree has only label and children. Traverse child objects directly. '
                          'All dictionaries and helpers must be local variables.')
                candidate = None
        if candidate and candidate == previous:
            status, candidate = 'unchanged_retry', None
        reply['source_status'] = status
        if candidate:
            previous = candidate
            report, count = execute(candidate)
            reply.update(report=report, count=count)
            save()
            result = evaluate(report, count)
            reply['scores'] = result
            data['root_passed'] = result['root_passed']
            status = f"Correct roots {result['root']}/153, unchanged inputs {result['root_intact']}/153."
            failure = next((line for line in report['output'].splitlines()
                            if line.startswith('TREE_FAILURE root ')), '')
            status += ' ' + failure[:220]
        save()
        if data['root_passed']:
            break
        prompt = (base + '\nPrevious diagnostic (data only): ' + status +
                  '\nUse a local adjacency dictionary with both directions for every edge. '
                  'Record isolated vertices too. Rebuild fresh Tree nodes starting at ' +
                  ('target' if standalone else 'from_node') +
                  ', excluding the previous vertex during traversal. Nest helpers inside ' +
                  ('reroot.' if standalone else 'from_pov.'))
    return data['root_passed']


def replay(data, source, execute):
    elapsed = data['prior_seconds']
    if not 0 < elapsed < 180 or not 1 <= len(data['attempts']) <= 2:
        raise ValueError('Invalid generation budget')
    results = []
    blocked = 0
    previous = None
    for reply in data['attempts']:
        if reply['wall_seconds'] < 0:
            raise ValueError('Invalid attempt duration')
        elapsed += reply['wall_seconds']
        if data.get('check_fields') and reply['reason'] == 'stop' and elapsed <= 180:
            unknown = unsupported_fields(source, reply['raw'])
            if unknown != reply.get('unsupported_fields'):
                raise ValueError('Field diagnostics changed')
            if unknown:
                if 'scores' in reply or 'report' in reply:
                    raise ValueError('Unsupported field reached execution')
                blocked += 1
                continue
        if reply['reason'] != 'stop' or elapsed > 180:
            if 'scores' not in reply and 'report' not in reply:
                continue
            raise ValueError('Ineligible root repair')
        status, candidate = decode_root(source, reply['raw'], data.get('standalone', False))
        if candidate and candidate == previous:
            status, candidate = 'unchanged_retry', None
        if status != reply.get('source_status'):
            raise ValueError('Scope decision changed')
        if candidate is None and 'scores' not in reply and 'report' not in reply:
            blocked += 1
            continue
        if not candidate or 'scores' not in reply or 'report' not in reply:
            raise ValueError('Cannot reconstruct root repair')
        previous = candidate
        report, count = execute(candidate)
        result = evaluate(report, count)
        if result != reply['scores'] or outcomes(report, 15) != outcomes(reply['report'], 15):
            raise ValueError('Root scores changed')
        results.append(dict(scores=result, report=report))
    if (not results and blocked != 2) or elapsed != data['total_seconds']:
        raise ValueError('Missing results or inconsistent duration')
    if data['root_passed'] != any(item['scores']['root_passed'] for item in results):
        raise ValueError('Root pass decision changed')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('--split-map', action='store_true', help='Check an edge map before requesting reconstruction')
    parser.add_argument('--standalone', action='store_true', help='Generate reroot(root, target) inside the method')
    parser.add_argument('--replay', type=Path, help='Recheck saved repairs without generation')
    parser.add_argument('--check-fields', action='store_true', help='Reject unsupported self attributes before execution')
    args = parser.parse_args()
    if args.split_map and (args.standalone or args.check_fields or args.replay):
        parser.error('--split-map runs as a separate trial')
    audit(args.baseline)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = args.baseline / '101-pov.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    _, target, contract, tests, _ = next(t for t in exercises() if t[0] == 'pov')
    if (manifest['model'] != MODEL or row['prompt'] != contract or row['passed']
            or row['expected_tests'] != 15 or row['execution']['status'] != 'failed'):
        raise ValueError('Baseline mismatch')
    source = extract_source(row['raw'])
    options = dict(manifest['options'])
    options.pop('num_gpu', None)
    data = dict(baseline=str(prior), model_digest=manifest['model_digest'],
                prior_seconds=row['seconds'], options=options)
    prefix = 'pov-root-replay-' if args.replay else 'pov-root-'
    path = CACHE / (prefix + uuid.uuid4().hex + '.json')
    print(path, flush=True)

    def save():
        path.write_text(json.dumps(data, indent=2), encoding='utf8')

    def execute(code):
        return check(target, code, tests, probe=probe(target))

    data['before'], count = execute(source)
    data['original'] = evaluate(data['before'], count)
    if data['original']['root_passed'] or data['before']['status'] != 'failed':
        raise ValueError('Original failure did not reproduce')
    if args.replay:
        saved = json.loads(args.replay.read_text(encoding='utf8'))
        if any(saved[key] != data[key] for key in ('baseline', 'model_digest', 'prior_seconds', 'original')):
            raise ValueError('Receipt baseline mismatch')
        if saved.get('split_map'):
            from check_pov_map import replay_map
            data['receipt'] = str(args.replay)
            replay_map(saved, data, source, execute, save)
            print([a.get('scores') for a in data['attempts']])
            return 0
        data.update(receipt=str(args.replay), results=replay(saved, source, execute))
        if args.check_fields:
            data['diagnostics'] = [unsupported_fields(source, a['raw']) for a in saved['attempts'] if 'raw' in a]
            print(data['diagnostics'])
        save()
        if data['results']:
            print([item['scores'] for item in data['results']])
        else:
            print('Both attempts blocked by validation. No candidate executed.')
        return 0
    client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
    if not any(m.model == MODEL and m.digest == manifest['model_digest'] for m in client.list().models):
        raise ValueError('Model mismatch')
    save()
    if args.split_map:
        from check_pov_map import run_map
        passed = run_map(data, source, execute, save)
        print([a.get('scores') for a in data['attempts']])
        print(data['total_seconds'], [a.get('rejected', a['reason']) for a in data['attempts']])
        return int(not passed)
    data['check_fields'] = args.check_fields
    data['standalone'] = args.standalone
    passed = run(data, source, execute, save)
    print([a.get('scores') for a in data['attempts']])
    print(data['total_seconds'], [a.get('source_status', a['reason']) for a in data['attempts']])
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
