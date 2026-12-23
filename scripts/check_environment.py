"""Check dependencies and local services without recording audio or opening apps."""

import argparse
import importlib
import importlib.metadata
import json
import sqlite3
import sys
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.chat import DEFAULT_MODEL, DEFAULT_GPU_LAYERS, KEEP_ALIVE
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inference", action="store_true", help="Also test the local AI model")
    args = parser.parse_args()
    failures = []

    def check(name, operation):
        try:
            result = operation()
            print(f"PASS {name}: {result}", flush=True)
        except Exception as exc:
            failures.append(name)
            print(f"FAIL {name}: {exc}", flush=True)

    print(f"Python {sys.version.split()[0]} | {sys.executable}", flush=True)
    for package, module in [
        ("ollama", "ollama"),
        ("sounddevice", "sounddevice"),
        ("numpy", "numpy"),
        ("pyttsx3", "pyttsx3"),
        ("pywin32", "win32api"),
    ]:
        def load(package=package, module=module):
            importlib.import_module(module)
            return importlib.metadata.version(package)
        check(package, load)

    def recognition():
        from jarvis.voice import VoiceEngine
        engine = VoiceEngine()
        try:
            engine.prepare()
            return engine.backend
        finally:
            engine.close()
    check('Command speech recognition', recognition)

    def wake():
        from jarvis.wakeword import WakeDetector
        import numpy as np
        detector = WakeDetector()
        if detector.detected(np.zeros(1280, dtype=np.int16)):
            raise RuntimeError('Unexpected wake activation on silence')
        return 'Hey Jarvis ONNX detector loaded; silence inactive'
    check('Wake detector', wake)

    def database():
        with sqlite3.connect(":memory:") as connection:
            assert connection.execute("select 1").fetchone() == (1,)
        return sqlite3.sqlite_version
    check("SQLite", database)

    def ui():
        import tkinter
        return f"Tcl {tkinter.Tcl().eval('info patchlevel')} (no window opened)"
    check("Tkinter", ui)

    def audio():
        import sounddevice as sd
        inputs = [d for d in sd.query_devices() if d['max_input_channels'] > 0]
        outputs = [d for d in sd.query_devices() if d['max_output_channels'] > 0]
        if not inputs or not outputs:
            raise RuntimeError("No input or output audio devices detected")
        sd.check_input_settings(channels=1, dtype="float32")
        sd.check_output_settings(channels=1, dtype="float32")
        return f"{len(inputs)} input / {len(outputs)} output entries; default formats supported"
    check("Audio devices", audio)

    def speech():
        import win32com.client
        engine = win32com.client.Dispatch('SAPI.SpVoice')
        voices = engine.GetVoices()
        if not voices.Count:
            raise RuntimeError("No Windows speech voices found")
        return f"{voices.Count} Windows voices available via direct SAPI"
    check("Windows speech engine", speech)

    def models():
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as response:
            names = [model["name"] for model in json.load(response)["models"]]
        if DEFAULT_MODEL not in names:
            raise RuntimeError(f"{DEFAULT_MODEL} missing; available: {names}")
        return ", ".join(names)
    check("Ollama models", models)

    if args.inference:
        def inference():
            from ollama import Client
            response = Client(host="http://127.0.0.1:11434", timeout=120).chat(
                model=DEFAULT_MODEL,
                messages=[{"role": "user", "content": "Reply with one short sentence confirming you are ready."}],
                options={"num_predict": 40, "num_ctx": 4096, "temperature": 0, "num_gpu": DEFAULT_GPU_LAYERS},
                keep_alive=KEEP_ALIVE,
            )
            content = response.message.content.strip()
            if not content:
                raise RuntimeError("Model returned an empty reply")
            return content
        check("Local AI inference", inference)

    print(f"\nResult: {len(failures)} failed checks", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
