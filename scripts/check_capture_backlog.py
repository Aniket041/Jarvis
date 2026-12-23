"""Test slow-consumer capture using only generated 1080p frames, no desktop or audio."""
import argparse
import gc
from pathlib import Path
from queue import Empty
import sys
import time
import tracemalloc
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.screen_demo import (
    CaptureFailure, CaptureFrame, CaptureObservation, CaptureWorker,
    CAPTURE_INTERVAL_SECONDS, sample_frame_luma,
)

WIDTH, HEIGHT = 1920, 1080
SIZE = WIDTH * HEIGHT * 3


def run(count, interval):
    generated = interpreted = replacements = received = 0
    last = -1
    gone = Event()

    def capture(_):
        nonlocal generated
        generated += 1
        return CaptureFrame(WIDTH, HEIGHT, bytes([40 if generated % 2 else 210])*SIZE,
                            float(generated), (0, 0), 120)

    def interpret(frame):
        nonlocal interpreted
        interpreted += 1
        return CaptureObservation(frame, 'fixture', 'READY')

    # Warm up the numeric library before measuring retained image buffers.
    sample_frame_luma(CaptureFrame(1, 1, b'abc', 0))
    worker = CaptureWorker(capture=capture, validate=lambda _: 'closed' if gone.is_set() else None,
                           interpret=interpret, interval=interval)
    start = time.monotonic()
    tracemalloc.start()
    worker.start(1)
    try:
        while generated < count:
            if not worker.is_alive or time.monotonic() > start + count*(interval+.5) + 30:
                raise RuntimeError('Capture stopped or exceeded its limit')
            # Simulate a display consumer that is five times slower than the producer.
            time.sleep(5*interval)
            if worker.messages.qsize() > 1:
                raise RuntimeError('Unbounded capture queue')
            try:
                item = worker.messages.get_nowait()
            except Empty:
                continue
            if not isinstance(item, CaptureObservation) or item.frame.captured_at <= last:
                raise RuntimeError('Unexpected or out of order observation')
            last = item.frame.captured_at
            received += 1
            replacements += int(item.skipped)
            del item
            if received % 60 == 0:
                print('Frames', generated, 'peak tracked MB', round(tracemalloc.get_traced_memory()[1]/2**20, 1),
                      flush=True)
        gone.set()
        worker._thread.join(interval+5)
        if (worker.is_alive or worker.messages.get_nowait() != CaptureFailure('closed')
                or not worker.messages.empty() or not replacements or interpreted != generated):
            raise RuntimeError('Target loss or skipped observation went undetected')
    finally:
        worker.stop()
        worker._thread.join(5)
    gc.collect()
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if retained >= SIZE or peak > 5*SIZE:
        raise RuntimeError('Excess image retention')
    print(f'{generated} captures, {received} received, {replacements} marked with gaps, '
          f'peak {peak/2**20:.2f} MiB, retained {retained/2**20:.2f} MiB, '
          f'{time.monotonic()-start:.2f}s. Closed target replaced pending image.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--sustained', action='store_true',
                        help='Use the real capture interval for at least 1,500 generated frames')
    args = parser.parse_args()
    run(1500, CAPTURE_INTERVAL_SECONDS) if args.sustained else run(35, .04)
