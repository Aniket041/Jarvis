"""Host monitor for the dedicated Windows clone. Only a fixed simulation is offered."""
import base64
from contextlib import contextmanager
import hashlib
from datetime import datetime
import io
from pathlib import Path
from queue import Empty, Queue
import re
import threading
import time
import zipfile

from . import windows_runner as runner
from . import sandbox_metrics, guest_documents, guest_calc, guest_grid
from .windows_isolation import isolation_issues
from .resources import memory_mb

MARKER = runner.ROOT / '.cache/execution/windows-active'
HISTORY = MARKER.with_name('monitor.log')
PASS = 'JARVIS_SIMULATION_OK'
STAGES = ('Guest Python started', 'Package staged', 'Planner imported',
          'Preview simulated', 'Movement rejected', 'Stop verified')
FIXTURE = """
from types import SimpleNamespace as Obj
from jarvis.screen_plan import ButtonPreview, PlanError
from jarvis.freefall import KillSwitch, ElementTable
print('Planner imported', flush=True)
button = dict(title='Save', role='button', x=10, y=15, w=20, h=30)
table = ElementTable('uia', 1, 100, 80, {1: button})
obs = Obj(frame=Obj(width=100, height=80, captured_at=0), elements=table)
target = (12, 29, 'fixture')
for case in ('success', 'move', 'stop'):
    stop = KillSwitch()
    plan = ButtonPreview(target, obs, 'Save', stop)
    plan.confirm()
    obs.frame.captured_at = plan.confirmed_at + 1
    if case == 'move':
        button['x'] += 1
    if case == 'stop':
        stop.trigger('Stop')
    try:
        result = plan.advance(target, obs, lambda target: None)
    except PlanError:
        if case == 'success':
            raise
    else:
        if case != 'success' or not result.posted_events or result.steps[0].raw != 'click 20 30':
            raise RuntimeError('Unexpected simulation result')
    print({'success':'Preview simulated', 'move':'Movement rejected', 'stop':'Stop verified'}[case], flush=True)
print('JARVIS_SIMULATION_OK')
"""


def guest_source(*, documents=False, calc=False, sales=False, selection=False):
    # Code and, for Calc only, a hash-verified fictional sample. No user documents.
    root = Path(__file__).parent
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr('jarvis/__init__.py', '')
        files = [root/'screen_plan.py', root/'screen_simulation.py',
                 *sorted((root/'freefall').glob('*.py'))]
        if documents or calc:
            files.append(root/'guest_documents.py')
        if selection:
            if not documents or calc or sales:
                raise ValueError('Selection requires only a disposable Notepad draft.')
            files.append(root/'guest_selection.py')
        if calc:
            files.extend((root/'guest_calc.py', root/'guest_grid.py', root/'guest_calc_access.py'))
        if sales:
            from .sample_report import sample_page
            files.append(root/'sample_report.py')
            bundle.writestr('jarvis/sample_sales.html', sample_page(root.parent))
        for path in files:
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError('Unexpected source location.')
            bundle.write(path, 'jarvis/' + path.relative_to(root).as_posix())
    data = base64.b64encode(buffer.getvalue()).decode('ascii')
    args = 'calc=True, sales=True' if sales else f'calc={calc!r}'
    if selection:
        args = 'selection=True'
    fixture = (f"from jarvis.guest_documents import run\nrun({args})\nif len(sys.argv) == 1: print('JARVIS_SIMULATION_OK')"
               if documents or calc else FIXTURE)
    return f"""print('Guest Python started', flush=True)
import base64, sys, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    package = Path(tmp) / 'simulation.zip'
    package.write_bytes(base64.b64decode('{data}'))
    sys.path.insert(0, str(package))
    print('Package staged', flush=True)
    exec({fixture!r})
"""


def inspect_guest():
    raw = runner.vbox('showvminfo', runner.VM, '--machinereadable', timeout=12)
    fields = dict(re.findall(r'^(memory|cpus|VMState)="?([^"\r\n]+)"?$', raw, re.M))
    size, available = int(fields['memory']), memory_mb()
    issues = []
    if MARKER.exists():
        issues.append('Recovery required')
    if isolation_issues(raw, runner.VM, runner.SNAPSHOT_UUID, 'poweroff'):
        issues.append('Requires powered-off isolated baseline')
    if not runner.MEDIA.is_file():
        issues.append('Runtime media missing')
    if size <= 0:
        issues.append('Invalid VM memory allocation')
    elif available < size + 512:
        issues.append(f'Low RAM. Free {size + 512 - available} MB more ({size + 512} MB required)')
    return (f"{fields['VMState']}  |  {fields['cpus']} vCPUs  |  {size} MB guest RAM"
            f"  |  {available} MB available on host"), issues


class StartupBlocked(ValueError):
    pass


def memory_only(issues):
    return len(issues) == 1 and issues[0].startswith('Low RAM.')


def review_state(issues):
    if memory_only(issues):
        return 'normal', issues[0] + '  |  Review now. Startup waits up to 60 seconds.'
    if issues:
        return 'disabled', '  /  '.join(issues)
    return 'normal', 'Ready for approval'


class ReviewWait:
    """An idle resource watch. It cannot hold a credential or a run approval."""
    __slots__ = ('expires', 'ready_since')

    def __init__(self, now):
        self.expires = now + 600
        self.ready_since = None

    def observe(self, issues, now):
        if now >= self.expires:
            return 'expired'
        if issues:
            self.ready_since = None
            return 'waiting' if memory_only(issues) else 'blocked'
        if self.ready_since is None:
            self.ready_since = now
        return 'ready' if now - self.ready_since >= 5 else 'checking'


def require_ready(cancel=None, notify=None):
    deadline = time.monotonic() + 60
    while True:
        _, issues = inspect_guest()
        remaining = deadline - time.monotonic()
        if not issues:
            if remaining <= 0:
                raise StartupBlocked('Startup blocked. Memory check expired. Review again.')
            return
        if cancel is None or not memory_only(issues) or remaining <= 0:
            raise StartupBlocked('Startup blocked. ' + ' / '.join(issues))
        if notify:
            notify(issues[0] + ' Waiting for memory. Stop cancels.')
        if cancel.wait(min(remaining, 3)):
            raise StartupBlocked('Cancelled before VM startup.')


class SimulationRequest:
    """Single-use bundle and display choice for the local review dialog."""
    def __init__(self, visible, *, documents=False, calc=False, sales=False, selection=False):
        if any(type(option) is not bool for option in (visible, documents, calc, sales, selection)):
            raise ValueError('Invalid display mode')
        if sales and not calc:
            raise ValueError('Sales export requires Calc.')
        if documents and calc or (documents or calc) and not visible:
            raise ValueError('Choose one app with a visible guest desktop.')
        self._visible = visible
        self.documents = documents
        self.calc = calc
        self.sales = sales
        self.selection = selection
        self._reviewed_options = (visible, documents, calc, sales, selection)
        self._source = guest_source(documents=documents, calc=calc, sales=sales, selection=selection)
        self._lock = threading.Lock()
        self.digest = hashlib.sha256(self._source.encode()).hexdigest()

    def discard(self):
        with self._lock:
            self._source = None

    def consume(self):
        with self._lock:
            source, self._source = self._source, None
        options = (self._visible, self.documents, self.calc, self.sales, self.selection)
        if (not source or hashlib.sha256(source.encode()).hexdigest() != self.digest
                or any(a is not b for a, b in zip(options, self._reviewed_options, strict=True))):
            raise ValueError('This request is invalid or already used.')
        return source, self._visible


@contextmanager
def awake_for_test(notify, set_state=None):
    """On the dedicated monitor worker only. No display, away mode or power plan change."""
    import ctypes
    continuous, system_required = 0x80000000, 1
    if set_state is None:
        set_state = ctypes.windll.kernel32.SetThreadExecutionState
        set_state.argtypes = [ctypes.c_uint32]
        set_state.restype = ctypes.c_uint32
    previous = set_state(continuous | system_required)
    try:
        if not previous:
            notify('Idle sleep protection unavailable. Keep the PC awake during this test.')
        yield
    finally:
        if previous and not set_state(continuous | previous):
            notify('Idle sleep request will clear when the test worker exits.')


def run_check(password, cancel, notify, *, request, emergency=None):
    source, visible = request.consume()
    stages = guest_documents.STAGES if request.documents else STAGES
    if request.selection:
        from . import guest_selection
        stages = guest_selection.STAGES
    if request.calc:
        sequence = guest_calc.SALES_STAGES if request.sales else guest_calc.STAGES
        checks = (sequence[2], guest_calc.LAUNCH_ACK, *sequence[3:])
        stages = (*guest_calc.STAGES[:2], guest_calc.EXTRACTING, guest_calc.STARTED, guest_calc.EXTRACTED, *checks)
    report = runner.run_script(source, password=password, cancel=cancel, emergency=emergency,
                               preflight=lambda: require_ready(cancel, notify), progress=notify, guest_seconds=90,
                               checkpoints=stages, visible=visible, desktop_wait=request.documents or request.calc,
                               calc=request.calc)
    if not report['cleanup_ok']:
        return 'Recovery required'
    if report['status'] == 'emergency':
        return 'Emergency stop requested and guest reset'
    if report['status'] == 'cancelled':
        return 'Cancelled and reset'
    if report.get('failure_stage') == 'stage_timeout':
        return 'Guest copy timed out before test started. Guest reset.'
    if report.get('failure_stage') == 'stage_failed':
        return 'Guest copy failed before test started. Guest reset.'
    lines = report.get('output', '').splitlines()
    if request.calc and report.get('calc_failure'):
        return report['calc_failure'] + '. Guest reset.'
    if request.calc and (report['status'] != 'passed' or lines != [*stages, PASS]):
        for error in (*guest_calc.ERRORS, *guest_calc.REPORT_ERRORS, *guest_grid.FAILURES,
                      guest_calc.DESKTOP_TIMEOUT):
            if error in lines:
                return error + '. Guest reset.'
        if guest_documents.FAILURES[7] in lines:
            return 'Calc desktop launcher timed out. Guest reset.'
        if sequence[2] not in lines:
            return 'Calc guest preparation failed. Guest reset.'
        return 'Calc desktop verification failed. Guest reset.'
    if request.documents:
        if request.selection:
            for error in guest_selection.FAILURES:
                if error in lines:
                    return error + '. Guest reset.'
        if len(lines) <= 3 or lines[3] not in guest_documents.INVENTORY:
            return 'Guest document probe failed and guest reset'
        notify(lines.pop(3))
        if len(lines) > 4 and lines[4] in {'Waiting - ' + item for item in guest_documents.FAILURES}:
            notify(lines.pop(4))
        for failure in guest_documents.FAILURES:
            if failure in lines:
                return f'Guest document check failed and guest reset. {failure}.'
    if report['status'] == 'passed' and lines == [*stages, PASS]:
        return 'Selection verified and guest reset' if request.selection else 'Simulation passed and guest reset'
    return 'Simulation failed and guest reset'


def failure_alert(result, reason):
    if result in ('Cancelled and reset', 'Simulation passed and guest reset', 'Selection verified and guest reset',
                  'Emergency stop requested and guest reset'):
        return ''
    return result + ('\n' + reason if reason else '')


def main():
    import tkinter as tk
    from tkinter import simpledialog, ttk
    root = tk.Tk()
    root.title('JARVIS | Sandbox monitor - App checks')
    panel = ttk.Frame(root, padding=20)
    panel.pack(fill='both', expand=True)
    ttk.Label(panel, text='Windows sandbox', font=('Segoe UI', 17, 'bold')).pack(anchor='w')
    ttk.Label(panel, text='Jarvis-Runner-Validation   /   Offline guest tests').pack(anchor='w')
    documents = tk.BooleanVar(value=False)
    app_check = ttk.Checkbutton(panel, variable=documents,
        text='Test Notepad on a temporary guest file and check for Excel or Calc')
    app_check.pack(anchor='w', pady=5)
    calc = tk.BooleanVar(value=False)
    calc_check = ttk.Checkbutton(panel, variable=calc,
        text='Test Calc 26.8.3 B2 workbook and scroll preview (11B)')
    calc_check.pack(anchor='w', pady=5)
    sales = tk.BooleanVar(value=False)
    sales_check = ttk.Checkbutton(panel, variable=sales, text='Test Calc sales export only (11C)')
    sales_check.pack(anchor='w', pady=5)
    selection = tk.BooleanVar(value=False)
    selection_check = ttk.Checkbutton(panel, variable=selection,
        text='Live guest test only: select JARVIS in temporary Notepad and restore the caret',
        command=lambda: launch.configure(text='Review guest selection' if selection.get()
                                         else 'Review and run simulation'))
    selection_check.pack(anchor='w', pady=5)
    resources = tk.StringVar(value='Checking VirtualBox...')
    status = tk.StringVar()
    metrics = tk.StringVar(value='VM process idle')
    alert = tk.StringVar()
    for variable in (resources, metrics, status):
        ttk.Label(panel, textvariable=variable).pack(anchor='w', pady=4)
    ttk.Label(panel, textvariable=alert, foreground='#aa2034', wraplength=570).pack(anchor='w')
    events = tk.Text(panel, width=78, height=10, state='disabled', bg='#151827', fg='#dddfff')
    events.pack(fill='both', expand=True, pady=10)
    controls = ttk.Frame(panel)
    controls.pack(fill='x')
    queue = Queue()
    waiting = None
    reviewing = False
    cancel = threading.Event()
    emergency = threading.Event()
    busy = checking = False
    sampling = None
    reason = ''
    peak_ram = peak_cpu = peak_gpu = None

    def measure(token):
        def publish(sample, cpu):
            queue.put(('metrics', (token, sample, cpu)))
        try:
            sandbox_metrics.observe(token, publish)
        except Exception:
            queue.put(('unavailable', token))

    def log(event):
        line = datetime.now().isoformat(timespec='seconds') + '  ' + event + '\n'
        events.configure(state='normal')
        events.insert('end', line)
        events.see('end')
        events.configure(state='disabled')
        try:
            with HISTORY.open('a', encoding='utf-8') as stream:
                stream.write(line)
        except OSError:
            status.set('History unavailable')

    def worker(password, request):
        def notify(message):
            queue.put(('event', message))
        try:
            with awake_for_test(notify):
                result = run_check(password, cancel, notify, request=request, emergency=emergency)
        except StartupBlocked as exc:
            result = str(exc)
        except Exception as exc:
            result = 'Check failed or blocked (' + type(exc).__name__ + ')'
            if MARKER.exists():
                result += ' - recovery required'
        queue.put(('done', result))

    def set_choices(state):
        for widget in (display, app_check, calc_check, sales_check, selection_check):
            widget.configure(state=state)

    def clear_wait(message):
        nonlocal waiting
        waiting = None
        set_choices('normal')
        stop.configure(text='Stop test', state='disabled')
        alert.set(message)

    def start(*, wait=False):
        nonlocal busy, sampling, reason, peak_ram, peak_cpu, peak_gpu, waiting, reviewing
        if busy or waiting or reviewing or MARKER.exists():
            return
        visible = show_vm.get()
        if sum((documents.get(), calc.get(), sales.get(), selection.get())) > 1:
            alert.set('Select only one test per run.')
            return
        use_calc = calc.get() or sales.get()
        if use_calc and not runner.CALC_MEDIA.is_file():
            alert.set('Calc runtime DVD missing. See README for offline media preparation.')
            return
        if (documents.get() or use_calc or selection.get()) and not visible:
            alert.set('Select Show VirtualBox window for the desktop check.')
            return
        if wait:
            waiting = ReviewWait(time.monotonic())
            set_choices('disabled')
            launch.configure(state='disabled')
            defer.configure(state='disabled')
            stop.configure(text='Cancel wait', state='normal')
            alert.set('')
            status.set('Waiting for memory before review. No password requested or VM started.')
            return
        mode = 'Visible VirtualBox window' if visible else 'Headless VirtualBox'
        try:
            request = SimulationRequest(visible, documents=documents.get() or selection.get(),
                                        calc=use_calc, sales=sales.get(), selection=selection.get())
        except Exception:
            alert.set('Could not prepare the fixed simulation. Run blocked.')
            return
        task = 'Guest Notepad' if request.documents else 'Offline planner'
        details = ('Check for Excel and Calc and create Check Notepad.cmd on the guest desktop.\n'
                   'Sign in as JarvisTest inside the VM and double-click it when it appears.\n'
                   'This opens a temporary draft and previews typing and scrolling.'
                   if request.documents else 'Stage the planner and simulate Save, movement and Stop.')
        if request.calc:
            task = 'Guest Calc sales export' if request.sales else 'Guest Calc B2'
            details = ('Attach the verified read-only Calc DVD and extract LibreOffice 26.8.3 inside the guest.\n'
                       'Sign in as JarvisTest and double-click Check Calc.cmd when it appears.\n'
                       'Open a read-only sample workbook, read B2 with Windows UI Automation '
                       'and simulate scrolling and selecting B2.')
            if request.sales:
                details = ('Extract the verified Calc DVD inside the guest. Sign in as JarvisTest and '
                           'double-click Check Sales.cmd when it appears. This verifies the fictional '
                           'sales spreadsheet with a temporary headless CSV export.')
        boundary = 'No live desktop input, shared folders or guest network.'
        if request.selection:
            task = 'Guest Notepad live selection'
            details = ('Live action in the disposable guest. Check for Excel or Calc. Sign in as JarvisTest '
                       'and double-click Check Selection.cmd. Select JARVIS in a new temporary Notepad '
                       'draft, verify the selection, restore the caret and verify unchanged text. '
                       'User input or focus loss stops further changes.')
            boundary = 'No host input, saving, clipboard, shared folders or guest network.'
        scope = f'{task} | {mode} | SHA256 {request.digest}'
        reviewing = True
        try:
            secret = simpledialog.askstring('Approve disposable run',
                f'{mode} - one run only - bundle {request.digest[:12]}\n'
                f'Reset Jarvis-Runner-Validation. {details}\n'
                'If RAM is low, the VM waits up to 60 seconds and starts only when all checks pass.\n'
                'Read host performance counters and reset the clone after the test.\n'
                f'{boundary}\n'
                'Enter the JarvisTest guest password to approve once.', show='*', parent=root)
        finally:
            reviewing = False
        if not secret:
            request.discard()
            log('Approval cancelled - ' + scope)
            status.set('Review cancelled. Waiting for the next readiness check.')
            return
        busy = True
        alert.set('')
        reason = ''
        peak_ram = peak_cpu = peak_gpu = None
        metrics.set('Waiting for the dedicated VM process')
        sampling = threading.Event()
        threading.Thread(target=measure, args=(sampling,), daemon=True).start()
        set_choices('disabled')
        defer.configure(state='disabled')
        cancel.clear()
        emergency.clear()
        launch.configure(state='disabled')
        stop.configure(state='normal')
        log(('Approved guest selection - ' if request.selection else 'Approved fixed guest simulation - ') + scope)
        if request.selection:
            alert.set('In the guest, double-click Check Selection. Leave input idle while selection is checked.')
        elif request.documents:
            alert.set('Sign in as JarvisTest inside VirtualBox. Double-click Check Notepad when it appears.')
        if request.calc and not request.sales:
            alert.set('Sign in as JarvisTest inside VirtualBox. Wait for extraction, then double-click Check Calc.')
        if request.sales:
            alert.set('Sign in as JarvisTest inside VirtualBox. Wait for extraction, then double-click Check Sales.')
        threading.Thread(target=worker, args=(secret.encode() + b'\n', request)).start()

    def force_stop():
        if busy and not emergency.is_set():
            emergency.set()
            cancel.set()
            panic.configure(state='disabled')
            stop.configure(state='disabled')
            log('Emergency stop requested for the disposable VM only')

    def request_stop():
        if waiting:
            clear_wait('')
            status.set('Wait cancelled. No VM started.')
            return
        if busy and not cancel.is_set():
            cancel.set()
            stop.configure(state='disabled')
            log('Stop requested. Waiting for current operation and reset.')

    def refresh():
        try:
            data = inspect_guest()
        except Exception:
            data = ('Guest status unavailable', ['Check VirtualBox'])
        queue.put(('status', data))

    def poll():
        nonlocal busy, checking, reason, peak_ram, peak_cpu, peak_gpu
        try:
            while True:
                kind, value = queue.get_nowait()
                if kind == 'metrics':
                    token, sample, cpu = value
                    if token is not sampling or token.is_set():
                        continue
                    if sample is None:
                        metrics.set('Waiting for a unique VM process')
                        continue
                    peak_ram = max(peak_ram or 0, sample.resident_mb)
                    if cpu is not None:
                        peak_cpu = max(peak_cpu or 0, cpu)
                    usage = 'sampling' if cpu is None else f'{cpu:.1f}%'
                    gpu = sample.gpu_percent
                    if gpu is not None:
                        peak_gpu = max(peak_gpu or 0, gpu)
                    gpu_text = 'unavailable' if gpu is None else f'{gpu}%'
                    metrics.set(f'Host CPU {usage}  |  Resident RAM {sample.resident_mb} MB  |  GPU engine {gpu_text}')
                elif kind == 'unavailable':
                    if value is sampling and not value.is_set():
                        metrics.set('VM process counters unavailable')
                        log('VM process counters unavailable')
                elif kind == 'status':
                    checking = False
                    summary, issues = value
                    resources.set(summary)
                    if waiting:
                        if MARKER.exists():
                            clear_wait('Wait stopped because the runner is reserved.')
                            continue
                        now = time.monotonic()
                        phase = waiting.observe(issues, now)
                        if phase == 'ready':
                            clear_wait('')
                            status.set('Ready for local review')
                            start()
                        elif phase in ('expired', 'blocked'):
                            clear_wait('Wait expired. No VM started.' if phase == 'expired'
                                       else 'Wait stopped. Check the sandbox status.')
                            status.set(review_state(issues)[1])
                        else:
                            info = issues[0] if issues else 'Checking memory stability'
                            status.set(f'{info}  |  Review pending for up to {int(waiting.expires-now)}s')
                    elif not busy and not reviewing and not MARKER.exists():
                        state, message = review_state(issues)
                        status.set(message)
                        launch.configure(state=state)
                        defer.configure(state='normal' if memory_only(issues) else 'disabled')
                else:
                    log(value)
                    status.set(value)
                    if value == guest_calc.LAUNCH_ACK:
                        alert.set('Desktop check started. Leave the VM open for automatic reset.')
                    if value == 'Attaching verified runtime' and not emergency.is_set():
                        panic.configure(state='normal')
                    if value == 'Resetting guest and checking isolation' or kind == 'done':
                        panic.configure(state='disabled')
                        stop.configure(state='disabled')
                    if kind == 'event' and not reason and any(word in value.lower() for word in
                            ('failed', 'failure', 'could not', 'unexpected', 'time limit', 'timed out')):
                        reason = value
                    if kind == 'done':
                        sampling.set()
                        alert.set(failure_alert(value, reason))
                        cpu_text = 'unavailable' if peak_cpu is None else f'{peak_cpu:.1f}%'
                        gpu_text = 'unavailable' if peak_gpu is None else f'{peak_gpu}%'
                        summary = ('No VM process samples' if peak_ram is None else
                                   f'Peaks  |  Host CPU {cpu_text}  |  RAM {peak_ram} MB  |  GPU engine {gpu_text}')
                        metrics.set(summary)
                        log(summary)
                        busy = False
                        set_choices('normal')
                        stop.configure(state='disabled')
        except Empty:
            pass
        root.after(150, poll)

    def tick():
        nonlocal checking
        if busy or MARKER.exists():
            if waiting:
                clear_wait('Wait stopped because the runner is reserved.')
            launch.configure(state='disabled')
            defer.configure(state='disabled')
            resources.set(f'Runner reserved  |  {memory_mb()} MB available on host')
            if not busy:
                status.set('Another run is active or recovery is required')
        elif not checking and not reviewing:
            checking = True
            threading.Thread(target=refresh, daemon=True).start()
        root.after(5000, tick)

    launch = ttk.Button(controls, text='Review and run simulation', command=start, state='disabled')
    launch.pack(side='left')
    defer = ttk.Button(controls, text='Wait to review', command=lambda: start(wait=True), state='disabled')
    defer.pack(side='left', padx=(6, 0))
    show_vm = tk.BooleanVar(value=True)
    display = ttk.Checkbutton(controls, text='Show VirtualBox window', variable=show_vm)
    display.pack(side='left', padx=12)
    panic = tk.Button(controls, text='Emergency stop VM', command=force_stop,
                      state='disabled', bg='#a91e34', fg='white', disabledforeground='#e6bfc5')
    panic.pack(side='right', padx=6)
    stop = ttk.Button(controls, text='Stop test', command=request_stop, state='disabled')
    stop.pack(side='right')
    root.protocol('WM_DELETE_WINDOW', lambda: request_stop() if busy else root.destroy())
    tick()
    poll()
    root.mainloop()


if __name__ == '__main__':
    main()
