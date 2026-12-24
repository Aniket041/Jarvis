"""Fixed Calc workbook preview for the disposable, offline Windows guest."""
import csv
from decimal import Decimal
import hashlib
import io
from pathlib import Path
import pkgutil
import re
import subprocess
import tempfile
import time
import uuid

from .freefall import KillSwitch
from .screen_plan import ControlPreview, display_geometry
from . import guest_grid

MSI = 'LibreOffice_26.8.3_Win_x86-64.msi'
SHA256 = '0e6918c273eabbdbbd800ee0dacbbf130a14c13c2e4cec861b06dd59e015bf94'
PACKAGE = Path(r'D:\calc.msi')
EXTRACTING = 'Extracting verified Calc package in guest'
STARTED = 'Windows Installer process started'
EXTRACTED = 'Calc extraction complete and launcher verified'
REPORT_START = 'Checking the fictional sales spreadsheet in Calc'
REPORT_OK = 'Calc export verified all rows, 17 units and INR 431.00'
REPORT_LIMIT = 90
REPORT_PROMPT = 'In the VM, sign in as JarvisTest and double-click Check Sales on the desktop'
LAUNCH_ACK = 'Guest desktop launcher started'
DESKTOP_TIMEOUT = 'Guest desktop check exceeded its processing time'
REPORT_ERRORS = ('Sample report preparation failed', 'Calc conversion unavailable',
                 'Calc conversion timed out before export', 'Calc exported unexpected sales data',
                 'Calc did not exit after creating an export', 'Calc produced no CSV file',
                 'Calc conversion returned a failure code', 'Sample workbook changed during export')
EXTRACT_SECONDS = 480
HOST_EXTRACT_SECONDS = EXTRACT_SECONDS + 10
TIMEOUT = f'Calc extraction exceeded {EXTRACT_SECONDS} seconds'
MISSING = 'Windows Installer finished without the expected Calc executable'
LAUNCH_ERROR = 'Windows Installer could not start'
INSTALL_ERRORS = {
    1601: 'Windows Installer service unavailable (1601)',
    1603: 'Windows Installer failed (1603)',
    1618: 'Another installation is running (1618)',
    1619: 'Windows Installer could not open the package (1619)',
    1625: 'Windows policy blocked the package (1625)',
    1632: 'Installer temporary folder unavailable (1632)',
    1639: 'Invalid Windows Installer arguments (1639)',
    3010: 'Installer requires a restart (3010)',
}
UNKNOWN_ERROR = 'Windows Installer returned an unexpected error'
MSI_FAILURES = {
    '1303': 'Insufficient folder permissions',
    '1309': 'Source file read failed',
    '1310': 'File write failed',
    '1311': 'Source cabinet missing',
    '1320': 'Destination path too long',
    '1334': 'File missing from cabinet',
    '1335': 'Cabinet unreadable',
    '1402': 'Cannot open registry key',
    '1606': 'Cannot access folder',
    '1925': 'Insufficient installation privileges',
    '2203': 'Cannot open installer database',
}
MSI_ACTIONS = ('CostFinalize', 'InstallValidate', 'InstallInitialize', 'InstallAdminPackage',
               'CreateFolders', 'InstallFiles', 'InstallFinalize', 'SetAdminInstallProperty')
DETAILS = {k: f'Windows Installer failed (1603) - {v} ({k})' for k, v in MSI_FAILURES.items()}
DETAILS.update({k: f'Windows Installer failed (1603) during {k}' for k in MSI_ACTIONS})
ERRORS = (TIMEOUT, MISSING, LAUNCH_ERROR, UNKNOWN_ERROR, *INSTALL_ERRORS.values(), *DETAILS.values())
PROMPT = 'In the VM, sign in as JarvisTest and double-click Check Calc on the desktop'
STAGES = ('Guest Python started', 'Package staged', PROMPT, 'Calc started',
          'Unique Calc workbook verified', 'Calc scroll preview passed',
          'B2 value 42 and cell preview verified', 'Workbook unchanged')
SALES_STAGES = (*STAGES[:2], REPORT_PROMPT, REPORT_START, REPORT_OK)
WORKBOOK = b'''<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 office:mimetype="application/vnd.oasis.opendocument.spreadsheet" office:version="1.3">
 <office:body><office:spreadsheet><table:table table:name="Preview">
 <table:table-row><table:table-cell office:value-type="string"><text:p>Item</text:p></table:table-cell>
 <table:table-cell office:value-type="string"><text:p>Quantity</text:p></table:table-cell></table:table-row>
 <table:table-row table:number-rows-repeated="100">
 <table:table-cell office:value-type="string"><text:p>Sample</text:p></table:table-cell>
 <table:table-cell office:value-type="float" office:value="42"><text:p>42</text:p></table:table-cell>
 </table:table-row></table:table></office:spreadsheet></office:body></office:document>'''


def verify(path):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != SHA256:
            raise ValueError('Calc package checksum mismatch')


def installer_failure(log):
    """Emit only known codes or action labels. Guest paths and raw logs stay in the VM."""
    action = None
    try:
        with log.open('rb') as stream:
            encoding = 'utf-16' if stream.read(2) in (b'\xff\xfe', b'\xfe\xff') else 'utf-8'
        with log.open(encoding=encoding, errors='replace') as stream:
            for line in stream:
                error = re.search(r'\bError (\d{4})\b', line)
                if error and error[1] in MSI_FAILURES:
                    return DETAILS[error[1]]
                match = re.search(r'Action ended [^\r\n]*?: (\w+)\. Return value 3\.', line)
                if not action and match and match[1] in MSI_ACTIONS:
                    action = match[1]
    except OSError:
        pass
    return DETAILS.get(action, INSTALL_ERRORS[1603])


def prepare(profile):
    verify(PACKAGE)
    target = profile / 'JarvisCalcPreview'
    target.mkdir()
    log = profile / 'JarvisCalcInstaller.log'
    print(EXTRACTING, flush=True)
    try:
        # Keep the installer's descendants off the VirtualBox guest output pipes.
        proc = subprocess.Popen([r'C:\Windows\System32\msiexec.exe', '/a', str(PACKAGE),
                                 '/qn', '/norestart', '/L*v', str(log), 'TARGETDIR=' + str(target)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:
        print(LAUNCH_ERROR, flush=True)
        raise
    print(STARTED, flush=True)
    try:
        code = proc.wait(timeout=EXTRACT_SECONDS)
    except subprocess.TimeoutExpired:
        print(TIMEOUT, flush=True)
        proc.kill()
        proc.wait(timeout=5)
        raise
    if code:
        message = installer_failure(log) if code == 1603 else INSTALL_ERRORS.get(code, UNKNOWN_ERROR)
        print(message, flush=True)
        raise RuntimeError('Calc extraction failed')
    if not (target / 'program' / 'scalc.exe').is_file():
        print(MISSING, flush=True)
        raise RuntimeError('Calc unavailable')
    print(EXTRACTED, flush=True)


def verify_export(data):
    """Compare every exported value to independent constants, including row order."""
    rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig')), strict=True))
    if len(rows) != 4 or rows[0] != ['Region', 'Units', 'Revenue (INR)']:
        raise ValueError('Invalid sales export')
    expected = [('East', 8, '185.75'), ('West', 9, '245.25'), ('Total', 17, '431.00')]
    for row, (name, units, revenue) in zip(rows[1:], expected, strict=True):
        if (len(row) != 3 or row[0] != name or row[1] != str(units)
                or not re.fullmatch(r'[0-9]{1,3}(?:[.,][0-9]{1,2})?', row[2])
                or Decimal(row[2].replace(',', '.')) != Decimal(revenue)):
            raise ValueError('Invalid sales row')


def check_report(profile):
    """Run only in the disposable guest after package verification and extraction."""
    from . import sample_report
    print(REPORT_START, flush=True)
    error = REPORT_ERRORS[0]
    try:
        # A timed-out office child can hold its private profile open until VM reset.
        # Preserve the actual conversion error if Windows refuses profile cleanup.
        with tempfile.TemporaryDirectory(prefix='jarvis-sales-', ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            (root / 'fixtures').mkdir()
            page = pkgutil.get_data('jarvis', 'sample_sales.html')
            if not page:
                raise ValueError('Missing sample')
            (root / 'fixtures/sample_sales.html').write_bytes(page)
            if sample_report.run_report('region', root=root).verified != 3:
                raise ValueError('Incomplete sales exercise')
            book = root / 'data/sample-reports/region/sales.fods'
            error = REPORT_ERRORS[1]
            command = [str(profile / 'JarvisCalcPreview/program/soffice.com'),
                       '-env:UserInstallation=' + (root / 'profile').as_uri(),
                       '--headless', '--norestore', '--nofirststartwizard',
                       '--convert-to', 'csv:Text - txt - csv (StarCalc):44,34,76,1,,1033,false,true,false',
                       '--outdir', str(root), str(book)]
            csv_file = root / 'sales.csv'
            try:
                subprocess.run(command, check=True, timeout=REPORT_LIMIT, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                error = REPORT_ERRORS[4 if csv_file.exists() else 2]
                raise
            except subprocess.CalledProcessError:
                error = REPORT_ERRORS[6]
                raise
            error = REPORT_ERRORS[5]
            with csv_file.open('rb') as stream:
                error = REPORT_ERRORS[3]
                data = stream.read(4097)
            if len(data) > 4096:
                raise ValueError('Oversized export')
            verify_export(data)
            error = REPORT_ERRORS[7]
            if sample_report.run_report('region', root=root, inspect_only=True).verified != 3:
                raise ValueError('Report changed')
    except Exception:
        print(error, flush=True)
        raise RuntimeError(error) from None
    print(REPORT_OK, flush=True)


def check(profile):
    from .guest_documents import observe
    folder = Path(tempfile.mkdtemp(prefix='jarvis-calc-'))
    marker = 'JarvisSheet' + uuid.uuid4().hex
    book = folder / (marker + '.fods')
    book.write_bytes(WORKBOOK)
    subprocess.Popen([str(profile / 'JarvisCalcPreview/program/scalc.exe'),
                      '-env:UserInstallation=' + (folder / 'profile').as_uri(),
                      '--norestore', '--nofirststartwizard', '--view', str(book)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(STAGES[3], flush=True)
    deadline = time.monotonic() + 80
    while time.monotonic() < deadline:
        current = observe(marker, None, calc=True)
        if current:
            break
        time.sleep(.5)
    else:
        raise RuntimeError('No unique Calc window')
    target, obs = current
    print(STAGES[4], flush=True)
    plan = ControlPreview(target, obs, 'Scroll down', KillSwitch())
    plan.confirm()
    time.sleep(.5)
    fresh = observe(marker, None, calc=True)
    if not fresh or not plan.advance(*fresh, lambda candidate: candidate != target):
        raise RuntimeError('Calc preview unavailable')
    print(STAGES[5], flush=True)
    try:
        pair = guest_grid.read_cell_pair(target, fresh[1].frame, calc_bridge=True)
        final = observe(marker, None, calc=True)
        if (not final or final[0] != target or display_geometry(final[1].frame) != plan.geometry
                or book.read_bytes() != WORKBOOK):
            raise guest_grid.GridError(guest_grid.CHANGED)
        guest_grid.preview_cell(*pair)
    except guest_grid.GridError as exc:
        if str(exc) in guest_grid.FAILURES:
            print(str(exc), flush=True)
        raise
    print(STAGES[6], flush=True)
    print(STAGES[7], flush=True)
