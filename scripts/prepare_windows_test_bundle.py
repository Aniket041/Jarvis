"""Package reviewed project inputs for later offline guest testing; executes no inputs."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / '.cache' / 'windows-vm' / 'inputs'


def prepare():
    files = []
    for directory in ('jarvis', 'tests'):
        folder = ROOT / directory
        if folder.is_symlink() or folder.is_junction():
            raise ValueError(f'Refusing linked directory: {directory}')
        files.extend(sorted(folder.glob('*.py')))
    files.extend([ROOT / 'requirements.txt', ROOT / 'requirements.in'])
    payload = {}
    for path in files:
        if path.is_symlink() or path.is_junction() or not path.is_file():
            raise ValueError(f'Refusing nonregular input: {path.name}')
        data = path.read_bytes()
        if len(data) > 1024 * 1024:
            raise ValueError(f'Input exceeds 1MiB: {path.name}')
        payload[path.relative_to(ROOT).as_posix()] = data
    manifest = {
        'schema': 1,
        'purpose': 'Project snapshot only; not test execution or isolation evidence',
        'files': {name: {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
                  for name, data in sorted(payload.items())},
        'limitations': ['No Python runtime, dependencies, models or credentials included',
                        'No candidate approval evidence; guest harness remains pending'],
    }
    encoded = json.dumps(manifest, sort_keys=True, indent=2).encode()
    identity = hashlib.sha256(encoded).hexdigest()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target = OUTPUT / f'project-{identity}.zip'
    if target.exists():
        raise FileExistsError(f'Bundle already exists: {target}')
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payload.items()):
            archive.writestr(name, data)
        archive.writestr('INPUT_MANIFEST.json', encoded)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        for name, data in payload.items():
            assert archive.read(name) == data
    print(json.dumps({'bundle': str(target), 'files': len(payload),
                      'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}, indent=2))


if __name__ == '__main__':
    prepare()
