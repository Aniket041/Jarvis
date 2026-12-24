"""Local synthetic SQLite comparison. The model only selects reviewed controls."""
import argparse
import json
from time import perf_counter

from jarvis.resources import memory_mb
from .evaluate import CATALOG, HERE, MODEL
from .playbook import CONTROLS, guidance

CODER = 'qwen2.5-coder:7b'
MENU = '\n'.join(f'{k}: {v[0]} -> {CATALOG[k]}' for k, v in CONTROLS.items())
PROMPT = ('You are diagnosing two separate SQLite problems. Classify each problem '
          'by its direct cause. Choose one most specific label per problem in order. '
          'Use unknown when no control fits. Return JSON only.\n' + MENU)
CHOICE = {'type': 'string', 'enum': [*CONTROLS, 'unknown']}
SCHEMA = {'type': 'object', 'properties': {'first': CHOICE, 'second': CHOICE},
          'required': ['first', 'second'], 'additionalProperties': False}


def select(raw):
    choice = json.loads(raw)
    if not isinstance(choice, dict) or set(choice) != {'first', 'second'}:
        return []
    labels = [choice[k] for k in ('first', 'second')]
    if labels[0] == labels[1] or any(type(k) is not str or k not in CONTROLS for k in labels):
        return []
    return guidance(labels)


def compare(client, model, cases, seeds):
    digest = next(m.digest for m in client.list().models if m.model == model)
    for seed in seeds:
        for name, brief in cases.items():
            row = dict(case=name, model=model, digest=digest, seed=seed, free_mb=memory_mb())
            start = perf_counter()
            try:
                reply = client.chat(model=model, messages=[dict(role='system', content=PROMPT),
                                    dict(role='user', content=brief)], format=SCHEMA,
                                    keep_alive='60s', options=dict(temperature=0.15, seed=seed,
                                                                  num_predict=40, num_ctx=2048))
                row.update(raw=reply.message.content, tokens=reply.eval_count,
                           input_tokens=reply.prompt_eval_count)
                row['labels'] = [p['label'] for p in select(reply.message.content)]
            except Exception as exc:
                row['failure'] = type(exc).__name__
            row['seconds'] = round(perf_counter() - start, 3)
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    from ollama import Client
    parser = argparse.ArgumentParser()
    parser.add_argument('model', choices=[MODEL, CODER])
    parser.add_argument('--development', action='store_true')
    args = parser.parse_args()
    briefs = 'incidents.json' if args.development else 'challenge.json'
    local = Client(host='http://127.0.0.1:11434', trust_env=False, follow_redirects=False, timeout=90)
    compare(local, args.model, json.loads((HERE / briefs).read_text()),
            (42,) if args.development else (101, 202))
