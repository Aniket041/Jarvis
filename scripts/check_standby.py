"""Measure real microphone standby only; no transcription, speech or actions.

Close/pause the normal listener first to avoid competing microphone streams.
Loads the normal speech model to include its standby memory footprint, then
samples wake detection. No audio is saved. This excludes the UI and Ollama.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.voice import VoiceEngine
from jarvis.wakeword import WakeDetector, wait_for_wake


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=30)
    parser.add_argument('--input-device', type=int)
    args = parser.parse_args()
    if not 5 <= args.seconds <= 60:
        parser.error('--seconds must be between 5 and 60')
    import win32api
    import win32process
    engine = VoiceEngine()
    timer = None
    try:
        engine.prepare()
        detector = WakeDetector()
        stop = threading.Event()
        memory = []
        def sample_level(rms, detected):
            memory.append(win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())['WorkingSetSize'])
        start, cpu = time.perf_counter(), time.process_time()
        timer = threading.Timer(args.seconds, stop.set)
        timer.start()
        activations = 0
        print(f'Standby measurement: {args.seconds}s. Microphone active; no commands or playback.', flush=True)
        while not stop.is_set():
            if wait_for_wake(stop, detector, args.input_device, sample_level):
                activations += 1
        elapsed = time.perf_counter() - start
        report = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(),
                      elapsed_seconds=round(elapsed, 3),
                      cpu_percent_one_core=round((time.process_time()-cpu)/elapsed*100, 2),
                      working_set_mib_min=round(min(memory)/1048576, 1) if memory else None,
                      working_set_mib_max=round(max(memory)/1048576, 1) if memory else None,
                      frames=len(memory), wake_activations=activations, backend=engine.backend,
                      scope='Real microphone/wake pipeline with speech model loaded; excludes GUI, launcher and Ollama. No transcription, playback or actions. Room conditions user-controlled.')
        path = Path(__file__).resolve().parents[1] / '.cache' / 'standby-resources.json'
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2), flush=True)
        return 0 if memory else 1
    finally:
        if timer is not None:
            timer.cancel()
        engine.close()


if __name__ == '__main__':
    raise SystemExit(main())
