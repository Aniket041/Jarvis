"""Compare direct local predictions, extracted arguments and exact structured input."""
import json
import uuid

from check_external_engineering import CACHE, Client, generate
from check_field_rewrite import STATE_SCHEMA
from check_state_feedback import MODEL, errors, question
from jarvis.tree_state import compute_state


KEYS = ('side', 'branch', 'root', 'left', 'right', 'leaf', 'replacement')
ARGS = dict(type='object', additionalProperties=False, required=list(KEYS),
            properties={k: (dict(type='string', enum=['left', 'right']) if k in KEYS[:2]
                            else dict(type='integer')) for k in KEYS})
# Freeze the answer key separately from both the evaluator and the prompts.
CASES = [
    (('left', 'left', 21, 7, 18, 5, 13), (7, 13, 5, [21, 7, 13, 18])),
    (('right', 'left', 4, 6, 6, 1, 0), (6, 0, 1, [4, 6, 6, 0])),
    (('left', 'right', 25, 17, 31, 2, -3), (17, -3, 2, [25, 17, -3, 31])),
    (('right', 'right', 8, 0, 9, 9, 12), (9, 12, 9, [8, 0, 9, 12])),
]


def answer(key):
    parent, value, original, tree = key
    return dict(missing_child=True, missing_parent=True, parent_value=parent,
                updated_child=value, original_child=original, full_root=tree)


def main():
    folder = CACHE / ('paths-' + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    options = dict(seed=101, temperature=.2, num_ctx=4096, num_gpu=0, num_predict=160)
    for i, (case, key) in enumerate(CASES):
        expected = answer(key)
        inputs = dict(zip(KEYS, case))
        exact = compute_state(**inputs)
        if errors(exact, expected):
            raise ValueError('Structured input check failed')
        for mode in (('direct', 'tool') if i % 2 == 0 else ('tool', 'direct')):
            prompt = question(case)
            if mode == 'tool':
                prompt = prompt.split('Predict these fields')[0] + (
                    'Extract the input as JSON. side is the direction from base to p. '
                    'branch is the direction from p to the edited leaf. root, left and right '
                    'are the original root and immediate child values. leaf is its original '
                    'grandchild value. replacement is the new value.')
            row = generate(client, MODEL, prompt, options, schema=ARGS if mode == 'tool' else STATE_SCHEMA)
            result = None
            try:
                parsed = json.loads(row['raw'])
                result = compute_state(**parsed) if mode == 'tool' else parsed
            except (ValueError, TypeError) as exc:
                row['error'] = str(exc)
            wrong = errors(result, expected)
            arguments_ok = mode == 'direct' or (result is not None and parsed == inputs)
            row.update(model_digest=digest, options=options, mode=mode, prompt=prompt, inputs=inputs,
                       exact=exact, expected=expected, result=result, errors=wrong, arguments_ok=arguments_ok,
                       passed=not wrong and arguments_ok and row['reason']=='stop' and row['seconds'] <= 180)
            (folder / f'{i}-{mode}.json').write_text(json.dumps(row, indent=2), encoding='utf8')
            print(i, mode, row['passed'], wrong, round(row['seconds'], 1), flush=True)


if __name__ == '__main__':
    main()
