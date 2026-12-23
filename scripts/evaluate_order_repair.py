"""Evaluate a local model's multi-module repair and retain every attempt."""
import json
from pathlib import Path
import sys
import time
import uuid

from ollama import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.chat import DEFAULT_MODEL
from jarvis.source_lines import LINE_ARRAY, join_source_lines
from scripts.check_order_retry_benchmark import FIXTURE, evaluate

FILES = ('inventory.py', 'order_service.py')

SCHEMA = {'type': 'object', 'properties': dict.fromkeys(FILES, LINE_ARRAY),
          'required': list(FILES), 'additionalProperties': False}


def decode_modules(raw):
    value = json.loads(raw)
    if not isinstance(value, dict) or set(value) != set(FILES):
        raise ValueError('Expected exactly the two requested modules')
    modules = {}
    for name, lines in value.items():
        source = join_source_lines(lines)
        if not source.strip() or len(source.encode()) > 64000:
            raise ValueError(f'{name}: empty or oversized module')
        compile(source, name, 'exec')
        modules[name] = source
    return modules


def main():
    directory = ROOT / '.cache/m10' / ('lines-' + uuid.uuid4().hex)
    directory.mkdir(parents=True)
    starter = {name: (FIXTURE / 'concurrency_starter' / name).read_text() for name in FILES}
    messages = [{'role': 'user', 'content': (FIXTURE / 'CONCURRENCY.md').read_text() +
                 '\nRepair these modules. Preserve interfaces and sequential behavior. Return only '
                 'complete modules, each an array of physical Python lines with indentation. '
                 'Do not include newline delimiters within items.\n' + json.dumps(starter)}]
    client = Client(host='http://127.0.0.1:11434', timeout=300)
    for attempt in range(1, 4):
        folder = directory / str(attempt)
        folder.mkdir()
        (folder / 'messages.json').write_text(json.dumps(messages), encoding='utf-8')
        started = time.monotonic()
        response = client.chat(model=DEFAULT_MODEL, messages=messages, format=SCHEMA,
                               options={'temperature': 0, 'num_predict': 2000})
        raw = response.message.content
        (folder / 'answer.json').write_text(raw, encoding='utf-8')
        report = {'model': DEFAULT_MODEL, 'seconds': round(time.monotonic()-started, 2),
                  'attempt': attempt, 'human_source_edits': 0}
        try:
            modules = decode_modules(raw)
        except (SyntaxError, ValueError) as exc:
            feedback = str(exc)
            report['source_error'] = feedback
        else:
            checks = {name: evaluate(modules, name) for name in ('check.py', 'check_concurrency.py')}
            report['checks'] = checks
            feedback = '\n'.join(r['output'] or r['status'] for r in checks.values() if r['status'] != 'passed')
        (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(folder, feedback or 'PASS', flush=True)
        if not feedback:
            return 0
        messages.extend([{'role': 'assistant', 'content': raw},
                         {'role': 'user', 'content': 'Repair both modules. Validation feedback:\n' + feedback}])
    return 1


if __name__ == '__main__':
    raise SystemExit(main())

