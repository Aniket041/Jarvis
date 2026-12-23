"""Exercise the real guest file handoff and deadlines without starting Windows or Calc.

The launcher is inspected as text only. A separate test process publishes either
fixed fixture lines or a deliberately incomplete result in the temporary folder.
"""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import guest_calc as calc, guest_documents as documents


def child(case):
    launcher = Path('Check Sales.cmd' if case == 'late' else 'Check Calc.cmd')
    deadline = time.monotonic() + 10
    while not launcher.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError('Fixture launcher missing')
        time.sleep(.05)
    time.sleep(.1)
    token = launcher.read_text().split()[-1]
    if len(token) != 32 or not token.isalnum():
        raise RuntimeError('Unexpected test token')
    temp = Path(token + '.tmp')
    if case == 'late':
        time.sleep(80)
    with temp.open('x', encoding='ascii') as stream:
        if case == 'interrupt':
            stream.write('incomplete private data')
            return
        stages = calc.SALES_STAGES if case == 'late' else calc.STAGES
        for stage in stages[3:]:
            print(stage, file=stream, flush=True)
            if stage == calc.REPORT_START:
                time.sleep(65)
    temp.rename(temp.with_suffix('.result'))


def scenario(case):
    start = time.monotonic()
    sales = case == 'late'
    stages = calc.SALES_STAGES if sales else calc.STAGES
    with tempfile.TemporaryDirectory(prefix='jarvis-handoff-') as name:
        root = Path(name)
        proc = None
        if case != 'absent':
            proc = subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                                     '--child', case], cwd=root)
        log = io.StringIO()
        try:
            try:
                with redirect_stdout(log):
                    documents.relay(root, root, calc=True, sales=sales)
            except RuntimeError:
                if case not in ('absent', 'interrupt'):
                    raise
            else:
                if case in ('absent', 'interrupt'):
                    raise AssertionError('Incomplete handoff accepted')
            if proc is not None and proc.wait(timeout=5):
                raise RuntimeError('Fixture process failed')
        finally:
            if proc is not None and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)
        expected = [stages[2], calc.LAUNCH_ACK, *stages[3:]]
        if case == 'interrupt':
            expected = [calc.PROMPT, calc.LAUNCH_ACK, calc.DESKTOP_TIMEOUT]
        if case == 'absent':
            expected = [calc.PROMPT, documents.FAILURES[7]]
        if log.getvalue().splitlines() != expected or list(root.glob('*.cmd')) or list(root.glob('*.result')):
            raise AssertionError('Unexpected stage, stale launcher or result')
    print(case, 'passed', round(time.monotonic()-start, 2), 'seconds', flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        child(sys.argv[2])
    else:
        scenario('normal')
        if sys.argv[1:] == ['--deadlines']:
            for name in ('absent', 'interrupt', 'late'):
                scenario(name)
