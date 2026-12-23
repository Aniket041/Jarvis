"""Paired development screen on four retired contracts. Never execute outputs on host."""
from evaluate_engineering_screen import (
    CHECK, SCHEMA, SUITE, ROOT, Client, DEFAULT_MODEL, join_source_lines, run_script,
)
import argparse
import json
import runpy
import time
import uuid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=DEFAULT_MODEL)
    model = parser.parse_args().model
    tasks = runpy.run_path(str(SUITE))['TASKS']
    folder = ROOT / '.cache/m10' / ('formats-' + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)
    client = Client(host='http://127.0.0.1:11434', timeout=180)
    for index, name in enumerate(('frame', 'watermark', 'dependencies', 'migration')):
        contract, probe = tasks[name]
        for mode in (('raw', 'array') if index % 2 == 0 else ('array', 'raw')):
            instruction = ('Return only complete Python source, without Markdown or explanation.'
                           if mode == 'raw' else
                           'Return complete Python source as an array of physical lines in the source field.')
            options = dict(seed=101, temperature=0.2, num_predict=1500)
            result = dict(model=model, options=options, task=name, mode=mode,
                          compiled=False, passed=False)
            start = time.monotonic()
            answer = client.chat(model=model, options=options,
                                 messages=[dict(role='user', content=contract + '\n' + instruction)],
                                 **({'format': SCHEMA} if mode == 'array' else {}))
            result.update(raw=answer.message.content, reason=answer.done_reason,
                          seconds=time.monotonic() - start)
            try:
                source = result['raw']
                if mode == 'array':
                    source = join_source_lines(json.loads(source)['source'])
                compile(source, name, 'exec')
                result['compiled'] = True
            except (SyntaxError, ValueError, KeyError, TypeError) as exc:
                result['error'] = str(exc)
            else:
                marker = uuid.uuid4().hex
                report = run_script(source + '\n' + CHECK + probe + f'\nprint({marker!r})\n')
                result['execution'] = report
                result['passed'] = (report['status'] == 'passed' and report.get('cleanup_ok')
                                    and marker in report['output'].splitlines()
                                    and result['seconds'] <= 180 and answer.done_reason != 'length')
            (folder / f'{name}-{mode}.json').write_text(json.dumps(result, indent=2), encoding='utf8')
            print(name, mode, result['compiled'], result['passed'], flush=True)
            if 'execution' in result and not result['execution'].get('cleanup_ok'):
                raise RuntimeError('Isolated runner cleanup unconfirmed')


if __name__ == '__main__':
    main()
