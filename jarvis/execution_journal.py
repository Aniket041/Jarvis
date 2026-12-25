"""Cross-process execution lease and narrowly scoped orphan recovery."""
import hashlib
import json
import msvcrt
import os
from pathlib import Path
from .paths import PROJECT_ROOT
import re
import subprocess
import tempfile

ROOT = PROJECT_ROOT


class ExecutionJournal:
    def __init__(self, root=ROOT):
        self.root = Path(root).resolve()
        self.directory = self.root / '.cache' / 'execution'
        self.owner = hashlib.sha256(str(self.root).casefold().encode()).hexdigest()
        self.stream = None

    def __enter__(self):
        for path in (self.root / '.cache', self.directory):
            if path.is_symlink() or path.is_junction():
                raise ValueError('Linked execution directory refused.')
        self.directory.mkdir(parents=True, exist_ok=True)
        for name in ('lease', 'active.json'):
            path = self.directory / name
            if path.is_symlink() or path.is_junction():
                raise ValueError('Linked execution record refused.')
        self.stream = (self.directory / 'lease').open('a+b')
        self.stream.seek(0)
        try:
            msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.stream.close()
            self.stream = None
            raise RuntimeError('Another JARVIS process owns the execution lease.') from None
        return self

    def __exit__(self, *args):
        if self.stream:
            self.stream.seek(0)
            msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
            self.stream.close()
            self.stream = None

    def save(self, name, phase):
        data = {'name': name, 'owner': self.owner, 'phase': phase, 'pid': os.getpid()}
        fd, temporary = tempfile.mkstemp(dir=self.directory)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as file:
                json.dump(data, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.directory / 'active.json')
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def clear(self):
        (self.directory / 'active.json').unlink(missing_ok=True)

    def recover(self, cli):
        path = self.directory / 'active.json'
        if not path.exists():
            return 'No interrupted execution to recover.'
        if path.stat().st_size > 4096:
            raise ValueError('Invalid execution journal.')
        data = json.loads(path.read_text(encoding='utf-8'))
        name = data.get('name', '')
        if not re.fullmatch(r'jarvis-run-[a-f0-9]{32}', name) or data.get('owner') != self.owner:
            raise ValueError('Execution ownership record invalid; no containers changed.')
        found = subprocess.run([str(cli), 'inspect', name], capture_output=True, text=True, timeout=20)
        if found.returncode:
            listed = subprocess.run([str(cli), 'container', 'list', '--all', '--filter', 'name='+name, '--quiet'],
                                    capture_output=True, text=True, timeout=20)
            if listed.returncode or listed.stdout.strip():
                raise RuntimeError('Cannot verify interrupted container absence.')
            if data.get('phase') == 'creating':
                raise RuntimeError('Interrupted during container creation; retain journal for operator review. No new run started.')
        else:
            info = json.loads(found.stdout)[0]
            if info.get('Name') != '/'+name or info.get('Config', {}).get('Labels', {}).get('jarvis.owner') != self.owner:
                raise RuntimeError('Container ownership mismatch; recovery refused.')
            removed = subprocess.run([str(cli), 'remove', '--force', name], capture_output=True, timeout=20)
            if removed.returncode:
                raise RuntimeError('Interrupted container cleanup failed; new execution refused.')
        self.clear()
        return 'Interrupted execution cleaned up; its tests must be rerun.'
