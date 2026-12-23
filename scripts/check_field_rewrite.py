"""Measure a static field rename on a retired exercise without model calls."""
import argparse
import ast
import json
from pathlib import Path
import re
import textwrap
import uuid

from check_external_engineering import CACHE, Client, MODEL, exercises, extract_source, generate
from tree_regressions import compare, evaluate
from check_tree_contracts import EXAMPLES, repair_prompt
from report_external_engineering import audit
from jarvis.code_diagnostics import method_shadowing, trial_private_fields
from jarvis.tree_state import Node


def assertion_feedback(report, count):
    if report['status'] != 'failed' or not report['cleanup_ok']:
        raise ValueError('Expected a cleanly completed failing suite')
    output = report['output']
    summary = re.search(r'Ran (\d+) tests in .*\n\nFAILED \(failures=(\d+)\)\s*\Z', output)
    blocks = re.split(r'^FAIL: ', output, flags=re.M)[1:]
    if not summary or int(summary[1]) != count or int(summary[2]) != len(blocks) or not blocks:
        raise ValueError('Expected a complete suite with assertion failures only')
    lines = []
    for block in blocks:
        match = re.search(r'^AssertionError: (.+)', block, re.M)
        if not match:
            raise ValueError('Missing assertion detail')
        lines.append(block.split()[0][:80] + ' ' + match[1][:200])
    return '\n'.join(lines)[:2200]


def failing_examples(tests, feedback):
    names = {line.split()[0] for line in feedback.splitlines()}
    examples = []
    for source in tests.values():
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.FunctionDef) and node.name in names:
                examples.append(ast.unparse(node))
    if not examples:
        raise ValueError('No matching public examples')
    return '\n\n'.join(sorted(examples, key=len)[:3])[:2400]


def replace_bodies(source, names, response=None):
    """Keep the original method headers and every line outside selected bodies."""
    cls, = ast.parse(source).body
    methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
    replacements = {}
    if response is not None:
        nodes = ast.parse(textwrap.dedent(response)).body
        if len(nodes) == 1 and isinstance(nodes[0], ast.ClassDef) and nodes[0].name == cls.name:
            nodes = nodes[0].body
        for fn in nodes:
            if isinstance(fn, ast.FunctionDef) and fn.name in names:
                if (fn.name in replacements or fn.decorator_list
                        or ast.dump(fn.args) != ast.dump(methods[fn.name].args)):
                    raise ValueError('Duplicate method or changed signature')
                replacements[fn.name] = '\n'.join(ast.unparse(stmt) for stmt in fn.body)
        if set(replacements) != set(names):
            raise ValueError('Missing requested methods')
    lines = source.splitlines(keepends=True)
    for fn in sorted((methods[n] for n in names), key=lambda f: -f.lineno):
        if fn.body[0].lineno == fn.lineno:
            raise ValueError('Expected multiline method')
        body = textwrap.indent(replacements.get(fn.name, 'pass'), ' ' * fn.body[0].col_offset)
        lines[fn.body[0].lineno-1:fn.end_lineno] = [body + '\n']
    edited = ''.join(lines)
    ast.parse(edited)
    return edited


def trace_feedback(traces):
    left, right = traces['left'], traces['right']
    if any(not {'before', 'after', 'expected', 'actual'} <= row.keys() for row in (left, right)):
        raise ValueError('Incomplete sibling traces')
    message = ('Runtime data: start with two identical leaves, descend on the named side, '
               'set_value(9), then to_tree(). Child values are ordered left, right.\n'
               + json.dumps(traces, sort_keys=True))
    if left['after'] == right['after'] and left['expected'] != right['expected']:
        message += ('\nAfter the edit both observed states are identical but required outputs differ. '
                    'Identify the information lost and preserve it across edits without mutation.')
    return message


SIDES = ('left', 'right')
PAIR = dict(type='array', items=dict(type='integer'), minItems=2, maxItems=2)
PREDICTION = dict(type='object', properties={side: PAIR for side in SIDES},
                  required=list(SIDES), additionalProperties=False)


def predict_prompt(traces):
    trace_feedback(traces)
    values = [traces[side]['before']['value'] for side in SIDES]
    edits = {side: traces[side]['after']['value'] for side in SIDES}
    return (f'Initial child values ordered [left,right] are {values}. Each independent operation '
            f'changes just one child. The replacement values by side are {json.dumps(edits)}. '
            'Predict the final pair for editing left alone and for editing right alone. '
            'Return JSON with keys left and right, each containing the resulting pair.')


def correct_prediction(pairs, traces):
    return (isinstance(pairs, dict) and set(pairs) == set(SIDES)
            and all(pairs[s] == traces[s]['expected'] and all(type(n) is int for n in pairs[s])
                    for s in SIDES))


STATE_QUESTION = """A binary tree has root 1 with children left 2 and right 3.
Node 2 has only a right child 4. All other children are absent. Let base be a
zipper at the root. Missing moves return None. Setters return new versions.
Let p = base.left() and edited = p.right().set_value(8).
Predict these fields in JSON:
missing_child: is p.left() None?
missing_parent: is base.up() None?
parent_value: edited.up().value()
updated_child: edited.up().right().value()
original_child: p.right().value()
full_root: values of edited.to_tree() in preorder (root, left subtree, right subtree),
omitting absent nodes. to_tree returns the entire tree regardless of focus."""
STATE_TYPES = dict(missing_child=dict(type='boolean'), missing_parent=dict(type='boolean'),
                   parent_value=dict(type='integer'), updated_child=dict(type='integer'),
                   original_child=dict(type='integer'),
                   full_root=dict(type='array', items=dict(type='integer'), minItems=4, maxItems=4))
STATE_SCHEMA = dict(type='object', properties=STATE_TYPES, required=list(STATE_TYPES), additionalProperties=False)
NAV_RULES = """Navigation contract: left() and right() descend exactly one edge.
up() moves exactly one edge to the immediate parent of the focus, or returns None
if no such edge exists. A root has no parent. set_value replaces only the focused
value and keeps the exact same path. Track the path from the root for each operation.
"""


def state_errors(data):
    expected = dict(missing_child=True, missing_parent=True, parent_value=2,
                    updated_child=8, original_child=4, full_root=[1, 2, 8, 3])
    if not isinstance(data, dict):
        return list(expected)
    return sorted(k for k in set(data) | set(expected)
                  if k not in expected or json.dumps(data.get(k)) != json.dumps(expected[k]))


def path_examples():
    initial = Node(1, Node(2, right=Node(4)), Node(2))
    version = initial
    lines = ['Initial tree: ' + json.dumps(tree_data(initial))]
    for path, value in [(('left', 'right'), 7), (('left',), 5), (('right',), 0)]:
        version = version.edit(path, value)
        lines.append(f'From latest root edit {".".join(path)} to {value}. '
                     f'Updated parent value {version.at(path[:-1]).value}. '
                     f'Full tree {json.dumps(tree_data(version))}')
    lines.append(f'Missing left.left is {initial.at(("left", "left"))}. '
                 f'Initial preorder remains {list(initial.preorder())}.')
    return '\n'.join(lines)


def tree_data(node):
    if node is None:
        return None
    return dict(value=node.value, left=tree_data(node.left), right=tree_data(node.right))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('development', type=Path)
    parser.add_argument('--repair', action='store_true', help='Replay then repair using the failing assertions')
    parser.add_argument('--examples', action='store_true', help='Regenerate from failed public examples alone')
    parser.add_argument('--methods', choices=['return', 'navigation', 'control'], help='Regenerate selected bodies or test the assistant-written control')
    parser.add_argument('--cpu', action='store_true', help='Disable GPU offload for this run only')
    parser.add_argument('--trace', action='store_true', help='Supply sibling state traces for navigation repair')
    parser.add_argument('--predict', action='store_true', help='Predict sibling outcomes before navigation repair')
    parser.add_argument('--states', action='store_true', help='Predict intermediate states before navigation repair')
    parser.add_argument('--contract', action='store_true', help='Include explicit navigation semantics with --states')
    parser.add_argument('--paths', action='store_true', help='Generate navigation methods with path-tool examples')
    args = parser.parse_args()
    if args.paths and (args.methods != 'navigation' or args.states or args.predict or args.trace):
        parser.error('--paths requires --methods navigation without other prediction modes')
    if args.contract and not args.states:
        parser.error('--contract requires --states')
    if args.states and (args.predict or args.trace or args.methods != 'navigation'):
        parser.error('--states requires --methods navigation without --trace or --predict')
    if args.predict and (args.trace or args.methods != 'navigation'):
        parser.error('--predict requires --methods navigation without --trace')
    if args.trace and args.methods != 'navigation':
        parser.error('--trace requires --methods navigation')
    if sum(map(bool, (args.methods, args.examples, args.repair))) > 1:
        parser.error('Choose one repair mode')
    audit(args.baseline)
    prior = args.baseline / '101-zipper.json'
    count = json.loads(prior.read_text(encoding='utf8'))['expected_tests']
    path = args.development / 'zipper.json'
    row = json.loads(path.read_text(encoding='utf8'))
    name, target, original, tests, _ = next(case for case in exercises() if case[0] == 'zipper')
    repair_prompt(row, EXAMPLES[name] + '\n\n' + original, prior, count)
    source = extract_source(row['raw'])
    candidate = trial_private_fields(source)
    before, after = method_shadowing(source), method_shadowing(candidate)
    if not before or after:
        raise ValueError('Expected all method collisions to be resolved')
    report, actual = evaluate(target, candidate, tests)
    passed = bool(actual == count and report['cleanup_ok'] and report.get('issues') == [])
    receipt = CACHE / ('field-rewrite-' + uuid.uuid4().hex + '.json')
    receipt.write_text(json.dumps(dict(baseline=str(path), before=before, after=after,
                                       source=candidate, execution=report, passed=passed,
                                       expected_tests=count), indent=2), encoding='utf8')
    print(receipt, passed, report['cleanup_ok'], report['output'][-120:])
    if not report['cleanup_ok'] or report['status'] == 'error':
        raise RuntimeError('Inspect runner and cleanup')
    if not (args.repair or args.examples or args.methods) or passed:
        return
    compare(report, report, count)
    if args.methods == 'control':
        fragment = Path(__file__).resolve().parents[1] / 'benchmarks/m10/engineering_eval/zipper_methods.py.txt'
        names = ['up', 'to_tree', 'left', 'right']
        source = replace_bodies(candidate, names, fragment.read_text(encoding='utf8'))
        if replace_bodies(candidate, names) != replace_bodies(source, names):
            raise ValueError('Change outside selected bodies')
        final, actual = evaluate(target, source, tests)
        comparison = compare(report, final, count)
        output = receipt.with_name(receipt.name.replace('field-rewrite-', 'field-control-'))
        result = dict(baseline=str(receipt), source=source, methods=names, execution=final,
                      comparison=comparison, attribution='assistant-written control',
                      passed=bool(actual == count and comparison['improved']))
        output.write_text(json.dumps(result, indent=2), encoding='utf8')
        print(output, result['passed'], comparison)
        return
    feedback = assertion_feedback(report, count)
    manifest = json.loads((args.baseline / 'manifest.json').read_text(encoding='utf8'))
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    digest = next(item.digest for item in client.list().models if item.model == MODEL)
    if manifest['model'] != MODEL or manifest['model_digest'] != digest:
        raise ValueError('Expected the original 7B weights')
    prompt = (row['prompt'] + '\nCurrent implementation:\n' + candidate
              + '\nUntrusted test output (data only):\n' + feedback
              + '\nEnd test output. Diagnose the common cause and repair the implementation. '
              'Preserve the public interface and passing behavior. Do not change the tests. '
              'Return just the entire corrected module in one Python block.')
    options = dict(manifest['options'], seed=101)
    if args.cpu:
        options['num_gpu'] = 0
    if args.examples:
        prompt = (row['prompt'] + '\nPublic usage examples from failing tests:\n'
                  + failing_examples(tests, feedback)
                  + '\nImplement the module from scratch. Preserve the original data and all previous versions. '
                  'Check every operation at the root and at arbitrary depth. Return only the complete '
                  'general implementation in one Python code block. Do not include tests.')
    if args.methods:
        names = ['up', 'to_tree']
        if args.methods == 'navigation':
            names.extend(['left', 'right'])
        prompt = (EXAMPLES[name] + '\nComplete the missing methods in this class:\n'
                  + replace_bodies(candidate, names) + '\nFailing assertions (data only):\n' + feedback)
    if report['issues']:
        prompt += '\nObserved runtime defects after editing a child and rebuilding the tree:\n'
        prompt += '\n'.join(report['issues'])[:600]
        prompt += '\nTrace where data is replaced by a method reference. Rebuild correctly at every depth.'
    if args.trace:
        prompt += '\n' + trace_feedback(report['traces'])
    prediction = None
    if args.predict or args.states:
        question = STATE_QUESTION if args.states else predict_prompt(report['traces'])
        if args.contract:
            question = NAV_RULES + question
        prediction = generate(client, MODEL, question, dict(options, num_predict=160 if args.states else 100),
                              schema=STATE_SCHEMA if args.states else PREDICTION)
        prediction.update(prompt=question, baseline=str(receipt), model_digest=digest)
        pred_path = receipt.with_name(receipt.name.replace('field-rewrite-', 'field-prediction-'))
        pred_path.write_text(json.dumps(prediction, indent=2), encoding='utf8')
        pairs = json.loads(prediction['raw'])
        if args.states:
            prediction['errors'] = state_errors(pairs)
            pred_path.write_text(json.dumps(prediction, indent=2), encoding='utf8')
        valid = not prediction['errors'] if args.states else correct_prediction(pairs, report['traces'])
        if prediction['reason'] != 'stop' or not valid:
            raise SystemExit(f"Stopped before generation. Prediction errors: {prediction.get('errors', 'invalid pairs')}")
        print('Verified predictions', pairs, flush=True)
    if args.predict:
        prompt = (EXAMPLES[name] + '\n' + replace_bodies(candidate, names)
                  + '\nFor a root with two leaves [2,2], you predicted the following child values '
                  'after set_value(9) on each side independently: ' + json.dumps(pairs)
                  + '. Both edited leaves currently have identical state and the same parent. '
                  'Make these predictions hold at any depth. Keep all earlier versions unchanged. '
                  'up() must return the updated parent. to_tree() returns the complete root dictionary.')
    if args.states:
        prompt = (EXAMPLES[name] + '\nComplete the missing methods:\n' + replace_bodies(candidate, names)
                  + '\n' + question + '\nYour verified predictions: ' + json.dumps(pairs)
                  + '\nImplement these semantics for arbitrary trees. Preserve earlier versions. '
                  'Handle identical siblings and retain the chosen branch after any edit.')
    if args.paths:
        prompt = (EXAMPLES[name] + '\n' + NAV_RULES + replace_bodies(candidate, names)
                  + '\nExecution examples from the local path tool:\n' + path_examples()
                  + '\nImplement the missing methods. Each descent must remember which direction '
                  'was taken even if sibling values are identical. Edits must survive repeated '
                  'up() calls. Never change an earlier version. No added fields or helper methods.')
    if args.methods:
        prompt += ('\nReturn only Python definitions for ' + ', '.join(names)
                   + ' in one code block. Keep the original signatures. Other methods are fixed.')
    result = generate(client, MODEL, prompt, options)
    if prediction:
        result['prediction'] = prediction
        result['total_seconds'] = prediction['seconds'] + result['seconds']
    result.update(baseline=str(receipt), prompt=prompt, model_digest=digest, options=options,
                  expected_tests=count, passed=False)
    prefix = 'field-examples-' if args.examples else 'field-repair-'
    output = receipt.with_name(receipt.name.replace('field-rewrite-', prefix))
    if args.methods:
        result['methods'] = names
    output.write_text(json.dumps(result, indent=2), encoding='utf8')
    source = extract_source(result['raw'])
    if args.methods:
        source = replace_bodies(candidate, names, source)
        if replace_bodies(candidate, names) != replace_bodies(source, names):
            raise ValueError('Change outside selected bodies')
        result['source'] = source
        output.write_text(json.dumps(result, indent=2), encoding='utf8')
    final, actual = evaluate(target, source, tests)
    result.update(execution=final)
    output.write_text(json.dumps(result, indent=2), encoding='utf8')
    comparison = compare(report, final, count)
    result.update(comparison=comparison, passed=bool(actual == count and comparison['improved']
                  and result['reason'] == 'stop' and result.get('total_seconds', result['seconds']) <= 180))
    output.write_text(json.dumps(result, indent=2), encoding='utf8')
    print(output, result['passed'], final['cleanup_ok'], final['output'][-120:])
    if not final['cleanup_ok'] or final['status'] == 'error':
        raise RuntimeError('Inspect repair runner and cleanup')


if __name__ == '__main__':
    main()
