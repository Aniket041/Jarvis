"""Bounded, mount-free Linux container execution; never execute source on Windows."""
import hashlib
import json
from pathlib import Path
import subprocess
import threading
import time
import uuid
from .execution_journal import ExecutionJournal

CLI = Path(r'C:\Program Files\WSL\wslc.exe')
IMAGE = 'docker.io/library/python@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90'
OUTPUT_LIMIT = 65536
_LOCK = threading.Lock()
BOOTSTRAP = '''import ctypes, os, resource
libc = ctypes.CDLL(None, use_errno=True)
if libc.prctl(38, 1, 0, 0, 0) != 0:
    raise RuntimeError('Cannot set no_new_privs')
assert os.getuid() == 65534
resource.setrlimit(resource.RLIMIT_AS, (134217728, 134217728))
assert resource.getrlimit(resource.RLIMIT_AS) == (134217728, 134217728)
assert resource.getrlimit(resource.RLIMIT_NPROC) == (8, 8)
'''


def command(name, owner=None):
    return [str(CLI), 'create', '--pull', 'never', '--name', name,
            '--label', 'jarvis.owner='+(owner or ExecutionJournal().owner),
            '--network', 'none', '--user', '65534:65534', '--cap-drop', 'ALL',
            '--cpus', '1', '--memory', '256M', '--shm-size', '8M',
            '--ulimit', 'nproc=8:8',
            '--ulimit', 'nofile=64:64', '--ulimit', 'fsize=1048576:1048576',
            '--ulimit', 'core=0:0', '--ulimit', 'cpu=15:15',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=32m',
            '--tmpfs', '/var/tmp:rw,nosuid,nodev,noexec,size=8m',
            '--tmpfs', '/run:rw,nosuid,nodev,noexec,size=1m',
            '-i', IMAGE, 'python', '-I', '-B', '-']


def run_script(source, *, cancel=None, timeout=30):
    """Internal API. A caller must supply reviewed inputs; no shell or network fallback.

    At most eight processes, each with a hard 128MiB address-space limit; physical
    RAM also capped at 256MiB. AS/NPROC bounds apply even when swap is available.
    This is Linux/stdlib only and does not verify Windows integration.
    """
    if not isinstance(source, str) or len(source.encode('utf-8')) > 200000:
        raise ValueError('Execution input exceeds 200 KB.')
    if not 0 < timeout <= 30:
        raise ValueError('Timeout must be between zero and 30 seconds.')
    if not CLI.is_file():
        raise RuntimeError('WSL container runtime unavailable; no host fallback.')
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError('An isolated run is already active.')
    journal = ExecutionJournal()
    try:
        journal.__enter__()
        journal.recover(CLI)
    except Exception:
        journal.__exit__()
        _LOCK.release()
        raise
    name = 'jarvis-run-' + uuid.uuid4().hex
    report = dict(container=name, image=IMAGE, input_sha256=hashlib.sha256(source.encode()).hexdigest(),
                  status='error', exit_code=None, output='', cleanup_ok=False)
    process = None
    buffer = bytearray()
    exceeded = threading.Event()
    worker = None
    writer = None
    try:
        if cancel is not None and cancel.is_set():
            report['status'] = 'cancelled'
            return report
        journal.save(name, 'creating')
        created = subprocess.run(command(name, journal.owner), capture_output=True, timeout=30)
        if created.returncode:
            report['output'] = created.stderr[:OUTPUT_LIMIT].decode('utf-8', 'replace')
            return report
        journal.save(name, 'created')
        process = subprocess.Popen([str(CLI), 'start', '-a', '-i', name],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        def read_output():
            while chunk := process.stdout.read1(4096):
                remaining = OUTPUT_LIMIT - len(buffer)
                buffer.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    exceeded.set()
        def write_input():
            try:
                process.stdin.write((BOOTSTRAP + source).encode('utf-8'))
                process.stdin.close()
            except (OSError, ValueError):
                pass
        worker = threading.Thread(target=read_output, daemon=True)
        writer = threading.Thread(target=write_input, daemon=True)
        worker.start()
        writer.start()
        deadline = time.monotonic() + timeout
        while True:
            if cancel is not None and cancel.is_set():
                report['status'] = 'cancelled'
                break
            if exceeded.is_set():
                report['status'] = 'output_limit'
                break
            if time.monotonic() >= deadline:
                report['status'] = 'timeout'
                break
            if process.poll() is not None:
                worker.join(2)
                report['exit_code'] = process.returncode
                report['status'] = 'output_limit' if exceeded.is_set() else ('passed' if process.returncode == 0 else 'failed')
                break
            time.sleep(.02)
    except (OSError, subprocess.SubprocessError) as exc:
        report['error'] = str(exc)
    finally:
        try:
            removed = subprocess.run([str(CLI), 'container', 'remove', '--force', name],
                                     capture_output=True, timeout=20)
            report['cleanup_ok'] = removed.returncode == 0
        except (OSError, subprocess.SubprocessError) as exc:
            report['cleanup_error'] = str(exc)
        if process is not None:
            try:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                for thread in (worker, writer):
                    if thread:
                        thread.join(2)
                for stream in (process.stdin, process.stdout):
                    if stream and not stream.closed:
                        stream.close()
            except (OSError, subprocess.SubprocessError) as exc:
                report['cleanup_ok'] = False
                report['cleanup_error'] = str(exc)
        report['output'] = buffer.decode('utf-8', 'replace') or report['output']
        try:
            if report['cleanup_ok']:
                journal.clear()
        except OSError as exc:
            report['cleanup_ok'] = False
            report['cleanup_error'] = str(exc)
        finally:
            if not report['cleanup_ok']:
                report['status'] = 'cleanup_failed'
            try:
                journal.__exit__()
            finally:
                _LOCK.release()
    return report
