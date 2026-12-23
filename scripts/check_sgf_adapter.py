"""One local adapter attempt on the retired SGF exercise. Replay never generates."""
import ast
import json
from pathlib import Path
import re
import symtable
import time
import uuid

from check_external_engineering import CACHE, MODEL, REVISION, Client, check, exercises
from check_repair_transfer import bounded_generate, outcomes
from check_sgf_integrated import INVALID, assemble
from check_sgf_property import program, trial
from check_sgf_tree import arguments, tree_trial, trees

LIMIT = 120
PROMPT = """Implement only def parse(input_string): for SGF in Python. Return JSON with source as
an array of indented Python lines. No imports, tests, comments or classes. Nest helpers inside parse.
Existing read_tree(text, i) reads one tree starting at index i and returns (root, next_index).
Each node including root is a tuple (properties_dict, list_of_child_nodes). The reader handles
all escaping, whitespace and branching. It ignores any suffix. Use this reader. Return one complete
tree as an existing SgfTree(properties, children), with children recursively converted to SgfTree.
The reader raises bare ValueError on malformed input. Your public ValueError must have exactly
one string argument per contract. Missing, malformed or trailing input: 'tree missing'.
Empty parentheses without nodes: 'tree with no nodes'. Lowercase letters in a property key:
'property must be in uppercase'. Property key without bracketed values: 'properties without delimiter'.
These errors can occur in nested trees. Grammar: tree = '(' node+ tree* ')', node = ';' property*,
property = uppercase_name ('[' text ']')+. Text may contain parentheses, lowercase, semicolons
and escaped brackets. No whitespace outside values. A node without properties is valid."""


BODY_PROMPT = """Write only the body of parse(input_string). The harness supplies the def line and
outer indentation. JSON source array of Python lines starting at column zero, nested lines
indented four spaces. No imports, comments, classes or tests. Never define parse, read_tree
or SgfTree. Both read_tree and SgfTree already exist. Use them directly.
Call root, end = read_tree(input_string, 0). On success require end == len(input_string).
Each node is (properties, list_of_child_nodes). Define a local helper convert(node) that returns
SgfTree(properties, list_of_recursively_converted_children). Return the converted root.
On bare ValueError from read_tree, diagnose malformed SGF. Raise ValueError with ONE exact
string: empty parentheses anywhere 'tree with no nodes', lowercase in any property name
'property must be in uppercase', uppercase name missing bracketed values 'properties without delimiter'.
For all other errors including empty input, unmatched parentheses or trailing input use 'tree missing'.
Names follow semicolons or previous bracketed values. Ignore text within brackets, including
escaped characters (escape character is chr(92)). No whitespace outside values."""


def body_program(raw):
    value = json.loads(raw)
    if not isinstance(value, dict) or set(value) != {'source'}:
        raise ValueError('Invalid body envelope')
    lines = value['source']
    if not isinstance(lines, list) or not lines or any(
            not isinstance(line, str) or '\n' in line or '\r' in line for line in lines):
        raise ValueError('Expected physical body lines')
    wrapped = ['def parse(input_string):'] + ['    ' + line for line in lines]
    source = program(json.dumps(dict(source=wrapped)), 'parse(input_string)')
    outer = ast.parse(source).body[0]
    calls = set()
    for item in ast.walk(outer):
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Name):
            calls.add(item.func.id)
        if item is not outer and isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == 'parse':
            raise ValueError('Duplicate parse definition')
    if not {'read_tree', 'SgfTree'} <= calls:
        raise ValueError('Missing required reader or constructor call')
    return source


def probe(target):
    return f"""
parse = importlib.import_module({Path(target).stem!r}).parse
hits = []
for text, expected in {INVALID!r}.items():
    try:
        parse(text)
    except ValueError as error:
        ok = type(error) is ValueError and error.args == (expected,)
    except Exception:
        ok = False
    else:
        ok = False
    hits.append('1' if ok else '0')
print('ADAPTER', ''.join(hits))
"""


def check_bindings(scope):
    for symbol in scope.get_symbols():
        if symbol.get_name() in ('read_tree', 'SgfTree') and symbol.is_local():
            raise ValueError('Redefined supplied name ' + symbol.get_name())
    for child in scope.get_children():
        check_bindings(child)


def prepare_retry(data, prior, verified, exercise, run=check):
    if (not data.get('body_only') or any(prior.get(k) != v for k, v in data.items())
            or 'retry_seconds' in prior):
        raise ValueError('Expected matching first body trial')
    replay = dict(data, reply=prior['reply'], seconds=prior['seconds'])
    evaluate(replay, verified, exercise, run)
    if (replay.get('score') != 0 or replay['extra'] != '0' * len(INVALID)
            or any(replay[k] != prior.get(k) for k in ('score', 'results', 'extra', 'passed'))
            or "NameError: name 'end' is not defined" not in replay['report']['output']):
        raise ValueError('Expected reproduced undefined cursor failure')
    if replay['seconds'] >= LIMIT:
        raise ValueError('No retry budget')
    data.update(retry_seconds=replay['seconds'], limit=LIMIT - replay['seconds'])
    data['prompt'] += (
        "\nRetry feedback: end was undefined. The reader returns a node AND an integer, "
        "not properties and children. Begin with try: then exactly root, end = read_tree(input_string, 0) "
        "inside it. Include except ValueError: for the diagnostic rules above. "
        "After checking end, return convert(root). Only unpack a node inside convert.")


HANDLER_PROMPT = """Generate only the indented Python statements INSIDE an except ValueError block.
Return JSON source array. First line at column zero, nested lines indented four spaces.
No def, imports, comments, return, or outer except. input_string is the failed SGF input.
Ignore exception text. Scan input_string with index i from 0 while i < len(input_string).
If input_string.startswith('()', i) raise ValueError('tree with no nodes').
If current character is '[' skip the entire escaped bracketed value by calling the existing
_, i = read_value(input_string, i) then continue. If that call raises ValueError break the loop.
If current character is lowercase raise ValueError('property must be in uppercase').
If uppercase, consume the full uppercase run. If next character is lowercase raise
ValueError('property must be in uppercase'). If at end or next character is not '[' raise
ValueError('properties without delimiter'). Continue without advancing past '['.
Otherwise increment i. After the loop always raise ValueError('tree missing')."""


REVIEWED_HANDLER = """i = 0
while i < len(input_string):
    if input_string.startswith('()', i):
        raise ValueError('tree with no nodes')
    if input_string[i] == '[':
        try:
            _, i = read_value(input_string, i)
        except ValueError:
            break
    elif input_string[i].isalpha():
        start = i
        while i < len(input_string) and input_string[i].isalpha():
            i += 1
        if not input_string[start:i].isupper():
            raise ValueError('property must be in uppercase')
        if i == len(input_string) or input_string[i] != '[':
            raise ValueError('properties without delimiter')
    else:
        i += 1
raise ValueError('tree missing')"""


def replace_handler(original, raw):
    source = body_program(original)
    handler, = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ExceptHandler)]
    value = json.loads(raw)
    if not isinstance(value, dict) or set(value) != {'source'}:
        raise ValueError('Invalid handler envelope')
    lines = value['source']
    if not isinstance(lines, list) or not lines or any(
            not isinstance(line, str) or '\n' in line or '\r' in line for line in lines):
        raise ValueError('Expected physical handler lines')
    fragment = ast.parse('\n'.join(lines))
    if any(isinstance(n, (ast.Return, ast.FunctionDef, ast.AsyncFunctionDef, ast.Yield, ast.YieldFrom))
           for n in ast.walk(fragment)):
        raise ValueError('Expected only diagnostic statements')
    if not fragment.body or not isinstance(fragment.body[-1], ast.Raise):
        raise ValueError('Handler must end with raise')
    body = json.loads(original)['source']
    body[handler.lineno - 1:handler.end_lineno - 1] = ['    ' + line for line in lines]
    return json.dumps(dict(source=body))


def prepare_handler(data, prior, verified, exercise, run=check):
    if 'retry_seconds' not in data or any(prior.get(k) != v for k, v in data.items()):
        raise ValueError('Expected the matching cursor retry')
    rerun = dict(data, reply=prior['reply'], seconds=prior['seconds'])
    evaluate(rerun, verified, exercise, run)
    if (rerun.get('score') != 19 or rerun.get('extra') != '11111000'
            or any(rerun[k] != prior.get(k) for k in ('score', 'results', 'extra', 'passed'))):
        raise ValueError('Failed to reproduce the 24/31 baseline')
    data.update(original=prior['reply']['raw'], prompt=HANDLER_PROMPT, limit=LIMIT,
                options=dict(data['options'], seed=108))


def retry_handler(data, prior, verified, exercise, run=check):
    if 'original' not in data or any(prior.get(k) != v for k, v in data.items()):
        raise ValueError('Expected matching handler receipt')
    rerun = dict(data, reply=prior['reply'], seconds=prior['seconds'])
    evaluate(rerun, verified, exercise, run)
    if (rerun.get('score') != 17 or rerun.get('extra') != '11100000'
            or any(rerun[k] != prior.get(k) for k in ('score', 'results', 'extra', 'passed'))
            or 'UnboundLocalError' not in rerun['report']['output'] or not 0 < prior['seconds'] < LIMIT):
        raise ValueError('Expected reproduced uninitialized handler index')
    data['limit'] -= prior['seconds']
    data['handler_seconds'] = prior['seconds']
    data['prompt'] += (
        "\nPrevious output read i before assignment. First line exactly i = 0. Second line "
        "while i < len(input_string): then INSIDE this loop check for () at every position. "
        "After consuming uppercase letters, check for lowercase BEFORE testing for a missing bracket. "
        "read_value raises ValueError, never returns -1. Catch it and break. No outer except.")


def evaluate(data, verified, exercise, run=check):
    data['passed'] = False
    if data['reply']['reason'] != 'stop' or (not data.get('assisted') and
            not 0 < data['seconds'] <= data.get('limit', LIMIT)):
        data['rejected'] = 'incomplete generation'
        return
    try:
        raw = data['reply']['raw']
        if 'original' in data:
            raw = replace_handler(data['original'], raw)
        adapter = body_program(raw) if data.get('body_only') else program(raw, 'parse(input_string)')
        check_bindings(symtable.symtable(adapter, '<adapter>', 'exec'))
    except (ValueError, SyntaxError, RecursionError) as exc:
        data['rejected'] = str(exc)[:160]
        return
    _, target, contract, tests, _ = exercise
    source = assemble(contract, verified, adapter)
    report, count = run(target, source, tests, probe=probe(target))
    data['report'] = report
    results = outcomes(report, 23)
    rows = re.findall(r'^ADAPTER ([01]+)$', report['output'], re.M)
    if len(rows) != 1 or len(rows[0]) != len(INVALID):
        raise ValueError('Incomplete extra checks')
    data['results'] = results
    data['extra'] = rows[0]
    data['score'] = list(results.values()).count('ok')
    data['passed'] = count == data['score'] == 23 and '0' not in data['extra']


def main():
    parser = arguments()
    parser.description = __doc__
    parser.add_argument('--adapter-replay', type=Path)
    parser.add_argument('--repair-handler', type=Path, help='Separate diagnostic-only trial on the cursor retry')
    parser.add_argument('--body-only', action='store_true', help='Supply the parse signature and outer indentation')
    parser.add_argument('--retry-cursor', type=Path, help='Recheck the failed body and charge its generation time')
    parser.add_argument('--small-handler', action='store_true', help='Use local Qwen Coder 3B only for the handler')
    parser.add_argument('--retry-handler', type=Path)
    parser.add_argument('--reviewed-handler', action='store_true', help='Separate assistant-written control')
    args = parser.parse_args()
    if args.reviewed_handler and (not args.repair_handler or args.small_handler or args.retry_handler):
        parser.error('Reviewed control requires --repair-handler without model retry flags')
    if args.small_handler and not args.repair_handler:
        parser.error('--small-handler requires --repair-handler')
    if not args.sequence or not args.replay:
        parser.error('Supply --sequence and --replay for the verified reader')
    verified = tree_trial(args)
    trial(verified, args.replay, 'tree', trees)
    if not verified.get('verified') or not verified['passed']:
        raise ValueError('Failed tree replay')
    exercise = next(t for t in exercises() if t[0] == 'sgf-parsing')
    data = dict(tree=str(args.replay), revision=REVISION, model_digest=verified['model_digest'],
                prompt=PROMPT, limit=LIMIT, options=dict(verified['options'], seed=107, num_predict=850))
    if args.body_only:
        data.update(body_only=True, prompt=BODY_PROMPT)
    if args.retry_cursor:
        prepare_retry(data, json.loads(args.retry_cursor.read_text(encoding='utf8')), verified, exercise)
        data['retry_receipt'] = str(args.retry_cursor)
    if args.repair_handler:
        prepare_handler(data, json.loads(args.repair_handler.read_text(encoding='utf8')), verified, exercise)
        data['handler_receipt'] = str(args.repair_handler)
    model = MODEL
    if args.small_handler:
        model = 'qwen2.5-coder:3b'
        data['handler_model'] = model
    if args.retry_handler:
        failed = json.loads(args.retry_handler.read_text(encoding='utf8'))
        retry_handler(data, failed, verified, exercise)
        data['first_handler'] = str(args.retry_handler)
    if args.reviewed_handler:
        data.update(assisted=True, prompt=None)
    path = CACHE / ('sgf-adapter-' + uuid.uuid4().hex + '.json')
    print(path, flush=True)
    if args.reviewed_handler:
        data.update(reply=dict(reason='stop', raw=json.dumps(dict(source=REVIEWED_HANDLER.splitlines()))),
                    seconds=0)
    if args.adapter_replay:
        saved = json.loads(args.adapter_replay.read_text(encoding='utf8'))
        if saved.get('body_only', False) != args.body_only or any(saved.get(k) != v for k, v in data.items()):
            raise ValueError('Adapter trial changed')
        if saved.get('handler_model', MODEL) != model:
            raise ValueError('Handler model changed')
        if args.small_handler:
            data['handler_digest'] = saved['handler_digest']
        data.update(reply=saved['reply'], seconds=saved['seconds'])
    elif not args.reviewed_handler:
        client = Client(host='http://127.0.0.1:11434', timeout=5, trust_env=False)
        installed = {m.model: m.digest for m in client.list().models}
        if installed.get(MODEL) != data['model_digest']:
            raise ValueError('Model mismatch')
        if args.small_handler:
            data['handler_digest'] = installed[model]
            if args.retry_handler and data['handler_digest'] != failed['handler_digest']:
                raise ValueError('Retry model changed')
        start = time.monotonic()
        data['reply'] = bounded_generate(data['prompt'], data['options'], data['limit'], model=model)
        data['seconds'] = time.monotonic() - start
    path.write_text(json.dumps(data, indent=2), encoding='utf8')
    try:
        evaluate(data, verified, exercise)
        if args.adapter_replay:
            if any(saved.get(k) != data.get(k) for k in ('passed', 'rejected', 'score', 'extra', 'results')):
                raise ValueError('Adapter result changed')
            data['verified'] = True
    finally:
        path.write_text(json.dumps(data, indent=2), encoding='utf8')
    print(data['seconds'], data.get('rejected'), data.get('score'), data.get('extra'))
    return int(not data['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
