"""Exercise real Tk countdown/cancel controls with fake time and NO OS shutdown.

No microphone, speaker or model calls. Does not change the normal listener.
"""
from pathlib import Path
import json
import sys
import tkinter as tk
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis import handsfree


def main():
    loop_factory = handsfree.HandsFreeLoop
    original_mainloop = tk.Tk.mainloop
    context = {}
    now = [0.0]
    shutdown = Mock(return_value='SIMULATION: shutdown dispatch observed. PC stays on.')
    results = []

    def factory(*args, **kwargs):
        loop = loop_factory(*args, **kwargs)
        loop.lifecycle.clock = lambda: now[0]
        loop.lifecycle.shutdown = shutdown
        context['loop'] = loop
        return loop

    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)

    def ui_mainloop(root, *args, **kwargs):
        root.title('JARVIS - SIMULATED shutdown test - PC stays on')
        lifecycle = context['loop'].lifecycle

        def button(label):
            return next(w for w in widgets(root) if w.winfo_class() == 'TButton' and w.cget('text') == label)

        def visible_countdown():
            return any(w.winfo_class() == 'TLabel' and 'PC SHUTDOWN IN' in str(w.cget('text'))
                       for w in widgets(root))

        def arm():
            lifecycle.handle('shut down my PC')
            assert '60 seconds' in lifecycle.handle('confirm shutdown')

        def check(name, assertion):
            assert assertion, name
            results.append({'check': name, 'passed': True})

        def step(index=0):
            try:
                if index == 0:
                    arm()
                elif index == 1:
                    check('Countdown label visible', visible_countdown())
                    button('Cancel shutdown').invoke()
                    now[0] += 61
                elif index == 2:
                    check('Button cancellation prevents dispatch and clears label', not shutdown.called and not visible_countdown())
                    arm()
                    lifecycle.handle('cancel shutdown')
                    now[0] += 61
                elif index == 3:
                    check('Spoken-command handler cancellation prevents dispatch', not shutdown.called)
                    arm()
                    button('Pause / mute').invoke()
                    now[0] += 61
                elif index == 4:
                    check('Pause cancellation prevents dispatch', not shutdown.called)
                    arm()
                    now[0] += 61
                elif index == 5:
                    check('Expiry reaches simulated backend exactly once', shutdown.call_count == 1)
                    now[0] += 61
                elif index == 6:
                    check('No repeat dispatch after expiry', shutdown.call_count == 1)
                    arm()
                    button('Quit completely').invoke()
                    return
                root.after(250, lambda: step(index + 1))
            except Exception as exc:
                results.append({'check': f'UI step {index}', 'passed': False, 'error': str(exc)})
                root.destroy()

        root.after(250, step)
        # Fail closed if the UI stalls: no real backend exists in this process.
        root.after(8000, root.destroy)
        original_mainloop(root, *args, **kwargs)
        check('Close cancels countdown', lifecycle.remaining() is None)
        now[0] += 61
        lifecycle.tick()
        check('No shutdown after UI close', shutdown.call_count == 1)

    session = Mock()
    with patch.object(handsfree, 'HandsFreeLoop', side_effect=factory), \
         patch.object(tk.Tk, 'mainloop', ui_mainloop), \
         patch('jarvis.lifecycle.subprocess.run', side_effect=AssertionError('OS execution forbidden')):
        handsfree._run_window(session, listen=False)
    path = ROOT / '.cache' / 'lifecycle-ui-check.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'simulation': True, 'results': results}, indent=2), encoding='utf-8')
    for row in results:
        print(row)
    return 0 if len(results) == 8 and all(row['passed'] for row in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
