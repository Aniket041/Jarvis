"""Strict local engineering response contract. Candidate code is never imported here."""
import ast
import json
import re

from .source_lines import LINE_ARRAY, join_source_lines

FIELDS = ('invariant', 'tradeoff', 'example', 'source')
SCHEMA = dict(type='object', properties={k: LINE_ARRAY if k == 'source' else dict(type='string', maxLength=250)
                                       for k in FIELDS},
              required=list(FIELDS), additionalProperties=False)


def phase_plan(contract):
    """Index public requirements without reordering or replacing the authoritative contract."""
    groups = {
        'Validation': r'validate|reject|unique|duplicate|before|invalid|raise valueerror',
        'State and order': r'order|offset|priority|snapshot|stable|copy|single pass|stream|revision',
        'Effects': r'call|return|build|notify|start|swap|write|send|save|publish',
        'Recovery': r'fail|error|exception|undo|close|rollback|resum|replay|cleanup|durable',
    }
    clauses = re.split(r'(?<=[.!?]) +', contract.strip())
    indexed = [f'{n}. {clause}' for n, clause in enumerate(clauses, 1)]
    for phase, pattern in groups.items():
        hits = [str(n) for n, clause in enumerate(clauses, 1) if re.search(pattern, clause, re.I)]
        if hits:
            indexed.append(phase + ' checks: ' + ', '.join(hits))
    return '\n'.join(indexed)


def request(starter, contract):
    return ('Implement the complete Python starter. Preserve signatures and supplied imports. '
            'Use standard library and supplied modules only. Respect all ordering, failure and '
            'resource requirements. For single-pass inputs avoid re-reading iterators. '
            'Keep original order on ties. Snapshot mutable data before reuse. '
            'Separate validation from side effects. Track completed effects and clean up '
            'only on failure when required, preserving the first exception. '
            'Keep code compact and avoid comments. '
            'Return JSON. source must be an array of physical Python lines, one per item. '
            'Keep indentation. No newline delimiters, fences, demo or tests. '
            'First state the algorithm invariant across steps including failure and cleanup. '
            'Use one sentence each for invariant, tradeoff and reproducible example '
            'including expected result.\nStarter:\n' + starter + '\nRequirements:\n' + phase_plan(contract) +
            '\nIn the invariant give an ordered implementation plan. Identify which checks '
            'must finish before the first effect. Track progress only after success. '
            'Consider a mid-operation failure and preserve the specified recovery behavior.')


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('Duplicate field')
    return dict(pairs)


def _check_api(required, actual):
    for node in required:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if not any(ast.dump(item) == ast.dump(node) for item in actual):
                raise ValueError('Missing starter import')
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            matches = [item for item in actual if getattr(item, 'name', None) == node.name]
            if len(matches) != 1 or type(matches[0]) is not type(node):
                raise ValueError('Missing or duplicate definition: ' + node.name)
            if isinstance(node, ast.ClassDef):
                _check_api(node.body, matches[0].body)
            elif ast.dump(matches[0].args) != ast.dump(node.args):
                raise ValueError('Signature mismatch: ' + node.name)


def decode(raw, starter):
    if not isinstance(raw, str) or len(raw) > 32768:
        raise ValueError('Invalid response size')
    obj = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(obj, dict) or set(obj) != set(FIELDS):
        raise ValueError('Wrong response fields')
    obj['source'] = join_source_lines(obj['source'])
    if any(len(obj[key]) > 250 for key in FIELDS[:-1] if isinstance(obj[key], str)):
        raise ValueError('Metadata too long')
    if any(not isinstance(value, str) or not value.strip() for value in obj.values()):
        raise ValueError('Expected nonempty strings')
    tree = ast.parse(obj['source'])
    compile(tree, '<candidate>', 'exec')
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            ast.literal_eval(node.value)
            continue
        raise ValueError('Unexpected top-level statement')
    _check_api(ast.parse(starter).body, tree.body)
    return obj
