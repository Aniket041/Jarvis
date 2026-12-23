"""Real Tk controls with a fake RAM source. No credentials, VirtualBox or user input."""
import argparse
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import sandbox_monitor as monitor


def descendants(parent):
    for child in parent.winfo_children():
        yield child
        yield from descendants(child)


def exercise(case):
    low = ['Low RAM. Free 402 MB more (4608 MB required)']
    readings = []
    errors = []
    root = tk.Tk()
    root.withdraw()
    started = time.monotonic()
    deadline = started + (630 if case == 'expire' else 45)

    def sample():
        count = len(readings)
        issues = low
        if case == 'recover' and count in (1, 3, 4, 5, 6):
            issues = []
        if case == 'blocked' and count:
            issues = ['Recovery required']
        readings.append((time.monotonic()-started, issues))
        return 'Synthetic resource test', issues

    def run():
        controls = {str(w.cget('text')): w for w in descendants(root) if 'text' in w.keys()}
        wait = controls['Wait to review']
        launch = controls['Review and run simulation']
        calc = next(w for text, w in controls.items() if text.startswith('Test Calc 26.8.3 B2'))
        stop = controls['Stop test']
        while wait.instate(['disabled']):
            yield
        assert launch.instate(['!disabled'])
        calc.invoke()
        wait.invoke()
        assert wait.instate(['disabled']) and launch.instate(['disabled'])
        assert calc.instate(['disabled']) and stop.cget('text') == 'Cancel wait'
        if case == 'cancel':
            stop.invoke()
        while stop.instate(['!disabled']):
            assert not prompt.called and not prepare.called
            yield
        assert calc.instate(['!disabled']) and stop.cget('text') == 'Stop test'
        if case == 'recover':
            assert len(readings) >= 5 and readings[-1][0] - readings[3][0] >= 5
            prompt.assert_called_once()
            assert 'B2' in prompt.call_args.args[1] and prompt.call_args.kwargs['show'] == '*'
            prepare.assert_called_once()
        else:
            prompt.assert_not_called()
            prepare.assert_not_called()
        if case == 'expire':
            assert time.monotonic()-started >= 600
        if case == 'blocked':
            assert launch.instate(['disabled'])
        launch_vm.assert_not_called()
        print(case, 'passed', len(readings), 'samples', round(time.monotonic()-started, 2),
              'seconds', flush=True)

    def close():
        for token in root.tk.splitlist(root.tk.call('after', 'info')):
            root.after_cancel(token)
        root.destroy()

    def tick():
        try:
            if time.monotonic() > deadline:
                raise TimeoutError(case)
            next(steps)
        except StopIteration:
            close()
        except Exception as exc:
            errors.append(exc)
            close()
        else:
            root.after(100, tick)

    with (tempfile.TemporaryDirectory() as tmp, patch('tkinter.Tk', return_value=root),
          patch.object(monitor, 'MARKER', Path(tmp)/'unused'),
          patch.object(monitor, 'HISTORY', Path(tmp)/'events'),
          patch.object(monitor.runner, 'CALC_MEDIA', Path(__file__)),
          patch.object(monitor, 'inspect_guest', side_effect=sample),
          patch.object(monitor, 'SimulationRequest', wraps=monitor.SimulationRequest) as prepare,
          patch('tkinter.simpledialog.askstring', return_value=None) as prompt,
          patch.object(monitor.runner, 'run_script', side_effect=AssertionError) as launch_vm):
        steps = run()
        root.after(100, tick)
        monitor.main()
        if errors:
            raise errors[0]
        if steps.gi_frame is not None:
            raise RuntimeError('Test window closed early')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--expiry', action='store_true', help='Also exercise the real ten-minute limit')
    args = parser.parse_args()
    for scenario in ('cancel', 'blocked', 'recover'):
        exercise(scenario)
    if args.expiry:
        exercise('expire')
