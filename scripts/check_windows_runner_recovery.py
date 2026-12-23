"""Exercise cold-boot cancellation and host-worker recovery on the disposable clone."""
import subprocess
import sys
import threading
import time
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import windows_runner as runner
from jarvis.code_review import CodeReview

marker = runner.ROOT / '.cache/execution/windows-active'


def verify_baseline():
    issues = runner.isolation_issues(runner.info(), runner.VM, runner.SNAPSHOT_UUID, 'poweroff')
    if issues or marker.exists():
        raise RuntimeError(f'Runner cleanup incomplete: {issues}')


def check(interrupt):
    verify_baseline()
    scratch = TemporaryDirectory()
    ready = Path(scratch.name) / 'mounted'
    worker = subprocess.Popen([sys.executable, __file__, '--worker', str(ready)], stdin=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 120
        while not ready.exists():
            if worker.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('Guest media attachment was not observed.')
            time.sleep(.1)
        if interrupt:
            worker.kill()
        else:
            worker.stdin.write(b'cancel\n')
            worker.stdin.flush()
        code = worker.wait(timeout=120)
        if interrupt:
            if not marker.exists():
                raise RuntimeError('Missing interruption journal.')
            print(CodeReview(None).command('recover --windows'), flush=True)
        elif code:
            raise RuntimeError('Cancellation fixture failed.')
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait(timeout=10)
        worker.stdin.close()
        scratch.cleanup()
    verify_baseline()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        cancel = threading.Event()
        real_command = runner.vbox
        def observe(*args, **kwargs):
            output = real_command(*args, **kwargs)
            if args[0] == 'storageattach':
                Path(sys.argv[2]).touch()
                if sys.stdin.buffer.readline().strip() == b'cancel':
                    cancel.set()
            return output
        with patch.object(runner, 'vbox', side_effect=observe):
            result = runner.run_script('pass', cancel=cancel, password=b'')
        if result['status'] != 'cancelled' or not result['cleanup_ok']:
            raise SystemExit(f'Unexpected result: {result}')
    else:
        check(False)
        print('PASS: cancellation restored the powered-off baseline.', flush=True)
        check(True)
        print('PASS: interrupted host worker recovered through /code recover --windows.')

