"""Silent real-Tk checks: X minimizes, wake restores, explicit Stop exits."""
from pathlib import Path
import sys
import tkinter as tk
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis import handsfree

original_loop = handsfree.HandsFreeLoop
original_mainloop = tk.Tk.mainloop
state = {}
checks = []

def factory(*args, **kwargs):
    loop = original_loop(*args, **kwargs)
    state['loop'] = loop
    return loop

def widgets(parent):
    for widget in parent.winfo_children():
        yield widget
        yield from widgets(widget)

def mainloop(root, *args, **kwargs):
    def step(index=0):
        try:
            loop = state['loop']
            if index == 0:
                loop.lifecycle.handle('shut down my PC')
                loop.lifecycle.handle('confirm shutdown')
                root.tk.call(root.protocol('WM_DELETE_WINDOW'))
            elif index == 1:
                assert root.state() == 'iconic'
                assert loop.lifecycle.remaining() is None
                checks.append('X minimizes and cancels shutdown countdown')
                loop.emit('notice', 'Wake phrase detected. Wait for Yes and Awake, then speak.')
            elif index == 2:
                assert root.state() == 'normal'
                checks.append('Wake event restores window')
                root.tk.call(root.protocol('WM_DELETE_WINDOW'))
            elif index == 3:
                loop.emit('error', 'Test microphone error')
            elif index == 4:
                assert root.state() == 'normal'
                checks.append('Error restores controls')
                next(w for w in widgets(root) if w.winfo_class() == 'TButton' and w.cget('text') == 'Quit completely').invoke()
                checks.append('Explicit Stop requested')
                return
            root.after(250, lambda: step(index + 1))
        except Exception as exc:
            state['error'] = str(exc) or type(exc).__name__
            root.destroy()
    root.after(250, step)
    root.after(5000, root.destroy)
    original_mainloop(root, *args, **kwargs)

with patch.object(handsfree, 'HandsFreeLoop', side_effect=factory), \
     patch.object(tk.Tk, 'mainloop', mainloop), \
     patch.object(handsfree.HandsFreeLoop, 'run', side_effect=AssertionError('No microphone allowed')):
    handsfree._run_window(Mock(), listen=False)
assert not state.get('error'), state.get('error')
assert len(checks) == 4, checks
print('\n'.join(checks))
