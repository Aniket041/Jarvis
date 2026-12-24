"""Run the fixed local playbook on synthetic briefs."""
import json
from time import perf_counter

from ollama import Client

from .evaluate import HERE, MODEL
from .playbook import advise, diagnose


def collect(cases, seeds):
    client = Client(host='http://127.0.0.1:11434', trust_env=False,
                    follow_redirects=False, timeout=90)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    for seed in seeds:
        for case, brief in cases.items():
            start = perf_counter()
            row = dict(case=case, seed=seed, model=MODEL, digest=digest)
            plan = diagnose(brief)
            row.update(controls=[p['label'] for p in plan],
                       local_ms=round((perf_counter() - start)*1000, 4))
            start = perf_counter()
            try:
                guidance, reply = advise(client, brief, seed)
                row.update(labels=[g['label'] for g in guidance], raw=reply.message.content,
                           tokens=reply.eval_count, input_tokens=reply.prompt_eval_count)
            except Exception as exc:
                row['failure'] = type(exc).__name__
            row['seconds'] = round(perf_counter() - start, 3)
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    collect(json.loads((HERE / 'fresh.json').read_text()), (101, 202))
