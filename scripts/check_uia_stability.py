"""Compare fresh UIA reads of one disposable fixture. Never log control names or IDs."""
from collections import Counter
import multiprocessing
from pathlib import Path
import sys
import time
import uuid
import win32con as wc
import win32gui as gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.freefall import WinUiaReader
from scripts.check_screen_documents import fixture, set_dpi_context


def measure(context, hold):
    set_dpi_context(context)
    title = 'JARVIS sample ' + uuid.uuid4().hex
    parent, child = multiprocessing.Pipe(duplex=False)
    proc = multiprocessing.Process(target=fixture, args=('sheet', title, child, context))
    proc.start()
    child.close()
    hwnd = None
    reader = None

    def owned():
        return bool(proc.is_alive() and hwnd and gui.IsWindow(hwnd)
                    and win32process.GetWindowThreadProcessId(hwnd)[1] == proc.pid
                    and gui.GetWindowText(hwnd) == title)

    try:
        if not parent.poll(10):
            raise TimeoutError('Fixture unavailable')
        pid, hwnd = parent.recv()
        if pid != proc.pid or not owned():
            raise RuntimeError('Fixture changed')
        time.sleep(.5)
        reader = WinUiaReader()
        prior = None
        mismatches = Counter()
        failed = 0
        for _ in range(41):
            if not owned():
                raise RuntimeError('Lost test fixture')
            left, top, right, bottom = gui.GetWindowRect(hwnd)
            # Diagnostic A/B. Keep references alive across reads without
            # reusing their properties, or release them before the new scan.
            refs = tuple(reader._live_elements) if hold else ()
            if not hold:
                reader._live_elements.clear()
            current = reader.read_window(hwnd, pid, frame_size=(right-left, bottom-top))
            del refs
            if current.truncated or not any(el.get('title') == 'Review' for el in current.elements.values()):
                raise RuntimeError('Incomplete control tree')
            def ancestry(node, path=()):
                path = (*path, node.control_type)
                yield node.native_token, path
                for nested in node.children:
                    yield from ancestry(nested, path)
            paths = dict(ancestry(reader._last_roots[0]))
            if prior and (prior.elements != current.elements or prior.native_tokens != current.native_tokens):
                failed += 1
                for key, row in current.elements.items():
                    if prior.elements.get(key) != row:
                        mismatches['properties-'+row['role']] += 1
                    if prior.native_tokens.get(key) != current.native_tokens.get(key):
                        path = paths.get(current.native_tokens.get(key), ())
                        mismatches['identity-'+row['role']+'-'+str(path)] += 1
            prior = current
            time.sleep(.05)
        print('DPI context', context, 'retain', hold, 'changed pairs', failed, '/ 40', dict(mismatches), flush=True)
        if failed:
            raise RuntimeError('Control identity or properties changed')
    finally:
        if reader:
            reader.close()
        parent.close()
        if owned():
            gui.PostMessage(hwnd, wc.WM_CLOSE, 0, 0)
        proc.join(5)
        if proc.is_alive():
            proc.terminate()
            proc.join(5)


if __name__ == '__main__':
    for context in (-1, -4):
        for retain in (False, True):
            measure(context, retain)
