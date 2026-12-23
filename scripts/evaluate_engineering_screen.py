"""Run the frozen local engineering screen twice without feeding back test results."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import time
import uuid

from ollama import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.chat import DEFAULT_MODEL
from jarvis.isolated_runner import run_script
from jarvis.source_lines import LINE_ARRAY, join_source_lines

SUITE = ROOT / 'benchmarks/m10/engineering_eval/tasks.py'
CHECK = """
def rejects(call):
    try: call()
    except ValueError: return
    raise AssertionError('Expected ValueError')
"""
SCHEMA = {'type':'object','properties':{'source':LINE_ARRAY},'required':['source'],'additionalProperties':False}


def main():
    tasks = runpy.run_path(str(SUITE))['TASKS']
    for name, (_, probe) in tasks.items():
        compile(CHECK + probe, name, 'exec')
    folder = ROOT / '.cache/m10' / ('engineering-' + uuid.uuid4().hex)
    folder.mkdir()
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    header = dict(model=DEFAULT_MODEL, suite_sha256=hashlib.sha256(SUITE.read_bytes()).hexdigest(),
                  rubric_sha256=hashlib.sha256(SUITE.with_name('README.md').read_bytes()).hexdigest())
    print(folder, flush=True)
    for seed in (101, 202):
        score = 0
        for name, (contract, probe) in tasks.items():
            result = dict(header, seed=seed, task=name, passed=False)
            started = time.monotonic()
            try:
                prompt = contract + '\nReturn complete Python source as an array of physical lines in the source field.'
                answer = client.chat(model=DEFAULT_MODEL, messages=[dict(role='user',content=prompt)],
                                     format=SCHEMA, options={'seed':seed,'temperature':.2,'num_predict':1500})
                result['generation_seconds'] = time.monotonic() - started
                result['done_reason'] = answer.done_reason
                result['raw'] = answer.message.content
                obj = json.loads(answer.message.content)
                source = join_source_lines(obj['source'])
                marker = uuid.uuid4().hex
                report = run_script(source + '\n' + CHECK + probe + f'\nprint({marker!r})\n')
                result['execution'] = report
                if not report.get('cleanup_ok'):
                    raise RuntimeError('Unconfirmed isolated cleanup')
                result['passed'] = (report['status']=='passed' and marker in report['output'].splitlines()
                                    and result['generation_seconds'] <= 180 and answer.done_reason != 'length')
            except Exception as exc:
                result['error'] = str(exc)
            result['elapsed_seconds'] = time.monotonic() - started
            (folder / f'{seed}-{name}.json').write_text(json.dumps(result,indent=2),encoding='utf8')
            print(seed,name,result['passed'],round(result['elapsed_seconds'],1),flush=True)
            if result.get('execution',{}).get('cleanup_ok') is False:
                raise RuntimeError('Inspect runner before continuing.')
            score += result['passed']
        print(f'Run {seed}: {score}/{len(tasks)}',flush=True)


if __name__ == '__main__':
    main()

