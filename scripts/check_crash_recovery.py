"""Terminate only a spawned fixture host, then recover its owned container."""
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.execution_journal import ExecutionJournal
from jarvis.isolated_runner import CLI, run_script

with ExecutionJournal() as journal:
    journal.recover(CLI)
child = subprocess.Popen([sys._base_executable, '-c', 'from jarvis.isolated_runner import run_script; run_script("import time; time.sleep(60)")'], cwd=ROOT)
try:
    deadline = time.monotonic()+15
    while time.monotonic() < deadline:
        path = ROOT / '.cache/execution/active.json'
        if path.exists():
            data = json.loads(path.read_text())
            if data.get('pid') == child.pid and data.get('phase') == 'created':
                break
        if child.poll() is not None:
            raise RuntimeError('Fixture exited before crash test')
        time.sleep(.1)
    else:
        raise RuntimeError('Fixture did not reach created state')
    time.sleep(.5)
    child.kill()
    child.wait(5)
    with ExecutionJournal() as journal:
        message = journal.recover(CLI)
    result = run_script('print("post-crash run passed")')
    assert result['status'] == 'passed' and result['cleanup_ok'], result
    (ROOT / '.cache/crash-recovery-acceptance.json').write_text(json.dumps({'recovery': message, 'next_run': result}, indent=2))
    print(message)
    print('New run passed after fixture-host termination and recovery.')
finally:
    if child.poll() is None:
        child.kill()
        child.wait(5)
    with ExecutionJournal() as journal:
        journal.recover(CLI)
