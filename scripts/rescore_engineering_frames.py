"""Rescore the two saved frame answers after correcting escaped bytes in the test."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import uuid

from evaluate_engineering_screen import CHECK, SUITE, join_source_lines, run_script


def main(folder):
    contract, probe = runpy.run_path(str(SUITE))['TASKS']['frame']
    compile(CHECK + probe, 'frame-check', 'exec')
    for seed in (101, 202):
        old = json.loads((folder / f'{seed}-frame.json').read_text())
        marker = uuid.uuid4().hex
        source = join_source_lines(json.loads(old['raw'])['source'])
        report = run_script(source + '\n' + CHECK + probe + f'\nprint({marker!r})\n')
        if not report['cleanup_ok']:
            raise RuntimeError('Cleanup failed')
        updated = dict(old, execution=report, suite_sha256=hashlib.sha256(SUITE.read_bytes()).hexdigest(),
                       passed=(report['status'] == 'passed' and marker in report['output'].splitlines()
                               and old['generation_seconds'] <= 180))
        (folder / f'{seed}-frame-rescored.json').write_text(json.dumps(updated, indent=2))
        print(seed, 'frame corrected', updated['passed'])


if __name__ == '__main__':
    main(Path(sys.argv[1]))
