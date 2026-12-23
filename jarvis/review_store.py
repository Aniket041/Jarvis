"""Versioned local proposal manifests and recovery journal; no code execution."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReviewStore:
    def __init__(self, root):
        self.root = Path(root)

    def folder(self, ident):
        if not re.fullmatch('[a-f0-9]{12}', ident):
            raise ValueError('Invalid proposal ID.')
        folder = self.root / '.cache' / 'code-proposals' / ident
        for path in (self.root / '.cache', folder.parent, folder):
            if path.is_symlink() or path.is_junction():
                raise ValueError('Linked review paths are not supported.')
        return folder

    def read_file(self, folder, name, limit):
        path = folder / name
        if path.is_symlink() or path.is_junction() or path.stat().st_size > limit:
            raise ValueError('Linked or oversized review artifact.')
        return path.read_bytes()

    def save(self, data, event):
        folder = self.folder(data['id'])
        path = folder / 'manifest.json'
        if path.is_symlink() or path.is_junction():
            raise ValueError('Linked manifest is not supported.')
        data['events'].append({'event': event, 'utc': datetime.now(timezone.utc).isoformat()})
        fd, name = tempfile.mkstemp(dir=folder, prefix='.manifest-')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(data, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def create(self, proposal):
        data = dict(version=1, id=proposal.id, target=proposal.target,
                    before_sha256=sha(proposal.before), after_sha256=sha(proposal.after),
                    state='proposed', validation='syntax_only', events=[])
        self.save(data, 'created')

    def load(self, ident):
        folder = self.folder(ident)
        data = json.loads(self.read_file(folder, 'manifest.json', 1000000))
        if data.get('version') != 1 or data.get('id') != ident or data.get('state') not in {
                'proposed', 'applying', 'applied', 'rolling_back', 'rolled_back', 'discarded'}:
            raise ValueError('Invalid proposal manifest.')
        before = self.read_file(folder, 'before.py', 64000)
        after = self.read_file(folder, 'candidate.py', 64000)
        if sha(before) != data['before_sha256'] or sha(after) != data['after_sha256']:
            raise ValueError('Review snapshot changed; approval and rollback refused.')
        return data, before, after

    def ids(self):
        base = self.folder('000000000000').parent
        if not base.exists():
            return []
        return sorted(p.name for p in base.iterdir() if re.fullmatch('[a-f0-9]{12}', p.name))
