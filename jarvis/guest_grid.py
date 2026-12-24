"""Read only the fixed B2 fixture via Windows UI Automation. No desktop input."""
from dataclasses import dataclass
import json
import subprocess

from .screen_plan import display_geometry
from .screen_simulation import evaluate_dry_run_commands


UNAVAILABLE = 'B2 accessibility provider unavailable'
AMBIGUOUS = 'Expected one visible spreadsheet grid'
WRONG_CELL = 'Could not verify B2 and its expected value'
CHANGED = 'Workbook window, display or B2 changed'
QUERY_SECONDS = 30  # Guest desktop allows 120s including up to 80s for Calc startup.
TIMED_OUT = 'B2 accessibility query timed out after 30 seconds'
NO_GRID = 'Calc exposed no visible UI Automation grid'
TREE_LIMIT = 'Calc accessibility scan reached the 500-control limit'
NO_VALUE = 'B2 does not expose the UI Automation value pattern'
NO_ITEM = 'B2 does not expose the UI Automation grid item pattern'
QUERY_FAILED = 'Calc accessibility provider failed during the grid query'
INVALID_REPLY = 'Invalid B2 accessibility response'
EXIT_ERRORS = {11: CHANGED, 12: AMBIGUOUS, 13: WRONG_CELL, 14: NO_GRID, 15: TREE_LIMIT,
               16: NO_VALUE, 17: NO_ITEM, 18: QUERY_FAILED,
               19: 'Calc accessibility bridge unavailable',
               20: 'Incomplete Calc accessibility tree',
               21: 'Neither UI Automation nor MSAA exposed a visible grid',
               22: 'Calc did not expose the IAccessible2 table interface'}
FAILURES = (UNAVAILABLE, TIMED_OUT, INVALID_REPLY, *EXIT_ERRORS.values())


class GridError(RuntimeError):
    pass


# Fixed query with numeric arguments only. Do not enumerate the desktop or the
# unbounded descendants of a spreadsheet. No workbook text crosses this pipe.
QUERY = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
function Bounds($node) {
    $r = $node.Current.BoundingRectangle
    @([int]$r.X,[int]$r.Y,[int]$r.Width,[int]$r.Height)
}
function Read-Cell {
$root = [Windows.Automation.AutomationElement]::FromHandle([IntPtr]$window)
if ($root.Current.ProcessId -ne $owner -or $root.Current.IsOffscreen -or !$root.Current.IsEnabled) { exit 11 }
$walk = [Windows.Automation.TreeWalker]::ControlViewWalker
$queue = New-Object System.Collections.Queue
$queue.Enqueue($root)
$remaining = 500
$grids = @()
while ($queue.Count) {
    $node = $queue.Dequeue()
    if ($node.Current.IsOffscreen -or !$node.Current.IsEnabled) { continue }
    if ($node.Current.ProcessId -ne $owner) { continue }
    $pattern = $null
    if ($node.TryGetCurrentPattern([Windows.Automation.GridPattern]::Pattern, [ref]$pattern)) {
        if ($pattern.Current.RowCount -ge 2 -and $pattern.Current.ColumnCount -ge 2) {
            $grids += $node
        }
        continue
    }
    $child = $walk.GetFirstChild($node)
    while ($null -ne $child) {
        if (--$remaining -le 0) { exit 15 }
        $queue.Enqueue($child)
        $child = $walk.GetNextSibling($child)
    }
}
if ($grids.Count -eq 0) {
    if (!$allowCalcBridge) { exit 14 }
    if ($null -ne $script:heldCell) { exit 11 }
    $script:usedBridge = $true
    Read-CalcTable
    return
}
if ($script:usedBridge) { exit 11 }
if ($grids.Count -ne 1) { exit 12 }
$sheet = $grids[0]
$grid = $sheet.GetCurrentPattern([Windows.Automation.GridPattern]::Pattern)
# Some virtualized grids allocate a different peer for every GetItem call.
# Re-read current properties from the original peer, including its parent.
if ($null -eq $script:heldCell) {
    $script:heldCell = $grid.GetItem(1,1)
}
$cell = $script:heldCell
if ($null -eq $cell -or $cell.Current.ProcessId -ne $owner -or $cell.Current.IsOffscreen -or
    !$cell.Current.IsEnabled -or $cell.Current.IsPassword) { exit 13 }
$itemPattern = $null
if (!$cell.TryGetCurrentPattern([Windows.Automation.GridItemPattern]::Pattern, [ref]$itemPattern)) { exit 17 }
$item = $itemPattern.Current
if ($item.Row -ne 1 -or $item.Column -ne 1 -or $item.RowSpan -ne 1 -or $item.ColumnSpan -ne 1 -or
    ![Windows.Automation.Automation]::Compare($sheet, $item.ContainingGrid)) { exit 13 }
$value = $null
if (!$cell.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$value)) { exit 16 }
if ($value.Current.Value -cne '42') { exit 13 }
@{window=@(Bounds $root); grid=@(Bounds $sheet); cell=@(Bounds $cell);
  gridId=@($sheet.GetRuntimeId()); cellId=@($cell.GetRuntimeId())} | ConvertTo-Json -Compress
}
try {
    Read-Cell
    Start-Sleep -Milliseconds 350
    Read-Cell
} catch { exit 18 }
"""


def _ints(values, low, high):
    if (not isinstance(values, list) or not low <= len(values) <= high
            or any(type(n) is not int or not -(2**31) <= n < 2**31 for n in values)):
        raise GridError(WRONG_CELL)
    return tuple(values)


def _contains(outer, inner):
    x, y, w, h = outer
    a, b, c, d = inner
    return x <= a < a+c <= x+w and y <= b < b+d <= y+h


@dataclass(frozen=True)
class CellEvidence:
    target: tuple
    geometry: tuple
    grid: tuple
    cell: tuple
    grid_id: tuple
    cell_id: tuple


def evidence(target, frame, record):
    if not isinstance(record, dict):
        raise GridError(WRONG_CELL)
    window, grid, cell = (_ints(record.get(k), 4, 4) for k in ('window', 'grid', 'cell'))
    grid_id, cell_id = (_ints(record.get(k), 1, 64) for k in ('gridId', 'cellId'))
    width, height, origin, dpi = display_geometry(frame)
    if not origin or window != (*origin, width, height) or type(dpi) is not int or dpi <= 0:
        raise GridError(CHANGED)
    if grid_id == cell_id or not _contains(window, cell) or not _contains(grid, cell):
        raise GridError(WRONG_CELL)
    return CellEvidence(target, display_geometry(frame), grid, cell, grid_id, cell_id)


def read_cell_pair(target, frame, *, calc_bridge=False):
    hwnd, pid, _ = target
    if any(type(value) is not int or value <= 0 for value in (hwnd, pid)):
        raise GridError(CHANGED)
    script = f'$window={hwnd}; $owner={pid};\n'
    if calc_bridge:
        from .guest_calc_access import BRIDGE
        script += '$allowCalcBridge=$true;\n' + BRIDGE
    script += QUERY
    try:
        result = subprocess.run(
            [r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
             '-NoProfile', '-NonInteractive', '-Command', script],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=QUERY_SECONDS)
        if result.returncode:
            raise GridError(EXIT_ERRORS.get(result.returncode, UNAVAILABLE))
        if len(result.stdout) > 4096:
            raise GridError(INVALID_REPLY)
        lines = result.stdout.splitlines()
        if len(lines) != 2:
            raise GridError(INVALID_REPLY)
        return tuple(evidence(target, frame, json.loads(line)) for line in lines)
    except subprocess.TimeoutExpired:
        raise GridError(TIMED_OUT) from None
    except (ValueError, RecursionError):
        raise GridError(INVALID_REPLY) from None
    except OSError:
        raise GridError(UNAVAILABLE) from None


def preview_cell(before, after):
    if not isinstance(before, CellEvidence) or before != after:
        raise GridError(CHANGED)
    width, height, (left, top), _ = before.geometry
    x, y, w, h = before.cell
    result = evaluate_dry_run_commands(
        f'click {x-left+w//2} {y-top+h//2}', frame_width=width, frame_height=height,
        context='Disposable Calc B2')
    if result.rejected or not result.posted_events or len(result.steps) != 1:
        raise GridError(WRONG_CELL)
    return result
