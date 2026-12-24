"""Development-only, split SQLite problem statements before selection."""
import json
from time import perf_counter

from .evaluate import CATALOG, HERE, MODEL
from .playbook import CONTROLS, guidance

OPTIONS = {action: name for name, action in CATALOG.items()}
QUESTION = ('Choose the one SQLite remedy that most directly resolves this incident. '
            'Use the symptom and the reason together. Return only the matching option.\n'
            + '\n'.join(f'{option} | {CONTROLS[name][0]} | {CONTROLS[name][1]}'
                        for option, name in OPTIONS.items()))
FORMAT = {'type': 'object', 'properties': {'option': {'type': 'string',
          'enum': [*OPTIONS, 'unknown']}}, 'required': ['option'], 'additionalProperties': False}


def select_labels(client, problems, seed):
    if (not isinstance(problems, (list, tuple)) or len(problems) != 2
            or any(not isinstance(p, str) or not p.strip() or len(p) > 1000 for p in problems)):
        raise ValueError('Expected two separate descriptions')
    labels = []
    tokens = 0
    for problem in problems:
        reply = client.chat(model=MODEL, messages=[dict(role='system', content=QUESTION),
                            dict(role='user', content=problem)], format=FORMAT,
                            options=dict(num_ctx=2048, temperature=0.15, seed=seed, num_predict=48),
                            keep_alive='60s')
        tokens += reply.eval_count
        labels.append(OPTIONS.get(json.loads(reply.message.content)['option']))
    return labels, tokens


def split_decision(client, problems, seed):
    labels, tokens = select_labels(client, problems, seed)
    return (guidance(labels) if None not in labels and len(set(labels)) == 2 else []), tokens


if __name__ == '__main__':
    from ollama import Client
    client = Client(host='http://127.0.0.1:11434', trust_env=False, follow_redirects=False, timeout=90)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    for seed in (101, 202):
        for name, problems in json.loads((HERE / 'separate.json').read_text()).items():
            start = perf_counter()
            row = dict(case=name, model=MODEL, digest=digest, seed=seed)
            try:
                plan, tokens = split_decision(client, problems, seed)
                row.update(labels=[p['label'] for p in plan], tokens=tokens)
            except Exception as exc:
                row['failure'] = type(exc).__name__
            row['seconds'] = round(perf_counter() - start, 3)
            print(json.dumps(row), flush=True)
