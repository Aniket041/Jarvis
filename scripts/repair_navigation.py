"""Diagnose a saved zipper exercise and request one bounded local repair."""
import argparse
import ast
import json
from pathlib import Path
import uuid

from check_external_engineering import CACHE, MODEL, Client, extract_source, generate
from check_field_rewrite import replace_bodies
from check_tree_contracts import EXAMPLES


METHODS = ('left', 'right', 'up', 'to_tree')


def navigation_issues(source):
    """Check direct accesses under this fixture's parent and direction contract."""
    cls, = ast.parse(source).body
    if not isinstance(cls, ast.ClassDef) or cls.name != 'Zipper':
        raise ValueError('Expected the single Zipper class')
    functions = {f.name: f for f in cls.body if isinstance(f, ast.FunctionDef)}
    findings = []
    for name in METHODS:
        fn = functions[name]
        pending = list(fn.body)
        messages = set()
        aliases = {'self'}
        parent_trees = set()
        for stmt in ast.walk(fn):
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                if ast.unparse(stmt.value) == 'self':
                    aliases.add(stmt.targets[0].id)
                if ast.unparse(stmt.value) == 'self.parent.tree':
                    parent_trees.add(stmt.targets[0].id)
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(node, ast.Subscript) and ast.unparse(node.value) == 'self.parent':
                messages.add('self.parent is a Zipper object, not a dictionary. Indexing it raises TypeError.')
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                if ast.unparse(node.value) in parent_trees | {f'{a}.parent.tree' for a in aliases}:
                    messages.add('Mutation of the parent tree breaks earlier versions.')
            if (name == 'to_tree' and isinstance(node, ast.Call)
                    and ast.unparse(node.func) in {f'{a}.to_tree' for a in aliases}):
                messages.add('Possible recursion on an unchanged focus inside to_tree.')
            if isinstance(node, ast.Call) and name in ('left', 'right') and ast.unparse(node.func) == 'Zipper':
                args = dict(zip(('tree', 'parent', 'left', 'right'), node.args))
                args.update({kw.arg: kw.value for kw in node.keywords})
                other = 'right' if name == 'left' else 'left'
                if ('parent' in args and ast.unparse(args['parent']) == 'self'
                        and other in args and ast.unparse(args[other]) == 'self._' + other):
                    messages.add(f'Carrying self._{other} on descent can leave two active directions. '
                                 'Clear the opposite flag on each move.')
            if (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)
                    and isinstance(node.comparators[0], ast.Constant)
                    and node.comparators[0].value in ('left', 'right')):
                side = node.comparators[0].value
                wrong = 'self._right' if side == 'left' else 'self._left'
                if ast.unparse(node.left) == wrong:
                    messages.add(f'Wrong flag for {side}. Check self._{side}.')
            pending.extend(ast.iter_child_nodes(node))
        findings.extend(f'{name}: {message}' for message in sorted(messages))
    return findings


def repair_scope(source, issues):
    """Hide defective bodies on the second pass once direction handling is clean."""
    if issues and all(item.startswith(('up:', 'to_tree:')) for item in issues):
        names = ('up', 'to_tree')
        guidance = ''
        if any('recursion' in item or 'Mutation' in item for item in issues):
            guidance = ('\nDiagnostics:\n' + '\n'.join(issues) +
                        '\nDo not assign to any dictionary or call to_tree inside either method. '
                        'Use parent.set_left or parent.set_right with the current subtree dictionary. '
                        'For to_tree, advance a local cursor using up() until it has no parent. '
                        'Return its tree field.')
        return names, (replace_bodies(source, names) + guidance
                       + '\nComplete only up(self) and to_tree(self). '
                       'A focus has a parent Zipper or None at the root. The current child '
                       'has either _left equal to "left" or _right equal to "right". '
                       'Moving up returns a new parent incorporating the current subtree using '
                       'its existing setter. At the root up returns None. to_tree returns the '
                       'entire root dictionary after moving up as many times as necessary. '
                       'Return the two Python methods only in a single code block.')
    return METHODS, (EXAMPLES['zipper'] + '\nCandidate:\n' + source + '\nStatic diagnostics:\n'
                     + '\n'.join(issues) + '\nFix all reported issues. Use the existing immutable setters on '
                     'the parent to preserve edits. Rebuild the complete tree by ascending to the root. '
                     'Do not mutate existing versions. Return only the four corrected methods '
                     'left, right, up and to_tree in one Python code block. Preserve signatures.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    row = json.loads(args.receipt.read_text(encoding='utf8'))
    source = row['source']
    issues = navigation_issues(source)
    if not issues:
        raise SystemExit('No applicable diagnostics.')
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    if digest != row['model_digest']:
        raise ValueError('Different local model weights')
    options = dict(seed=101, num_gpu=0, num_predict=1500, num_ctx=4096, temperature=.2)
    names, prompt = repair_scope(source, issues)
    output = CACHE / ('navigation-' + uuid.uuid4().hex + '.json')
    print(output, issues, flush=True)
    result = generate(client, MODEL, prompt, options)
    result.update(baseline=str(args.receipt), model_digest=digest, prompt=prompt,
                  options=options, findings=issues, methods=names)
    output.write_text(json.dumps(result, indent=2), encoding='utf8')
    if result['reason'] != 'stop' or result['seconds'] > 180:
        raise SystemExit('Incomplete or over-budget generation')
    candidate = replace_bodies(source, names, extract_source(result['raw']))
    if replace_bodies(candidate, names) != replace_bodies(source, names):
        raise ValueError('Unexpected change outside the selected bodies')
    result.update(source=candidate, remaining=navigation_issues(candidate))
    output.write_text(json.dumps(result, indent=2), encoding='utf8')
    print('Remaining diagnostics', result['remaining'])


if __name__ == '__main__':
    main()
