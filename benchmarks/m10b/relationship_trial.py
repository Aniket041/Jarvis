"""Local synthetic decision trial. No expected answers or model SQL."""
import json
from time import perf_counter

from jarvis.relationship_policy import FORMAT, QUESTIONS, checked, propose, timing, unsupported
from jarvis.resources import memory_mb
from .evaluate import HERE, MODEL

PROMPT = """Select a tenant-local SQLite relationship policy. All IDs are integers.
presence: required when every child needs a parent, optional when unassigned children are legal.
sharing: many when multiple children can reference one parent, unique if at most one can.
timing: immediate when check must happen at insert, deferred when parent may arrive later in the transaction.
If a field is unspecified return unknown for that field. Return all unknown if the brief requires
deletion cascades, cross-tenant links, partial keys or anything other than these policies."""


def run(screen=False, trial=None):
    from ollama import Client
    client = Client(host='http://127.0.0.1:11434', trust_env=False, follow_redirects=False, timeout=90)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    screen = screen or bool(trial)
    prefix = trial or ('screen' if screen else 'relationship')
    cases = json.loads((HERE / (prefix + '_cases.json')).read_text())
    for seed in (101, 202):
        for name, item in cases.items():
            row = dict(seed=seed, case=name, model=MODEL, digest=digest, free_mb=memory_mb())
            started = perf_counter()
            try:
                if (timing(item) is None if trial else screen and unsupported(item)):
                    print(json.dumps(dict(row, screened=True, accepted=False, seconds=0, tokens=0)), flush=True)
                    continue
                response = client.chat(model=MODEL, messages=[dict(role='system', content=QUESTIONS if screen else PROMPT),
                                       dict(role='user', content=item['brief'])], format=FORMAT,
                                       options=dict(temperature=0.15, num_ctx=2048, num_predict=64,
                                                    seed=seed), keep_alive='60s')
                row.update(choice=json.loads(response.message.content), tokens=response.eval_count)
                design = checked(item, row['choice']) if trial else propose(item['link'], row['choice'])
                row['accepted'] = design is not None
                if trial:
                    row['timing'] = design.timing if design else None
            except Exception as exc:
                row['failure'] = type(exc).__name__
            row['seconds'] = round(perf_counter()-started, 3)
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--screen', action='store_true')
    parser.add_argument('--trial', choices=['timing_a', 'timing_b'])
    args = parser.parse_args()
    run(args.screen, args.trial)
