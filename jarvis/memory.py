"""Explicit, local preferences; conversation transcripts are never saved."""

from contextlib import closing
from pathlib import Path
from .paths import PROJECT_ROOT
import sqlite3

MEMORY_PATH = PROJECT_ROOT / 'data' / 'preferences.sqlite3'
KEYS = {'name', 'language', 'response_style'}
HELP = '/remember name=Alex (also language, response_style); /memory; /forget name; /forget all'


class PreferenceStore:
    def __init__(self, path=MEMORY_PATH):
        self.path = Path(path)

    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=3)
        connection.execute('CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        return connection

    def all(self):
        if not self.path.exists():
            return {}
        with closing(self.connect()) as connection:
            return dict(connection.execute('SELECT key, value FROM preferences ORDER BY key'))

    def save(self, key, value):
        if key not in KEYS or not value or len(value) > 200 or any(ord(c) < 32 for c in value):
            raise ValueError('Use name, language, or response_style with a value of 1-200 characters on one line.')
        with closing(self.connect()) as connection, connection:
            connection.execute('INSERT OR REPLACE INTO preferences VALUES (?, ?)', (key, value))

    def forget(self, key):
        if key not in KEYS | {'all'}:
            raise ValueError('Choose name, language, response_style, or all.')
        with closing(self.connect()) as connection, connection:
            if key == 'all':
                connection.execute('DELETE FROM preferences')
            else:
                connection.execute('DELETE FROM preferences WHERE key = ?', (key,))


def handle_memory_command(text, store=None):
    verb, _, argument = text.strip().partition(' ')
    verb = verb.lower()
    if verb not in {'/remember', '/memory', '/forget'}:
        return None
    store = store if store is not None else PreferenceStore()
    try:
        if verb == '/memory':
            if argument.strip():
                return HELP
            values = store.all()
            return '\n'.join(f'{key}: {value}' for key, value in values.items()) or 'No saved preferences.'
        if verb == '/remember':
            key, separator, value = argument.partition('=')
            if not separator:
                return HELP
            store.save(key.strip().lower(), value.strip())
            return f'Saved preference: {key.strip().lower()}.'
        store.forget(argument.strip().lower())
        return 'Preference removed. Use /reset to clear any earlier conversation references.'
    except ValueError as exc:
        return str(exc)
    except (OSError, sqlite3.Error):
        return 'Could not access saved preferences. Check the project data folder permissions and database.'
