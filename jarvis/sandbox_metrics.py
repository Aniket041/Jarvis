"""Read-only Windows host counters for a single VirtualBox runner."""
from dataclasses import dataclass
import os
import time

from .windows_runner import VM

QUERY = ("SELECT ProcessId,CreationDate,Name,WorkingSetSize,KernelModeTime,UserModeTime "
         "FROM Win32_Process WHERE ProcessId=")


@dataclass(frozen=True)
class Sample:
    identity: tuple
    timestamp: float
    cpu_seconds: float
    resident_mb: int
    gpu_percent: int | None = None


def gpu_peak(wmi, pid):
    """Busiest host GPU engine for this process. Engines may run concurrently."""
    prefix = f'pid_{pid}_'
    rows = wmi.ExecQuery(
        'SELECT Name,UtilizationPercentage FROM Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine '
        f"WHERE Name LIKE '{prefix}%'")
    values = [int(row.UtilizationPercentage) for row in rows
              if row.Name.startswith(prefix) and row.UtilizationPercentage is not None]
    return max((n for n in values if 0 <= n <= 100), default=None)


def sample(machine, wmi, *, gpu=False):
    # SessionPID is available even when Windows hides the VM command line.
    if machine.Id.lower() != VM:
        return None
    pid = machine.SessionPID
    if type(pid) is not int or pid <= 0:
        return None
    rows = list(wmi.ExecQuery(QUERY + str(pid)))
    if len(rows) != 1 or machine.SessionPID != pid:
        return None
    row = rows[0]
    if (row.ProcessId != pid or not row.CreationDate or
            row.Name.lower() not in ('virtualboxvm.exe', 'vboxheadless.exe')):
        return None
    timestamp = time.monotonic()
    usage = None
    if gpu:
        try:
            usage = gpu_peak(wmi, pid)
        except Exception:
            # An unsupported GPU provider must not suppress valid CPU or RAM.
            pass
        if machine.SessionPID != pid:
            return None
    return Sample((pid, row.CreationDate), timestamp,
                  (int(row.KernelModeTime)+int(row.UserModeTime))/10_000_000,
                  int(row.WorkingSetSize)//1048576, usage)


def cpu_percent(previous, current, cores):
    if not previous or not current or previous.identity != current.identity or not cores:
        return None
    elapsed = current.timestamp - previous.timestamp
    used = current.cpu_seconds - previous.cpu_seconds
    if elapsed <= 0 or used < 0:
        return None
    return min(100.0, 100 * used / (elapsed * cores))


def observe(stop, publish):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    wmi = vbox = None
    try:
        wmi = win32com.client.GetObject('winmgmts:root/cimv2')
        vbox = win32com.client.Dispatch('VirtualBox.VirtualBox')
        previous = None
        while not stop.wait(2):
            try:
                current = sample(vbox.FindMachine(VM), wmi, gpu=True)
            except pythoncom.com_error:
                # Session properties can be unavailable during boot or reset.
                current = None
            publish(current, cpu_percent(previous, current, os.cpu_count()))
            previous = current
    finally:
        del wmi, vbox
        pythoncom.CoUninitialize()
