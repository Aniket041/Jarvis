"""Check saved external evaluation receipts offline without executing generated code."""
import argparse
import json
from pathlib import Path
import re
from statistics import median

from check_external_engineering import REVISION, SEEDS, TASKS


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def audit(folder):
    manifest = read(folder / 'manifest.json')
    if (manifest['revision'] != REVISION or manifest['seeds'] != list(SEEDS)
            or manifest['tasks'] != list(TASKS) or not manifest['model_digest']):
        raise ValueError('Unexpected evaluation manifest')
    references = {}
    containers = set()
    scores = {}
    for seed in (None, *SEEDS):
        passed = []
        times = []
        for task in TASKS:
            path = folder / f'{seed or "reference"}-{task}.json'
            row = read(path)
            if row['task'] != task or row['seed'] != seed:
                raise ValueError(f'Incorrect receipt identity in {path}')
            if seed is not None:
                times.append(row['seconds'])
                if row['prompt'] != references[task]['prompt']:
                    raise ValueError(f'Prompt differs from reference in {path}')
                if row['reason'] == 'timeout' and 'execution' not in row and row['passed'] is False:
                    continue
            report = row['execution']
            if (report['cleanup_ok'] is not True or report['container'] in containers
                    or report['status'] not in ('passed', 'failed', 'timeout', 'output_limit')):
                raise ValueError(f'Invalid runner or cleanup record in {path}')
            containers.add(report['container'])
            count = row['expected_tests']
            if count < 1 or (seed is not None and count != references[task]['expected_tests']):
                raise ValueError(f'Incorrect suite size in {path}')
            marker = re.search(r'\nOK\n[0-9a-f]{32} (\d+)\n?\Z', report['output'])
            success = (report['status'] == 'passed' and report['exit_code'] == 0
                       and marker is not None and int(marker[1]) == count
                       and (seed is None or (row['reason'] == 'stop' and 0 <= row['seconds'] <= 180)))
            if row['passed'] is not success or (seed is None and not success):
                raise ValueError(f'Inconsistent result in {path}')
            if seed is None:
                references[task] = row
            if success:
                passed.append(task)
        if seed is not None:
            scores[seed] = dict(passed=passed, score=len(passed), median_seconds=round(median(times), 1))
    return dict(model=manifest['model'], reference_tests=sum(r['expected_tests'] for r in references.values()),
                containers_cleaned=len(containers), runs=scores,
                meets_score_target=all(run['score'] >= 9 for run in scores.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+')
    try:
        reports = [audit(folder) for folder in parser.parse_args().folders]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f'Cannot verify this run. {exc}')
    print(json.dumps(reports, indent=2))
