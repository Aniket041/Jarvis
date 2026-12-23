"""Run the fixed report task in throwaway folders with real process boundaries."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from xml.dom.minidom import parseString
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.sample_report import PAGE_HASH, run_report

SCRIPT = str(Path(__file__).resolve())
EXPECTED = [['Region', 'Units', 'Revenue (INR)'], ['East', '8', '185.75'],
            ['West', '9', '245.25'], ['Total', '17', '431.00']]


def verify_artifacts(folder):
    """Independent reader for the known rows, numeric cells and human-readable report."""
    spreadsheet = (folder / 'sales.fods').read_bytes()
    assert len(spreadsheet) <= 65536 and b'<!' not in spreadsheet
    with parseString(spreadsheet) as doc:
        rows = doc.getElementsByTagName('table:table-row')
        assert len(rows) == len(EXPECTED)
        for row_number, row in enumerate(rows):
            cells = row.getElementsByTagName('table:table-cell')
            assert len(cells) == 3
            for col, cell in enumerate(cells):
                text = cell.getElementsByTagName('text:p')[0].firstChild.data
                assert text == EXPECTED[row_number][col]
                if row_number and col:
                    assert cell.getAttribute('office:value-type') == 'float'
                    assert cell.getAttribute('office:value') == text
                assert not cell.hasAttribute('table:formula')
    text = (folder / 'report.md').read_text(encoding='utf-8').splitlines()
    assert text[0] == '# Sample sales by region'
    assert text[6:] == ['| ' + ' | '.join(values) + ' |' for values in EXPECTED[1:]]


def check_browser(root, page):
    chrome = Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
    # The only page available to this disposable profile is the fixed local input.
    assert hashlib.sha256(page.read_bytes().replace(b'\r\n', b'\n')).hexdigest() == PAGE_HASH
    proc = subprocess.run(
        [str(chrome), '--headless', '--dump-dom', '--user-data-dir=' + str(root/'profile'),
         '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-extensions',
         '--disable-background-networking', '--proxy-server=127.0.0.1:9', page.as_uri()],
        capture_output=True, check=True, timeout=40)
    table = proc.stdout.split(b'<table id="sales">', 1)[1].split(b'</table>', 1)[0]
    rows = ET.fromstring(b'<table>' + table + b'</table>').findall('./tbody/tr')
    assert len(rows) == 6 and sum(int(r[2].text) for r in rows) == 17


def child_task(mode):
    root = Path.cwd()
    if not root.name.startswith('jarvis-sample-') or root.parent != Path(tempfile.gettempdir()).resolve():
        raise ValueError('A temporary fixture directory is required.')
    if mode == 'delayed':
        time.sleep(1)
    def checkpoint(step):
        if mode == 'interrupt' and step == 2:
            raise SystemExit(42)
    outcome = run_report('region', root=root, checkpoint=checkpoint)
    if outcome.verified != 3:
        raise RuntimeError(outcome.describe())
    verify_artifacts(root/'data/sample-reports/region')


def exercise(case, browser):
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='jarvis-sample-') as tmp:
        root = Path(tmp).resolve()
        page = root / 'fixtures/sample_sales.html'
        page.parent.mkdir()
        if case == 'missing':
            failed = run_report('region', root=root)
            assert failed.verified == 0 and not (root/'data').exists()
        shutil.copyfile(ROOT/'fixtures/sample_sales.html', page)
        if browser and case == 'normal':
            check_browser(root, page)
        folder = root / 'data/sample-reports/region'
        def child(mode, code=0):
            result = subprocess.run([sys.executable, SCRIPT, '--child', mode], cwd=root, timeout=25)
            assert result.returncode == code
        if case == 'interrupt':
            child('interrupt', 42)
        if case == 'cancel':
            steps = []
            outcome = run_report('region', root=root, cancelled=lambda: len(steps) == 2,
                                 checkpoint=steps.append)
            assert outcome.verified == 2 and outcome.status == 'Stopped'
        if case in ('interrupt', 'cancel'):
            assert not (folder/'report.md').exists()
            before = (folder/'sales.fods').stat()
        child('delayed' if case == 'delayed' else 'normal')
        verify_artifacts(folder)
        if case in ('interrupt', 'cancel'):
            after = (folder/'sales.fods').stat()
            assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)
        assert len(list(folder.iterdir())) == 5
    print(case, 'verified', round(time.monotonic()-start, 2), 's', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--browser', action='store_true')
    parser.add_argument('--child', choices=('normal', 'delayed', 'interrupt'))
    args = parser.parse_args()
    if args.child:
        child_task(args.child)
    else:
        for case in ('normal', 'delayed', 'missing', 'cancel', 'interrupt'):
            exercise(case, args.browser)
