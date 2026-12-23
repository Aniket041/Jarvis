"""Verify the frozen 10A attempt matrix and report execution ceilings before manual review."""
import hashlib
import json
from pathlib import Path
import sys

from qualify_10a import FOLDER, ROOT, TASKS, SEEDS, file_hash, prompt

EXPECTED = '6cc990760109be36a54542bd1bf10c76babc93619909cfefb53e6c1609e33bf7'
CALIBRATION = ROOT / '.cache/m10/calibration-ca252fb7fd724393b1c60774d01b63b2'


def result(row):
    report = row.get('report')
    if row['state'] != 'complete':
        return 'incomplete'
    if row['reason'] != 'stop':
        return row['reason']
    if not 0 < row['seconds'] <= 180:
        return 'late'
    if row.get('invalid'):
        return 'invalid source'
    if not report or not report['cleanup_ok']:
        return 'unverified'
    if report['status'] != 'passed' or report['exit_code'] != 0:
        if report['status'] != 'failed':
            return report['status']
        return 'recovery failed' if report['functional'] else 'functional failed'
    return 'checks passed' if report['functional'] and report['recovery'] else 'missing checks'


def audit():
    manifest = FOLDER/'manifest.json'
    if file_hash(manifest) != EXPECTED:
        raise ValueError('Manifest mismatch')
    frozen = json.loads(manifest.read_text())
    for name, digest in frozen['hashes'].items():
        if file_hash((CALIBRATION if name.endswith('.json') else ROOT)/name) != digest:
            raise ValueError('Changed input: '+name)
    for task in TASKS:
        if hashlib.sha256(prompt(task).encode('ascii')).hexdigest() != frozen['prompts'][task]:
            raise ValueError('Changed prompt: '+task)
    for seed in SEEDS:
        for task in TASKS:
            path = FOLDER / f'{seed}-{task}.json'
            if not path.exists():
                yield seed, task, 'pending', None
                continue
            row = json.loads(path.read_text(encoding='utf8'))
            if (row['seed'],row['task'],row['manifest']) != (seed,task,EXPECTED):
                raise ValueError('Receipt mismatch')
            if 'report' in row and row['report']['image'] != frozen['image']:
                raise ValueError('Runner image changed')
            yield seed,task,result(row),row


if __name__ == '__main__':
    for seed,task,status,row in audit():
        if row:
            print(seed,task,status,round(row.get('seconds',0),1),row.get('tokens','-'))
