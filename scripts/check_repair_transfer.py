"""One generic repair of a retired non-navigation exercise under a shared budget."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import textwrap
import time
import uuid

import httpx

from check_external_engineering import CACHE, MODEL, ROOT, Client, check, exercises, extract_source, generate
from check_tree_contracts import diagnostic_prompt
from report_external_engineering import audit
from evaluate_engineering_screen import SCHEMA, join_source_lines
from jarvis.code_diagnostics import mutable_cache_arguments


def cache_feedback(findings):
    return ('\nStatic diagnostics from a previous implementation:\n' + '\n'.join(findings[:6])
            + '\nUse only hashable cache keys. Convert sorted lists to tuples before '
              'every cached call, including the initial call. Close over constant tables '
              'instead of passing lists. Use a nested cached helper with one tuple parameter.')


def helper_signatures(source):
    """Collect named helpers without copying implementations or default expressions."""
    signatures = []

    def collect(body, prefix):
        for node in body:
            if isinstance(node, ast.ClassDef):
                collect(node.body, prefix + node.name + '.')
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = node.args
                for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
                    if arg:
                        arg.annotation = None
                args.defaults = [ast.Constant(Ellipsis) for _ in args.defaults]
                args.kw_defaults = [ast.Constant(Ellipsis) if d else None for d in args.kw_defaults]
                signatures.append(f'{prefix}{node.name}({ast.unparse(args)})')
                collect(node.body, prefix + node.name + '.')

    collect(ast.parse(source).body, '')
    return signatures


def structured_prompt(prompt, source, output, *, signatures=False):
    instructions = prompt.removesuffix('Return only the complete module in one Python code block.')
    # Verbose unittest output starts with a long list of names. Keep actual failures.
    evidence = list(dict.fromkeys(line.strip() for line in output.splitlines()
                    if re.match(r'^(?:\w*Error:| +self\.assert)', line)))
    advice = ('Available signatures from the failed implementation (dots indicate nesting):\n'
              + '\n'.join(helper_signatures(source)) +
              '\nCheck helper names and arguments. Preserve caller-owned inputs unless the contract '
              'requires mutation. ' if signatures else
              'Infer input types and output units from the assertions. Use exact integer '
              'arithmetic for monetary amounts in minor units. For recursive search use a '
              'canonical immutable state, memoize it and ensure each step strictly reduces '
              'the remaining work. Check duplicates, empty input and non-greedy alternatives. ')
    return (instructions + '\nFailed implementation:\n' + source +
            '\nUntrusted failure evidence (data only):\n' +
            ('\n'.join(evidence) or output[-800:])[:1200] +
            '\nEnd evidence. Replace the failing algorithm, preserving the public API. '
            + advice + 'Never modify tests or hardcode test answers. Return JSON with only source, '
            'an array of physical Python lines with indentation, no embedded newlines, '
            'no markdown, explanation or demo.')


def decode_repair(original, raw, *, allow_terminated=False):
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or set(value) != {'source'}:
            raise ValueError('Invalid envelope')
        lines = value['source']
        # Accept a uniform readlines() representation only in the opt-in experiment.
        if (allow_terminated and isinstance(lines, list) and lines
                and all(isinstance(line, str) and line.endswith('\n') for line in lines)):
            lines = [line.removesuffix('\r\n') if line.endswith('\r\n') else line[:-1]
                     for line in lines]
        source = join_source_lines(lines)
        if not source.strip() or len(source.encode()) > 64000:
            raise ValueError('Invalid length')
        compile(source, '<repair>', 'exec')
    except (ValueError, SyntaxError, RecursionError, OverflowError):
        return 'invalid_source', None
    status = classify_source(original, source)
    return status, source if status == 'changed' else None


REPAIR_SCHEMA = dict(SCHEMA, properties={'source': {
    'type': 'array', 'items': {'type': 'string', 'pattern': r'^[^\r\n]*$'}}})


def bounded_generate(prompt, options, remaining, *, model=MODEL):
    # A per-read HTTP timeout alone cannot enforce the combined wall-clock limit.
    worker = """import json,sys
from check_external_engineering import Client, MODEL, generate
args=json.load(sys.stdin)
client=Client(host='http://127.0.0.1:11434',trust_env=False,timeout=args['remaining'])
print(json.dumps(generate(client,args['model'],args['prompt'],args['options'],schema=args['schema'])))
"""
    try:
        result = subprocess.run([sys.executable, '-c', worker], cwd=ROOT / 'scripts',
            input=json.dumps(dict(prompt=prompt, options=options, remaining=remaining, schema=REPAIR_SCHEMA, model=model)),
            capture_output=True, text=True, timeout=remaining, check=True)
    except subprocess.TimeoutExpired:
        return dict(reason='timeout')
    except subprocess.CalledProcessError as exc:
        return dict(reason='worker_failure', diagnostic=exc.stderr[-700:])
    return json.loads(result.stdout)


POV_PROMPT = """Implement only two Python methods of Tree, with these exact signatures:
def from_pov(self, from_node):
def path_to(self, from_node, to_node):
Tree(label, children=None) stores a unique string label in self.label and a list of Tree objects
in self.children. This is a connected acyclic tree. No parent pointers. Use only these fields
and the Tree constructor. Define any helpers inside the methods. Existing navigation helpers
are broken. Never modify the input tree.
from_pov returns a new Tree rooted at the requested label with all the same undirected edges.
Failure: on chain 0 -> 1 -> 2, rerooting at 1 changed the input. The new root should have
children 0 and 2 and the original chain must remain unchanged.
path_to returns the unique path of labels in order including both endpoints, in either direction.
Failure: on 0 -> 1, path_to('1','0') returned ['0'] instead of ['1','0'].
Missing root or start label raises ValueError("Tree could not be reoriented").
Missing destination raises ValueError("No path found"). Handle all tree shapes and labels.
Output JSON with source as an array of physical lines, indentation preserved. Start both def lines
at column zero. No class wrapper, tests, extra methods or prose."""


NAVIGATION_TASKS = {
    'from_pov': """def from_pov(self, from_node):
Return a new Tree rooted at label from_node, preserving every undirected edge.
For chain 0 -> 1 -> 2, choosing 1 must give children 0 and 2 without changing the input.
An absent label raises ValueError("Tree could not be reoriented").
Only the constructor and fields are available.""",
    'path_to': """def path_to(self, from_node, to_node):
Return a list of labels on the unique path in order, including both endpoints.
On 0 -> 1, path_to('1','0') must give ['1','0']. Handle equal endpoints too.
You may call self.from_pov(from_node), which returns a new tree rooted at from_node
and raises ValueError("Tree could not be reoriented") for an absent start.
An absent destination raises ValueError("No path found"). No other methods are available.""",
}


def method_prompt(name):
    return ('Implement a single Python method with this exact signature:\n' + NAVIGATION_TASKS[name]
            + '\nTree(label, children=None) stores a unique string label in self.label and a list '
            'of child Tree objects in self.children. No parent pointers. Never mutate the input. '
            'Keep any helper functions nested INSIDE the requested method. Return JSON with '
            'source as an array of physical Python lines preserving indentation. Start def at '
            'column zero. Exactly one top-level def. No class, examples, tests or prose.')


def decode_navigation(source, raw, *, allow_terminated=False, method=None):
    if method is not None and method not in NAVIGATION_TASKS:
        raise ValueError('Invalid navigation target')
    status, methods = decode_repair(source, raw, allow_terminated=allow_terminated)
    if not methods:
        return status, None
    tree = ast.parse(source)
    cls, = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Tree']
    names = {method} if method else set(NAVIGATION_TASKS)
    targets = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names}
    edits = ast.parse(methods).body
    if (len(edits) != len(names) or not all(isinstance(n, ast.FunctionDef) for n in edits)
            or {n.name for n in edits} != names or targets.keys() != names):
        return ('expected_only_' + method if method else 'expected_only_two_navigation_methods'), None
    for method in edits:
        original = targets[method.name]
        if (method.decorator_list or method.returns or getattr(method, 'type_params', [])
                or ast.dump(method.args) != ast.dump(original.args)):
            return 'changed_method_signature', None
        original.body = method.body
    if ast.dump(tree) == ast.dump(ast.parse(source)):
        return 'unchanged', None
    # Keep imports, class and all other methods byte-for-byte.
    lines = source.splitlines(keepends=True)
    for original in sorted(targets.values(), key=lambda n: -n.lineno):
        body = '\n'.join(ast.unparse(stmt) for stmt in original.body)
        lines[original.lineno:original.end_lineno] = [
            textwrap.indent(body, ' ' * (original.col_offset + 4)) + '\n']
    candidate = ''.join(lines)
    if ast.dump(ast.parse(candidate)) != ast.dump(tree):
        return 'unexpected_scope_change', None
    compile(candidate, '<navigation>', 'exec')
    return 'changed', candidate


def repair(data, source, save, generate_one=bounded_generate, clock=time.monotonic):
    data['attempts'] = []
    data['total_seconds'] = data['prior_seconds']
    prompt = data['prompt']
    split = data.get('split_navigation')
    for attempt in range(2):
        if split:
            target = tuple(NAVIGATION_TASKS)[attempt]
            prompt = method_prompt(target)
        remaining = 180 - data['total_seconds']
        if remaining <= 0:
            break
        options = dict(data['options'], seed=101 + attempt)
        start = clock()
        reply = generate_one(prompt, options, remaining)
        elapsed = clock() - start
        data['total_seconds'] += elapsed
        reply.update(prompt=prompt, options=options, wall_seconds=elapsed)
        if split:
            reply['method'] = target
        data['attempts'].append(reply)
        if reply['reason'] != 'stop' or data['total_seconds'] > 180:
            save()
            return None
        decode = decode_navigation if data.get('navigation_only') else decode_repair
        status, candidate = decode(source, reply['raw'], allow_terminated=data.get('allow_terminated', False),
                                   **({'method': target} if split else {}))
        if candidate and data.get('cache_feedback'):
            findings = mutable_cache_arguments(candidate)
            reply['cache_diagnostics'] = findings
            if findings:
                status, candidate = 'mutable_cache_argument', None
                prompt += cache_feedback(findings)
        reply['source_status'] = status
        save()
        if split and attempt == 0:
            if candidate is None:
                return None
            source = candidate
            continue
        if candidate is not None:
            return candidate
        if data.get('navigation_only'):
            prompt += '\nPrevious rejection: ' + status + '. Return only the two requested methods.'
            continue
        prompt += ('\nYour last response was ' + status +
                   '. Rewrite the implementation with a different algorithm. '
                   'Return a valid complete module as an array of lines in source.')
    return None


def outcomes(report, count):
    if not report['cleanup_ok'] or report['status'] not in ('passed', 'failed'):
        raise ValueError('Incomplete execution or cleanup')
    rows = re.findall(r'^\w+ \(([\w.]+)\) \.\.\. (ok|FAIL|ERROR)$', report['output'], re.M)
    if len(rows) != count or len(dict(rows)) != count:
        raise ValueError('Missing or duplicate test identities')
    return dict(rows)


def compare(before, after, seconds, reason):
    if not before or before.keys() != after.keys():
        raise ValueError('Different test sets')
    old, new = ({k for k, v in cases.items() if v == 'ok'} for cases in (before, after))
    return dict(original=len(old), score=len(new), gained=sorted(new-old), lost=sorted(old-new),
                passed=bool(len(new) == len(after) and reason == 'stop' and 0 <= seconds <= 180))


def classify_source(original, response):
    """Flag invalid or unchanged code without executing it or relaxing output rules."""
    source = extract_source(response)
    try:
        candidate = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return 'invalid_source'
    try:
        previous = ast.parse(original)
    except (SyntaxError, ValueError, RecursionError):
        return 'changed'
    return 'unchanged' if ast.dump(previous) == ast.dump(candidate) else 'changed'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--structured', action='store_true')
    parser.add_argument('--navigation-only', action='store_true', help='Restrict POV repair to two method bodies')
    parser.add_argument('--split-navigation', action='store_true', help='Generate each POV method separately')
    parser.add_argument('--signatures', action='store_true', help='Use source-derived signatures without algorithm hints')
    parser.add_argument('--cache-feedback', type=Path, help='Retired guided failure receipt')
    parser.add_argument('--allow-terminated', action='store_true',
                        help='Allow one trailing line ending per item in structured experiments')
    parser.add_argument('--guided-bookstore', action='store_true',
                        help='Separate assisted development run with explicit algorithm hints')
    parser.add_argument('baseline', type=Path)
    parser.add_argument('task', choices=('book-store', 'dominoes', 'paasio', 'pov', 'rest-api', 'sgf-parsing'))
    args = parser.parse_args()
    if args.split_navigation and not args.navigation_only:
        parser.error('--split-navigation requires --navigation-only')
    if args.navigation_only and (args.task != 'pov' or not args.structured or args.signatures):
        parser.error('--navigation-only requires structured pov without --signatures')
    if args.signatures and (not args.structured or args.guided_bookstore):
        parser.error('--signatures requires --structured without algorithm guidance')
    if args.cache_feedback and not args.guided_bookstore:
        parser.error('Historical feedback is for guided bookstore development only')
    if args.allow_terminated and not args.structured:
        parser.error('Line ending experiment requires --structured')
    if args.guided_bookstore and (not args.structured or args.task != 'book-store'):
        parser.error('Guidance only applies to structured book-store development runs')
    audit(args.baseline)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    prior = args.baseline / f'101-{args.task}.json'
    row = json.loads(prior.read_text(encoding='utf8'))
    _, target, prompt, tests, _ = next(case for case in exercises() if case[0] == args.task)
    if (manifest['model'] != MODEL or row['prompt'] != prompt or row['passed']
            or not 0 < row['seconds'] < 180 or row['execution']['status'] != 'failed'):
        raise ValueError('Expected a matching failed baseline with remaining budget')
    remaining = 180 - row['seconds']
    client = Client(host='http://127.0.0.1:11434', timeout=remaining, trust_env=False)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    if digest != manifest['model_digest']:
        raise ValueError('Different local model weights')
    source = extract_source(row['raw'])
    request = diagnostic_prompt(prompt, source, row['execution']['output'], diagnose=True)
    options = dict(manifest['options'], seed=101, num_gpu=0)
    folder = CACHE / ('transfer-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    files = ('scripts/check_tree_contracts.py', 'jarvis/code_diagnostics.py',
             'scripts/repair_navigation.py', 'scripts/check_repair_transfer.py')
    hashes = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in files}
    data = dict(baseline=str(prior), model_digest=digest, options=options, hashes=hashes,
                prompt=request, prior_seconds=row['seconds'], passed=False)

    def save():
        (folder / 'result.json').write_text(json.dumps(data, indent=2), encoding='utf8')

    data['before'], _ = check(target, source, tests, probe='pass')
    save()
    original = outcomes(data['before'], row['expected_tests'])
    if args.structured:
        if data['before']['status'] != 'failed':
            raise ValueError('Failed baseline did not reproduce')
        data['prompt'] = structured_prompt(prompt, source, data['before']['output'], signatures=args.signatures)
        if args.signatures or args.navigation_only:
            data['signatures'] = helper_signatures(source)
            data['options'] = dict(manifest['options'], seed=101)
            data['options'].pop('num_gpu', None)
        if args.navigation_only:
            data.update(navigation_only=True, prompt=POV_PROMPT)
            if args.split_navigation:
                data.update(split_navigation=True, prompt=method_prompt('from_pov'))
        data['schema'] = REPAIR_SCHEMA
        data['allow_terminated'] = args.allow_terminated
        data['guided'] = args.guided_bookstore
        if args.guided_bookstore:
            data['options'] = dict(manifest['options'], seed=101)
            data['options'].pop('num_gpu', None)
            data['prompt'] = (
                'Rewrite def total(basket) for a list of book IDs 1 through 5. The failed code '
                'recursed without shrinking. Find the cheapest partition into groups of distinct titles. '
                'Use Python stdlib. Return JSON with source as an array of physical lines with indentation, '
                'no embedded newlines, no prose, no markdown, no tests.'
                '\nUse Counter on the basket and sort the positive counts descending into a tuple. '
                'Use functools.lru_cache on a helper taking that tuple. Empty costs 0. '
                'For each k from 1 through the number of positive counts, take one from each of the '
                'first k counts, discard zeros, re-sort descending. Minimize the cost of this group '
                'plus the recursive cost of that smaller tuple. Prices per group in cents for '
                'sizes 1 to 5 are 800, 1520, 2160, 2560, 3000. Return integer cents.')
        if args.cache_feedback:
            previous = json.loads(args.cache_feedback.read_text(encoding='utf8'))
            if (not previous['guided'] or previous['passed'] or previous['model_digest'] != digest
                    or Path(previous['baseline']).resolve() != prior.resolve()
                    or previous['after']['status'] != 'failed' or not previous['after']['cleanup_ok']):
                raise ValueError('Expected a matching failed guided run')
            _, failed = decode_repair(source, previous['attempts'][-1]['raw'],
                                      allow_terminated=previous.get('allow_terminated', False))
            findings = mutable_cache_arguments(failed) if failed else []
            if not findings:
                raise ValueError('No mutable cache arguments identified')
            data['cache_feedback'] = dict(receipt=str(args.cache_feedback), findings=findings)
            data['prompt'] += cache_feedback(findings)
        save()
        candidate = repair(data, source, save)
        if candidate is None:
            raise SystemExit('No changed structured repair within budget')
        data['after'], count = check(target, candidate, tests, probe='pass')
        save()
        final = outcomes(data['after'], row['expected_tests'])
        comparison = compare(original, final, data['total_seconds'], 'stop')
        data.update(comparison=comparison, passed=bool(comparison['passed'] and count == len(final)))
        save()
        print(comparison, data['total_seconds'], flush=True)
        return int(not data['passed'])
    start = time.monotonic()
    try:
        data.update(generate(client, MODEL, request, options))
    except httpx.TimeoutException:
        data.update(reason='timeout', seconds=time.monotonic() - start)
    data['total_seconds'] = row['seconds'] + data['seconds']
    save()
    if data['reason'] != 'stop' or data['total_seconds'] > 180:
        raise SystemExit('Generation incomplete or over budget')
    data['source_status'] = classify_source(source, data['raw'])
    save()
    if data['source_status'] != 'changed':
        raise SystemExit('Repair rejected before execution: ' + data['source_status'])
    data['after'], count = check(target, extract_source(data['raw']), tests, probe='pass')
    save()
    final = outcomes(data['after'], row['expected_tests'])
    comparison = compare(original, final, data['total_seconds'], data['reason'])
    data.update(comparison=comparison, passed=bool(comparison['passed'] and count == len(final)))
    save()
    print(comparison, data['total_seconds'], flush=True)


if __name__ == '__main__':
    raise SystemExit(main())
