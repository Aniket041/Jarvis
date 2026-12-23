"""One explicitly started voice question about a snapshot of a selected window."""
from dataclasses import dataclass
import re
from threading import Event

from .screen_guide import ScreenGuideError
from .screen_plan import number_command

RECORD_SECONDS = 20


def plan_draft(text):
    """An explicit preview prefix can fill the draft field, never confirm it."""
    match = re.fullmatch(r'(?:preview plan|प्लान प्रीव्यू|प्लॅन प्रीव्ह्यू)[,:]? +(.+)',
                         text.strip(), re.IGNORECASE)
    if not match:
        return None
    goal = match[1].strip().rstrip('.!?।')
    if not goal or not goal.isprintable() or len(goal) > 500:
        raise ScreenGuideError('Use a short one-line preview plan.')
    return 'Plan ' + goal


@dataclass(frozen=True)
class VoiceUpdate:
    request_id: int
    phase: str
    text: str = ''


class VoiceQuestion:
    def __init__(self, request_id, messages):
        self.request_id = request_id
        self.messages = messages
        self.finished = Event()
        self.cancelled = Event()

    def cancel(self):
        self.cancelled.set()
        self.finished.set()

    def send(self, phase, text=''):
        if not self.cancelled.is_set():
            self.messages.put(VoiceUpdate(self.request_id, phase, text))

    def run(self, guide, context, validate, *, engine=None, recorder=None):
        """Run off Tk's thread. No transcript is dispatched as an action."""
        try:
            from .voice import VoiceEngine, VoiceError, record_audio
            if engine is None:
                engine = VoiceEngine()
            if recorder is None:
                recorder = record_audio

            def current():
                if self.cancelled.is_set():
                    return False
                invalid = validate()
                if invalid:
                    raise ScreenGuideError(invalid)
                return not self.cancelled.is_set()

            if not current() or self.finished.is_set():
                return
            try:
                audio = recorder(seconds=RECORD_SECONDS, stop_requested=self.finished.is_set,
                                 write=lambda *_args, **_kw: self.send('recording'))
                self.finished.set()
                if not current():
                    return
                self.send('transcribing')
                question = engine.transcribe(audio)
                del audio
                if not current():
                    return
                if number_command(question) is not None:
                    self.send('numbers', question)
                    return
                draft = plan_draft(question)
                if draft is not None:
                    self.send('draft', draft)
                    return
                self.send('question', question)
                answer = guide.answer(question, context[0], elements_text=context[1])
                if not current():
                    return
                self.send('answer', answer)
                engine.speak(answer, cancelled=self.cancelled)
            except VoiceError as exc:
                self.send('error', str(exc))
            finally:
                engine.close()
        except ScreenGuideError as exc:
            self.send('error', str(exc))
        except Exception:
            self.send('error', 'Voice unavailable. Check the selected window and local audio setup.')
        finally:
            self.messages.put(VoiceUpdate(self.request_id, 'done'))

    def run_windows(self, guide, context, validate):
        import pythoncom
        pythoncom.CoInitialize()
        try:
            self.run(guide, context, validate)
        finally:
            pythoncom.CoUninitialize()
