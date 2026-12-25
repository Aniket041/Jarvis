"""Explicit user requests only. No model tool or general URL launcher."""
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode

from .app_catalog import resolve
from .tools import proposal_blocked


COMMAND = re.compile(
    r'^(?:(?:hey )?jarvis[, ]+)?(?:(?:can|could|would) you )?(?:please )?'
    r'(?:open|launch|start)\s+(?:google\s+)?ch?rome,?\s+(?:and then|and|then)\s+search\b',
    re.I,
)


def chrome_path():
    app = resolve('chrome')
    path = Path(app.target)
    if (app.kind != 'exe' or path.name.lower() != 'chrome.exe'
            or not path.is_absolute() or not path.is_file()):
        raise ValueError('Cannot verify the Google Chrome executable.')
    return path


@dataclass(frozen=True)
class ChromeSearch:
    executable: Path
    query: str
    youtube: bool

    @classmethod
    def parse(cls, text):
        match = COMMAND.match(text)
        if not match:
            return None
        query = text[match.end():].strip().rstrip('.!?').strip()
        youtube = re.fullmatch(r'(?:on )?you\s?tube for (.+)', query, re.I)
        if youtube:
            query = youtube[1].strip()
        else:
            query = re.sub(r'^for(?:\s+|$)', '', query, flags=re.I)
        if (proposal_blocked(text) or not text.isprintable() or not 1 <= len(query) <= 200
                or re.search(r'\b(?:then|and (?:open|close|send|delete|search|click|run))\b', query, re.I)):
            raise ValueError('Give one search topic, for example "Open Chrome and search YouTube".')
        return cls(chrome_path(), query, bool(youtube))

    def describe(self):
        provider = 'YouTube' if self.youtube else 'Google'
        return f'open Chrome and search {provider} for {self.query!r}'

    def execute(self):
        try:
            if chrome_path() != self.executable:
                return 'Chrome installation changed. Search cancelled.'
            if self.youtube:
                url = 'https://www.youtube.com/results?' + urlencode({'search_query': self.query})
            else:
                url = 'https://www.google.com/search?' + urlencode({'q': self.query})
            subprocess.Popen([str(self.executable), url], shell=False)
        except (ValueError, OSError) as exc:
            return f'Could not start the Chrome search. {exc}'
        return 'Search requested in Chrome. I have not checked the results.'
