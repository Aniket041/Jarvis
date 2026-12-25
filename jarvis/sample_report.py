"""Fixed local report exercise. Only the shipped fixture and two named reports are supported."""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time
import xml.etree.ElementTree as ET


# The standalone guest fixture ships without desktop path helpers.
import sys
if getattr(sys, 'frozen', False):
    from .paths import PROJECT_ROOT as ROOT
else:
    ROOT = Path(__file__).resolve().parents[1]
PAGE_HASH = '5d7806e82869c395f7eb38d934115185706bb008d832c7df19b0bcaca47e2a82'
STEPS = ('read sample sales', 'create spreadsheet', 'write report')
EXPECTED = {
    'region': (('East', 8, '185.75'), ('West', 9, '245.25')),
    'item': (('Folder', 4, '81.00'), ('Notebook', 3, '225.00'), ('Pen', 10, '125.00')),
}
TOTAL = ('Total', 17, '431.00')
NS = {prefix: f'urn:oasis:names:tc:opendocument:xmlns:{prefix}:1.0'
      for prefix in ('office', 'table', 'text')}


class ReportError(ValueError):
    pass


def _check_path(path):
    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
        raise ReportError('Linked report paths are not supported.')


def _read(path):
    _check_path(path)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ReportError('Expected a regular file.')
    with path.open('rb') as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise ReportError('Unexpected file size.')
    return data


def sample_page(root):
    directory = root / 'fixtures'
    _check_path(directory)
    data = _read(directory / 'sample_sales.html').replace(b'\r\n', b'\n')
    if hashlib.sha256(data).hexdigest() != PAGE_HASH:
        raise ReportError('The sample page changed. Check the original fixture.')
    return data


def aggregate(root, group):
    if group not in EXPECTED:
        raise ReportError('Choose item or region.')
    data = sample_page(root)
    # Only parse the pinned static table. Never load scripts, links or external resources.
    table = data[data.index(b'<table id="sales">'):data.index(b'</table>') + 8]
    rows = ET.fromstring(table).findall('./tbody/tr')
    result = {}
    for row in rows:
        region, item, quantity, price = [cell.text for cell in row.findall('td')]
        key = item if group == 'item' else region
        count, amount = result.get(key, (0, Decimal(0)))
        result[key] = count + int(quantity), amount + int(quantity) * Decimal(price)
    summary = tuple((name, count, f'{amount:.2f}') for name, (count, amount) in sorted(result.items()))
    total = ('Total', sum(c for c, _ in result.values()), f'{sum(a for _, a in result.values()):.2f}')
    if len(rows) != 6 or summary != EXPECTED[group] or total != TOTAL:
        raise ReportError('Unexpected sales totals.')
    return (*summary, total)


def workbook(group, rows):
    # FODS is a single XML spreadsheet. Prefixes are fixed without global registration.
    doc = ET.Element('office:document', {
        **{'xmlns:' + key: value for key, value in NS.items()},
        'office:version': '1.3', 'office:mimetype': 'application/vnd.oasis.opendocument.spreadsheet'})
    sheet = ET.SubElement(ET.SubElement(doc, 'office:body'), 'office:spreadsheet')
    table = ET.SubElement(sheet, 'table:table', {'table:name': 'Sales'})
    for i, cells in enumerate(((group.title(), 'Units', 'Revenue (INR)'), *rows)):
        row = ET.SubElement(table, 'table:table-row')
        for j, value in enumerate(cells):
            attrs = {'office:value-type': 'string'}
            if i and j:
                attrs = {'office:value-type': 'float', 'office:value': str(value)}
            cell = ET.SubElement(row, 'table:table-cell', attrs)
            ET.SubElement(cell, 'text:p').text = str(value)
    return ET.tostring(doc, encoding='utf-8', xml_declaration=True)


def read_workbook(data, group):
    try:
        doc = ET.fromstring(data)
        result = []
        for index, row in enumerate(doc.findall('.//table:table-row', NS)):
            cells = row.findall('table:table-cell', NS)
            values = [c.findtext('text:p', namespaces=NS) for c in cells]
            if index == 0:
                if values != [group.title(), 'Units', 'Revenue (INR)']:
                    raise ReportError('Unexpected spreadsheet header.')
                continue
            name, units, revenue = values
            for c, value in zip(cells[1:], (units, revenue)):
                if (c.get('{' + NS['office'] + '}value-type') != 'float' or
                        c.get('{' + NS['office'] + '}value') != value):
                    raise ReportError('Unexpected spreadsheet value.')
            result.append((name, int(units), revenue))
        if tuple(result) != (*EXPECTED[group], TOTAL):
            raise ReportError('Spreadsheet does not match the expected totals.')
        return result
    except (ET.ParseError, TypeError, ValueError) as exc:
        raise ReportError('Spreadsheet verification failed.') from exc


def report_text(group, rows):
    lines = [f'# Sample sales by {group}', '', 'Six sample orders. All amounts are in INR.', '',
             f'| {group.title()} | Units | Revenue (INR) |', '| --- | ---: | ---: |']
    lines.extend(f'| {label} | {units} | {amount} |' for label, units, amount in rows)
    return ('\n'.join(lines) + '\n').encode()


_PUBLISH_LOCK = threading.Lock()


def _publish(path, content, cancelled):
    """Publish complete bytes without replacing an existing file, even on a concurrent run."""
    _check_path(path)
    if not path.exists():
        scratch = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                scratch = Path(temp.name)
                temp.write(content)
                temp.flush()
                os.fsync(temp.fileno())
            if cancelled():
                return False
            try:
                os.link(scratch, path)
            except FileExistsError:
                pass
            except PermissionError:
                with _PUBLISH_LOCK:
                    if not path.exists():
                        os.replace(scratch, path)
                        scratch = None
        finally:
            if scratch is not None:
                scratch.unlink(missing_ok=True)
    if _read(path) != content:
        raise ReportError('Existing output differs. It was left untouched.')
    return True


@dataclass(frozen=True)
class Outcome:
    group: str
    verified: int
    status: str

    def describe(self):
        if self.verified == 3:
            return (f'Verified sales by {self.group}. 17 units, INR 431.00. '
                    f'Files are in data/sample-reports/{self.group}.')
        return (f'{self.status}. Verified {self.verified}/3. '
                f'Remaining steps include {", ".join(STEPS[self.verified:])}.')


def run_report(group, *, root=ROOT, cancelled=lambda: False, one_step=False,
               checkpoint=lambda step: None, inspect_only=False):
    """Reconcile existing outputs on every invocation. Marker files contain hashes only."""
    if group not in EXPECTED:
        raise ReportError('Unknown report group.')
    verified = 0
    try:
        if cancelled():
            return Outcome(group, 0, 'Stopped')
        root = Path(root)
        _check_path(root)
        rows = aggregate(root, group)
        folder = root
        for part in ('data', 'sample-reports', group):
            if cancelled():
                return Outcome(group, verified, 'Stopped')
            folder /= part
            _check_path(folder)
            if not inspect_only:
                folder.mkdir(exist_ok=True)
        for index, name in enumerate((None, 'sales.fods', 'report.md'), 1):
            if cancelled():
                return Outcome(group, verified, 'Stopped')
            marker = folder / f'step-{index}.sha256'
            _check_path(marker)
            recorded = marker.exists()
            if index == 1:
                digest = PAGE_HASH
            else:
                if index == 2:
                    content = workbook(group, rows)
                else:
                    data = _read(folder / 'sales.fods')
                    if data != workbook(group, rows):
                        raise ReportError('Spreadsheet changed since verification.')
                    content = report_text(group, read_workbook(data, group))
                digest = hashlib.sha256(content).hexdigest()
            receipt = (digest + '\n').encode()
            if recorded and _read(marker) != receipt:
                raise ReportError('Checkpoint mismatch. Review the test folder.')
            if inspect_only and not recorded:
                return Outcome(group, verified, 'Awaiting confirmation')
            if name:
                path = folder / name
                if recorded:
                    if not path.exists() or _read(path) != content:
                        raise ReportError('Previously verified output missing or changed. Review before retrying.')
                elif not _publish(path, content, cancelled):
                    return Outcome(group, verified, 'Stopped')
                if index == 2:
                    data = _read(path)
                    if data != content:
                        raise ReportError('Spreadsheet changed during verification.')
                    read_workbook(data, group)
            if not recorded:
                if cancelled():
                    return Outcome(group, verified, 'Stopped')
                if not _publish(marker, receipt, cancelled):
                    return Outcome(group, verified, 'Stopped')
                verified = index
                checkpoint(index)
                if one_step and index < 3:
                    return Outcome(group, verified, 'Paused')
            verified = index
        if not inspect_only:
            return run_report(group, root=root, inspect_only=True)
        return Outcome(group, verified, 'Complete')
    except FileNotFoundError:
        return Outcome(group, verified, 'Input or output missing. Restore it before retrying')
    except ReportError as exc:
        return Outcome(group, verified, str(exc).rstrip('.'))
    except OSError:
        return Outcome(group, verified, 'Local file operation failed. Check access and disk space')


@dataclass(frozen=True)
class Proposal:
    group: str
    expires: float
    paused: bool = False


def report_turn(text, pending, cancelled, *, root=ROOT, checkpoint=None):
    """Accept only a fixed exercise, never a file path or a model-selected task."""
    key = ' '.join(text.casefold().strip('.!? ').split())
    request = re.fullmatch(
        r'(?:(?:make|create|prepare|resume) (?:a |the )?)?sample (?:sales )?report(?: by (region|item))?', key)
    correction = re.fullmatch(r'(?:group|report) by (region|item)(?: instead)?', key)
    now = time.monotonic()
    if pending and now >= pending.expires:
        pending = None
    if request or (pending and correction) or key == 'resume report' and pending:
        group = ((request[1] or 'region') if request else
                 correction[1] if correction else pending.group)
        return (f'Read the bundled sample sales page, group by {group}, then verify a spreadsheet and '
                f'report in data/sample-reports/{group}. Existing files stay intact. '
                'Say confirm report for all remaining steps, next report step for one, or cancel.',
                Proposal(group, now+120))
    if pending and key in ('cancel', 'no', 'never mind', 'stop report', 'cancel report'):
        return 'Report stopped. Existing files are unchanged.', None
    if pending and key == 'pause report':
        return 'Report paused. Say resume report to review it again.', Proposal(pending.group, now+120, True)
    if key in ('confirm report', 'next report step', 'report status', 'resume report',
               'pause report', 'stop report', 'cancel report'):
        if not pending:
            return 'No current report. Ask for a sample sales report by region or item.', None
        if key == 'report status':
            return run_report(pending.group, root=root, inspect_only=True).describe(), pending
        if pending.paused:
            return 'Report paused. Say resume report first.', pending
        outcome = run_report(pending.group, root=root, cancelled=cancelled,
                             one_step=key == 'next report step', checkpoint=checkpoint or (lambda step: None))
        if outcome.status == 'Paused' and not cancelled():
            return outcome.describe() + ' Say next report step or confirm report.', pending
        return outcome.describe(), None
    return None, None
