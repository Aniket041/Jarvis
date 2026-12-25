"""Run with the project environment's Python: python -m jarvis."""

import argparse
import sys

from .chat import ChatError, ChatSession, DEFAULT_MODEL, DEFAULT_GPU_LAYERS
from .app_catalog import close_app, list_apps
from .actions import open_app
from .search import search_files
from .memory import PreferenceStore, handle_memory_command, HELP as MEMORY_HELP
from .resources import CODING_RAM_MB
from .database_review import handle_database_command


def run_chat(session, read=input, write=print):
    write(f"JARVIS | local model: {session.model}")
    write("Type a message. Commands: /help, /reset, exit. Ctrl+C also quits.")
    write("Recent conversation stays in memory for this session only.")
    try:
        while True:
            text = read("You> ").strip()
            if not text:
                continue
            from .code_review import handle_code_command
            code_result = handle_database_command(text, session)
            if code_result is None:
                code_result = handle_code_command(session, text)
            if code_result is not None:
                write(code_result)
                continue
            command = text.lower()
            memory_result = handle_memory_command(text)
            if memory_result is not None:
                write(memory_result)
                continue
            if command in {"exit", "quit", "/exit"}:
                break
            if command == "/help":
                write(MEMORY_HELP)
                write("/db for an offline SQLite tenant relationship check.")
                write("/project manages local projects, requirements, notes and tasks.")
                write("/code opens the text-only reviewed code proposal workflow.")
                write('Try "Create a sample sales report by region" to preview the local test workflow.')
                write("/apps lists installed apps; /apps refresh rescans; /close NAME requests normal window closure.")
                write("/find NAME searches filenames in the approved Jarvis folder.")
                write("/reset starts a fresh conversation. /open notepad, /open calculator or /open browser opens an app. exit quits. Messages can be up to 2000 characters.")
                continue
            if command == "/reset":
                session.reset()
                write("Conversation cleared.")
                continue
            if command == "/open" or command.startswith("/open "):
                answer = open_app(text[5:].strip())
                session.record_local_action(text, answer)
                write(answer)
                continue
            if command == '/apps' or command == '/apps refresh':
                write(list_apps(refresh=command.endswith('refresh')))
                continue
            if command == '/close' or command.startswith('/close '):
                answer = close_app(command[6:].strip())
                session.record_local_action(text, answer)
                write(answer)
                continue
            if command == "/find" or command.startswith("/find "):
                answer = search_files(text[5:].strip())
                session.record_local_action(text, answer)
                write(answer)
                continue
            if text.startswith("/") and command.split()[0] != '/project':
                write("Unknown command. Type /help for available commands.")
                continue
            write("JARVIS is thinking...", flush=True)
            try:
                write(f"JARVIS> {session.ask(text)}\n")
            except ChatError as exc:
                write(f"JARVIS> {exc}\n")
    except (EOFError, KeyboardInterrupt):
        write("")
    write("Goodbye.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Chat with JARVIS using a local Ollama model.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Installed Ollama model name")
    parser.add_argument('--coding-model', choices=tuple(CODING_RAM_MB),
                        help='Optional installed local model for reviewed code only')
    parser.add_argument('--cpu', action='store_true', help='Use CPU-only chat instead of GPU acceleration')
    parser.add_argument("--voice", action="store_true", help="English voice conversation with Enter-to-record controls")
    parser.add_argument("--desktop", action="store_true", help="Open the desktop assistant with voice off by default")
    parser.add_argument("--classic", action="store_true", help="Use the original desktop or hands-free controls")
    parser.add_argument('--hands-free', action='store_true', help='Open hands-free controls and start waiting for Hey Jarvis')
    parser.add_argument('--paused', action='store_true', help='Open hands-free controls with microphone off')
    parser.add_argument('--minimized', action='store_true', help='Start hands-free controls minimized to the taskbar')
    parser.add_argument('--listen', action='store_true', help='Start microphone listening immediately; requires --hands-free')
    parser.add_argument('--startup', choices=['status', 'enable', 'disable'], help='Manage Windows sign-in listening; enable activates the microphone at next sign-in')
    parser.add_argument("--input-device", type=int, help="Microphone index from --list-audio-devices")
    parser.add_argument("--list-audio-devices", action="store_true", help="List audio devices and exit")
    parser.add_argument("--test-speaker", action="store_true", help="Play a short spoken test without loading the speech model or microphone")
    args = parser.parse_args()
    if args.coding_model and (args.voice or args.hands_free or args.startup or args.list_audio_devices or args.test_speaker):
        parser.error('--coding-model is for text or desktop sessions only')
    if args.listen and not args.hands_free:
        parser.error('--listen requires --hands-free')
    if args.minimized and not args.hands_free:
        parser.error('--minimized requires --hands-free')
    if args.paused and (not args.hands_free or args.listen):
        parser.error('--paused requires --hands-free and cannot combine with --listen')
    modes = [args.desktop, args.voice, args.hands_free, args.test_speaker, args.list_audio_devices, args.startup is not None]
    if sum(bool(mode) for mode in modes) > 1:
        parser.error('Choose one launch mode or startup operation at a time')
    if args.startup:
        from .startup import configure_startup
        print(configure_startup(args.startup))
        return 0
    if args.classic and not (args.desktop or args.hands_free):
        parser.error('--classic requires --desktop or --hands-free')
    startup_overlay = args.hands_free and args.minimized and args.listen and args.input_device is None
    if (args.desktop or startup_overlay) and not args.classic and args.input_device is None:
        try:
            from .overlay import run_overlay
        except ImportError:
            pass  # Keep the original interface available without Qt.
        else:
            store = PreferenceStore()
            session = ChatSession(model=args.model, preferences=store, coding_model=args.coding_model,
                                  gpu_layers=0 if args.cpu else DEFAULT_GPU_LAYERS)
            return run_overlay(session, store, listen=(startup_overlay or not args.paused))
    if args.hands_free:
        from .handsfree import run_handsfree
        return run_handsfree(ChatSession(model=args.model, preferences=PreferenceStore(), gpu_layers=0 if args.cpu else DEFAULT_GPU_LAYERS), device=args.input_device, listen=not args.paused, minimized=args.minimized)
    if args.desktop:
        if args.voice or args.test_speaker or args.list_audio_devices or args.input_device is not None:
            parser.error('--desktop cannot be combined with audio options')
        from .desktop import run_desktop
        store = PreferenceStore()
        return run_desktop(ChatSession(model=args.model, preferences=store, coding_model=args.coding_model,
                                       gpu_layers=0 if args.cpu else DEFAULT_GPU_LAYERS), store)
    if args.test_speaker:
        from .voice import VoiceEngine, VoiceError
        engine = VoiceEngine()
        try:
            print("Playing a test through the Windows default speech output...", flush=True)
            engine.speak("Hello. This is Jarvis. This is a speaker test.")
            print("Speech playback completed. If silent, check Windows output device and volume mixer.")
            return 0
        except VoiceError as exc:
            print(str(exc))
            return 1
        finally:
            engine.close()
    if args.list_audio_devices:
        import sounddevice as sd
        try:
            print(sd.query_devices())
        except sd.PortAudioError as exc:
            print(f"Cannot list audio devices: {exc}")
            return 1
        return 0
    if args.voice:
        if not sys.stdin.isatty():
            print("Voice mode needs an interactive Windows terminal. Run this command directly without piping input.")
            return 1
        from .voice import run_voice
        return run_voice(ChatSession(model=args.model, preferences=PreferenceStore(), gpu_layers=0 if args.cpu else DEFAULT_GPU_LAYERS), device=args.input_device)
    return run_chat(ChatSession(model=args.model, preferences=PreferenceStore(), coding_model=args.coding_model,
                                gpu_layers=0 if args.cpu else DEFAULT_GPU_LAYERS))


if __name__ == "__main__":
    raise SystemExit(main())
