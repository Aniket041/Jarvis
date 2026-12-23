"""Verify downloaded wheels against SHA256 digests published by official PyPI."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
from urllib.request import urlopen

from pip._vendor.packaging.utils import parse_wheel_filename


def verify(path):
    name, version, _, _ = parse_wheel_filename(path.name)
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    for attempt in range(3):
        try:
            with urlopen(url, timeout=20) as response:
                metadata = json.load(response)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1)
    artifact = next(item for item in metadata["urls"] if item["filename"] == path.name)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != artifact["digests"]["sha256"]:
        raise ValueError(f"Official PyPI checksum mismatch: {path.name}")
    print(f"VERIFIED {path.name}", flush=True)
    return {"file": path.name, "sha256": digest, "metadata_source": url}


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / ".cache" / "wheels"
    wheels = sorted(directory.glob("*.whl"))
    if not wheels:
        raise SystemExit("No wheels found")
    with ThreadPoolExecutor(max_workers=4) as pool:
        verified = list(pool.map(verify, wheels))
    (directory / "verification.json").write_text(json.dumps(verified, indent=2), encoding="utf-8")
    print(f"Verified all {len(verified)} wheel files against official PyPI.")
