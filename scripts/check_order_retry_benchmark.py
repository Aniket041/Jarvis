"""Score a two-module development candidate inside the existing isolated runner."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.isolated_runner import run_script

FIXTURE = ROOT / 'benchmarks/m10/order_retry'


def evaluate(modules, checker="check.py"):
    files = dict(modules, **{'check.py': (FIXTURE / checker).read_text()})
    script = (
        'from pathlib import Path\nimport sys, runpy\n'
        "root = Path('/tmp/benchmark')\nroot.mkdir()\n"
        f'for name, source in {files!r}.items():\n'
        "    (root / name).write_text(source, encoding='utf-8')\n"
        "sys.path.insert(0, str(root))\nrunpy.run_path(str(root / 'check.py'))\n"
    )
    report = run_script(script)
    print(report['status'], report.get('output', '').strip(), flush=True)
    if not report.get('cleanup_ok'):
        raise RuntimeError('Benchmark guest cleanup failed')
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--concurrency', action='store_true')
    args = parser.parse_args()
    directory = args.candidate or FIXTURE
    modules = {name: (directory / name).read_text(encoding='utf-8-sig')
               for name in ('inventory.py', 'order_service.py')}
    if args.concurrency and not args.candidate:
        parser.error('--concurrency requires --candidate DIRECTORY')
    report = evaluate(modules, 'check_concurrency.py' if args.concurrency else 'check.py')
    if args.candidate:
        return int(report['status'] != 'passed')
    if report['status'] != 'failed' or 'Replay changed the original receipt' not in report['output']:
        raise RuntimeError('Starter did not fail the replay assertion')
    modules['inventory.py'] = modules['inventory.py'].replace(
        'self.stock = stock', 'self.stock = stock\n        self.receipts = {}')
    modules['order_service.py'] = """def submit(inventory, key, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('Invalid quantity')
    if key in inventory.receipts:
        previous, balance = inventory.receipts[key]
        if previous != quantity:
            raise ValueError('Conflicting quantity')
        return balance
    balance = inventory.reserve(quantity)
    inventory.receipts[key] = quantity, balance
    return balance
"""
    return int(evaluate(modules)['status'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())

