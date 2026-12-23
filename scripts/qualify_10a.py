"""Freeze calibrated inputs, then run each local task exactly once per seed."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from ollama import Client

from calibrate_10a import CACHE, ROOT, TASKS, file_hash, run, suite_hashes
from benchmarks.m10.qualification import SEEDS
from jarvis.isolated_runner import IMAGE

MODEL = 'qwen2.5-coder:3b'
OPTIONS = dict(num_gpu=0, num_ctx=3072, temperature=0.2, num_predict=1500)
FOLDER = CACHE / 'fresh-10a-v1'
WORKER = """import json,sys
from ollama import Client
args=json.load(sys.stdin)
reply=Client(host='http://127.0.0.1:11434',trust_env=False,timeout=180).chat(**args)
print(json.dumps(dict(raw=reply.message.content,reason=reply.done_reason,
                      tokens=reply.eval_count,context=reply.prompt_eval_count)))
"""


def prompt(name):
    starter, contract = TASKS[name]
    return ("Return only a complete executable Python 3 module, standard library and supplied modules only. "
            "Include concise comments explaining your invariant, a tradeoff and a reproducible example with "
            "expected result. No top-level demo. Implement this starter:\n" + starter + "\n" + contract)


def manifest(folder):
    hashes = suite_hashes()
    if json.loads((folder/'hashes.json').read_text()) != hashes:
        raise ValueError('Calibration inputs changed')
    for f in ('scripts/qualify_10a.py', 'benchmarks/m10/qualification.py',
              'benchmarks/m10/QUALIFICATION.md', 'benchmarks/m10/heldout/PROTOCOL.md'):
        hashes[f] = file_hash(ROOT/f)
    prompts = {}
    for name in TASKS:
        text = prompt(name).encode('ascii')
        if len(text)>1450:
            raise ValueError('Prompt too long')
        prompts[name] = hashlib.sha256(text).hexdigest()
        for tag in ('reference1', 'reference2', 'defect'):
            path = folder/f'{name}-{tag}.json'
            record = json.loads(path.read_text())
            if not record['calibrated'] or not record['cleanup_ok'] or record['image'] != IMAGE:
                raise ValueError('Unverified calibration')
            hashes[path.name] = file_hash(path)
    client = Client(host='http://127.0.0.1:11434', trust_env=False, timeout=10)
    digest = next(m.digest for m in client.list().models if m.model == MODEL)
    return dict(hashes=hashes, prompts=prompts, model=MODEL, digest=digest, options=OPTIONS,
                seeds=list(SEEDS), image=IMAGE, wall_seconds=180, python=sys.version)


def unwrap(raw):
    lines = raw.strip().splitlines()
    if len(lines)>=3 and lines[0].lower() in ('```python', '```py', '```') and lines[-1]=='```':
        return '\n'.join(lines[1:-1])
    return raw


def generate(name, seed):
    args = dict(model=MODEL, messages=[dict(role='user', content=prompt(name))],
                options=dict(OPTIONS, seed=seed))
    start = time.monotonic()
    try:
        result = subprocess.run([sys.executable, '-c', WORKER], input=json.dumps(args), text=True,
                                capture_output=True, timeout=180)
        reply = json.loads(result.stdout) if not result.returncode else dict(reason='worker_failure',
                                                                             error=result.stderr[-500:])
    except subprocess.TimeoutExpired:
        reply = dict(reason='timeout')
    reply['seconds'] = time.monotonic()-start
    return reply


def attempt(path, seed, name, frozen):
    row = dict(seed=seed, task=name, manifest=frozen, state='submitted')
    with path.open('x', encoding='utf8') as f:
        json.dump(row, f)

    def save():
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(row, indent=2), encoding='utf8')
        tmp.replace(path)

    row.update(generate(name, seed))
    row['state'] = 'generated'
    save()
    if row['reason']=='stop' and row['seconds']<=180:
        source = unwrap(row['raw'])
        try:
            compile(source, '<candidate>', 'exec')
        except (SyntaxError, ValueError, OverflowError, RecursionError) as exc:
            row['invalid'] = str(exc)[:180]
        else:
            row['report'] = run(name, source)
            save()
            if not row['report']['cleanup_ok']:
                raise RuntimeError('Unconfirmed cleanup')
    row['state'] = 'complete'
    save()
    print(seed, name, row['reason'], round(row['seconds'],1), row.get('report',{}).get('status','no execution'),flush=True)
    if row['reason']=='worker_failure':
        raise RuntimeError('Check model availability before continuing')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('calibration', type=Path)
    parser.add_argument('--freeze', action='store_true')
    args = parser.parse_args()
    data = manifest(args.calibration)
    path = FOLDER/'manifest.json'
    if args.freeze:
        FOLDER.mkdir()
        path.write_text(json.dumps(data,indent=2),encoding='utf8')
        print(file_hash(path), max(len(prompt(n)) for n in TASKS), data['digest'])
        return
    if json.loads(path.read_text()) != data:
        raise ValueError('Frozen manifest changed')
    frozen = file_hash(path)
    for seed in SEEDS:
        for name in TASKS:
            receipt = FOLDER/f'{seed}-{name}.json'
            if receipt.exists():
                row = json.loads(receipt.read_text(encoding='utf8'))
                if row['manifest'] != frozen or row['seed'] != seed or row['task'] != name:
                    raise ValueError('Attempt identity mismatch')
                print('Already submitted', seed, name, row['state'], flush=True)
                continue
            attempt(receipt, seed, name, frozen)


if __name__ == '__main__':
    main()
