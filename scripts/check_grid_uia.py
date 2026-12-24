"""Opt-in Windows UIA check on a disposable read-only WPF grid. No real input."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
import uuid

import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.guest_grid import AMBIGUOUS, NO_GRID, GridError, WRONG_CELL, read_cell_pair, preview_cell


FIXTURE = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
$window = New-Object Windows.Window
$window.Title = $marker
$window.Width = 540
$window.Height = 310
$panel = New-Object Windows.Controls.StackPanel
for ($i=0; $i -lt $copies; $i++) {
$grid = New-Object Windows.Controls.DataGrid
$grid.IsReadOnly = $true
$grid.CanUserAddRows = $false
$grid.LayoutTransform = New-Object Windows.Media.ScaleTransform($factor, $factor)
$grid.ItemsSource = @([PSCustomObject]@{Item='Item';Quantity='Quantity'},
                      [PSCustomObject]@{Item='Sample';Quantity=$quantity})
if ($copies -eq 1) { $window.Content = $grid }
else { [void]$panel.Children.Add($grid) }
}
if ($copies -ne 1) { $window.Content = $panel }
$window.ShowDialog() | Out-Null
"""


def check(factor, quantity, copies=1, *, bridge=False):
    marker = 'JARVIS fixture ' + uuid.uuid4().hex
    if factor not in (1, 1.25, 1.5) or quantity not in ('42', '43') or copies not in (0, 1, 2):
        raise ValueError('Unsupported fixture')
    proc = subprocess.Popen(
        [r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
         '-NoProfile', '-NonInteractive', '-STA', '-Command',
         f"$marker='{marker}'; $factor={factor}; $quantity='{quantity}'; $copies={copies};" + FIXTURE],
        creationflags=subprocess.CREATE_NO_WINDOW)
    hwnd = None
    try:
        for _ in range(100):
            hwnd = win32gui.FindWindow(None, marker)
            if hwnd and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid:
                break
            if proc.poll() is not None:
                raise RuntimeError('Test window unavailable')
            time.sleep(.1)
        else:
            raise TimeoutError('Fixture did not start')

        def sample():
            if (not win32gui.IsWindowVisible(hwnd) or win32gui.GetWindowText(hwnd) != marker
                    or win32process.GetWindowThreadProcessId(hwnd)[1] != proc.pid):
                raise RuntimeError('Fixture lost')
            x, y, right, bottom = win32gui.GetWindowRect(hwnd)
            dpi = ctypes.windll.user32.GetDpiForWindow(wintypes.HWND(hwnd))
            frame = SimpleNamespace(origin=(x, y), width=right-x, height=bottom-y, dpi=dpi)
            return read_cell_pair((hwnd, proc.pid, marker), frame, calc_bridge=bridge)

        time.sleep(.8)
        if quantity == '43' or copies != 1:
            expected = {0: NO_GRID, 1: WRONG_CELL, 2: AMBIGUOUS}[copies]
            if bridge and copies == 0:
                from jarvis.guest_grid import EXIT_ERRORS
                expected = EXIT_ERRORS[21]
            try:
                sample()
            except GridError as exc:
                if str(exc) != expected:
                    raise
                print('Expected refusal:', expected)
                return
            raise AssertionError('Invalid B2 fixture was accepted')
        first, second = sample()
        print('Grid DPI', first.geometry[-1], 'layout scale', factor, preview_cell(first, second).summary())
        x, y = first.geometry[2]
        win32gui.SetWindowPos(hwnd, 0, x+25, y+20, 0, 0, 0x15)
        time.sleep(.3)
        moved, _ = sample()
        try:
            preview_cell(second, moved)
        except GridError:
            print('Moved grid rejected')
        else:
            raise AssertionError('Moved grid was accepted')
    finally:
        if proc.poll() is None:
            if hwnd and win32gui.IsWindow(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid:
                win32gui.PostMessage(hwnd, 0x10, 0, 0)
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    for scale in (1, 1.25, 1.5):
        check(scale, '42')
    check(1, '43')
    check(1, '42', copies=0)
    check(1, '42', copies=2)
    check(1, '42', copies=0, bridge=True)
