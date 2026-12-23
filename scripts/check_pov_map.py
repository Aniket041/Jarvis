"""Two-stage development repair of the retired POV root method."""
import ast
import json
import re
import textwrap
import time

from check_external_engineering import run_script
from check_repair_transfer import bounded_generate, decode_repair


PROMPTS = {
    'edge_map': """def edge_map(root):
Input is a tree of nodes. Each node has exactly two fields: label (unique string)
and children (list of child nodes). Return a dictionary mapping EVERY label to a list
of its neighboring labels. For every parent-child edge include both directions once.
Include singleton and leaf nodes. Traverse all depths. Do not mutate the tree.
Use a local dictionary and a stack of nodes. No imports or methods on nodes.""",
    'rebuild': """def rebuild(graph, target):
graph is an undirected tree represented by a dictionary mapping each string label to
a list of all neighboring labels, including both directions of every edge.
Return a fresh Tree rooted at label target. The existing constructor is Tree(label, children)
where children is a list of Tree instances. Do not mutate graph. If target is absent
raise ValueError("Tree could not be reoriented"). Inside rebuild use a nested recursive
helper taking a label and its previous label. Skip only the previous label when
building children. Start at target with previous None. No imports or class definitions.""",
}


def prompt(name):
    return ('Write one standalone Python function with this exact signature:\n' + PROMPTS[name]
            + '\nOutput only JSON with source as an array of physical Python lines preserving '
            'indentation. One top-level def. No examples, tests, comments or prose.')


def function(name, raw, *, signature=None):
    status, code = decode_repair('', raw, allow_terminated=True)
    if not code:
        raise ValueError(status)
    body = ast.parse(code).body
    expected = ast.parse((signature or PROMPTS[name].splitlines()[0]) + ' pass').body[0]
    if (len(body) != 1 or not isinstance(body[0], ast.FunctionDef) or body[0].name != name
            or body[0].decorator_list or body[0].returns or getattr(body[0], 'type_params', [])
            or ast.dump(body[0].args) != ast.dump(expected.args)):
        raise ValueError('Invalid function scope or signature')
    for node in ast.walk(body[0]):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef)):
            raise ValueError('Expected a local function')
        if isinstance(node, ast.Name) and node.id == 'self':
            raise ValueError('Unexpected self reference')
    return ast.unparse(body[0])


MAP_CHECK = """
from itertools import product
class Node:
    __slots__ = ('label', 'children')
    def __init__(self, label):
        self.label = label
        self.children = []

def cases():
    for size in range(1, 7):
        yield from product(*(range(i) for i in range(1, size)))
    yield tuple(range(63))
    yield (0,) * 63

correct = intact = total = 0
for parents in cases():
    total += 1
    nodes = [Node('v' + str(i)) for i in range(len(parents)+1)]
    expected = {n.label: [] for n in nodes}
    for i, p in enumerate(parents, 1):
        parent, child = nodes[p], nodes[i]
        parent.children.append(child)
        expected[parent.label].append(child.label)
        expected[child.label].append(parent.label)
    def snapshot():
        return [(n.label, id(n.children), tuple(n.children)) for n in nodes]
    before = snapshot()
    try:
        actual = edge_map(nodes[0])
        ok = (isinstance(actual, dict) and actual.keys() == expected.keys()
              and all(isinstance(actual[k], list) and sorted(actual[k]) == sorted(v)
                      for k, v in expected.items()))
        correct += int(ok)
    except Exception:
        pass
    try:
        intact += int(snapshot() == before)
    except Exception:
        pass
print('EDGE_MAP', correct, intact, total)
"""


def map_scores(report):
    rows = re.findall(r'^EDGE_MAP (\d+) (\d+) 156$', report['output'], re.M)
    if (not report['cleanup_ok'] or report['status'] != 'passed' or report['exit_code'] != 0
            or len(rows) != 1 or max(map(int, rows[0])) > 156):
        raise ValueError('Incomplete map validation')
    correct, intact = map(int, rows[0])
    return dict(correct=correct, intact=intact, passed=correct == intact == 156)


def combine(source, parts):
    from check_pov_root import decode_root
    code = ('def reroot(root, target):\n' + textwrap.indent('\n'.join(parts), '    ') +
            '\n    return rebuild(edge_map(root), target)')
    status, candidate = decode_root(source, json.dumps(dict(source=code.splitlines())), True)
    if not candidate:
        raise ValueError(status)
    return candidate


def run_map(data, source, execute, save, generate=bounded_generate, clock=time.monotonic,
            isolate=run_script):
    from check_pov_root import evaluate
    data.update(split_map=True, attempts=[], total_seconds=data['prior_seconds'], root_passed=False)
    if not 0 < data['total_seconds'] < 180:
        raise ValueError('Invalid baseline time')
    parts = []
    for i, name in enumerate(PROMPTS):
        remaining = 180 - data['total_seconds']
        if remaining <= 0:
            break
        options = dict(data['options'], seed=101 + i)
        start = clock()
        reply = generate(prompt(name), options, remaining)
        elapsed = clock() - start
        data['total_seconds'] += elapsed
        reply.update(stage=name, prompt=prompt(name), options=options, wall_seconds=elapsed)
        data['attempts'].append(reply)
        save()
        if reply['reason'] != 'stop' or data['total_seconds'] > 180:
            break
        try:
            parts.append(function(name, reply['raw']))
            if i:
                candidate = combine(source, parts)
        except (ValueError, SyntaxError, RecursionError) as exc:
            reply['rejected'] = str(exc)[:200]
            save()
            break
        if not i:
            reply['report'] = isolate(parts[0] + '\n' + MAP_CHECK)
            save()
            reply['scores'] = map_scores(reply['report'])
        else:
            report, count = execute(candidate)
            reply.update(report=report, count=count)
            save()
            reply['scores'] = evaluate(report, count)
            data['root_passed'] = reply['scores']['root_passed']
        save()
        if not i and not reply['scores']['passed']:
            break
    return data['root_passed']


def replay_map(saved, data, source, execute, save, isolate=run_script):
    """Re-run validation from recorded replies without asking the model again."""
    if not saved.get('split_map') or not 1 <= len(saved['attempts']) <= 2:
        raise ValueError('Expected one or two map trial responses')
    replies = iter(saved['attempts'])
    times = iter(t for a in saved['attempts'] for t in (0, a['wall_seconds']))

    def recorded(request, options, remaining):
        item = next(replies, None)
        if (not item or item['wall_seconds'] < 0 or item['prompt'] != request
                or item['options'] != options or item['stage'] != tuple(PROMPTS)[len(data['attempts'])]):
            raise ValueError('Unexpected stage or changed prompt')
        return {k: item[k] for k in ('reason', 'raw') if k in item}

    run_map(data, source, execute, save, recorded, lambda: next(times), isolate)
    if (data['total_seconds'] != saved['total_seconds'] or data['root_passed'] != saved['root_passed']
            or len(data['attempts']) != len(saved['attempts'])):
        raise ValueError('Map trial decision changed')
    for old, new in zip(saved['attempts'], data['attempts']):
        if any(old.get(key) != new.get(key) for key in ('scores', 'rejected', 'count')):
            raise ValueError('Map trial results changed')
    data['verified'] = True
    save()
