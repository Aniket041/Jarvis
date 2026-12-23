"""Live fixed-fixture acceptance for the internal container runner."""
import json
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.isolated_runner import run_script

def main():
    fixtures = [
        ('pass', 'assert 4 + 4 == 8\nprint("ok")', 'passed', 30),
        ('fail', 'assert 4 + 4 == 9', 'failed', 30),
        ('memory', 'bytearray(256 * 1024 * 1024)', 'failed', 30),
        ('output', 'while True: print("x" * 4096, flush=True)', 'output_limit', 30),
        ('timeout', 'import time\ntime.sleep(60)', 'timeout', 2),
        ('storage_exhaustion', '''import errno, pathlib
blocked = False
for index in range(48):
    try:
        pathlib.Path('/tmp/f'+str(index)).write_bytes(b'x' * 1048576)
    except OSError as exc:
        assert exc.errno == errno.ENOSPC, exc
        blocked = True
        break
assert blocked, 'tmpfs did not enforce capacity'
''', 'passed', 30),
        ('process_exhaustion', '''import errno, subprocess
children = []
blocked = False
try:
    for index in range(12):
        try: children.append(subprocess.Popen(['sleep', '30']))
        except OSError as exc:
            assert exc.errno == errno.EAGAIN, exc
            blocked = True
            break
    assert blocked, 'process cap did not apply'
finally:
    for child in children: child.kill()
    for child in children: child.wait()
''', 'passed', 30),
        ('boundary', '''import pathlib, socket, resource, os
assert resource.getrlimit(resource.RLIMIT_AS) == (134217728, 134217728)
assert resource.getrlimit(resource.RLIMIT_NPROC) == (8, 8)
assert os.getuid() == 65534
status = pathlib.Path('/proc/self/status').read_text()
assert 'NoNewPrivs:\\t1' in status
assert 'CapEff:\\t0000000000000000' in status
assert not pathlib.Path('/mnt/c').exists()
assert not pathlib.Path('/var/run/docker.sock').exists()
try:
    socket.create_connection(('1.1.1.1', 443), timeout=1)
except OSError: pass
else: raise AssertionError('network available')
for folder in ['/tmp', '/var/tmp', '/run', '/dev/shm']:
    stats = os.statvfs(folder)
    assert stats.f_blocks * stats.f_frsize <= 32 * 1024 * 1024
print('boundaries passed')
''', 'passed', 30),
    ]
    reports = []
    for name, source, expected, timeout in fixtures:
        report = run_script(source, timeout=timeout)
        report.update(fixture=name, expected=expected)
        reports.append(report)
        print(name, report['status'], 'cleanup', report['cleanup_ok'], flush=True)
    event = threading.Event()
    timer = threading.Timer(2, event.set)
    timer.start()
    try:
        report = run_script('import subprocess, time\nsubprocess.Popen(["sleep", "60"])\ntime.sleep(60)', cancel=event)
    finally:
        timer.cancel()
    report.update(fixture='cancel_with_child', expected='cancelled')
    reports.append(report)
    print('cancel_with_child', report['status'], 'cleanup', report['cleanup_ok'])
    target = ROOT / '.cache' / 'runner-acceptance.json'
    target.write_text(json.dumps(reports, indent=2), encoding='utf-8')
    return 0 if all(r['status'] == r['expected'] and r['cleanup_ok'] for r in reports) else 1

if __name__ == '__main__':
    raise SystemExit(main())
