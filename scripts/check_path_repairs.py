"""Run saved repair receipts through the public tests and a separate edit suite."""
import argparse
import json
from pathlib import Path
import re
import uuid

from check_external_engineering import CACHE, ROOT, check, exercises
from tree_regressions import compare, evaluate


def path_score(report, count):
    if not report['cleanup_ok']:
        raise ValueError('Unconfirmed cleanup')
    if report['status'] == 'passed' and count == 30:
        return 30
    output = report['output']
    failed = re.findall(r'^(?:FAIL|ERROR): (test_\w+) ', output, re.M)
    if (report['status'] != 'failed' or 'Ran 30 tests in ' not in output
            or not failed or len(set(failed)) != len(failed) or len(failed) > 30):
        raise ValueError('Incomplete path suite')
    return 30 - len(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts', type=Path, nargs='+', help='Baseline first')
    args = parser.parse_args()
    folder = CACHE / ('path-repairs-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    _, target, _, tests, _ = next(item for item in exercises() if item[0] == 'zipper')
    extra = (ROOT / 'benchmarks/m10/engineering_eval/path_checks.py').read_text(encoding='utf8')
    for index, file in enumerate(args.receipts):
        source = json.loads(file.read_text(encoding='utf8'))['source']
        public, count = evaluate(target, source, tests)
        if not index:
            baseline = public
        result = compare(baseline, public, 14)
        paths, total = check(target, source, {'path_checks.py': extra})
        record = dict(receipt=str(file), comparison=result, public=public, paths=paths)
        dest = folder / f'{index}.json'
        dest.write_text(json.dumps(record, indent=2), encoding='utf8')
        score = path_score(paths, total)
        record.update(path_score=score, passed=bool(count == 14 and total == 30 and result['improved']))
        dest.write_text(json.dumps(record, indent=2), encoding='utf8')
        print(index, result['score'], score, record['passed'], flush=True)


if __name__ == '__main__':
    main()
