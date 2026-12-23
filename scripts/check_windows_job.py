"""Fixed Windows fixture for Job Object termination and child cleanup."""
import ctypes
from ctypes import wintypes
import os
from queue import Empty, Queue
import subprocess
import sys
import tempfile
from threading import Thread
from pathlib import Path


def read_ready(pipe, timeout=15):
    lines = Queue(maxsize=1)
    Thread(target=lambda: lines.put(pipe.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=timeout)
    except Empty as exc:
        raise TimeoutError('Fixture did not report readiness') from exc
    if not line:
        raise RuntimeError('Fixture exited before reporting readiness')
    return line


def check(interrupt=False):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)

    def api(name, result, *arguments):
        function = getattr(kernel, name)
        function.restype = result
        function.argtypes = arguments
        return function

    handle = wintypes.HANDLE
    dword = wintypes.DWORD
    boolean = wintypes.BOOL
    create = api('CreateJobObjectW', handle, ctypes.c_void_p, wintypes.LPCWSTR)
    assign = api('AssignProcessToJobObject', boolean, handle, handle)
    terminate = api('TerminateJobObject', boolean, handle, wintypes.UINT)
    close = api('CloseHandle', boolean, handle)
    open_process = api('OpenProcess', handle, dword, boolean, dword)
    wait = api('WaitForSingleObject', dword, handle, dword)
    set_info = api('SetInformationJobObject', boolean, handle, ctypes.c_int,
                   ctypes.c_void_p, dword)

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64),
            ('flags', dword), ('min_working_set', ctypes.c_size_t),
            ('max_working_set', ctypes.c_size_t), ('active_processes', dword),
            ('affinity', ctypes.c_size_t), ('priority', dword), ('scheduling', dword),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [('basic', BasicLimits), ('io', ctypes.c_uint64 * 6),
                    ('memory', ctypes.c_size_t * 4)]

    def checked(value):
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    with tempfile.TemporaryDirectory(prefix='jarvis-job-') as directory:
        gate = Path(directory) / 'go'
        # The trusted parent waits for assignment before it can create a child.
        parent_code = (
            'import pathlib, subprocess, sys, time\n'
            'gate = pathlib.Path(sys.argv[1])\n'
            'deadline = time.monotonic() + 10\n'
            'while not gate.exists():\n'
            '    if time.monotonic() >= deadline: sys.exit(2)\n'
            '    time.sleep(.02)\n'
            'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])\n'
            'print(child.pid, flush=True)\n'
            'child.wait()\n'
        )
        job = checked(create(None, None))
        child_handle = None
        parent = None
        assigned = False
        try:
            limits = ExtendedLimits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            checked(set_info(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
            parent = subprocess.Popen(
                [sys.executable, '-c', parent_code, str(gate)],
                stdout=subprocess.PIPE, text=True,
            )
            parent_handle = checked(open_process(0x101, False, parent.pid))
            try:
                checked(assign(job, parent_handle))
                assigned = True
            finally:
                close(parent_handle)
            gate.touch()
            child_pid = int(read_ready(parent.stdout))
            child_handle = checked(open_process(0x100000, False, child_pid))
            if wait(child_handle, 0) != 258:
                raise RuntimeError('Child was not running before cancellation')
            if interrupt:
                # An outer fixture owns the worker handle and terminates it after this signal.
                print(f'{parent.pid} {child_pid}', flush=True)
                parent.wait(timeout=35)
                raise RuntimeError('Controller did not interrupt the worker')
            checked(terminate(job, 77))
            if parent.wait(timeout=5) != 77 or wait(child_handle, 5000) != 0:
                raise RuntimeError('Job cancellation did not terminate both processes')
        finally:
            if assigned:
                terminate(job, 77)
            if child_handle:
                close(child_handle)
            if parent is not None:
                if parent.poll() is None:
                    parent.kill()
                parent.wait(timeout=5)
                parent.stdout.close()
            close(job)
    if Path(directory).exists():
        raise RuntimeError('Fixture directory was not removed')
    print('PASS: Windows Job Object stopped parent and child and removed fixture directory')


def check_recovery():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handles = []
    with tempfile.TemporaryDirectory(prefix='jarvis-job-recovery-') as directory:
        env = dict(os.environ, TEMP=directory, TMP=directory)
        worker = subprocess.Popen([sys.executable, __file__, '--worker'],
                                  stdout=subprocess.PIPE, text=True, env=env)
        try:
            pids = [int(value) for value in read_ready(worker.stdout, timeout=25).split()]
            if len(pids) != 2:
                raise RuntimeError('Worker did not report its two fixture processes')
            for pid in pids:
                process = kernel.OpenProcess(0x100000, False, pid)
                if not process:
                    raise ctypes.WinError(ctypes.get_last_error())
                handles.append(process)
                if kernel.WaitForSingleObject(process, 0) != 258:
                    raise RuntimeError('Fixture process exited before worker interruption')
            worker.kill()
            worker.wait(timeout=5)
            if any(kernel.WaitForSingleObject(process, 5000) != 0 for process in handles):
                raise RuntimeError('A fixture process survived abrupt worker termination')
        finally:
            if worker.poll() is None:
                worker.kill()
            worker.wait(timeout=5)
            worker.stdout.close()
            for process in handles:
                kernel.CloseHandle(process)
    print('PASS: abrupt Windows worker termination stopped both fixture processes')


if __name__ == '__main__':
    if os.name != 'nt':
        raise SystemExit('This fixture requires Windows')
    if sys.argv[1:] == ['--worker']:
        check(interrupt=True)
    else:
        check()
        check_recovery()
