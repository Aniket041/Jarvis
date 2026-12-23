"""Prepare a verified local speech model in the project's ignored cache."""

from pathlib import Path
import hashlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REVISION = "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
# Official Hugging Face revision metadata: SHA256 for LFS, Git blob IDs otherwise.
FILES = {
    "config.json": (2227, "594369787efe617005d199b03739ee0ead7e3ab7"),
    "model.bin": (145216508, "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef"),
    "tokenizer.json": (2128466, "15d7bdf9ba25718ca2504eec6a8f02bc55af0a6a"),
    "vocabulary.txt": (422309, "ee695b8d3e3c10d488304e04468efec4ca27554a"),
}


def valid(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as stream:
        if len(digest) == 64:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        else:
            actual = hashlib.sha1(f"blob {size}\0".encode() + stream.read()).hexdigest()
    return actual == digest


MULTILINGUAL_FILES = {
    "config.json": (2309, "867cf1a0fece1394e01d55e287ba2f09a577c046"),
    "model.bin": (145217532, "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9"),
    "tokenizer.json": (2203239, "7818adb6de9fa3064d3ff81226fdd675be1f6344"),
    "vocabulary.txt": (459861, "c9074644d9d1205686f16d411564729461324b75"),
}


TURBO_FILES = {
    "config.json": (2263, "0351d1d6870005e865747b781b5d7c23ea0459cd"),
    "model.bin": (1617884929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
    "preprocessor_config.json": (340, "931c77a740890c46365c7ae0c9d350ba3cca908f"),
    "tokenizer.json": (2710337, "17456db595adc78a973f97d69d8cb50bc87c0b1c"),
    "vocabulary.json": (1068114, "0adcd01e7c237205d593b707e66dd5d7bc785d2d"),
}


def main():
    import argparse
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--multilingual', action='store_true')
    group.add_argument('--turbo', action='store_true', help='Optional speech preview model')
    args = parser.parse_args()
    multi = args.multilingual
    model = 'base' if multi else 'base.en'
    files = MULTILINGUAL_FILES if multi else FILES
    revision = 'ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66' if multi else REVISION
    repo = f'Systran/faster-whisper-{model}'
    if args.turbo:
        model, files = 'large-v3-turbo', TURBO_FILES
        repo = 'mobiuslabsgmbh/faster-whisper-large-v3-turbo'
        revision = '0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf'
    from faster_whisper import WhisperModel

    destination = ROOT / ".cache" / "models" / model
    destination.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in files.items():
        target = destination / name
        cached = Path.home() / '.cache/huggingface/hub' / ('models--' + repo.replace('/', '--')) / 'snapshots' / revision / name
        if not target.exists() and valid(cached, size, digest):
            shutil.copyfile(cached, target)
        if not valid(target, size, digest):
            print(f"Downloading {name} ({size / 1_000_000:.1f} MB) ...", flush=True)
            partial = target.with_suffix(target.suffix + ".part")
            subprocess.run([
                "curl.exe", "-4", "--fail", "--location", "--silent", "--show-error",
                "--retry", "3", "--retry-all-errors", "--connect-timeout", "20", "--max-time", "300",
                "--output", str(partial),
                f"https://huggingface.co/{repo}/resolve/{revision}/{name}?download=true",
            ], check=True)
            if not valid(partial, size, digest):
                raise RuntimeError(f"Model file verification failed: {name}")
            partial.replace(target)
        print(f"Verified {name}", flush=True)
    WhisperModel(str(destination), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
    print(f"Speech model loaded successfully on CPU int8: {destination}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Speech model setup failed: {exc}. Retry this command to reuse verified files.")



