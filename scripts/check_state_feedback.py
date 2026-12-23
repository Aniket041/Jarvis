"""Paired prediction experiment. Only the previous calibration error is disclosed."""
import json
import uuid

from check_external_engineering import CACHE, Client, generate
from check_field_rewrite import NAV_RULES, STATE_QUESTION, STATE_SCHEMA


MODEL = 'qwen3:4b-instruct-2507-q4_K_M'
CALIBRATION = ('left', 'right', 1, 2, 3, 4, 8)
CASES = (
    ('right', 'left', 10, 20, 30, 40, 55),
    ('left', 'left', 7, 5, 9, 3, 6),
    ('right', 'right', 12, 14, 14, 16, 19),
)


def execute(case):
    """Represent nodes by immutable paths. Sorted paths visit parent, left, right."""
    side, branch, root, left, right, leaf, replacement = case
    path = (side, branch)
    base = {(): root, ('left',): left, ('right',): right, path: leaf}
    edited = base | {path: replacement}
    return dict(missing_child=(side, opposite(branch)) not in base,
                missing_parent=True, parent_value=edited[path[:-1]],
                updated_child=edited[path], original_child=base[path],
                full_root=[edited[key] for key in sorted(edited)])


def opposite(side):
    return 'right' if side == 'left' else 'left'


def question(case):
    side, branch, root, left, right, leaf, replacement = case
    parent = left if side == 'left' else right
    return NAV_RULES + f"""A binary tree has root {root} with children left {left} and right {right}.
The root's {side} child (value {parent}) has only a {branch} child {leaf}.
All other children are absent. Let base be a zipper at the root.
Let p = base.{side}() and edited = p.{branch}().set_value({replacement}).
Predict these fields in JSON:
missing_child: is p.{opposite(branch)}() None?
missing_parent: is base.up() None?
parent_value: edited.up().value()
updated_child: edited.up().{branch}().value()
original_child: p.{branch}().value()
full_root: values of edited.to_tree() in preorder (root, left subtree, right subtree),
omitting absent nodes. to_tree returns the entire tree regardless of focus."""


def errors(actual, expected):
    if not isinstance(actual, dict) or set(actual) != set(expected):
        return list(expected)
    return [key for key in expected if json.dumps(actual[key]) != json.dumps(expected[key])]


def correction(previous):
    expected = execute(CALIBRATION)
    wrong = errors(previous, expected)
    return ('Previous independent exercise:\n' + STATE_QUESTION + '\n' +
            '\n'.join(f'{k}: previous prediction {previous[k]}, execution result {expected[k]}'
                      for k in wrong) + '\nNew exercise follows. Use only its tree values.\n')


def main():
    prior = CACHE / 'state-comparison-0d98899bb38740058c1dd764fe09344f/contract.json'
    saved = json.loads(prior.read_text(encoding='utf8'))
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    if (saved['model_digest'] != digest or saved['prompt'] != NAV_RULES + STATE_QUESTION
            or saved['reason'] != 'stop'):
        raise ValueError('Calibration model or question mismatch')
    feedback = correction(json.loads(saved['raw']))
    options = dict(seed=101, temperature=.2, num_ctx=4096, num_gpu=0, num_predict=160)
    folder = CACHE / ('feedback-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    for index, case in enumerate(CASES):
        arms = [('baseline', ''), ('feedback', feedback)]
        for label, prefix in (arms if index % 2 == 0 else reversed(arms)):
            prompt = prefix + question(case)
            row = generate(client, MODEL, prompt, options, schema=STATE_SCHEMA)
            expected = execute(case)
            try:
                wrong = errors(json.loads(row['raw']), expected)
            except json.JSONDecodeError:
                wrong = list(expected)
            row.update(model_digest=digest, prompt=prompt, options=options, expected=expected,
                       errors=wrong, passed=not wrong and row['reason'] == 'stop' and row['seconds'] <= 180)
            (folder / f'{index}-{label}.json').write_text(json.dumps(row, indent=2), encoding='utf8')
            print(index, label, row['passed'], wrong, round(row['seconds'], 1), flush=True)


if __name__ == '__main__':
    main()
