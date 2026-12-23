"""Compare local models on the retired tree prediction task without generating code."""
import argparse
import json
import uuid

from check_external_engineering import CACHE, Client, MODEL, generate
from check_field_rewrite import NAV_RULES, STATE_QUESTION, STATE_SCHEMA, state_errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=(MODEL, 'qwen3:4b-instruct-2507-q4_K_M'), required=True)
    model = parser.parse_args().model
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    digest = next(m.digest for m in client.list().models if m.model == model)
    folder = CACHE / ('state-comparison-' + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)
    options = dict(seed=101, temperature=0.2, num_ctx=4096, num_gpu=0, num_predict=160)
    for label, prefix in [('plain', ''), ('contract', NAV_RULES)]:
        question = prefix + STATE_QUESTION
        result = generate(client, model, question, options, schema=STATE_SCHEMA)
        result.update(prompt=question, model=model, model_digest=digest, options=options)
        try:
            errors = state_errors(json.loads(result['raw']))
        except json.JSONDecodeError:
            errors = ['invalid JSON']
        result.update(errors=errors, passed=not errors and result['reason'] == 'stop' and result['seconds'] <= 180)
        (folder / (label + '.json')).write_text(json.dumps(result, indent=2), encoding='utf8')
        print(label, result['passed'], errors, round(result['seconds'], 2), flush=True)


if __name__ == '__main__':
    main()
