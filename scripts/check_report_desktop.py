"""Run real Tk report controls against a disposable copy of the local sample."""
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import desktop, sample_report
from jarvis.chat import ChatSession
from jarvis.workspace import Workspace


def widgets(root):
    for child in root.winfo_children():
        yield child
        yield from widgets(child)


def scenario(root, workspace, session, entered, release):
    def button(label):
        return next((w for w in widgets(root) if isinstance(w, ttk.Button)
                     and w.winfo_ismapped() and w.cget('text') == label), None)

    def press(label):
        def ready():
            widget = button(label)
            return widget is not None and widget.instate(['!disabled'])
        yield ready
        widget = button(label)
        for axis in ('x', 'y'):
            start = getattr(widget, 'winfo_root' + axis)() - getattr(root, 'winfo_root' + axis)()
            size = 'winfo_width' if axis == 'x' else 'winfo_height'
            assert 0 <= start <= getattr(root, size)()-getattr(widget, size)(), label
        widget.invoke()

    entry = next(w for w in widgets(root) if isinstance(w, ttk.Entry))
    draft = 'My unsent draft'
    entry.insert(0, draft)
    root.geometry('780x540')
    yield from press('Projects')
    yield lambda: button('Send').instate(['!disabled'])
    assert entry.get() == draft
    assert any('/project new' in w.get('1.0', 'end') for w in widgets(root) if isinstance(w, tk.Text))
    entry.delete(0, 'end')
    entry.insert(0, '/project new Inventory')
    yield from press('Send')
    yield lambda: button('Send').instate(['!disabled'])
    assert session.workspace.active and (workspace/'projects'/session.workspace.active).is_dir()
    for command, expected in (
            ('memory decision Use SQLite', 'Saved memory #1'),
            ('memory find SQLite', 'decision: Use SQLite'),
            ('job plan brief', 'Nothing has run'),
            ('job approve 1', 'permission is off'),
            ('allow jobs 5', 'allow jobs for 5 minutes'),
            ('job approve 1', 'Job #1 queued'),
            ('resources', 'MiB disk')):
        entry.insert(0, '/project ' + command)
        yield from press('Send')
        yield lambda: button('Send').instate(['!disabled'])
        assert any(expected in w.get('1.0', 'end') for w in widgets(root) if isinstance(w, tk.Text)), command
    yield lambda: session.workspace.jobs.thread is None
    assert (workspace/'projects'/session.workspace.active/'job-1/tasks.json').is_file()
    entry.insert(0, draft)
    yield from press('Sample report')
    yield from press('By item')
    yield from press('Pause')
    yield from press('Resume')
    yield from press('One step')
    yield from press('Stop')
    yield lambda: session.pending_report is None and button('Stop') is None
    folder = workspace / 'data/sample-reports/item'
    assert (folder/'step-1.sha256').is_file() and not (folder/'sales.fods').exists()
    yield from press('Sample report')
    yield from press('By item')
    yield from press('Run remaining')
    yield entered.is_set
    yield from press('Stop')
    release.set()
    yield lambda: session.pending_report is None and button('Stop') is None
    assert not (folder/'sales.fods').exists()
    yield from press('Sample report')
    yield from press('By item')
    yield from press('Run remaining')
    yield lambda: session.pending_report is None and button('Stop') is None
    assert (folder/'report.md').is_file()
    assert not (folder.parent/'region').exists()
    assert '431.00' in session.history[-1]['content']
    assert entry.get() == draft
    assert not session.client.chat.called
    print('Desktop grouping, pause, resume, single step, stop, recovery and draft preservation passed')


def main():
    with tempfile.TemporaryDirectory(prefix='jarvis-report-desktop-') as tmp:
        workspace = Path(tmp)
        (workspace/'fixtures').mkdir()
        shutil.copyfile(sample_report.ROOT/'fixtures/sample_sales.html', workspace/'fixtures/sample_sales.html')
        session = ChatSession(client=Mock(), workspace=Workspace(workspace/'projects'))
        root = tk.Tk()
        entered, release = threading.Event(), threading.Event()
        publish = sample_report._publish

        def delayed(path, content, cancelled):
            if path.name == 'sales.fods' and not entered.is_set():
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('Stop timed out')
            return publish(path, content, cancelled)

        steps = scenario(root, workspace, session, entered, release)
        condition = lambda: True
        deadline = time.monotonic()+20
        failure = []

        def tick():
            nonlocal condition
            try:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Desktop check timed out')
                if condition():
                    condition = next(steps)
                root.after(120, tick)
            except StopIteration:
                root.destroy()
            except Exception as exc:
                failure.append(exc)
                root.destroy()

        root.after(400, tick)
        def turn(*args):
            return sample_report.report_turn(*args, root=workspace)
        with patch('tkinter.Tk', return_value=root), patch('jarvis.chat.report_turn', side_effect=turn):
            with patch.object(sample_report, '_publish', side_effect=delayed):
                desktop.run_desktop(session, Mock())
        if failure:
            raise failure[0]
        if steps.gi_frame is not None:
            raise RuntimeError('Window closed early')


if __name__ == '__main__':
    main()
