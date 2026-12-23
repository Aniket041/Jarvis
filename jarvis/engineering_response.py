"""Strict local engineering response contract. Candidate code is never imported here."""
import ast
import json

FIELDS = ('invariant', 'tradeoff', 'example', 'source')
SCHEMA = dict(type='object', properties={k: dict(type='string') for k in FIELDS},
              required=list(FIELDS), additionalProperties=False)


def request(starter, contract):
    return ('Implement the complete Python starter. Preserve signatures and supplied imports. '
            'Use standard library and supplied modules only. Respect all ordering, failure and '
            'resource requirements. For single-pass inputs avoid re-reading iterators. '
            'Keep original order on ties. Snapshot mutable data before reuse. '
            'Separate validation from side effects. Track completed effects and clean up '
            'only on failure when required, preserving the first exception. '
            'Keep code compact and avoid comments. '
            'Return JSON. source must be a plain Python module, no fences, demo or tests. '
            'First state the algorithm invariant across steps including failure and cleanup. '
            'Use one sentence each for invariant, tradeoff and reproducible example '
            'including expected result.\nStarter:\n' + starter + '\nRequirements:\n' + contract)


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
