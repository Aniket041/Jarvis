"""Two independent local runs on pinned public Python exercises."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import time
import uuid

import httpx

from evaluate_engineering_screen import Client, ROOT, run_script


CACHE = ROOT / '.cache/m10'
REVISION = '1cc1ba5719672d8cf2342c7b3e3cb5030f40d863'
MODEL = 'qwen2.5-coder:7b'
TASKS = ('dominoes', 'satellite', 'book-store', 'sgf-parsing', 'paasio',
         'rest-api', 'pov', 'bank-account', 'react', 'zipper')
SEEDS = (101, 202)


def exercises():
    paths = [f'exercises/practice/{name}' for name in TASKS]
    archive = subprocess.check_output([
        'git', '-C', str(CACHE / 'exercism-python'), 'archive', REVISION, *paths,
    ])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        files = {item.name: tar.extractfile(item).read().decode('utf8')
                 for item in tar if item.isfile()}
    for name, path in zip(TASKS, paths):
        prefix = path + '/'
        meta = json.loads(files[prefix + '.meta/config.json'])['files']
        target, = meta['solution']
        docs = [files.get(prefix + '.docs/' + doc, '') for doc in
                ('introduction.md', 'instructions.md', 'instructions.append.md')]
        prompt = '\n'.join(docs) + '\nImplement this Python module using the standard library:\n'
        prompt += files[prefix + target] + '\nReturn only the complete module in one Python code block.'
        tests = {key: files[prefix + key] for key in meta['test']}
        yield name, target, prompt, tests, files[prefix + meta['example'][0]]


def check(target, source, tests, *, probe=''):
    marker = uuid.uuid4().hex
    # Run the unmodified upstream tests inside the container. Count real tests,
    # including failures, and require the expected completion marker.
    script = f"""
import pathlib, sys, unittest, importlib
root = pathlib.Path('/tmp/exercise')
root.mkdir()
for filename, contents in {dict(tests, **{target: source})!r}.items():
    (root / filename).write_text(contents, encoding='utf8')
sys.path.insert(0, str(root))
test_module = importlib.import_module({Path(next(iter(tests))).stem!r})
suite = unittest.defaultTestLoader.loadTestsFromModule(test_module)
result = unittest.TextTestRunner(stream=sys.stdout, verbosity={2 if probe else 1}).run(suite)
{probe}
if not result.testsRun or not result.wasSuccessful() or result.skipped:
    raise SystemExit(1)
print({marker!r}, result.testsRun)
"""
    report = run_script(script)
    match = re.search(rf'^{marker} (\d+)$', report['output'], re.MULTILINE)
    count = int(match[1]) if match and report['status'] == 'passed' else 0
    return report, count


def generate(client, model, prompt, options, *, schema=None):
    start = time.monotonic()
    answer = client.chat(model=model, messages=[{'role': 'user', 'content': prompt}],
                         options=options, **({'format': schema} if schema else {}))
    return dict(raw=answer.message.content, reason=answer.done_reason,
                seconds=time.monotonic() - start, tokens=answer.eval_count)


def extract_source(raw):
    raw = raw.strip()
    block = re.fullmatch(r'```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```', raw, re.S)
    return block[1] if block else raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-only', action='store_true')
    parser.add_argument('--model', choices=(MODEL, 'qwen2.5-coder:3b'), default=MODEL)
    parser.add_argument('--gpu-layers', type=int, help='Override automatic GPU placement for this run')
    args = parser.parse_args()
    folder = CACHE / ('external-' + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)
    cases = list(exercises())
    counts = {}
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    options = dict(temperature=0.2, num_predict=1500)
    if args.gpu_layers is not None:
        options.update(num_gpu=args.gpu_layers, num_ctx=4096)
    manifest = dict(model=args.model, options=options, revision=REVISION, seeds=SEEDS, tasks=TASKS,
                    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    if not args.validate_only:
        manifest['model_digest'] = next(item.digest for item in client.list().models
                                        if item.model == args.model)
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    for seed in (None, *SEEDS):
        score = 0
        label = 'reference' if seed is None else str(seed)
        for name, target, prompt, tests, example in cases:
            receipt = folder / f'{label}-{name}.json'
            result = dict(task=name, seed=seed, passed=False, prompt=prompt)
            if seed is None:
                source = example
            else:
                started = time.monotonic()
                try:
                    result.update(generate(client, args.model, prompt, dict(options, seed=seed)))
                except httpx.TimeoutException:
                    result.update(reason='timeout', seconds=time.monotonic() - started)
                    receipt.write_text(json.dumps(result, indent=2), encoding='utf8')
                    print(label, name, 'timeout', flush=True)
                    continue
                source = extract_source(result['raw'])
            report, count = check(target, source, tests)
            if seed is None:
                counts[name] = count
            complete = seed is None or (result['reason'] == 'stop' and result['seconds'] <= 180)
            passed = bool(complete and count and count == counts[name] and report.get('cleanup_ok'))
            result.update(execution=report, passed=passed, expected_tests=counts[name])
            receipt.write_text(json.dumps(result, indent=2), encoding='utf8')
            print(label, name, passed, count, round(result.get('seconds', 0), 1), flush=True)
            if not report.get('cleanup_ok') or report['status'] == 'error':
                raise RuntimeError('Inspect isolated runner and cleanup before continuing.')
            score += passed
        print(label, score, '/', len(cases), flush=True)
        if seed is None and (args.validate_only or score != len(cases)):
            return int(score != len(cases))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
