"""Dedicated wake detection, then bounded command transcription and response."""

from collections import deque
from contextlib import contextmanager
from pathlib import Path
import queue
import re
import threading
import time

import numpy as np
import sounddevice as sd

from .actions import handle_spoken_action
from .tools import APPS
from .chat import ChatError
from .voice import SAMPLE_RATE, VoiceEngine, VoiceError
from .wakeword import WakeDetector, wait_for_wake

BLOCK_SIZE = 1600  # 100 ms
DEFAULT_THRESHOLD = 0.003
CONVERSATION_IDLE_SECONDS = 20


def wake_request(text):
    """Require Jarvis at the start of this utterance, not a quoted mention."""
    match = re.fullmatch(r'(?:hey\s+)?jarvis\b[\s,.!?:;-]*(.*)', text.strip(), re.I)
    return match.group(1).strip() if match else None


class Segmenter:
    """Bounded pre-roll and silence endpointing with a ten-second hard cap."""
    def __init__(self, threshold=DEFAULT_THRESHOLD):
        if not 0 < threshold <= 1:
            raise ValueError('Voice threshold must be between 0 and 1.')
        self.threshold = threshold
        self.before = deque(maxlen=3)
        self.blocks = []
        self.silent = 0
        self.voiced = 0

    def feed(self, block):
        if block.shape != (BLOCK_SIZE,) or not np.isfinite(block).all():
            raise VoiceError('Invalid microphone data. Listening stopped.')
        loud = float(np.sqrt(np.mean(block * block))) >= self.threshold
        if not self.blocks:
            self.before.append(block.copy())
            if not loud:
                return None
            self.blocks = list(self.before)
            self.before.clear()
        else:
            self.blocks.append(block.copy())
        self.voiced += int(loud)
        self.silent = 0 if loud else self.silent + 1
        if len(self.blocks) >= 100 or self.silent >= 8:
            audio = np.concatenate(self.blocks) if self.voiced >= 3 else None
            self.blocks = []
            self.silent = 0
            self.voiced = 0
            return audio
        return None


def capture_utterance(cancel, device=None, threshold=DEFAULT_THRESHOLD, on_level=None, start_timeout=None, on_ready=None):
    segmenter = Segmenter(threshold)
    idle_samples = 0
    try:
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype='float32',
                            blocksize=BLOCK_SIZE, device=device) as stream:
            if cancel.is_set():
                return None
            if on_ready is not None:
                on_ready()
            while not cancel.is_set():
                block, overflow = stream.read(BLOCK_SIZE)
                if overflow:
                    raise VoiceError('Microphone overflow. Listening paused; retry.')
                audio = segmenter.feed(block[:, 0])
                idle_samples += BLOCK_SIZE
                if on_level is not None:
                    rms = float(np.sqrt(np.mean(block[:, 0] * block[:, 0])))
                    on_level(rms, rms >= threshold)
                if audio is not None:
                    return audio
                if start_timeout is not None and idle_samples >= SAMPLE_RATE * start_timeout and not segmenter.blocks:
                    return None
    except (sd.PortAudioError, OSError, ValueError) as exc:
        raise VoiceError(f'Cannot capture microphone audio. Listening paused: {exc}') from exc
    return None


class HandsFreeLoop:
    def __init__(self, session, emit, device=None, engine_factory=VoiceEngine,
                 capture=capture_utterance, clock=time.monotonic):
        from .lifecycle import Lifecycle
        self.lifecycle = Lifecycle(clock=clock)
        self.session = session
        self.emit = emit
        self.device = device
        self.engine_factory = engine_factory
        self.threshold = DEFAULT_THRESHOLD
        self.capture = capture if capture is not capture_utterance else self._capture
        self.clock = clock
        self.last_request = None
        self.last_time = float('-inf')
        self.detector = None
        self.acknowledge = None
        self.conversation_active = False

    def _capture(self, cancel, device=None):
        if self.detector is None:
            self.emit('status', 'Loading wake detector - microphone off')
            self.detector = WakeDetector()
        on_level = lambda rms, detected: self.emit('level', (rms, detected))
        while not cancel.is_set():
            if not self.conversation_active:
                self.emit('status', f'Waiting for {self.detector.phrases} - commands are not being transcribed')
                if not wait_for_wake(cancel, self.detector, device, on_level) or cancel.is_set():
                    return None
                self.emit('notice', 'Wake phrase detected. Wait for the spoken reply and Awake, then speak. Follow-ups need no wake phrase for 20 seconds after each reply.')
                if self.acknowledge is not None:
                    self.emit('status', 'Acknowledging wake - microphone off')
                    self.acknowledge()
                    if cancel.wait(0.3):
                        return None
                self.conversation_active = True
            self.emit('status', 'Preparing conversation microphone')
            audio = capture_utterance(cancel, device, threshold=self.threshold,
                                      on_level=on_level, start_timeout=CONVERSATION_IDLE_SECONDS,
                                      on_ready=lambda: self.emit('status', 'Awake - listening for your next request (20-second idle timeout)'))
            if audio is not None:
                return audio
            self.conversation_active = False
            self.lifecycle.expire_proposal()
            self.session.clear_task_context()
            if not cancel.is_set():
                self.emit('notice', 'Conversation idle for 20 seconds. Say Hey Jarvis to start again.')
        return None

    def run(self, cancel, *, awake=False):
        # COM/TTS is initialized and closed on this same worker thread.
        self.conversation_active = awake
        self.session.clear_task_context()
        engine = self.engine_factory()
        self.acknowledge = engine.acknowledge
        try:
            self.emit('status', 'Loading speech model - microphone off')
            engine.prepare()
            self.emit('notice', f'Speech recognition: {engine.backend}')
            while not cancel.is_set():
                audio = self.capture(cancel, device=self.device)
                if audio is None or cancel.is_set():
                    break
                if len(audio) >= SAMPLE_RATE * 10:
                    self.conversation_active = False
                    self.session.clear_task_context()
                    self.emit('notice', 'Continuous sound exceeded the command limit; discarded without transcription or action. Say Hey Jarvis again, then a short command. For background noise, pause and choose Low sensitivity.')
                    continue
                self.emit('status', 'Recognizing locally - microphone off')
                try:
                    transcript = engine.transcribe(audio)
                except VoiceError as exc:
                    # Silence/noise may pass the amplitude gate; retry only that case.
                    if str(exc).startswith('No clear speech'):
                        self.conversation_active = False
                        self.session.clear_task_context()
                        self.emit('notice', 'Sound was captured but no clear speech was recognized. Check the selected microphone and speak closer to it.')
                        continue
                    raise
                if cancel.is_set():
                    break
                # Capture is reachable only after the dedicated detector fires.
                # Permit an optional repeated wake phrase in the command.
                request = wake_request(transcript)
                if request is None:
                    request = transcript.strip()
                if not request:
                    self.emit('notice', 'No command heard. Say Hey Jarvis again, then your command.')
                    continue
                key = ' '.join(request.casefold().split()).rstrip('.!?')
                if key in {'stop listening', 'go to sleep', 'end conversation'}:
                    self.lifecycle.cancel()
                    self.conversation_active = False
                    self.session.clear_task_context()
                    self.emit('notice', 'Conversation ended. Say Hey Jarvis when you need me.')
                    continue
                if key == self.last_request and self.clock() - self.last_time < 4:
                    self.emit('notice', 'Repeated request ignored; wait four seconds before retrying.')
                    continue
                if cancel.is_set():
                    break
                self.emit('request', request)
                self.emit('status', 'Processing - microphone off')
                try:
                    if request.lstrip().casefold().startswith('/project'):
                        self.emit('notice', 'Use text mode for project slash commands.')
                        continue
                    answer = self.lifecycle.handle(request)
                    if answer is not None:
                        self.session.clear_task_context()
                    else:
                        answer = handle_spoken_action(request)
                    if answer is None:
                        answer = self.session.ask(request)
                    else:
                        self.session.record_local_action(request, answer)
                    self.emit('reply', answer)
                    if not cancel.is_set():
                        self.emit('status', 'Speaking - microphone off')
                        engine.speak('The installed app names are displayed in the window.'
                                     if 'discovered apps:' in answer else answer)
                    if self.lifecycle.exit_requested:
                        break
                    if self.lifecycle.background_requested:
                        self.lifecycle.background_requested = False
                        self.conversation_active = False
                        self.emit('background', 'Waiting for a wake phrase in the background')
                except ChatError as exc:
                    self.emit('notice', str(exc))
                self.last_request = key
                self.last_time = self.clock()
                # Do not reopen the microphone until playback and its tail finish.
                cancel.wait(0.8)
        except Exception as exc:
            self.emit('error', f'Listening paused: {exc}')
        finally:
            self.lifecycle.cancel()
            if self.lifecycle.exit_requested:
                self.emit('exit', 'Closing JARVIS')
            self.acknowledge = None
            self.conversation_active = False
            self.session.clear_task_context()
            engine.close()
            self.emit('stopped', 'Microphone off')


@contextmanager
def listener_lock():
    """Prevent multiple JARVIS listeners from acting on the same utterance."""
    import msvcrt
    path = Path(__file__).resolve().parents[1] / 'data' / 'handsfree.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as lock:
        if lock.seek(0, 2) == 0:
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError('Another JARVIS hands-free window is already open. Use its Start/Pause controls.') from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def run_handsfree(session, device=None, listen=False, minimized=False):
    with listener_lock():
        return _run_window(session, device, listen, minimized)


def _run_window(session, device=None, listen=False, minimized=False):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText

    root = tk.Tk()
    root.title('JARVIS - Wake-word controls')
    from .ui_theme import apply_theme, header, status_card, style_transcript, insert_message
    apply_theme(root)
    display_scale = max(1.0, root.winfo_fpixels('1i') / 96)
    root.geometry(f'{min(960, int((root.winfo_screenwidth()-80)/display_scale))}x{min(660, int((root.winfo_screenheight()-120)/display_scale))}')
    root.minsize(780, 540)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(2, weight=1)
    header(root, 'Voice', 'Your voice. Your assistant. On this computer.')
    status = tk.StringVar(value='Paused - microphone off')
    status_card(root, status)
    log = ScrolledText(root, state='disabled', wrap='word')
    style_transcript(log)
    log.grid(row=2, column=0, padx=28, pady=(0, 14), sticky='nsew')
    controls = ttk.Frame(root)
    controls.grid(row=3, column=0, padx=24, pady=(0, 16), sticky='w')
    settings = ttk.Frame(root)
    settings.grid(row=4, column=0, padx=24, pady=(0, 20), sticky='ew')
    settings.columnconfigure(1, weight=1)
    ttk.Label(settings, text='Microphone').grid(row=0, column=0, padx=4)
    device_options = {'Windows default': None}
    try:
        for index, info in enumerate(sd.query_devices()):
            if info['max_input_channels'] > 0:
                device_options[f'{index}: {info["name"]}'] = index
    except sd.PortAudioError:
        pass
    if device is not None and device not in device_options.values():
        device_options[f'Device {device}'] = device
    chosen_device = tk.StringVar(value=next(label for label, value in device_options.items() if value == device))
    device_box = ttk.Combobox(settings, textvariable=chosen_device, values=list(device_options), state='readonly')
    device_box.grid(row=0, column=1, sticky='ew', padx=4)
    ttk.Label(settings, text='Command sensitivity').grid(row=0, column=2, padx=4)
    sensitivities = {'High (quiet voice)': DEFAULT_THRESHOLD, 'Standard': 0.012, 'Low (noisy room)': 0.025}
    sensitivity = tk.StringVar(value='High (quiet voice)')
    sensitivity_box = ttk.Combobox(settings, textvariable=sensitivity, values=list(sensitivities), state='readonly', width=20)
    sensitivity_box.grid(row=0, column=3, padx=4)
    level_text = tk.StringVar(value='Microphone off')
    ttk.Label(settings, textvariable=level_text).grid(row=1, column=0, columnspan=2, sticky='w', padx=4, pady=5)
    meter = ttk.Progressbar(settings, maximum=100)
    meter.grid(row=1, column=2, columnspan=2, sticky='ew', padx=4)
    events = queue.Queue()
    worker = None
    cancel = threading.Event()
    closing = False
    failed = False
    loop = HandsFreeLoop(session, lambda kind, value: events.put((kind, value)), device=device)

    def run_worker(token):
        try:
            import pythoncom
            pythoncom.CoInitialize()
            try:
                loop.run(token)
            finally:
                pythoncom.CoUninitialize()
        except Exception as exc:
            events.put(('error', f'Listening could not start: {exc}'))
            events.put(('stopped', 'Microphone off'))

    def append(value):
        prefix, separator, body = value.partition(': ')
        roles = {'Request': 'You', 'Reply': 'Jarvis', 'Notice': 'Notice', 'Error': 'Error', 'System': 'System'}
        insert_message(log, roles.get(prefix, 'System'), body if prefix in roles and separator else value)
        log.configure(state='normal')
        # Bound the UI transcript as well as the audio buffers.
        if int(log.index('end-1c').split('.')[0]) > 300:
            log.delete('1.0', '101.0')
        log.see('end')
        log.configure(state='disabled')

    def start():
        nonlocal worker, cancel, failed
        if worker is not None and worker.is_alive():
            return
        failed = False
        cancel = threading.Event()
        loop.device = device_options[chosen_device.get()]
        loop.threshold = sensitivities[sensitivity.get()]
        device_box.configure(state='disabled')
        sensitivity_box.configure(state='disabled')
        start_button.configure(state='disabled')
        worker = threading.Thread(target=run_worker, args=(cancel,), daemon=True)
        worker.start()

    def pause():
        loop.lifecycle.cancel()
        cancel.set()
        loop.session.clear_task_context()
        status.set('Pausing - current recognition/reply may need to finish'
                   if worker is not None and worker.is_alive() else 'Paused - microphone off')

    def close():
        nonlocal closing
        closing = True
        pause()
        start_button.configure(state='disabled')

    def background():
        # Window visibility must never implicitly start or stop the microphone.
        # Cancel a pending PC shutdown before hiding its countdown controls.
        loop.lifecycle.cancel()
        root.iconify()

    def show():
        if root.state() == 'iconic':
            root.deiconify()
            root.lift()

    start_button = ttk.Button(controls, text='Start listening', command=start, style='Accent.TButton')
    start_button.pack(side='left', padx=4)
    ttk.Button(controls, text='Pause / mute', command=pause).pack(side='left', padx=4)
    ttk.Button(controls, text='Quit completely', command=close).pack(side='left', padx=4)
    ttk.Button(controls, text='Cancel shutdown', command=lambda: append('Notice: ' + loop.lifecycle.cancel())).pack(side='left', padx=4)
    shutdown_status = tk.StringVar(value='')
    ttk.Label(settings, textvariable=shutdown_status).grid(row=2, column=0, columnspan=4, sticky='w', padx=4)
    root.protocol('WM_DELETE_WINDOW', background)

    def poll():
        nonlocal failed
        for _ in range(100):
            try:
                kind, value = events.get_nowait()
            except queue.Empty:
                break
            if kind == 'exit':
                close()
            elif kind == 'background':
                background()
            elif kind == 'level':
                if not cancel.is_set():
                    rms, detected = value
                    meter['value'] = min(100, rms * 2000)
                    level_text.set('Microphone input detected' if rms >= 0.001 else 'Low microphone signal')
            elif kind == 'error':
                show()
                failed = True
                status.set(value)
                append(value)
            elif kind == 'status':
                if not cancel.is_set():
                    status.set(value)
                    if 'microphone off' in value.lower():
                        meter['value'] = 0
                        level_text.set('Microphone off')
            elif kind == 'stopped':
                meter['value'] = 0
                level_text.set('Microphone off')
                if not failed:
                    status.set('Paused - microphone off')
            else:
                if kind == 'notice' and value.startswith('Wake phrase detected.'):
                    show()
                append(f'{kind.capitalize()}: {value}')
        remaining = loop.lifecycle.remaining()
        shutdown_status.set('' if remaining is None else f'PC SHUTDOWN IN {remaining}s - Cancel shutdown to stop')
        result = loop.lifecycle.tick()
        if result is not None:
            append('Notice: ' + result)
        if worker is None or not worker.is_alive():
            if closing:
                root.destroy()
                return
            start_button.configure(state='normal')
            device_box.configure(state='readonly')
            sensitivity_box.configure(state='readonly')
        root.after(100, poll)

    append('System: Say Hey Jarvis, wait for the spoken reply and Awake, then speak. Follow up within 20 seconds. Say end conversation to return to standby.')
    append('System: Try: Open Notepad / Find file README / Calculate four plus four. Use Pause / mute for privacy. No raw audio is saved.')
    append('System: X minimizes and keeps the current listening state. Say Close Jarvis to return to background wake standby. Say Jarvis to reopen. Quit completely stops the listener too.')
    def warm_chat():
        events.put(('notice', 'Preparing chat model in the background. Local app commands remain available.'))
        try:
            session.warmup()
            events.put(('notice', 'Chat model ready.'))
        except Exception:
            events.put(('notice', 'Chat warm-up unavailable. Local app commands still work; chat will retry on your next request.'))
    threading.Thread(target=warm_chat, daemon=True).start()
    root.after(100, poll)
    if listen:
        root.after(200, start)
    if minimized:
        root.after(250, background)
    root.mainloop()
    return 0
