"""Offline design decisions. Never execute model text."""
import json
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).parent
MODEL = 'qwen3:4b-instruct-2507-q4_K_M'
CATALOG = {
    'scope': 'bind tenant and role at the trusted service boundary',
    'references': 'composite parent and child keys including tenant',
    'replay': 'deduplicate by scoped request and compare immutable payload',
    'snapshot': 'pin a consistent WAL read transaction across queries',
    'restart': 'discard stale read transaction and retry the whole decision',
    'fifo': 'serialize writers fairly inside one process',
    'cover': 'covering index on tenant, order and cents',
    'aggregate': 'sum independent child relations before combining',
    'expand': 'nullable expansion with compatibility trigger and resumable batches',
    'contract': 'atomic validated table replacement with strict default',
    'restore': 'restore verified snapshot into a new database',
    'journal': 'apply ordered external receipts through an exact cutoff',
    'reverse': 'transactionally revert index and schema version',
    'abort': 'roll back incomplete unit on cancellation',
}
FORMAT = {'type': 'object', 'properties': {
    'actions': {'type': 'array', 'items': {'type': 'string', 'enum': list(CATALOG)},
                'minItems': 2, 'maxItems': 2},
    **{k: {'type': 'string'} for k in ('reason', 'evidence', 'recovery')}},
    'required': ['actions', 'reason', 'evidence', 'recovery'], 'additionalProperties': False}


def run():
    from ollama import Client

    client = Client(host='http://127.0.0.1:11434', trust_env=False,
                    follow_redirects=False, timeout=90)
    cases = json.loads((HERE / 'incidents.json').read_text())
    if len(cases) != 10:
        raise ValueError('Expected ten briefs')
    prompt = ('As a SQLite WAL architect select the TWO distinct catalog controls directly '
              'addressing both requirements. Explain the cause, give specific verification '
              'evidence to collect and safe recovery preserving committed data. One succinct '
              'sentence per field. Catalog: ' + json.dumps(CATALOG))
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    for seed in (101, 202):
        for name, brief in cases.items():
            start = perf_counter()
            result = dict(seed=seed, case=name, model=MODEL, digest=digest)
            try:
                reply = client.chat(model=MODEL, messages=[dict(role='system', content=prompt),
                                    dict(role='user', content=brief)], format=FORMAT,
                                    options=dict(temperature=0.2, seed=seed, num_predict=256, num_ctx=4096))
                result.update(answer=json.loads(reply.message.content),
                              tokens=reply.eval_count, input_tokens=reply.prompt_eval_count)
            except Exception as exc:
                result['failure'] = type(exc).__name__
            result['seconds'] = round(perf_counter() - start, 3)
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    run()
