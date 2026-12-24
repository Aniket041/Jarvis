"""Disposable server validation. Accept no user paths, scripts or connection strings."""
import json
from pathlib import Path
import subprocess
from time import perf_counter
from uuid import uuid4

from jarvis.isolated_runner import CLI

IMAGE = 'docker.io/library/postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325'


def manifest():
    return [f'{name}|{i}|1|{7*i+offset}' for name, offset in [('blue', 1), ('green', 2)]
            for i in range(1, 501)] + ['blue|1', 'green|1', 'green|2']


def run():
    name = 'jarvis-postgres-' + uuid4().hex
    args = [str(CLI), 'run', '--rm', '--name', name, '--pull', 'never', '--network', 'none',
            '--cap-drop', 'ALL', '--user', '70:70', '--cpus', '1', '--memory', '384M',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=192m,mode=1777',
            '--entrypoint', '/bin/sh', '-i', IMAGE, '-s']
    try:
        proc = subprocess.run(args, input=Path(__file__).with_suffix('.sh').read_text().encode(),
                              capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:
        subprocess.run([str(CLI), 'rm', '-f', name], timeout=15, check=False)
        raise
    if proc.returncode:
        # psql diagnostics may include the credential bootstrap statement.
        raise RuntimeError(f'Container check failed ({proc.returncode}). Diagnostics withheld.')
    start = perf_counter()
    lines = proc.stdout.decode().splitlines()
    begin = lines.index('START_RESTORE')
    end = lines.index('END_RESTORE')
    if lines[begin+1:end] != manifest():
        raise ValueError('Recovery manifest mismatch')
    seconds = float(lines[end+1]) + perf_counter() - start
    return dict(version=lines[end+2], recovered=1000, accounts=3, restore_ms=round(seconds*1000, 2),
                passed=seconds <= 5)


if __name__ == '__main__':
    for _ in range(3):
        result = run()
        print(json.dumps(result), flush=True)
        if not result['passed']:
            raise SystemExit(1)
