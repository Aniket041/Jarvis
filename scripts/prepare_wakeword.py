"""Fetch release-pinned openWakeWord assets and verify recorded SHA256 hashes.

Hashes were recorded from official HTTPS release downloads on 2026-11-16;
the upstream release API does not provide its own published digest.
"""
from pathlib import Path
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ASSETS = {
    'embedding_model.onnx': '70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f',
    'hey_jarvis_v0.1.onnx': '94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb',
    'melspectrogram.onnx': 'ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f',
}


def main():
    target = ROOT / '.cache' / 'models' / 'wakeword'
    target.mkdir(parents=True, exist_ok=True)
    for name, digest in ASSETS.items():
        path = target / name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            partial = path.with_suffix('.download')
            subprocess.run(['curl.exe', '-fL', '--retry', '3', '--connect-timeout', '20', '--max-time', '180',
                            f'https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/{name}',
                            '-o', str(partial)], check=True)
            if hashlib.sha256(partial.read_bytes()).hexdigest() != digest:
                raise RuntimeError(f'Hash mismatch: {name}; not installed.')
            partial.replace(path)
        print(f'Verified {name}', flush=True)
    from jarvis.wakeword import WakeDetector
    detector = WakeDetector()
    import numpy as np
    print('Detector loads; silence activation:', detector.detected(np.zeros(1280, dtype=np.int16)))


if __name__ == '__main__':
    main()
