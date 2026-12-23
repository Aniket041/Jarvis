"""Bounded filename-only search within the approved project folder."""

from pathlib import Path
import os
import stat
import time

SEARCH_ROOT = Path(r"C:\Git Projects\Jarvis")
MAX_ENTRIES = 10000
MAX_RESULTS = 20
MAX_SECONDS = 2


def search_files(query):
    query = query.strip()
    if not query or len(query) > 100 or any(c in query for c in '/\\:*?"<>|') or any(ord(c) < 32 for c in query):
        return "Use /find followed by part of a filename (1-100 characters, no paths or wildcards)."
    root = SEARCH_ROOT
    matches = []
    partial = False
    visited = 0
    deadline = time.monotonic() + MAX_SECONDS
    pending = [root]
    try:
        if root.is_symlink() or root.is_junction() or not root.is_dir():
            return "The approved search folder is unavailable."
        root = root.resolve(strict=True)
        pending = [root]
        while pending:
            directory = pending.pop()
            try:
                if directory.is_symlink() or directory.is_junction() or not directory.resolve().is_relative_to(root):
                    partial = True
                    continue
                with os.scandir(directory) as entries:
                    for entry in entries:
                        visited += 1
                        if visited > MAX_ENTRIES or time.monotonic() >= deadline:
                            partial = True
                            pending.clear()
                            break
                        if entry.name.startswith('.') or entry.name == '__pycache__':
                            continue
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if entry.is_symlink() or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                                continue
                            path = Path(entry.path)
                            if not path.resolve().is_relative_to(root):
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                pending.append(path)
                            elif entry.is_file(follow_symlinks=False) and query.casefold() in entry.name.casefold():
                                matches.append(str(path.relative_to(root)))
                                if len(matches) >= MAX_RESULTS:
                                    partial = True
                                    pending.clear()
                                    break
                        except OSError:
                            partial = True
            except OSError:
                partial = True
    except OSError:
        return "The approved search folder is unavailable."
    header = f"Files in {root}:" if matches else f"No matching filenames found in {root}."
    result = '\n'.join([header] + sorted(matches, key=str.casefold))
    if partial:
        result += '\nSearch incomplete: a limit was reached or an entry was inaccessible. Try a more specific filename.'
    return result
