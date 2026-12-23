"""Verify the concurrency checker against a known race before accepting the fix."""
import json
import uuid

from check_order_retry_benchmark import FIXTURE, ROOT, evaluate


def main():
    path = ROOT / '.cache/m10' / f'order-acceptance-{uuid.uuid4().hex}.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    reports = {}
    print(path, flush=True)
    for label in ('concurrency_starter', 'reviewed'):
        modules = {name: (FIXTURE / label / name).read_text(encoding='utf8')
                   for name in ('inventory.py', 'order_service.py')}
        report = evaluate(modules, 'check_serial.py')
        reports[label] = report
        path.write_text(json.dumps(reports, indent=2), encoding='utf8')
        if label == 'concurrency_starter':
            if report['status'] != 'failed' or 'AssertionError: Duplicate debit' not in report['output']:
                raise RuntimeError('Negative control did not reproduce the expected race')
        elif report['status'] != 'passed' or report['output'].count('PASS ') != 4:
            raise RuntimeError('Reviewed implementation did not pass every workload')


if __name__ == '__main__':
    main()
