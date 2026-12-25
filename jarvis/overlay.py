"""Qt desktop overlay. All UI mutations happen on the GUI thread."""
from pathlib import Path
import re
import sys
import threading

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot, Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine

from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

from .chat import ChatError, ChatSession
from .desktop import respond
from .sample_report import STEPS


class Assistant(QObject):
    changed = Signal()
    event = Signal(str, object)
    volume = Signal(float)
    reveal = Signal()
    quitRequested = Signal()

    def __init__(self, session, store):
        super().__init__()
        self.session, self.store = session, store
        self.mode = 'panel'
        self.voice_state = 'off'
        self.voice = None
        self.cancel = threading.Event()
        self.gate = threading.Event()
        self.gate.set()
        self.busy = self.stopping = self.closing = False
        self.messages = []
        self.steps = []
        self.done = 0
        self.task = ''
        self.seconds = None
        self.event.connect(self.receive, Qt.ConnectionType.QueuedConnection)
        self.timer = QTimer(self, interval=200)
        self.timer.timeout.connect(self.countdown)
        self.session.report_checkpoint = self.checkpoint

    @Property('QVariantMap', notify=changed)
    def state(self):
        return dict(mode=self.mode, voice=self.voice_state, busy=self.busy,
                    stopping=self.stopping, task=self.task, steps=self.steps, done=self.done,
                    paused=not self.gate.is_set(), messages=self.messages,
                    seconds=self.seconds if self.seconds is not None else -1)

    def append(self, role, text):
        self.messages = (self.messages + [dict(role=role, body=str(text))])[-80:]

    @Slot(str)
    def showMode(self, mode):
        if mode not in ('orb', 'pill', 'panel'):
            return
        if mode == 'orb' and self.voice_state not in ('off', 'waiting', 'muting'):
            self.mute()
        if mode == 'orb' and self.voice:
            self.voice.lifecycle.cancel()
            self.seconds = None
        self.mode = mode
        self.changed.emit()

    def checkpoint(self, step):
        self.event.emit('step', step)
        self.gate.wait()

    def sync_task(self, reply):
        report, plan = self.session.pending_report, self.session.pending_plan
        if report:
            if self.task != 'report' or getattr(self, 'group', None) != report.group:
                self.done = 0
            self.group = report.group
            self.task = 'report'
            self.steps = [s.capitalize() for s in STEPS]
            count = re.search(r'Verified (\d)/3', reply)
            if count:
                self.done = int(count[1])
            if report.paused:
                self.gate.clear()
        elif plan:
            self.task = 'plan'
            self.steps = [s.describe() for s in plan.steps]
            self.done = plan.index
        elif self.session.pending_tool:
            self.task = 'tool'
            self.steps = [self.session.pending_tool[0].describe()]
            self.done = 0
        else:
            self.task, self.steps, self.done = '', [], 0
            self.gate.set()

    @Slot(str, result=bool)
    def send(self, text):
        text = text.strip()
        if not text or len(text) > 2000 or self.busy or self.closing:
            return False
        if self.voice_state not in ('off', 'waiting'):
            return False
        if self.voice:
            self.mute()
        self.busy, self.stopping = True, False
        self.gate.set()
        if text.lower() == '/reset':
            self.messages = []
        else:
            self.append('You', text)
        self.showMode('panel')

        def worker():
            try:
                reply = respond(self.session, text, self.store)
            except ChatError as exc:
                reply = str(exc)
            except Exception:
                reply = 'Could not finish the request. Check your local service and project folder.'
            self.event.emit('answer', reply)
        threading.Thread(target=worker, daemon=True).start()
        return True

    @Slot()
    def pause(self):
        if self.task != 'report' or self.stopping:
            return
        if self.busy:
            if self.gate.is_set():
                self.gate.clear()
            else:
                self.gate.set()
            self.changed.emit()
        else:
            self.send('pause report' if self.gate.is_set() else 'resume report')

    @Slot()
    def stop(self):
        if self.voice_state != 'off':
            self.mute()
        if self.busy:
            self.stopping = True
            self.session.clear_task_context()
            self.gate.set()
        elif self.task:
            self.send('cancel')
        self.changed.emit()

    @Slot()
    def mute(self):
        self.cancel.set()
        if self.voice_state != 'off':
            self.voice_state = 'muting'
        if self.voice:
            self.voice.lifecycle.cancel()
            self.seconds = None
        self.volume.emit(0)
        self.showMode('panel')

    @Slot(bool)
    def listen(self, awake=True):
        if self.busy or self.voice_state != 'off' or self.closing or self.task:
            return
        self.cancel = threading.Event()
        self.voice_state = 'loading'
        if awake:
            self.showMode('pill')
        token = self.cancel

        def worker():
            try:
                import pythoncom
                from .handsfree import HandsFreeLoop, listener_lock
                with listener_lock():
                    pythoncom.CoInitialize()
                    try:
                        # Keep spoke-to-act proposals isolated from keyboard confirmations.
                        session = ChatSession(model=self.session.model, preferences=self.store,
                                              gpu_layers=self.session.gpu_layers)
                        def warmup():
                            try:
                                session.warmup()
                            except Exception:
                                pass  # Local commands remain usable without Ollama.
                        threading.Thread(target=warmup, daemon=True).start()
                        loop = HandsFreeLoop(session, self.event.emit)
                        self.event.emit('loop', loop)
                        if not token.is_set():
                            loop.run(token, awake=awake)
                    finally:
                        pythoncom.CoUninitialize()
            except Exception as exc:
                self.event.emit('error', f'Voice unavailable. {exc}')
            finally:
                self.event.emit('released', None)
        threading.Thread(target=worker, daemon=True).start()

    @Slot()
    def countdown(self):
        if not self.voice:
            return
        remaining = self.voice.lifecycle.remaining()
        if remaining != self.seconds:
            self.seconds = remaining
            self.showMode('panel')
        result = self.voice.lifecycle.tick()
        if result:
            self.append('Notice', result)
            self.changed.emit()

    @Slot()
    def cancelShutdown(self):
        if self.voice:
            self.append('Notice', self.voice.lifecycle.cancel())
            self.seconds = None
            self.changed.emit()

    @Slot(str, object)
    def receive(self, kind, value):
        if kind == 'level':
            if self.voice_state == 'listening':
                self.volume.emit(min(1.0, value[0] * 24))
            return
        if kind == 'loop':
            self.voice = value
            self.timer.start()
        elif kind == 'released':
            self.timer.stop()
            self.voice = self.seconds = None
            self.voice_state = 'off'
            self.volume.emit(0)
        elif kind == 'exit':
            self.close()
        elif kind == 'step':
            self.done = value
        elif kind == 'answer':
            self.busy = False
            if self.stopping:
                self.session.clear_task_context()
                self.append('Notice', 'Stopped. Actions already started may have finished.')
            else:
                self.append('Jarvis', value)
            self.stopping = False
            self.sync_task(str(value))
        elif kind == 'error':
            self.append('Notice', value)
            self.showMode('panel')
        elif not self.cancel.is_set():
            if kind == 'background':
                self.voice_state = 'waiting'
                self.showMode('orb')
            elif kind == 'status':
                prefix = value.split()[0]
                self.voice_state = {'Waiting': 'waiting', 'Awake': 'listening',
                                    'Acknowledging': 'waking', 'Preparing': 'waking',
                                    'Recognizing': 'recognizing', 'Processing': 'thinking',
                                    'Speaking': 'speaking'}.get(prefix, 'loading')
                if prefix == 'Awake' and self.seconds is None:
                    self.showMode('pill')
                elif prefix == 'Waiting' and self.seconds is None:
                    self.showMode('orb')
                elif prefix in ('Processing', 'Speaking'):
                    self.showMode('panel')
            elif kind in ('reply', 'request'):
                self.append('You' if kind == 'request' else 'Jarvis', value)
                self.showMode('panel')
            elif kind == 'notice':
                if value.startswith('Wake phrase detected'):
                    self.showMode('pill')
                elif not value.startswith(('Speech recognition:', 'Conversation idle', 'Conversation ended')):
                    self.append('Notice', value)
                    self.showMode('panel')
        self.changed.emit()
        if self.closing and not self.busy and self.voice_state == 'off':
            self.quitRequested.emit()

    @Slot()
    def close(self):
        self.closing = True
        self.cancel.set()
        if self.voice:
            self.voice.lifecycle.cancel()
        self.session.clear_task_context()
        self.gate.set()
        if not self.busy and self.voice_state == 'off':
            self.quitRequested.emit()
        else:
            self.stopping = True
            self.changed.emit()


def load_ui(assistant):
    QQuickStyle.setStyle('Basic')
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('assistant', assistant)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name('overlay_ui') / 'Main.qml')))
    if not engine.rootObjects():
        raise RuntimeError('Could not load the JARVIS desktop interface.')
    return engine


def run_overlay(session, store, *, listen=False):
    app = QGuiApplication([sys.argv[0]])
    app.setApplicationName('JARVIS')
    icon = Path(__file__).resolve().parents[1] / '.cache/desktop-build/Jarvis.ico'
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    name = 'JarvisOverlay-' + Path.home().name
    client = QLocalSocket()
    client.connectToServer(name)
    if client.waitForConnected(300):
        client.disconnectFromServer()
        return 0
    if not server.listen(name):
        raise RuntimeError('Unable to start the JARVIS window.')
    assistant = Assistant(session, store)
    engine = load_ui(assistant)
    assistant.quitRequested.connect(app.quit)

    def activate():
        while server.hasPendingConnections():
            server.nextPendingConnection().deleteLater()
        assistant.showMode('panel')
        assistant.reveal.emit()
    server.newConnection.connect(activate)
    if listen:
        assistant.listen(False)
    result = app.exec()
    server.close()
    return result
