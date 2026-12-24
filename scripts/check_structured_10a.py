"""Run constrained local generation on retired 10A tasks. Never assigns points."""
import argparse
import json
import subprocess
import sys
import time
import uuid

from ollama import Client

from audit_10a import audit, EXPECTED
from qualify_10a import CACHE, MODEL, OPTIONS, TASKS, WORKER, run
from jarvis.engineering_response import SCHEMA, decode, request


def trial(name, folder, model, digest):
    starter, contract = TASKS[name]
    args = dict(model=model, messages=[dict(role='user', content=request(starter, contract))],
                options=dict(OPTIONS, seed=101, num_thread=4), format=SCHEMA)
    if model == 'qwen2.5-coder:7b':
        args['keep_alive'] = 0  # Release model memory before booting the test container.
    receipt = folder / (name + '.json')
    row = dict(official=False, retired_manifest=EXPECTED, model_digest=digest, task=name, args=args, state='submitted')
    receipt.write_text(json.dumps(row), encoding='utf8')
    start = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, '-c', WORKER], input=json.dumps(args),
                              capture_output=True, text=True, timeout=180, check=True)
        reply = json.loads(proc.stdout)
        row.update(reply, seconds=time.monotonic()-start)
        if (reply['reason'] != 'stop' or row['seconds'] > 180
                or not 0 < reply['tokens'] <= OPTIONS['num_predict']
                or not 0 < reply['context'] <= OPTIONS['num_ctx'] - OPTIONS['num_predict']):
            raise ValueError('Generation incomplete')
        candidate = decode(reply['raw'], starter)
    except (ValueError, SyntaxError, OverflowError, RecursionError, subprocess.SubprocessError) as exc:
        detail = '' if isinstance(exc, subprocess.SubprocessError) else str(exc)[:150]
        row.update(state='rejected', seconds=time.monotonic()-start,
                   error=(type(exc).__name__ + ' ' + detail).strip())
    else:
        row.update(state='validated')
        receipt.write_text(json.dumps(row), encoding='utf8')
        report = run(name, candidate['source'])
        row.update(state='tested', report=report)
    receipt.write_text(json.dumps(row), encoding='utf8')
    report = row.get('report', {})
    print(name, row['state'], row.get('error', ''), report.get('status'),
          report.get('functional'), report.get('recovery'), flush=True)
    if report and not report.get('cleanup_ok'):
        raise RuntimeError('Unconfirmed cleanup')
    return (report.get('status') == 'passed' and report.get('exit_code') == 0
            and report['functional'] and report['recovery'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tasks', nargs='*')
    parser.add_argument('--model', default=MODEL, choices=(MODEL, 'qwen3:4b-instruct-2507-q4_K_M', 'qwen2.5-coder:7b'))
    args = parser.parse_args()
    names = args.tasks or list(TASKS)
    if len(set(names)) != len(names) or not set(names) <= TASKS.keys():
        parser.error('Use unique retired task names')
    rows = list(audit())
    if len(rows) != 20 or any(r[2] in ('pending', 'incomplete', 'unverified') for r in rows):
        raise RuntimeError('Cannot verify retired evaluation')
    client = Client(host='http://127.0.0.1:11434', trust_env=False, timeout=10)
    installed = {m.model: m.digest for m in client.list().models}
    if not installed.get(args.model):
        parser.error('Selected model is unavailable locally')
    folder = CACHE / ('structured-10a-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    results = [trial(name, folder, args.model, installed[args.model]) for name in names]
    print('Retired development checks', sum(results), '/', len(results))
    return int(not all(results))


if __name__ == '__main__':
    raise SystemExit(main())
