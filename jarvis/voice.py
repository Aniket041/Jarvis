"""Explicitly triggered local recording, transcription, and Windows speech."""

from pathlib import Path
import re
import sqlite3
import time
import subprocess
import unicodedata
from .multilingual import app_command, spoken_reply

import numpy as np
import sounddevice as sd

from .chat import ChatError
from .app_catalog import close_app, list_apps
from .actions import open_app, handle_spoken_action
from .search import search_files
from .memory import PreferenceStore, handle_memory_command, HELP as MEMORY_HELP

MODEL_PATH = Path(__file__).resolve().parents[1] / ".cache" / "models" / "base.en"
TURBO_PATH = MODEL_PATH.with_name('large-v3-turbo')
SAMPLE_RATE = 16000
WAKE_REPLIES = {'hi': 'जी, बोलिए।', 'mr': 'हो, बोला.'}


def preferred_language():
    preference = PreferenceStore().all().get('language', '').strip().casefold()
    return {'hindi': 'hi', 'hinglish': 'hi', 'marathi': 'mr', 'english': 'en'}.get(preference)


class VoiceError(Exception):
    """Recoverable microphone, transcription, or speech-output error."""


def check_transcript(text, hint):
    """Reject clear decoding loops or script mismatches before any command parsing."""
    if not text:
        raise VoiceError("No clear speech detected. Please try again.")
    if hint in ('hi', 'mr') and any(
            ch.isalpha() and not unicodedata.name(ch, '').startswith(('LATIN ', 'DEVANAGARI '))
            for ch in text):
        raise VoiceError('Unexpected writing system for Hindi or Marathi. Please repeat the command.')
    if re.search(r'([^\W\d_])\1{7,}', text.casefold()):
        raise VoiceError('No clear speech detected. Repeating letters in the transcript. Please try again.')
    words = re.split(r'[\s,;.!?।]+', text.casefold())
    if any(len(word) >= 3 and not word.isdigit() and words[i:i+5] == [word]*5
           for i, word in enumerate(words)):
        raise VoiceError('No clear speech detected. Repeating words in the transcript. Please try again.')
    sentences = [' '.join(part.casefold().split()) for part in re.split(r'[.!?।]+', text) if part.strip()]
    long_sentences = [part for part in sentences if len(part.split()) >= 5]
    if any(a == b or a.startswith(b + ' ') or b.startswith(a + ' ')
           for index, a in enumerate(long_sentences) for b in long_sentences[index + 1:]):
        raise VoiceError('No clear speech detected. Repeating phrases in the transcript. Please try again.')


def record_audio(device=None, seconds=30, stop_requested=None, write=print):
    """Capture mono float32 audio; close the microphone on every exit path."""
    if not 0 < seconds <= 30:
        raise VoiceError("Recording duration must be between 0 and 30 seconds.")
    chunks = []
    statuses = []
    remaining = int(SAMPLE_RATE * seconds)

    def callback(indata, frames, timing, status):
        nonlocal remaining
        if status:
            statuses.append(str(status))
        take = min(frames, remaining)
        chunks.append(indata[:take, 0].copy())
        remaining -= take
        if remaining <= 0:
            raise sd.CallbackStop

    try:
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", device=device, callback=callback) as stream:
            write("RECORDING - press Enter to stop (maximum 30 seconds).", flush=True)
            deadline = time.monotonic() + seconds
            while stream.active and time.monotonic() < deadline:
                if stop_requested is not None and stop_requested():
                    break
                time.sleep(0.02)
    except (sd.PortAudioError, ValueError, OSError) as exc:
        raise VoiceError(
            "Cannot record from this microphone. Check Windows microphone permissions "
            "and use --list-audio-devices / --input-device to choose another input. "
            f"Details: {exc}"
        ) from exc
    if statuses:
        raise VoiceError("Audio capture was interrupted or overflowed. Please record again.")
    if not chunks:
        raise VoiceError("No audio was captured. Please try again.")
    return np.concatenate(chunks)


def enter_pressed():
    import msvcrt
    while msvcrt.kbhit():
        key = msvcrt.getwch()
        if key == "\x03":
            raise KeyboardInterrupt
        if key in {"\r", "\n"}:
            return True
    return False


class VoiceEngine:
    def __init__(self, model_path=None):
        multi = MODEL_PATH.with_name('base')
        ready = all((multi / name).is_file() for name in ('config.json', 'model.bin', 'vocabulary.txt', 'tokenizer.json'))
        self.model_path = Path(model_path) if model_path is not None else (multi if ready else MODEL_PATH)
        self.language = 'en'
        self.model = None
        self.speaker = None
        self.backend = 'Whisper'

    def prepare(self):
        if self.model is not None:
            return
        required = ("model.bin", "config.json", "tokenizer.json")
        if self.model_path == TURBO_PATH:
            required += ("vocabulary.json", "preprocessor_config.json")
        else:
            required += ("vocabulary.txt",)
        if any(not (self.model_path / name).is_file() for name in required):
            raise VoiceError("Speech model is incomplete. Run: .\\.venv\\Scripts\\python.exe scripts\\prepare_voice.py")
        try:
            from faster_whisper import WhisperModel
            self.model = WhisperModel(str(self.model_path), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
        except Exception as exc:
            if 'application control' in str(exc).lower():
                try:
                    from .windows_speech import WindowsSpeechModel
                    self.model = WindowsSpeechModel()
                    self.backend = 'Windows offline English recognition (Whisper blocked by Application Control)'
                    return
                except Exception as fallback_error:
                    raise VoiceError(
                        'Windows Application Control blocked Whisper and Windows speech fallback failed. '
                        f'Microphone off. Details: {fallback_error}'
                    ) from fallback_error
            raise VoiceError(f"Cannot load the local speech model. Rerun scripts/prepare_voice.py. Details: {exc}") from exc

    def transcribe(self, audio, *, language_hint=None):
        if language_hint not in (None, 'hi', 'mr', 'en'):
            raise VoiceError('Unsupported transcription language.')
        # Reject short/silent input before running Whisper to avoid silence hallucinations.
        if isinstance(audio, np.ndarray):
            if audio.ndim != 1 or not np.isfinite(audio).all():
                raise VoiceError("Audio must be a finite mono recording.")
            if len(audio) < SAMPLE_RATE // 4 or float(np.max(np.abs(audio))) < 0.002:
                raise VoiceError("No clear speech detected. Speak closer to the microphone and try again.")
        self.prepare()
        try:
            turbo = self.model_path == TURBO_PATH and self.backend == 'Whisper'
            multilingual = turbo or (self.model_path.name == 'base' and self.backend == 'Whisper')
            if language_hint in ('hi', 'mr') and not multilingual:
                raise VoiceError('Hindi and Marathi require local multilingual Whisper.')
            hint = (language_hint or preferred_language()) if multilingual else 'en'
            segments, info = self.model.transcribe(
                audio, language=hint, vad_filter=True,
                **({'beam_size': 3, 'temperature': 0.0} if turbo else {'beam_size': 5}),
                condition_on_previous_text=False,
                initial_prompt=None if multilingual else "JARVIS. Notepad. Calculator. Find file README.",
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            raise VoiceError(f"Transcription failed. Please try recording again. Details: {exc}") from exc
        check_transcript(text, hint)
        command = app_command(text)
        self.language = command[2] if command else getattr(info, 'language', 'en')
        return text

    def acknowledge(self):
        # The previous conversation's detected language can differ from the saved preference.
        try:
            self.language = preferred_language() or 'en'
        except (OSError, sqlite3.Error):
            self.language = 'en'
        if self.language in WAKE_REPLIES:
            try:
                self.speak(WAKE_REPLIES[self.language])
                return
            except VoiceError:
                # Keep wake usable when the optional Indic voice is unavailable.
                self.language = 'en'
        self.speak('Yes?')

    def speak(self, text, *, cancelled=None):
        try:
            if cancelled is not None and cancelled.is_set():
                return
            text = spoken_reply(text, self.language)
            if re.search(r'[\u0900-\u097f]', text):
                import winsound
                engine = MODEL_PATH.parents[1] / 'speech/offline/eSpeak NG/espeak-ng.exe'
                if not engine.is_file():
                    raise VoiceError('Offline Indic voice engine missing. See README multilingual setup.')
                voice = 'mr' if self.language == 'mr' else 'hi'
                if cancelled is not None:
                    # Play directly in a dedicated child so Stop affects only this utterance.
                    with subprocess.Popen(
                        [str(engine), f'--path={engine.parent}', '-v', voice, '-b', '1', '--stdin'],
                        stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
                    ) as child:
                        try:
                            child.stdin.write(text.encode('utf-8'))
                            child.stdin.close()
                            deadline = time.monotonic() + 90
                            while child.poll() is None:
                                if cancelled.wait(0.05):
                                    return
                                if time.monotonic() >= deadline:
                                    raise VoiceError('Speech timed out.')
                            if child.returncode:
                                raise VoiceError('Offline voice playback failed.')
                        finally:
                            if child.poll() is None:
                                child.terminate()
                    return
                audio = subprocess.run([str(engine), f'--path={engine.parent}', '-v', voice, '-b', '1', '--stdout', '--stdin'],
                                       input=text.encode('utf-8'), capture_output=True, check=True,
                                       timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
                winsound.PlaySound(audio.stdout, winsound.SND_MEMORY)
                return
            if self.speaker is None:
                import win32com.client
                self.speaker = win32com.client.Dispatch('SAPI.SpVoice')
                self.speaker.Rate = 0
                self.speaker.Volume = 100
            # Synchronous plain text: each call completes before mic reopens.
            # Bypass pyttsx3's event loop, which skipped subsequent utterances.
            if cancelled is None:
                self.speaker.Speak(text, 16)
            elif not cancelled.is_set():
                self.speaker.Speak(text, 17)  # Async, plain text.
                while not self.speaker.WaitUntilDone(50):
                    if cancelled.is_set():
                        self.close()
                        break
        except Exception as exc:
            self.close()
            raise VoiceError(f"Speech output failed. The reply is still available as text. Details: {exc}") from exc

    def close(self):
        if self.speaker is not None:
            try:
                self.speaker.Speak('', 2)  # Purge pending speech on this voice only.
            except Exception:
                pass
            self.speaker = None


def run_voice(session, engine=None, device=None, read=input, write=print, recorder=record_audio):
    engine = engine if engine is not None else VoiceEngine()
    write("JARVIS voice | local speech | Enter starts recording; Enter stops it.")
    write("Type /reset, /help, or exit at the prompt. Ctrl+C quits.")
    write("Say 'open Notepad', 'open Calculator' or 'open browser' (Microsoft Edge) to launch an app.")
    write("Say 'find file README' or type /find README to search project filenames.")
    try:
        write("Loading local speech model...", flush=True)
        engine.prepare()
        while True:
            typed = read("Press Enter to speak> ").strip()
            command = typed.lower()
            memory_result = handle_memory_command(typed)
            if memory_result is not None:
                write(memory_result)
                continue
            if command in {"exit", "quit", "/exit"}:
                break
            if command == "/reset":
                session.reset()
                write("Conversation cleared.")
                continue
            if command == "/help":
                write(MEMORY_HELP)
                write("/apps lists installed apps; /apps refresh rescans; /close NAME requests normal window closure.")
                write("Say find file NAME or type /find NAME to search the approved Jarvis folder.")
                write("Enter starts/stops recording (30-second limit). /reset clears context. Say open Notepad or open Calculator, or type /open notepad, /open calculator or /open browser. exit quits.")
                continue
            if command == "/open" or command.startswith("/open "):
                answer = open_app(command[5:].strip())
                session.record_local_action(command, answer)
                write(answer)
                continue
            if command == '/apps' or command == '/apps refresh':
                write(list_apps(refresh=command.endswith('refresh')))
                continue
            if command == '/close' or command.startswith('/close '):
                answer = close_app(command[6:].strip())
                session.record_local_action(command, answer)
                write(answer)
                continue
            if command == "/find" or command.startswith("/find "):
                answer = search_files(command[5:].strip())
                session.record_local_action(command, answer)
                write(answer)
                continue
            if command:
                write("Press Enter to record, or type /help. Use normal chat mode for typed messages.")
                continue
            try:
                audio = recorder(device=device, stop_requested=enter_pressed, write=write)
                write("Recording stopped. Transcribing...", flush=True)
                text = engine.transcribe(audio)
                write(f"You said> {text}")
                if text.lstrip().casefold().startswith('/project'):
                    write('Use text mode for project slash commands.')
                    continue
                answer = handle_spoken_action(text)
                if answer is None:
                    write("JARVIS is thinking...", flush=True)
                    answer = session.ask(text)
                else:
                    session.record_local_action(text, answer)
                write(f"JARVIS> {answer}")
                engine.speak('The installed app names are displayed in the terminal.'
                             if 'discovered apps:' in answer else answer)
            except (VoiceError, ChatError) as exc:
                write(str(exc))
    except VoiceError as exc:
        write(str(exc))
        return 1
    except (EOFError, KeyboardInterrupt):
        write("")
    finally:
        engine.close()
    write("Goodbye.")
    return 0



