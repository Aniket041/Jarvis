"""Read-only preflight for the dedicated offline Windows test VM."""
import json
from pathlib import Path
import sys
import subprocess


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.windows_isolation import isolation_issues

VBOX = Path(r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
VM = 'Jarvis-Windows-Test'
VM_UUID = '9a324d13-2945-4c10-b6e7-e52ecda8c40c'
BASELINE = '39ef7450-47cf-4b5c-a4f6-48deefbc6d9a'


def check():
    result = subprocess.run(
        [str(VBOX), 'showvminfo', VM_UUID, '--machinereadable'],
        capture_output=True, text=True, check=True, timeout=15,
    )
    issues = isolation_issues(result.stdout, VM_UUID, BASELINE, 'poweroff')
    print(json.dumps({'vm': VM, 'baseline': BASELINE, 'issues': issues,
                      'scope': 'Configuration only. Restore the baseline before each execution.'}, indent=2))
    return bool(issues)


if __name__ == '__main__':
    raise SystemExit(check())

