"""Compare receipt indexing on the predeclared late-key replay workload."""
import json
import re

from check_order_retry_benchmark import FIXTURE, ROOT, evaluate

LINEAR_SUBMIT = """def submit(inventory, key, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('Invalid quantity')
    with inventory.order_lock:
        for stored_key, previous_quantity, balance in inventory.receipts:
            if key == stored_key:
                if quantity != previous_quantity:
                    raise ValueError('Conflicting quantity')
                return balance
        balance = inventory.reserve(quantity)
        inventory.receipts.append((key, quantity, balance))
        return balance
"""


def main():
    keyed = {name: (FIXTURE / 'reviewed' / name).read_text()
             for name in ('inventory.py', 'order_service.py')}
    linear = {'inventory.py': keyed['inventory.py'].replace('self.receipts = {}', 'self.receipts = []'),
              'order_service.py': LINEAR_SUBMIT}
    times = {}
    for label, modules in [('linear', linear), ('keyed', keyed)]:
        for checker in ('check.py', 'check_concurrency.py', 'check_performance.py'):
            result = evaluate(modules, checker)
            if result['status'] != 'passed':
                raise RuntimeError(f'{label}: {checker} failed')
        times[label] = float(re.search(r'median_seconds=([\d.]+)', result['output']).group(1))
    times['speedup'] = times['linear'] / times['keyed']
    print(json.dumps(times))
    (ROOT / '.cache/m10/order_performance.json').write_text(json.dumps(times, indent=2))
    return int(times['speedup'] < 5)


if __name__ == '__main__':
    raise SystemExit(main())
