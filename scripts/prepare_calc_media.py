"""Build a separate read-only Calc test DVD from two pinned inputs."""
import hashlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / '.cache/iso-tools')]
import pycdlib
from jarvis import guest_calc, windows_runner as runner


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def contents(iso):
    result = {}
    for directory, _, files in iso.walk(joliet_path='/'):
        for name in files:
            key = directory.rstrip('/') + '/' + name
            checksum = hashlib.sha256()
            with iso.open_file_from_iso(joliet_path=key) as stream:
                while chunk := stream.read(1024 * 1024):
                    checksum.update(chunk)
            result[key] = checksum.hexdigest()
    return result


def main():
    if digest(runner.MEDIA) != runner.MEDIA_HASH:
        raise ValueError('Unexpected base DVD')
    package = runner.MEDIA.parent / 'inputs' / guest_calc.MSI
    guest_calc.verify(package)
    output = runner.MEDIA.with_name('calc-runtime.iso')
    base = pycdlib.PyCdlib()
    base.open(str(runner.MEDIA))
    image = pycdlib.PyCdlib()
    image.new(interchange_level=3, joliet=3, vol_ident='JARVIS_CALC')
    try:
        image.add_directory(iso_path='/RUNTIME', joliet_path='/runtime')
        expected = {}
        for name, checksum in contents(base).items():
            if not name.startswith('/runtime/'):
                continue
            path = name.removesuffix(';1')
            data = io.BytesIO()
            base.get_file_from_iso_fp(data, joliet_path=name)
            size = data.tell()
            data.seek(0)
            image.add_fp(data, size, iso_path=path.upper().replace('-', '_') + ';1', joliet_path=path)
            expected[path] = checksum
        if '/runtime/python.exe' not in expected:
            raise ValueError('Missing Python runtime')
        expected['/calc.msi'] = guest_calc.SHA256
        image.add_file(str(package), iso_path='/CALC.MSI;1', joliet_path='/calc.msi')
        with output.open('x+b') as stream:
            image.write_fp(stream)
    finally:
        image.close()
        base.close()
    check = pycdlib.PyCdlib()
    check.open(str(output))
    try:
        if contents(check) != expected:
            raise ValueError('DVD content mismatch')
    finally:
        check.close()
    print(len(expected), 'files verified. DVD SHA256', digest(output))


if __name__ == '__main__':
    main()
