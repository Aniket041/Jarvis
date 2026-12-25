"""Run a selected review test in the dedicated, resettable Windows validation clone."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from .execution_journal import ExecutionJournal, ROOT
from .windows_isolation import isolation_issues

VBOX = Path(r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
VM = '35fcebdf-02b1-4ebd-8495-5d062b537d20'
SNAPSHOT_UUID = 'd60455ac-1de8-4a64-af46-83a6e27358e3'
SNAPSHOT_NAME = 'jarvis-runner-authenticated-baseline'
MEDIA = ROOT / '.cache/windows-vm/job-portable-recovery.iso'
MEDIA_HASH = '9af51e4bfb256d0ab34f1e629bd5c02a4069689a1eff8efe7682237b77e03296'


CALC_MEDIA = MEDIA.with_name('calc-runtime.iso')
CALC_MEDIA_HASH = '782b4c1494276f04583e1fe679a51a989c715848501c70ffd8a032d112cf9339'


def vbox(*args, timeout=90):
    result = subprocess.run([VBOX, *args], capture_output=True, text=True,
                            errors='replace', timeout=timeout)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f'VirtualBox {args[0]} exited {result.returncode}: {detail}')
    return result.stdout


def info():
    return vbox('showvminfo', VM, '--machinereadable')


def baseline():
    import re
    listing = vbox('snapshot', VM, 'list', '--machinereadable')
    # Child snapshots have matching numeric suffixes on their UUID and name.
    nodes = re.findall(r'^SnapshotUUID((?:-\d+)*)="([a-f0-9-]{36})"$', listing, re.M)
    matches = [suffix for suffix, uid in nodes if uid == SNAPSHOT_UUID]
    if (len(matches) != 1 or
            f'SnapshotName{matches[0]}="{SNAPSHOT_NAME}"' not in listing.splitlines()):
        raise ValueError('Provision the dedicated Windows runner snapshot before testing.')
    return SNAPSHOT_UUID


def restore(snapshot):
    current = info()
    if f'UUID="{VM}"' not in current.splitlines():
        raise RuntimeError('Runner identity mismatch.')
    if 'VMState="running"' in current.splitlines():
        vbox('controlvm', VM, 'poweroff')
    vbox('snapshot', VM, 'restore', snapshot, timeout=180)
    issues = isolation_issues(info(), VM, snapshot, 'poweroff')
    if issues:
        raise RuntimeError(', '.join(issues))


def verify_guest_identity(identity, notify):
    if identity.returncode:
        detail = identity.stderr.lower()
        if any(token in detail for token in (b'verr_authentication_failure', b'authentication failure',
                                             b'authentication failed', b'logon failure',
                                             b'failed to authenticate', b'wrong user name or password')):
            notify('Guest authentication failed. Check the JarvisTest password locally.')
        else:
            notify('Guest Control could not verify the Windows account')
    elif b'\\jarvistest' not in identity.stdout.lower() or b'S-1-5-32-544' in identity.stdout:
        notify('Unexpected guest identity or administrator membership')
    else:
        return
    raise RuntimeError('Standard-user guest login failed.')


def wait_for_service(cancel, notify):
    deadline = time.monotonic() + 240
    failures = 0
    while not cancel.is_set() and time.monotonic() < deadline:
        try:
            current = vbox('showvminfo', VM, '--machinereadable', timeout=12)
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            transient = isinstance(exc, subprocess.TimeoutExpired) or any(
                msg in str(exc).lower() for msg in ('object is not ready', 'session is not locked'))
            if not transient or failures >= 3:
                notify('VirtualBox status read failed')
                raise
            failures += 1
            notify('Temporary VirtualBox status error. Retrying read')
            cancel.wait(2)
            continue
        if 'GuestAdditionsFacility_VirtualBox System Service=50,' in current:
            return current
        cancel.wait(1)
    if not cancel.is_set():
        notify('Guest service startup timed out')
        raise RuntimeError('Guest Control service did not become active within four minutes.')


def reset_after_run(snapshot, notify):
    try:
        restore(snapshot)
    except (RuntimeError, subprocess.TimeoutExpired):
        # The headless process can release its session after poweroff returns.
        time.sleep(3)
        current = info().splitlines()
        if (f'UUID="{VM}"' not in current
                or f'CurrentSnapshotUUID="{snapshot}"' not in current
                or not {'VMState="aborted"', 'VMState="poweroff"'}.intersection(current)
                or baseline() != snapshot):
            raise
        notify('Retrying reset of stopped test clone')
        restore(snapshot)


def emergency_watch(request, finished, marker, cancel, notify):
    """Only active after startvm succeeds, under the owning execution lease."""
    while not request.wait(.1):
        if finished.is_set():
            return
    if request.is_set():
        cancel.set()
        try:
            current = vbox('showvminfo', VM, '--machinereadable', timeout=5).splitlines()
            required = {f'UUID="{VM}"', f'CurrentSnapshotUUID="{SNAPSHOT_UUID}"',
                        'VMState="running"'}
            if (not required.issubset(current) or marker.is_symlink()
                    or marker.read_text(encoding='ascii') != SNAPSHOT_UUID):
                notify('Emergency power-off refused. Check runner identity.')
                return
            vbox('controlvm', VM, 'poweroff', timeout=20)
            notify('Emergency power-off completed for the test clone')
        except (OSError, RuntimeError, subprocess.SubprocessError):
            notify('Emergency power-off failed. Checking reset.')
        return


def stage_test(path, dest, auth, password, cancel, notify, *, limit=90):
    """Copy once and keep Stop responsive even on a slow guest."""
    if cancel.is_set():
        return 'cancelled'
    command = [VBOX, 'guestcontrol', VM, 'copyto', *auth, str(path), dest]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            proc.stdin.write(password)
            proc.stdin.close()
            start = time.monotonic()
            delayed = False
            while proc.poll() is None:
                if cancel.wait(.2):
                    return 'cancelled'
                elapsed = time.monotonic() - start
                if elapsed >= limit:
                    notify(f'Guest file transfer timed out after {limit} seconds')
                    return 'stage_timeout'
                if elapsed >= 20 and not delayed:
                    notify(f'Still copying guest test ({limit} second limit)')
                    delayed = True
            return 'stage_failed' if proc.returncode else 'staged'
        finally:
            if proc.poll() is None:
                proc.kill()


class CalcWatch:
    """Bound extraction on the host even if the guest clock or installer stalls."""
    def __init__(self, notify):
        self.notify = notify
        self.started = None
        self.next_update = 30
        self.failure = None

    def checkpoint(self, stage):
        from . import guest_calc
        if stage == guest_calc.EXTRACTING:
            self.started = time.monotonic()
        elif stage == guest_calc.EXTRACTED:
            self.started = None

    def expired(self, output):
        from . import guest_calc
        started = self.started
        if started is None:
            return False
        lines = output.splitlines()
        elapsed = int(time.monotonic() - started)
        for error in guest_calc.ERRORS:
            if error.encode() in lines:
                self.failure = error
                return True
        if elapsed >= guest_calc.HOST_EXTRACT_SECONDS:
            self.failure = f'Host stopped Calc preparation after {guest_calc.HOST_EXTRACT_SECONDS} seconds'
            return True
        if elapsed >= self.next_update:
            self.notify(f'Waiting for Calc extraction ({elapsed} seconds elapsed)')
            self.next_update = elapsed + 30
        return False


def run_script(source, *, cancel, password, preflight=None, progress=lambda stage: None,
               guest_seconds=30, checkpoints=(), visible=False, emergency=None, desktop_wait=False,
               calc=False):
    if type(visible) is not bool:
        raise ValueError('Select visible or headless mode.')
    if type(guest_seconds) is not int or not 1 <= guest_seconds <= 90:
        raise ValueError('Invalid guest timeout.')
    if desktop_wait:
        if not visible:
            raise ValueError('Guest desktop requires a visible VM.')
        guest_seconds += 90
    if calc:
        if not desktop_wait or not preflight:
            raise ValueError('Calc requires monitored desktop approval.')
        from . import guest_calc
        # Budget separately for media verification, MSI extraction, interactive
        # launch and desktop work. A slow installer cannot consume the last two.
        guest_seconds = 90 + guest_calc.HOST_EXTRACT_SECONDS + 90 + 120 + 10
    def notify(stage):
        try:
            progress(stage)
        except Exception:
            # A disconnected monitor must never prevent snapshot cleanup.
            cancel.set()

    if len(source.encode()) > 200000:
        raise ValueError('Execution input exceeds 200 KB.')
    dvd, expected_hash = (CALC_MEDIA, CALC_MEDIA_HASH) if calc else (MEDIA, MEDIA_HASH)
    with dvd.open('rb') as media:
        if hashlib.file_digest(media, 'sha256').hexdigest() != expected_hash:
            raise ValueError('Windows runtime media hash mismatch.')
    with ExecutionJournal():
        snapshot = baseline()
        marker = ROOT / '.cache/execution/windows-active'
        if preflight:
            preflight()
            if cancel.is_set():
                raise ValueError('Cancelled before startup.')
        if marker.exists() and marker.read_text(encoding='ascii') != snapshot:
            raise ValueError('Windows recovery record differs from the current baseline.')
        marker.write_text(snapshot, encoding='ascii')
        report = dict(backend='windows', snapshot=snapshot, status='failed', cleanup_ok=False)
        finished = threading.Event()
        watcher = None
        try:
            notify('Restoring baseline')
            restore(snapshot)
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            notify('Starting isolated Windows')
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            vbox('startvm', VM, '--type', 'gui' if visible else 'headless', timeout=180)
            if emergency is not None:
                watcher = threading.Thread(target=emergency_watch,
                    args=(emergency, finished, marker, cancel, notify))
                watcher.start()
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            notify('Attaching verified runtime')
            vbox('storageattach', VM, '--storagectl', 'SATA', '--port', '1',
                 '--device', '0', '--type', 'dvddrive', '--medium', str(dvd))
            notify('Waiting for Windows guest service')
            current = wait_for_service(cancel, notify)
            if current is None:
                report['status'] = 'cancelled'
                return report
            issues = isolation_issues(current, VM, snapshot, 'running', str(dvd).replace(chr(92), chr(92) * 2))
            if issues:
                notify('Guest isolation check failed')
                raise RuntimeError(', '.join(issues))
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            notify('Checking standard user')
            auth = ['--username', 'JarvisTest', '--passwordfile', 'stdin']
            def guest(action, args, timeout):
                return subprocess.run([VBOX, 'guestcontrol', VM, action, *auth, *args],
                                      input=password, capture_output=True, timeout=timeout)
            identity = guest('run', ['--exe', r'C:\Windows\System32\whoami.exe',
                             '--wait-stdout', '--timeout', '90000', '--', '/all'], 100)
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            verify_guest_identity(identity, notify)
            notify('Staging guest test')
            dest = r'C:\Users\Public\jarvis-selected-test.py'
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'test.py'
                path.write_text(source, encoding='utf-8')
                staged = stage_test(path, dest, auth, password, cancel, notify)
                if staged != 'staged':
                    if cancel.is_set():
                        report['status'] = 'cancelled'
                    else:
                        report['failure_stage'] = staged
                        report['output'] = 'Guest test transfer failed before execution.'
                    return report
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            notify('Running guest test')
            if cancel.is_set():
                report['status'] = 'cancelled'
                return report
            command = [VBOX, 'guestcontrol', VM, 'run', *auth, '--exe',
                       r'D:\runtime\python.exe', '--wait-stdout', '--wait-stderr',
                       '--timeout', str(guest_seconds * 1000), '--', '-I', '-B', dest]
            with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT) as proc:
                output = bytearray()
                overflow = threading.Event()
                watch = CalcWatch(notify) if calc else None
                def drain():
                    pending = iter(checkpoints)
                    checkpoint = next(pending, None)
                    while block := proc.stdout.read1(4096):
                        remaining = 65536 - len(output)
                        output.extend(block[:remaining])
                        while checkpoint and checkpoint.encode() in output.splitlines():
                            if watch:
                                watch.checkpoint(checkpoint)
                            notify(checkpoint)
                            checkpoint = next(pending, None)
                        if len(block) > remaining:
                            overflow.set()
                reader = threading.Thread(target=drain, daemon=True)
                reader.start()
                try:
                    proc.stdin.write(password)
                    proc.stdin.close()
                    deadline = time.monotonic() + guest_seconds + 5
                    while proc.poll() is None:
                        if watch and not cancel.is_set() and watch.expired(output):
                            report['calc_failure'] = watch.failure
                            notify(watch.failure)
                            proc.kill()
                            break
                        if cancel.is_set() or overflow.is_set() or time.monotonic() >= deadline:
                            if not cancel.is_set() and not overflow.is_set():
                                notify('Guest time limit reached')
                            proc.kill()
                            break
                        time.sleep(.05)
                    proc.wait(timeout=5)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    reader.join(5)
                report['output'] = output.decode('utf-8', 'replace')
                # A fast installer failure can exit between polls. Check the drained output too.
                if watch and not cancel.is_set() and not watch.failure and watch.expired(output):
                    report['calc_failure'] = watch.failure
                    notify(watch.failure)
                if cancel.is_set():
                    report['status'] = 'cancelled'
                elif report.get('calc_failure'):
                    report['status'] = 'failed'
                elif proc.returncode == 0 and not overflow.is_set() and not reader.is_alive():
                    report['status'] = 'passed'
                    notify('Guest process exited successfully')
                else:
                    notify('Guest execution failed or exceeded its limits')
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            notify('Runner failure (' + type(exc).__name__ + ')')
            report['output'] = str(exc)
        finally:
            finished.set()
            if watcher is not None and watcher.ident is not None:
                watcher.join()
            if emergency is not None and emergency.is_set():
                report['status'] = 'emergency'
            notify('Resetting guest and checking isolation')
            if report['status'] == 'emergency':
                if marker.is_symlink() or marker.read_text(encoding='ascii') != snapshot:
                    raise RuntimeError('Runner ownership changed during emergency stop.')
                if f'CurrentSnapshotUUID="{snapshot}"' not in info().splitlines():
                    raise RuntimeError('Guest snapshot changed during emergency stop.')
            reset_after_run(snapshot, notify)
            marker.unlink()
            report['cleanup_ok'] = True
        return report

def ask_password():
    # A separate UI process also works when desktop chat runs on a worker thread.
    import sys
    prompt = (
        "import sys, tkinter as tk; from tkinter.simpledialog import askstring; "
        "r=tk.Tk(); r.withdraw(); r.attributes('-topmost', True); "
        "s=askstring('JARVIS Windows runner', 'JarvisTest guest password', show='*', parent=r); "
        "r.destroy(); sys.exit(1) if not s else sys.stdout.buffer.write(s.encode('utf-8'))"
    )
    python = ROOT / '.venv' / 'Scripts' / 'python.exe' if getattr(sys, 'frozen', False) else sys.executable
    result = subprocess.run([python, '-I', '-c', prompt], capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or not result.stdout:
        raise ValueError('Windows test canceled before login.')
    return result.stdout + b'\n'



def recover():
    with ExecutionJournal():
        marker = ROOT / '.cache/execution/windows-active'
        if not marker.exists():
            return 'No interrupted Windows run to recover.'
        snapshot = baseline()
        if marker.read_text(encoding='ascii') != snapshot:
            raise ValueError('Windows snapshot changed. Inspect the disposable clone before recovery.')
        restore(snapshot)
        marker.unlink()
        return 'Windows test clone restored. Rerun the interrupted test.'




