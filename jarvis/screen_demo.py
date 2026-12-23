"""Read-only capture of the synthetic test window or an explicitly selected Chrome window."""

import asyncio
import base64
import ctypes
import hashlib
from dataclasses import dataclass, replace
from pathlib import Path
import subprocess
import os
import queue
import re
import struct
import sys
import threading
import time
import zlib

from .freefall import KillSwitch
from .screen_guide import MAX_GUIDE_CONTEXT_CHARS, ScreenGuide, ScreenGuideError
from .screen_voice import VoiceQuestion, VoiceUpdate
from .screen_plan import ControlPreview, NumberedButtons, PlanError, last_input_tick, number_command
from .screen_sequence import Sequence, build_sequence
from .screen_simulation import PREVIEW_ROUTES

DEMO_WINDOW_TITLE = 'JARVIS Screen Demo - Test Window'
CAPTURE_INTERVAL_SECONDS = 1.0
MAX_CAPTURE_WIDTH = 1920
MAX_CAPTURE_HEIGHT = 1080
MAX_OCR_TEXT_CHARS = 1000
SYNTHETIC_TARGET_LABEL = 'Synthetic test window'
FRAME_GATE_COLUMNS = 256
FRAME_GATE_ROWS = 160
FRAME_GATE_LUMA_THRESHOLD = 6
FRAME_GATE_HEARTBEAT_SECONDS = 2.0
OCR_BLOCKED = 'OCR unavailable. Control previews only.'
TESSERACT = Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe')


class ScreenCaptureError(Exception):
    """A safe, user-visible screen capture failure."""


class ScreenInterpretationError(Exception):
    """A safe, user-visible local OCR failure."""


@dataclass(frozen=True)
class CaptureFrame:
    width: int
    height: int
    rgb: bytes
    captured_at: float
    origin: tuple[int, int] | None = None
    dpi: int | None = None

    def png(self):
        def chunk(name, data):
            payload = name + data
            checksum = zlib.crc32(payload) & 0xFFFFFFFF
            return struct.pack('>I', len(data)) + payload + struct.pack('>I', checksum)

        scanlines = b''.join(
            b'\x00' + self.rgb[row * self.width * 3:(row + 1) * self.width * 3]
            for row in range(self.height)
        )
        header = struct.pack('>IIBBBBB', self.width, self.height, 8, 2, 0, 0, 0)
        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
                + chunk(b'IDAT', zlib.compress(scanlines, 3))
                + chunk(b'IEND', b''))


@dataclass(frozen=True)
class CaptureFailure:
    message: str


@dataclass(frozen=True)
class CaptureObservation:
    frame: CaptureFrame
    text: str
    state: str
    elements: object = None
    ocr_engine: str = 'Windows OCR'
    skipped: bool = False


@dataclass(frozen=True)
class CaptureTarget:
    hwnd: int
    title: str
    process_id: int
    executable_path: str
    kind: str


@dataclass(frozen=True)
class GuideResult:
    request_id: int
    answer: str = ''
    error: str = ''
    mode: str = 'guide'
    sequence: Sequence | None = None


def guide_context(observation):
    controls = observation.elements
    lines = '\n'.join(controls.lines(limit=40)) if controls is not None else ''
    return (observation.text.strip()[:MAX_GUIDE_CONTEXT_CHARS],
            lines.strip()[:MAX_GUIDE_CONTEXT_CHARS])


def classify_screen_state(text):
    match = re.search(r'\bstate\s*[:\-]\s*(loading|completed|error|ready)\b',
                      text, re.IGNORECASE)
    return match.group(1).upper() if match else 'UNKNOWN'


def sample_frame_luma(frame):
    if (frame.width <= 0 or frame.height <= 0
            or len(frame.rgb) != frame.width * frame.height * 3):
        raise ScreenCaptureError('Windows returned an incomplete captured image.')

    import numpy as np

    def positions(size, count):
        return (np.arange(count) * size + size // 2) // count

    xs = positions(frame.width, FRAME_GATE_COLUMNS)
    ys = positions(frame.height, FRAME_GATE_ROWS)
    pixels = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(frame.height, frame.width, 3)
    samples = pixels[ys[:, None], xs].astype(np.uint16)
    luma = samples @ np.array([77, 150, 29], dtype=np.uint16)
    return (luma >> 8).astype(np.uint8).tobytes()


class FrameChangeGate:
    """Skip OCR for stable frames while periodically refreshing the baseline."""

    def __init__(self, threshold=FRAME_GATE_LUMA_THRESHOLD,
                 heartbeat=FRAME_GATE_HEARTBEAT_SECONDS):
        self.threshold = threshold
        self.heartbeat = heartbeat
        self._last_grid = None
        self._last_size = None
        self._last_interpreted_at = None

    def should_interpret(self, frame, now=None):
        now = time.monotonic() if now is None else now
        grid = sample_frame_luma(frame)
        size = (frame.width, frame.height, frame.origin, frame.dpi)
        if self._last_grid is None or size != self._last_size:
            self._remember(grid, size, now)
            return True

        changed = grid != self._last_grid and any(abs(current - previous) > self.threshold
                      for current, previous in zip(grid, self._last_grid))
        heartbeat = now - self._last_interpreted_at >= self.heartbeat
        if changed or heartbeat:
            self._remember(grid, size, now)
            return True
        return False

    def _remember(self, grid, size, now):
        self._last_grid = grid
        self._last_size = size
        self._last_interpreted_at = now


def recognize_text_local(frame):
    async def recognize():
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise ScreenInterpretationError(
                'Windows OCR is unavailable for the signed-in user languages.'
            )
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(frame.png())
        await writer.store_async()
        await writer.flush_async()
        stream.seek(0)
        decoder = await BitmapDecoder.create_async(stream)
        bitmap = await decoder.get_software_bitmap_async()
        result = await engine.recognize_async(bitmap)
        return result.text

    try:
        return asyncio.run(recognize())
    except ScreenInterpretationError:
        raise
    except Exception as exc:
        raise ScreenInterpretationError(f'Local Windows OCR failed: {exc}') from exc


def interpret_capture(frame):
    text = recognize_text_local(frame)
    return CaptureObservation(frame, text, classify_screen_state(text))


def tesseract_capture(frame):
    """Send only this frame to a fixed local binary through private pipes."""
    try:
        result = subprocess.run(
            [str(TESSERACT), 'stdin', 'stdout', '--tessdata-dir',
             str(TESSERACT.parent / 'tessdata'), '-l', 'eng', '--psm', '11'],
            input=frame.png(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            check=True, timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
        text = result.stdout.decode('utf-8').strip()
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        raise ScreenInterpretationError('Local Tesseract unavailable.') from exc
    return CaptureObservation(frame, text, classify_screen_state(text), ocr_engine='Tesseract · English')


def bgra_bitmap_to_rgb(pixels, width, height):
    expected_size = width * height * 4
    if len(pixels) != expected_size:
        raise ScreenCaptureError('Windows returned an incomplete test-window image.')

    rgb = bytearray(width * height * 3)
    rgb[0::3] = pixels[2::4]
    rgb[1::3] = pixels[1::4]
    rgb[2::3] = pixels[0::4]
    return bytes(rgb)


def validate_demo_window(hwnd):
    """Accept only the visible, non-minimized demo window owned by this process."""
    import pywintypes
    import win32gui
    import win32process

    try:
        if not win32gui.IsWindow(hwnd):
            return 'The selected test window no longer exists.'
        if win32gui.GetWindowText(hwnd) != DEMO_WINDOW_TITLE:
            return 'Capture refused: the selected window is not the JARVIS test window.'
        if win32process.GetWindowThreadProcessId(hwnd)[1] != os.getpid():
            return 'Capture refused: the selected test window belongs to another process.'
        if not win32gui.IsWindowVisible(hwnd):
            return 'The selected test window is hidden.'
        if win32gui.IsIconic(hwnd):
            return 'The selected test window is minimized.'
    except pywintypes.error as exc:
        raise ScreenCaptureError(f'Cannot verify the selected test window: {exc}') from exc
    return None


def list_chrome_targets():
    import pywintypes
    import win32gui
    import win32process
    from .app_catalog import matching_windows, resolve

    try:
        app = resolve('Chrome')
        targets = []
        for hwnd in matching_windows(app):
            if win32gui.IsIconic(hwnd):
                continue
            title = win32gui.GetWindowText(hwnd)
            process_id = win32process.GetWindowThreadProcessId(hwnd)[1]
            targets.append(CaptureTarget(hwnd, title, process_id, app.target, 'chrome'))
        return targets
    except ValueError as exc:
        raise ScreenCaptureError(f'Cannot find the installed Chrome app: {exc}') from exc
    except pywintypes.error as exc:
        raise ScreenCaptureError(f'Cannot list Chrome windows: {exc}') from exc


def validate_capture_target(target):
    if target.kind == 'synthetic':
        return validate_demo_window(target.hwnd)
    if target.kind != 'chrome':
        return 'Capture refused: unsupported window type.'

    import pywintypes
    import win32gui
    import win32process
    from .app_catalog import process_identity

    try:
        if not win32gui.IsWindow(target.hwnd):
            return 'The selected Chrome window no longer exists.'
        if not win32gui.IsWindowVisible(target.hwnd):
            return 'The selected Chrome window is hidden.'
        if win32gui.IsIconic(target.hwnd):
            return 'The selected Chrome window is minimized.'
        process_id = win32process.GetWindowThreadProcessId(target.hwnd)[1]
        if process_id != target.process_id:
            return 'Capture refused: the selected Chrome window changed processes.'
        executable_path, _ = process_identity(process_id)
        if (not executable_path or os.path.basename(executable_path).casefold() != 'chrome.exe'
                or executable_path.casefold() != target.executable_path.casefold()):
            return 'Capture refused: the selected window is no longer Google Chrome.'
    except pywintypes.error as exc:
        raise ScreenCaptureError(f'Cannot verify the selected Chrome window: {exc}') from exc
    return None


def capture_window_pixels(hwnd):
    """Capture a previously validated window using Windows PrintWindow."""
    import pywintypes
    import win32gui
    import win32ui

    try:
        rect = win32gui.GetWindowRect(hwnd)
        left, top, right, bottom = rect
        user32 = ctypes.WinDLL('user32', use_last_error=True)
        get_dpi = user32.GetDpiForWindow
        get_dpi.argtypes = (ctypes.c_void_p,)
        get_dpi.restype = ctypes.c_uint
        dpi = get_dpi(hwnd)
        if not dpi:
            raise ScreenCaptureError('Cannot verify the window display scale.')
        width, height = right - left, bottom - top
        if not 0 < width <= MAX_CAPTURE_WIDTH or not 0 < height <= MAX_CAPTURE_HEIGHT:
            raise ScreenCaptureError('Window dimensions are outside the capture limit.')

        window_dc = win32gui.GetWindowDC(hwnd)
        if not window_dc:
            raise ScreenCaptureError('Windows did not provide a capture surface.')
        source_dc = None
        memory_dc = None
        bitmap = None
        previous_bitmap = None
        try:
            source_dc = win32ui.CreateDCFromHandle(window_dc)
            memory_dc = source_dc.CreateCompatibleDC()
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(source_dc, width, height)
            previous_bitmap = memory_dc.SelectObject(bitmap)
            print_window = user32.PrintWindow
            print_window.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)
            print_window.restype = ctypes.c_bool
            if not print_window(hwnd, memory_dc.GetSafeHdc(), 2):
                raise ScreenCaptureError('Windows could not render the selected window.')
            pixels = bitmap.GetBitmapBits(True)
            if rect != win32gui.GetWindowRect(hwnd) or dpi != get_dpi(hwnd):
                raise ScreenCaptureError('Window moved or changed scale during capture. Restart capture.')
        finally:
            if memory_dc is not None:
                if previous_bitmap is not None:
                    memory_dc.SelectObject(previous_bitmap)
                memory_dc.DeleteDC()
            if bitmap is not None:
                win32gui.DeleteObject(bitmap.GetHandle())
            win32gui.ReleaseDC(hwnd, window_dc)
    except (pywintypes.error, OSError) as exc:
        raise ScreenCaptureError(f'Windows screen capture failed: {exc}') from exc

    return CaptureFrame(width, height, bgra_bitmap_to_rgb(pixels, width, height), time.time(),
                        (left, top), dpi)


def capture_demo_window(hwnd):
    """Capture pixels from the owned test window using Windows PrintWindow."""
    invalid = validate_demo_window(hwnd)
    if invalid is not None:
        raise ScreenCaptureError(invalid)
    return capture_window_pixels(hwnd)


def capture_selected_window(target):
    invalid = validate_capture_target(target)
    if invalid is not None:
        raise ScreenCaptureError(invalid)
    return capture_window_pixels(target.hwnd)


def read_target_controls_safe(target, frame):
    """Best-effort local UIA control inspection for the already-validated target window."""
    if not isinstance(target, CaptureTarget) or not target.hwnd or not target.process_id:
        return None
    try:
        from .freefall import WinUiaReader

        with WinUiaReader() as reader:
            return reader.read_window(
                target.hwnd,
                target.process_id,
                frame_size=(frame.width, frame.height),
            )
    except Exception:
        return None


class CaptureWorker:
    """Capture and interpret one validated window locally until stopped."""

    def __init__(self, capture=capture_demo_window, validate=validate_demo_window,
                 interpret=interpret_capture, interval=CAPTURE_INTERVAL_SECONDS,
                 read_controls=None):
        self.capture = capture
        self.validate = validate
        self.interpret = interpret
        self.interval = interval
        self.read_controls = read_controls
        self.messages = queue.Queue(maxsize=1)
        self._stop = threading.Event()
        self._dispatch_lock = threading.Lock()
        self._thread = None
        self.frame_gate = FrameChangeGate()

    @property
    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, hwnd):
        if self.is_alive:
            raise RuntimeError('A screen capture is already running.')
        with self._dispatch_lock:
            self._discard_pending()
            self._stop.clear()
        self.frame_gate = FrameChangeGate()
        self._thread = threading.Thread(target=self._run, args=(hwnd,),
                                        name='jarvis-screen-demo', daemon=True)
        self._thread.start()

    def stop(self):
        with self._dispatch_lock:
            self._stop.set()
            self._discard_pending()

    def _discard_pending(self):
        try:
            self.messages.get_nowait()
            return True
        except queue.Empty:
            return False

    def _publish(self, message):
        # Capture must never block on a busy GUI or accumulate full-size images.
        # A lost observation invalidates review even if the pixels later revert.
        with self._dispatch_lock:
            if self._stop.is_set():
                return
            if self._discard_pending() and isinstance(message, CaptureObservation):
                message = replace(message, skipped=True)
            self.messages.put_nowait(message)

    def _run(self, hwnd):
        fallback = False
        cached_key = None
        controls_only = False
        while not self._stop.is_set():
            try:
                invalid = self.validate(hwnd)
                if invalid is not None:
                    if not self._stop.is_set():
                        self._publish(CaptureFailure(invalid))
                    return
                with self._dispatch_lock:
                    if self._stop.is_set():
                        return
                frame = self.capture(hwnd)
                if self._stop.is_set():
                    return
                invalid = self.validate(hwnd)
                if invalid is not None:
                    if not self._stop.is_set():
                        self._publish(CaptureFailure(invalid))
                    return
                if not self.frame_gate.should_interpret(frame):
                    if self._stop.wait(self.interval):
                        return
                    continue
                if not fallback:
                    try:
                        observation = self.interpret(frame)
                    except ScreenInterpretationError as exc:
                        if 'application control policy' not in str(exc).casefold():
                            raise
                        fallback = True
                if fallback and not controls_only:
                    if self._stop.is_set():
                        return
                    try:
                        # Only reuse text evidence within this session. Read controls live.
                        key = (frame.width, frame.height, frame.origin, frame.dpi,
                               hashlib.blake2b(frame.rgb, digest_size=16).digest())
                        if key == cached_key:
                            observation = CaptureObservation(frame, text, state, ocr_engine=engine)
                        else:
                            observation = tesseract_capture(frame)
                            text, state = observation.text, observation.state
                            engine = observation.ocr_engine
                            cached_key = key
                    except ScreenInterpretationError:
                        if self.read_controls is None:
                            raise
                        controls_only = True
                if controls_only:
                    observation = CaptureObservation(frame, '', OCR_BLOCKED)
                if self._stop.is_set():
                    return
                if self.read_controls is not None and observation.elements is None:
                    elements = self.read_controls(hwnd, frame)
                    if elements is not None:
                        observation = replace(observation, elements=elements)
                invalid = self.validate(hwnd)
                if invalid is not None:
                    if not self._stop.is_set():
                        self._publish(CaptureFailure(invalid))
                    return
            except (ScreenCaptureError, ScreenInterpretationError) as exc:
                if not self._stop.is_set():
                    self._publish(CaptureFailure(str(exc)))
                return
            if self._stop.is_set():
                return
            self._publish(observation)
            if self._stop.wait(self.interval):
                return


class ScreenObservationDemo:
    preview_route = 'Dry-run'
    sequence = None
    sequence_cancel = None
    sequence_index = 0
    voice_job = None
    control_preview = None
    numbers = None
    badges = ()

    def __init__(self, root, screen_guide=None):
        import tkinter as tk
        from tkinter import ttk
        from .ui_theme import apply_theme

        self.tk = tk
        self.ttk = ttk
        self.root = root
        screen_width = self.root.winfo_screenwidth()
        self.root.title('JARVIS - Visual HUD')
        self.root.geometry(f'460x220+{max(16, screen_width - 480)}+24')
        self.root.minsize(420, 200)
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.attributes('-alpha', 0.96)
        self.root.bind('<Escape>', lambda _event: self.close())
        apply_theme(root)

        self.source = tk.Toplevel(root)
        self.source.title(DEMO_WINDOW_TITLE)
        self.source.geometry('620x380+40+40')
        self.source.protocol('WM_DELETE_WINDOW', self._source_closed)
        self.source_state = tk.StringVar(value='STATE: READY')
        self._build_test_window()

        self.worker = None
        self.capturing = False
        self.stopping = False
        self.preview_error = None
        self.photo = None
        self.capture_targets = {}
        self.active_target = None
        self.latest_observation = None
        self.screen_guide = screen_guide if screen_guide is not None else ScreenGuide()
        self.killswitch = KillSwitch()
        self.guide_messages = queue.Queue()
        self.guide_request_id = 0
        self.guide_job_running = False
        self.guide_thread = None
        self.guide_thread_request_id = None
        self.voice_job = None
        self.voice_phase = ''
        self.expanded = False
        self._drag_offset = None
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self._build_observer()
        self.root.after(100, self._poll)
        self.root.after(200, self._show_source)

    def _build_test_window(self):
        ttk = self.ttk
        frame = ttk.Frame(self.source, padding=24)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Synthetic JARVIS test window',
                  style='Title.TLabel').pack(anchor='w', pady=(8, 24))
        ttk.Label(frame, text='Synthetic test window for local capture.').pack(anchor='w')
        ttk.Label(frame, textvariable=self.source_state,
                  font=('Segoe UI', 22, 'bold')).pack(anchor='w', pady=24)
        controls = self.test_controls = ttk.Frame(frame)
        controls.pack(anchor='w')
        for label, state in [('Show loading state', 'STATE: LOADING'),
                             ('Show completed state', 'STATE: COMPLETED'),
                             ('Show error state', 'STATE: ERROR')]:
            ttk.Button(controls, text=label,
                       command=lambda value=state: self.source_state.set(value)).pack(
                           side='left', padx=(0, 8))

        ttk.Label(frame, text='Notes').pack(anchor='w', pady=(10, 0))
        self.test_notes = ttk.Entry(frame)
        self.test_notes.pack(anchor='w', fill='x')

    def _build_observer(self):
        tk, ttk = self.tk, self.ttk
        from .orb import ParticleOrb

        shell = tk.Frame(self.root, bg='#171322', highlightbackground='#7453a6',
                         highlightthickness=1)
        shell.pack(fill='both', expand=True)
        header = tk.Frame(shell, bg='#241d36', height=82)
        header.pack(fill='x')
        header.pack_propagate(False)

        self.orb = ParticleOrb(header, '#241d36', width=66, height=66)
        self.orb.pack(side='left', padx=(12, 8), pady=8)
        brand = tk.Frame(header, bg='#241d36')
        brand.pack(side='left', fill='y', pady=17)
        self.brand_label = tk.Label(
            brand, text='J A R V I S', bg='#241d36', fg='#e9dcff',
            font=('Segoe UI', 14, 'bold'),
        )
        self.brand_label.pack(anchor='w')
        tagline = tk.Label(
            brand, text='VISUAL HUD  /  LOCAL ONLY', bg='#241d36', fg='#b7abc9',
            font=('Segoe UI', 8, 'bold'),
        )
        tagline.pack(anchor='w', pady=(2, 0))

        self.quick_capture_button = tk.Button(
            header, text='START', command=self._toggle_capture,
            bg='#8e67c8', fg='#171322', activebackground='#b28ae9',
            activeforeground='#171322', relief='flat', borderwidth=0,
            font=('Segoe UI', 9, 'bold'), padx=12, pady=8, cursor='hand2',
        )
        self.quick_capture_button.pack(side='right', padx=(4, 10))
        self.expand_button = tk.Button(
            header, text='EXPAND', command=self.toggle_expanded,
            bg='#392f4b', fg='#e9dcff', activebackground='#514165',
            activeforeground='#ffffff', relief='flat', borderwidth=0,
            font=('Segoe UI', 8, 'bold'), padx=9, pady=8, cursor='hand2',
        )
        self.expand_button.pack(side='right', padx=4)
        self.close_button = tk.Button(
            header, text='X', command=self.close,
            bg='#30283d', fg='#cbbce0', activebackground='#58374e',
            activeforeground='#ffffff', relief='flat', borderwidth=0,
            font=('Segoe UI', 9, 'bold'), padx=9, pady=8, cursor='hand2',
        )
        self.close_button.pack(side='right', padx=(4, 2))
        self.indicator = tk.Label(
            shell, text='CAPTURE OFF', bg='#342b42', fg='#b7abc9',
            font=('Segoe UI', 9, 'bold'), padx=12, pady=7, anchor='w',
        )
        self.indicator.pack(fill='x', padx=12, pady=(10, 4))
        self.status = tk.StringVar(value='Choose a window, then start read-only capture.')
        self.status_label = tk.Label(
            shell, textvariable=self.status, bg='#171322', fg='#c8bdd8',
            font=('Segoe UI', 9), justify='left', anchor='w', wraplength=420,
        )
        self.status_label.pack(fill='x', padx=14, pady=(2, 10))

        self.detail_panel = tk.Frame(shell, bg='#1d1928')
        self._build_detail_panel(self.detail_panel)
        self.orb.set_status('ready')
        self._bind_drag(header)
        self._bind_drag(self.orb)
        self._bind_drag(self.brand_label)
        self._bind_drag(tagline)

    def _read_only_text(self, parent, variable, rows, color):
        """Keep capture controls reachable even when OCR or the model fills the panel."""
        container = self.tk.Frame(parent, bg='#211d2d')
        box = self.tk.Text(container, height=rows, width=1, wrap='word',
                           bg='#211d2d', fg=color, font=('Segoe UI', 9),
                           relief='flat', padx=8, pady=4, state='disabled')
        scroll = self.ttk.Scrollbar(container, command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        box.pack(fill='both', expand=True)
        previous = None

        def refresh(*_):
            nonlocal previous
            value = variable.get()
            if previous == value:
                return
            previous = value
            box.configure(state='normal')
            box.delete('1.0', 'end')
            box.insert('1.0', value)
            box.configure(state='disabled')
            box.yview_moveto(0)

        refresh()
        token = variable.trace_add('write', refresh)
        box.bind('<Destroy>', lambda _: variable.trace_remove('write', token))
        return container

    def _build_detail_panel(self, frame):
        tk, ttk = self.tk, self.ttk
        ttk.Label(frame, text='SCREEN OBSERVATION', style='Eyebrow.TLabel').pack(
            anchor='w', padx=14, pady=(10, 0))
        self.screen_state = tk.StringVar(value='Local OCR state: not observed')
        ttk.Label(frame, textvariable=self.screen_state,
                  font=('Segoe UI', 12, 'bold')).pack(anchor='w', padx=14, pady=(8, 6))
        self.recognized_text = tk.StringVar(value='')
        self._read_only_text(frame, self.recognized_text, 2, '#c8bdd8').pack(
            fill='x', padx=14, pady=(0, 8))

        guide = ttk.Frame(frame)
        guide.pack(anchor='w', fill='x', padx=14, pady=(0, 10))
        heading = ttk.Frame(guide)
        heading.pack(fill='x')
        ttk.Label(heading, text='LOCAL GUIDE / READ ONLY',
                  style='Eyebrow.TLabel').pack(side='left')
        self.route_picker = ttk.Combobox(heading, values=PREVIEW_ROUTES, state='readonly', width=21)
        self.route_picker.current(0)
        self.route_picker.bind('<<ComboboxSelected>>', self._change_route)
        self.route_picker.pack(side='right')
        ttk.Label(heading, text='Simulation mode  ').pack(side='right')
        ttk.Label(
            guide,
            text='Local Ollama receives your question, screen text and control details. No actions run.',
            style='Muted.TLabel',
        ).pack(anchor='w', pady=(2, 5))
        question_row = ttk.Frame(guide)
        question_row.pack(fill='x')
        self.guide_question = tk.StringVar()
        self.guide_question.trace_add('write', self._preview_takeover)
        self.guide_entry = ttk.Entry(question_row, textvariable=self.guide_question,
                                     state='disabled')
        self.guide_entry.pack(side='left', fill='x', expand=True, padx=(0, 8))
        self.guide_entry.bind('<Return>', lambda _event: self.ask_screen())
        self.guide_button = ttk.Button(
            question_row, text='Ask local Guide', command=self.ask_screen,
            state='disabled',
        )
        self.guide_button.pack(side='left')
        self.voice_button = ttk.Button(question_row, text='Speak', command=self.ask_voice,
                                       state='disabled', width=10)
        self.voice_button.pack(side='left', padx=(6, 0))
        self.dry_run_button = ttk.Button(
            question_row, text='Preview steps (no actions)',
            command=lambda: self.ask_screen('dry_run'), state='disabled',
        )
        self.dry_run_button.pack(side='left', padx=(6, 0))
        self.guide_answer = tk.StringVar(value='Start capture to ask about the selected window.')
        self._read_only_text(guide, self.guide_answer, 3, '#e1d5f2').pack(fill='x', pady=(5, 0))

        target_row = ttk.Frame(frame)
        target_row.pack(anchor='w', fill='x', padx=14, pady=(0, 10))
        ttk.Label(target_row, text='Window:').pack(side='left', padx=(0, 8))
        self.target_choice = tk.StringVar(value=SYNTHETIC_TARGET_LABEL)
        self.target_picker = ttk.Combobox(
            target_row, textvariable=self.target_choice, state='readonly',
            values=(SYNTHETIC_TARGET_LABEL,), width=42,
        )
        self.target_picker.pack(side='left', fill='x', expand=True, padx=(0, 8))
        self.refresh_button = ttk.Button(
            target_row, text='Refresh Chrome windows',
            command=self.refresh_chrome_windows,
        )
        self.refresh_button.pack(side='left')

        actions = ttk.Frame(frame)
        actions.pack(anchor='w', padx=14, pady=(0, 10))
        self.start_button = ttk.Button(
            actions, text='Start read-only capture', command=self.start,
            style='Accent.TButton')
        self.start_button.pack(side='left', padx=(0, 8))
        self.stop_button = ttk.Button(actions, text='Stop capture',
                                      command=self.stop, state='disabled')
        self.stop_button.pack(side='left')
        self.number_button = ttk.Button(actions, text='Show numbers', state='disabled',
                                        command=lambda: self._numbers('hide' if self.numbers else 'show'))
        self.number_button.pack(side='left', padx=(8, 0))
        self.cancel_preview_button = ttk.Button(actions, text='Cancel preview', command=self._preview_takeover)

        preview_frame = tk.Frame(frame, bg='#12101b', highlightbackground='#45355d',
                                 highlightthickness=1)
        preview_frame.pack(fill='both', expand=True, padx=14, pady=(0, 6))
        self.preview = ttk.Label(preview_frame, text='No screen image captured.',
                                 anchor='center', justify='center')
        self.preview.pack(fill='both', expand=True, padx=4, pady=4)
        self.timestamp = ttk.Label(frame, text='', style='Muted.TLabel')
        self.timestamp.pack(anchor='w', padx=14, pady=(0, 10))

    def _bind_drag(self, widget):
        widget.bind('<ButtonPress-1>', self._begin_drag)
        widget.bind('<B1-Motion>', self._drag_window)

    def _begin_drag(self, event):
        self._drag_offset = (event.x_root - self.root.winfo_x(),
                             event.y_root - self.root.winfo_y())

    def _drag_window(self, event):
        if self._drag_offset is None:
            return
        width, height = self.root.winfo_width(), self.root.winfo_height()
        x = max(0, min(event.x_root - self._drag_offset[0],
                       self.root.winfo_screenwidth() - width))
        y = max(0, min(event.y_root - self._drag_offset[1],
                       self.root.winfo_screenheight() - height))
        self.root.geometry(f'+{x}+{y}')

    def toggle_expanded(self):
        self._hide_numbers()
        self._preview_takeover()
        if self.expanded and self.voice_job is not None:
            self._cancel_voice()
            self.guide_request_id += 1
            self.status.set('Voice cancelled. Screen capture continues.')
            self.guide_answer.set('Voice question cancelled.')
        self.expanded = not self.expanded
        if self.expanded:
            self.detail_panel.pack(fill='both', expand=True, pady=(0, 8))
            self.expand_button.configure(text='COLLAPSE')
            self._set_hud_size(760, min(920, self.root.winfo_screenheight() - 64))
        else:
            self.detail_panel.pack_forget()
            self.expand_button.configure(text='EXPAND')
            self._set_hud_size(460, 220)

    def _set_hud_size(self, width, height):
        x = max(0, min(self.root.winfo_x(), self.root.winfo_screenwidth() - width))
        y = max(0, min(self.root.winfo_y(), self.root.winfo_screenheight() - height))
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def _toggle_capture(self):
        if self.capturing or self.stopping:
            self.stop()
        else:
            self.start()

    def _show_source(self):
        if self.source.winfo_exists():
            self.source.lift()

    def refresh_chrome_windows(self):
        if self.capturing or self.stopping:
            self.status.set('Stop capture before refreshing the window list.')
            return
        self.capture_targets = {}
        try:
            targets = list_chrome_targets()
        except ScreenCaptureError as exc:
            self.target_picker.configure(values=(SYNTHETIC_TARGET_LABEL,))
            self.target_choice.set(SYNTHETIC_TARGET_LABEL)
            self.status.set(str(exc))
            return

        labels = [SYNTHETIC_TARGET_LABEL]
        for index, target in enumerate(targets, 1):
            title = ' '.join(target.title.split())
            if len(title) > 120:
                title = title[:117] + '...'
            label = f'Chrome - {title} [window {index}]'
            labels.append(label)
            self.capture_targets[label] = target
        self.target_picker.configure(values=tuple(labels))
        if self.target_choice.get() not in labels:
            self.target_choice.set(SYNTHETIC_TARGET_LABEL)
        if targets:
            self.status.set(f'Found {len(targets)} visible Chrome window(s). Select one to capture.')
        else:
            self.status.set('No visible, non-minimized Chrome windows found.')

    def start(self):
        if self.worker is not None and self.worker.is_alive:
            self.status.set('Wait for the previous capture to stop.')
            return
        choice = self.target_choice.get()
        if choice == SYNTHETIC_TARGET_LABEL:
            import win32gui

            hwnd = win32gui.FindWindow(None, DEMO_WINDOW_TITLE)
            if not hwnd:
                self.status.set('Capture refused: the test window is not available.')
                return
            target = CaptureTarget(hwnd, DEMO_WINDOW_TITLE, os.getpid(), '', 'synthetic')
            self.source.deiconify()
            self.source.lift()
        else:
            target = self.capture_targets.get(choice)
            if target is None:
                self.status.set('Capture refused: refresh and select an available window.')
                return
        try:
            invalid = validate_capture_target(target)
        except ScreenCaptureError as exc:
            self.status.set(str(exc))
            return
        if invalid is not None:
            self.status.set('Capture refused: ' + invalid)
            return

        self._clear_preview()
        if target.kind == 'chrome':
            self.source.withdraw()
        self.worker = CaptureWorker(capture=capture_selected_window,
                                    validate=validate_capture_target,
                                    read_controls=read_target_controls_safe)
        self.killswitch = KillSwitch()
        self.worker.start(target)
        self.capturing = True
        self.stopping = False
        self.preview_error = None
        self.active_target = target
        if target.kind == 'chrome':
            indicator = 'CAPTURE ON - SELECTED CHROME WINDOW'
            description = f'Capturing Chrome locally: {target.title}'
        else:
            indicator = 'CAPTURE ON - TEST WINDOW ONLY'
            description = 'Capturing the selected JARVIS test window locally.'
        self._set_indicator(indicator, '#a8e6bf', '#263a2d')
        self.status.set(description)
        self.quick_capture_button.configure(text='STOP', state='normal')
        self.orb.set_status('working')
        self.target_picker.configure(state='disabled')
        self.refresh_button.configure(state='disabled')
        self.start_button.configure(state='disabled')
        self.stop_button.configure(state='normal')

    def stop(self):
        self.killswitch.trigger('Capture stopped')
        if self.worker is not None and self.worker.is_alive:
            self.worker.stop()
            self.stopping = True
            self.capturing = False
            self._set_indicator('STOPPING - NO NEW CAPTURES', '#ffd28a', '#463723')
            self.status.set('Stop requested. Any in-flight image will be discarded.')
            self.stop_button.configure(state='disabled')
            self.quick_capture_button.configure(text='STOPPING', state='disabled')
            self._clear_preview()
        else:
            self._clear_preview()
            self._finish_capture('Capture is off.')

    def _source_closed(self):
        if self.worker is not None:
            self.stop()
        self.source.destroy()
        self.status.set('Test window closed. Capture is off.')

    def _clear_preview(self):
        self._invalidate_guide_context()
        self.photo = None
        self.preview.configure(image='', text='No screen image captured.')
        self.timestamp.configure(text='')
        self.screen_state.set('Local OCR state: not observed')
        self.recognized_text.set('')
        self.guide_question.set('')
        self.guide_answer.set('Screen context cleared. Start capture to ask about a window.')
        self._update_guide_controls()

    def _invalidate_guide_context(self):
        self._hide_numbers()
        self._preview_takeover()
        self._cancel_voice()
        self.guide_request_id += 1
        self.latest_observation = None

    def _cancel_voice(self):
        if self.voice_job is not None:
            self.voice_job.cancel()
            self.voice_phase = ''
            self.voice_button.configure(state='disabled', text='Speak')

    def _update_guide_controls(self):
        enabled = (
            self.capturing
            and self.latest_observation is not None
            and not self.guide_job_running
        )
        state = 'normal' if enabled else 'disabled'
        self.guide_entry.configure(state=state)
        self.guide_button.configure(state=state)
        preview = getattr(self, 'control_preview', None)
        checking = preview is not None and preview.confirmed_at is not None
        self.dry_run_button.configure(state='disabled' if checking else state)
        if hasattr(self, 'number_button'):
            self.number_button.configure(state='disabled' if checking else state)
        if hasattr(self, 'voice_button'):
            recording = self.voice_phase == 'recording'
            self.voice_button.configure(text='Finish' if recording else 'Speak',
                                        state='normal' if recording else state)

    def ask_voice(self):
        self._preview_takeover()
        if self.voice_job is not None:
            if self.voice_phase == 'recording':
                self.voice_job.finished.set()
                self.voice_phase = 'finishing'
                self._update_guide_controls()
            return
        if (not self.expanded or not self.capturing or self.guide_job_running
                or self.active_target is None or self.latest_observation is None):
            return
        self.guide_request_id += 1
        target = self.active_target
        context = guide_context(self.latest_observation)
        self.voice_job = VoiceQuestion(self.guide_request_id, self.guide_messages)
        self.guide_thread_request_id = self.guide_request_id
        self.guide_job_running = True
        self.voice_phase = 'starting'
        self.guide_question.set('')
        self.guide_answer.set('Opening microphone for a read-only question...')
        self._update_guide_controls()
        self.guide_thread = threading.Thread(
            target=self.voice_job.run_windows,
            args=(self.screen_guide, context, lambda: validate_capture_target(target)),
            name='jarvis-screen-voice', daemon=True)
        self.guide_thread.start()

    def _handle_voice_update(self, update):
        if self.voice_job is None or update.request_id != self.voice_job.request_id:
            return
        current = update.request_id == self.guide_request_id and self.capturing
        if update.phase == 'done':
            speech_error = self.voice_phase == 'speech_error'
            self.voice_job = None
            self.voice_phase = ''
            self.guide_job_running = False
            self.guide_thread = self.guide_thread_request_id = None
            if current and not speech_error:
                self.status.set('Voice finished. Microphone off.')
        elif not current:
            return
        elif update.phase == 'error':
            if self.voice_phase == 'answer':
                self.status.set('Speech failed. Read the reply below.')
                self.voice_phase = 'speech_error'
                return
            self.guide_answer.set('Guide error: ' + update.text)
        else:
            self.voice_phase = update.phase
            if update.phase == 'recording':
                self.status.set('MIC ON - Finish to submit, Stop to cancel (20 seconds max).')
                self.guide_answer.set('Listening for your screen question...')
            elif update.phase == 'transcribing':
                self.status.set('Microphone off. Transcribing locally...')
            elif update.phase == 'numbers':
                self.guide_question.set(update.text)
                self._numbers(number_command(update.text))
            elif update.phase == 'draft':
                self._hide_numbers()
                self.guide_question.set(update.text)
                self.guide_answer.set('Check the transcribed plan and edit any mistakes. '
                                      'Click Preview steps to review. Nothing has run.')
            elif update.phase == 'question':
                self.guide_question.set(update.text)
                self.status.set('Microphone off. Asking the local Guide...')
            elif update.phase == 'answer':
                self.status.set('Speaking - Stop cancels audio and capture.')
                self.guide_answer.set(update.text)
        self._update_guide_controls()

    def _hide_numbers(self):
        self.numbers = None
        for badge in self.badges:
            badge.destroy()
        self.badges = ()
        if hasattr(self, 'number_button'):
            self.number_button.configure(text='Show numbers')

    def _numbers(self, command):
        if not self.capturing or self.latest_observation is None:
            return
        self._preview_takeover()
        selection = self.numbers
        self._hide_numbers()
        if command == 'hide':
            self.guide_answer.set('Numbers hidden.')
            return
        try:
            if validate_capture_target(self.active_target):
                raise PlanError('Window unavailable. Start capture again.')
            obs = self._plan_observation(self.latest_observation)
            if command == 'show':
                self.numbers = NumberedButtons(self.active_target, obs, scale=self.preview_scale)
                self.number_button.configure(text='Hide numbers')
                self._draw_badges()
                self.guide_answer.set('Tap a number or say “Preview number one” within 20 seconds. '
                                      'Only a simulation can be confirmed.')
                if self.numbers.omitted:
                    self.guide_answer.set(self.guide_answer.get() +
                                          ' Crowded buttons are hidden. Use their labels.')
            elif selection is None:
                raise PlanError('Choose Show numbers first.')
            else:
                self.control_preview = selection.select(command, self.active_target, obs,
                                                        self.killswitch, input_clock=last_input_tick)
                self._offer_preview(f'button {command} — {self.control_preview.control.title}')
        except (PlanError, ScreenCaptureError) as exc:
            self._hide_numbers()
            self.guide_answer.set(str(exc))

    def _draw_badges(self):
        if not self.numbers or self.badges:
            return
        width, height = self.photo.width(), self.photo.height()
        for index, button in enumerate(self.numbers.buttons, 1):
            x, y = button.center
            dx, dy = x // self.preview_scale - width // 2, y // self.preview_scale - height // 2
            badge = self.tk.Button(self.preview, text=str(index), font=('Segoe UI', 9, 'bold'),
                                   bg='#6733bf', fg='white', activebackground='#9767e6',
                                   activeforeground='white', relief='flat', cursor='hand2',
                                   command=lambda n=index: self._select_badge(n))
            badge.place(relx=.5, rely=.5, x=dx, y=dy, anchor='center',
                        width=self.numbers.badge_width, height=self.numbers.badge_height)
            self.badges = (*self.badges, badge)

    def _select_badge(self, number):
        if not self.guide_job_running and self.numbers:
            self.guide_question.set(f'Preview {number}')
            self._numbers(number)

    def _preview_takeover(self, *_):
        self.sequence = None
        self.sequence_index = 0
        if self.sequence_cancel is not None:
            self.sequence_cancel.set()
            self.sequence_cancel = None
            self.guide_request_id += 1
            self.cancel_preview_button.pack_forget()
            self.guide_answer.set('Planning cancelled. No input sent.')
        if self.control_preview is not None:
            self.control_preview.cancel()
            self.control_preview = None
            self.cancel_preview_button.pack_forget()
            self.dry_run_button.configure(text='Preview steps (no actions)')
            self.guide_answer.set('Preview cancelled. Nothing executed.')
            self._update_guide_controls()

    def _change_route(self, _event):
        self._hide_numbers()
        self._preview_takeover()
        self.preview_route = self.route_picker.get()
        self.guide_answer.set(self.preview_route + ' selected. No live input is available.')

    def _plan_observation(self, observation):
        # Tk does not expose themed buttons to UIA on every Windows installation.
        # Only the built-in fixture can supply widget geometry directly.
        if self.active_target is None or self.active_target.kind != 'synthetic':
            return observation
        import win32gui
        from .freefall.elements import parse_table
        if validate_capture_target(self.active_target):
            raise PlanError('The synthetic window is unavailable.')
        try:
            left, top, right, bottom = win32gui.GetWindowRect(self.active_target.hwnd)
        except win32gui.error as exc:
            raise PlanError('Test window unavailable.') from exc
        controls = [
            dict(n=index, role='field' if widget is self.test_notes else 'button',
                 title='Notes' if widget is self.test_notes else widget.cget('text'),
                 x=widget.winfo_rootx()-left, y=widget.winfo_rooty()-top,
                 w=widget.winfo_width(), h=widget.winfo_height(), enabled=widget.instate(['!disabled']))
            for index, widget in enumerate([*self.test_controls.winfo_children(), self.test_notes], 1)
            if widget.winfo_viewable()
        ]
        table = parse_table(dict(table='fixture', frame_seq=0, frame=[right-left, bottom-top],
                                 elements=controls))
        return replace(observation, elements=table)

    def _preview_control(self, request):
        try:
            if self.control_preview is None:
                self.control_preview = ControlPreview(
                    self.active_target, self._plan_observation(self.latest_observation), request,
                    self.killswitch, input_clock=last_input_tick)
                self._offer_preview(request)
            else:
                self.control_preview.confirm()
                self.dry_run_button.configure(text='Checking target...', state='disabled')
                self.guide_answer.set('Checking the window. Mouse or keyboard input cancels this preview.')
        except (PlanError, ScreenCaptureError) as exc:
            self._preview_takeover()
            self.guide_answer.set(str(exc))

    def _offer_preview(self, request):
        self.guide_answer.set(f'{self.preview_route} · Simulate "{request}" in {self.active_target.title}? '
                              'Confirm within 30 seconds. No input will be sent.')
        self.dry_run_button.configure(text='Confirm simulation')
        self.cancel_preview_button.pack(side='left', padx=(8, 0))

    def _start_sequence(self, request):
        try:
            target = self.active_target
            if validate_capture_target(target):
                raise PlanError('Window unavailable. Restart capture.')
            observation = self._plan_observation(self.latest_observation)
            tick = last_input_tick()
        except (PlanError, ScreenCaptureError, OSError) as exc:
            self.guide_answer.set(str(exc))
            return
        self.guide_request_id += 1
        request_id = self.guide_request_id
        cancel = self.sequence_cancel = threading.Event()
        stop = self.killswitch

        def run():
            try:
                plan = build_sequence(request, target, observation, stop,
                                      cancelled=lambda: cancel.is_set() or last_input_tick() != tick)
                result = GuideResult(request_id, mode='sequence', sequence=plan)
            except PlanError as exc:
                result = GuideResult(request_id, error=str(exc), mode='sequence')
            except Exception:
                result = GuideResult(request_id, error='Cannot safely plan this preview.', mode='sequence')
            self.guide_messages.put(result)

        self.guide_job_running = True
        self.guide_thread_request_id = request_id
        self.guide_answer.set('Planning locally. New input cancels. No actions will run.')
        self.cancel_preview_button.pack(side='left', padx=(8, 0))
        self._update_guide_controls()
        self.guide_thread = threading.Thread(target=run, name='jarvis-preview-plan', daemon=True)
        self.guide_thread.start()

    def _offer_sequence_step(self):
        plan = self.sequence
        if validate_capture_target(self.active_target):
            raise PlanError('Window unavailable. Restart capture.')
        self.control_preview = plan.proposal(self.sequence_index, self.active_target,
                                             self._plan_observation(self.latest_observation),
                                             self.killswitch, last_input_tick)
        self._offer_preview(plan.steps[self.sequence_index])
        self.guide_answer.set(
            f'{self.preview_route} · Simulate step {self.sequence_index + 1} of {len(plan.steps)} in {self.active_target.title}? '
            f'{plan.steps[self.sequence_index]}\nPlan: ' + ' → '.join(plan.steps) +
            '\nConfirm each simulation separately. No input will be sent.')

    def _advance_preview(self, observation):
        if self.control_preview is None:
            return
        try:
            current = self._plan_observation(observation)
            if self.sequence:
                self.sequence.validate(self.active_target, current)
            result = self.control_preview.advance(self.active_target, current, validate_capture_target,
                                                  route=self.preview_route)
            if result is None:
                return
            message = f'{self.control_preview.control.title}\n{result.summary()}'
            if self.sequence:
                plan = self.sequence
                self.sequence_index += 1
                if self.sequence_index < len(plan.steps):
                    self._offer_sequence_step()
                    self._update_guide_controls()
                    return
                message = (f'{self.preview_route} · Simulated {len(plan.steps)} steps. NOTHING EXECUTED.\n'
                           + ' → '.join(plan.steps) +
                           f'\nPlanning {plan.elapsed:.1f}s, {plan.turns} turns, {plan.refusals} invalid replies.')
        except (PlanError, ScreenCaptureError) as exc:
            message = str(exc)
        self._preview_takeover()
        self.guide_answer.set(message)

    def ask_screen(self, mode='guide'):
        if not self.capturing or self.latest_observation is None:
            self.guide_answer.set('Start capture and wait for an OCR observation first.')
            return
        if self.guide_job_running:
            return
        if mode not in ('guide', 'dry_run'):
            raise ValueError(f'Unsupported screen Guide mode: {mode}')
        question = self.guide_question.get().strip()
        if not question:
            self.guide_answer.set('Enter a question or task for the selected window.')
            return
        if mode == 'dry_run' and self.control_preview is not None:
            self._preview_control(question)
            return
        command = number_command(question)
        if command is not None:
            self._numbers(command)
            return
        self._hide_numbers()
        if mode == 'dry_run' and question.casefold().startswith('plan '):
            self._preview_takeover()
            self._start_sequence(question[5:].strip())
            return
        if mode == 'dry_run' and re.match(r'(click|type|scroll|shortcut|menu|dialog)\b', question, re.I):
            self._preview_control(question)
            return
        self._preview_takeover()

        self.guide_request_id += 1
        request_id = self.guide_request_id
        observation = self.latest_observation
        self.guide_job_running = True
        self.guide_answer.set(
            'Preparing a local preview; nothing will run...'
            if mode == 'dry_run' else 'Asking the local Guide...'
        )
        self._update_guide_controls()
        screen_text, elements_text = guide_context(observation)
        self.guide_thread = threading.Thread(
            target=self._run_screen_guide,
            args=(request_id, mode, question, screen_text, elements_text),
            name='jarvis-screen-guide',
            daemon=True,
        )
        self.guide_thread_request_id = request_id
        self.guide_thread.start()

    def _run_screen_guide(self, request_id, mode, question, ocr_text, elements_text=''):
        try:
            if mode == 'dry_run':
                answer = (
                    self.screen_guide.preview(question, ocr_text, elements_text=elements_text)
                    if elements_text
                    else self.screen_guide.preview(question, ocr_text)
                )
            else:
                answer = (
                    self.screen_guide.answer(question, ocr_text, elements_text=elements_text)
                    if elements_text
                    else self.screen_guide.answer(question, ocr_text)
                )
        except ScreenGuideError as exc:
            self.guide_messages.put(GuideResult(request_id, error=str(exc), mode=mode))
        else:
            self.guide_messages.put(GuideResult(request_id, answer=answer, mode=mode))

    def _handle_guide_result(self, result):
        self.guide_job_running = False
        self.guide_thread = None
        self.guide_thread_request_id = None
        if result.request_id == self.guide_request_id and self.capturing:
            if result.mode == 'sequence':
                self.sequence_cancel = None
                self.cancel_preview_button.pack_forget()
            if result.error:
                self.guide_answer.set('Guide error: ' + result.error)
            elif result.mode == 'sequence' and result.sequence:
                self.sequence = result.sequence
                try:
                    self._offer_sequence_step()
                except (PlanError, ScreenCaptureError) as exc:
                    self._preview_takeover()
                    self.guide_answer.set(str(exc))
            elif result.mode == 'dry_run':
                self.guide_answer.set(
                    'DRY-RUN PREVIEW - NOTHING EXECUTED\n' + result.answer
                )
            else:
                self.guide_answer.set(result.answer)
        self._update_guide_controls()

    def _set_indicator(self, text, foreground, background):
        self.indicator.configure(text=text, fg=foreground, bg=background)

    def _finish_capture(self, message):
        self.capturing = False
        self.stopping = False
        self.active_target = None
        self._set_indicator('CAPTURE OFF', '#b7abc9', '#342b42')
        self.status.set(message)
        self.quick_capture_button.configure(text='START', state='normal')
        self.orb.set_status('ready')
        self.target_picker.configure(state='readonly')
        self.refresh_button.configure(state='normal')
        self.start_button.configure(state='normal')
        self.stop_button.configure(state='disabled')

    def _accept_observation(self, observation):
        previous = self.latest_observation
        if previous is None:
            self.guide_answer.set('Ready for a question or a preview.')
        elif (observation.skipped or previous.state != observation.state
              or guide_context(previous) != guide_context(observation)):
            self._hide_numbers()
            self._preview_takeover()
            if self.voice_job is not None:
                self._cancel_voice()
                self.status.set('Screen changed. Voice cancelled.')
            self.guide_request_id += 1
            message = 'Window text or controls changed.'
            if observation.skipped:
                message = 'A screen update was missed. Preview cancelled.'
            elif previous.state != observation.state:
                message = f'OCR state changed from {previous.state} to {observation.state}.'
            self.guide_answer.set(message + ' Ask again for the current view.')
        self.latest_observation = observation

    def _show_observation(self, observation):
        self._accept_observation(observation)
        self._advance_preview(observation)
        frame = observation.frame
        image_data = base64.b64encode(frame.png()).decode('ascii')
        photo = self.tk.PhotoImage(master=self.root, data=image_data, format='PNG')
        available_w = max(1, self.preview.winfo_width() - 4) if self.expanded else 720
        available_h = max(1, self.preview.winfo_height() - 4) if self.expanded else 400
        scale = max(1, (frame.width + available_w - 1) // available_w,
                    (frame.height + available_h - 1) // available_h)
        if self.numbers:
            try:
                if scale != self.preview_scale:
                    raise PlanError('Preview resized. Show numbers again.')
                self.numbers.validate(self.active_target, self._plan_observation(observation))
            except (PlanError, ScreenCaptureError) as exc:
                self._hide_numbers()
                self.guide_answer.set(str(exc))
        self.preview_scale = scale
        if scale > 1:
            photo = photo.subsample(scale, scale)
        self.photo = photo
        self.preview.configure(image=photo, text='')
        stamp = time.strftime('%H:%M:%S', time.localtime(frame.captured_at))
        controls = getattr(observation, 'elements', None)
        controls_note = f', {len(controls)} controls' if controls is not None else ''
        self.timestamp.configure(
            text=f'Latest local frame: {stamp} ({frame.width} x {frame.height}{controls_note})'
        )
        self.screen_state.set(OCR_BLOCKED if observation.state == OCR_BLOCKED
                              else observation.ocr_engine + ' · ' + observation.state)
        text = observation.text.strip()
        if len(text) > MAX_OCR_TEXT_CHARS:
            text = text[:MAX_OCR_TEXT_CHARS] + ' [truncated]'
        self.recognized_text.set(text or 'No readable text detected.')
        self._update_guide_controls()

    def _poll(self):
        if self.numbers and time.monotonic() >= self.numbers.deadline:
            self._hide_numbers()
            self.guide_answer.set('Numbers expired. Show numbers again.')
        if self.control_preview is not None:
            try:
                self.control_preview.check_pending()
            except PlanError as exc:
                self._preview_takeover()
                self.guide_answer.set(str(exc))
        worker = self.worker
        if worker is not None:
            while True:
                try:
                    message = worker.messages.get_nowait()
                except queue.Empty:
                    break
                if isinstance(message, CaptureFailure):
                    self._clear_preview()
                    self._finish_capture(message.message)
                elif isinstance(message, CaptureObservation) and self.capturing:
                    try:
                        self._show_observation(message)
                    except self.tk.TclError as exc:
                        worker.stop()
                        self.capturing = False
                        self.stopping = True
                        self.preview_error = f'Preview failed; capture stopping: {exc}'
                        self._invalidate_guide_context()
                        self._set_indicator('STOPPING - NO NEW CAPTURES', '#ffd28a', '#463723')
                        self.status.set(self.preview_error)
                        self.stop_button.configure(state='disabled')
                        self.quick_capture_button.configure(text='STOPPING', state='disabled')

            if not worker.is_alive:
                if self.capturing or self.stopping:
                    self._finish_capture(self.preview_error or 'Capture stopped.')

        while True:
            try:
                result = self.guide_messages.get_nowait()
            except queue.Empty:
                break
            if isinstance(result, VoiceUpdate):
                self._handle_voice_update(result)
            else:
                self._handle_guide_result(result)
        if (self.guide_job_running and self.guide_thread is not None
                and not self.guide_thread.is_alive() and self.guide_messages.empty()):
            self._cancel_voice()
            self.voice_job = None
            request_id = self.guide_thread_request_id
            self.guide_job_running = False
            self.guide_thread = None
            self.guide_thread_request_id = None
            if (request_id == self.guide_request_id and self.capturing
                    and self.latest_observation is not None):
                self.guide_answer.set(
                    'The local Guide stopped unexpectedly. Check the console for details.'
                )
            self._update_guide_controls()
        self.root.after(100, self._poll)

    def close(self):
        self.killswitch.trigger('HUD closed')
        self._invalidate_guide_context()
        if self.worker is not None:
            self.worker.stop()
        self.root.destroy()


def main():
    if sys.platform != 'win32':
        print('The read-only screen demo requires Windows.')
        return 1
    import tkinter as tk

    root = tk.Tk()
    ScreenObservationDemo(root)
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
