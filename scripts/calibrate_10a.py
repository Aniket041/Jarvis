"""Calibrate hidden checks without sending any prompts to a model."""
import hashlib
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.m10.heldout.contracts import TASKS
from benchmarks.m10.heldout.private import CHECKS, SETUP
from jarvis.isolated_runner import run_script

CACHE = ROOT / '.cache/m10'


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def suite_hashes():
    return {name: file_hash(ROOT / name) for name in (
        'benchmarks/m10/heldout/contracts.py', 'benchmarks/m10/heldout/private.py',
        'scripts/calibrate_10a.py', 'jarvis/isolated_runner.py', 'jarvis/execution_journal.py')}


def script(name, source, marker):
    _, _, normal, fault, setup = CHECKS[name]
    return (SETUP + setup + "\nc = types.ModuleType('candidate')\n"
            + f"exec({source!r},vars(c))\n"
            + "globals().update({k:v for k,v in vars(c).items() if k in ('publish','install')})\n"
            + normal + f"\nprint('{marker} functional', flush=True)\n"
            + fault + f"\nprint('{marker} recovery', flush=True)\n")


def run(name, source):
    marker = uuid.uuid4().hex
    report = run_script(script(name, source, marker))
    rows = report['output'].splitlines()
    report['functional'] = rows.count(marker + ' functional') == 1
    report['recovery'] = rows.count(marker + ' recovery') == 1
    return report


def main():
    if TASKS.keys() != CHECKS.keys() or len(TASKS) != 10:
        raise ValueError('Task mismatch')
    folder = CACHE / ('calibration-' + uuid.uuid4().hex)
    folder.mkdir()
    (folder / 'hashes.json').write_text(json.dumps(suite_hashes()), encoding='utf8')
    print(folder, flush=True)
    success = True
    for name in TASKS:
        for mode in ('reference1', 'reference2', 'defect'):
            defect = mode == 'defect'
            report = run(name, CHECKS[name][int(defect)])
            if not report['cleanup_ok']:
                raise RuntimeError('Unconfirmed cleanup')
            if defect:
                ok = (report['status'] == 'failed' and report['functional'] and not report['recovery']
                      and 'AssertionError' in report['output'])
            else:
                ok = report['status'] == 'passed' and report['functional'] and report['recovery']
            report['calibrated'] = ok
            (folder / f'{name}-{mode}.json').write_text(json.dumps(report), encoding='utf8')
            print(name, mode, ok, '' if ok else report['output'][-220:], flush=True)
            success &= ok
    return int(not success)


if __name__ == '__main__':
    raise SystemExit(main())
