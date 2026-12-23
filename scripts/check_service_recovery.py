"""Run the two-service recovery scenario inside the existing bounded WSL guest."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.isolated_runner import run_script


def main():
    base = ROOT / 'benchmarks/m10/service_recovery'
    files = {name: (base / name).read_text() for name in ('inventory_service.py', 'order_service.py', 'check.py')}
    script = (
        "import os, pathlib, runpy, tempfile\nos.chdir(tempfile.mkdtemp(dir='/tmp'))\n"
        f"for name, source in {files!r}.items():\n    pathlib.Path(name).write_text(source)\n"
        "runpy.run_path('check.py')\n"
    )
    report = run_script(script)
    out = ROOT / '.cache/m10/service-recovery.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(report['status'], report['output'], 'cleanup:', report['cleanup_ok'])
    return int(report['status'] != 'passed' or not report['cleanup_ok'])


if __name__ == '__main__':
    raise SystemExit(main())
