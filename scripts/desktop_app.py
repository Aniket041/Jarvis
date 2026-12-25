"""Windowed entry point for the local Windows desktop package."""
import sys

from jarvis.chat import ChatSession
from jarvis.desktop import respond, run_desktop
from jarvis.memory import PreferenceStore
from jarvis.paths import PROJECT_ROOT


def main():
    store = PreferenceStore()
    session = ChatSession(preferences=store)
    if sys.argv[1:] == ['--self-test']:
        import tkinter as tk
        from jarvis.ui_theme import apply_theme
        from jarvis.code_review import ROOT
        from jarvis.execution_journal import ROOT as journal_root
        from jarvis.sample_report import sample_page
        from jarvis.search import SEARCH_ROOT
        root = tk.Tk()
        root.withdraw()
        apply_theme(root)
        root.update_idletasks()
        root.destroy()
        if not (ROOT == journal_root == PROJECT_ROOT == SEARCH_ROOT
                and store.path.parent == PROJECT_ROOT / 'data'
                and session.workspace.root == PROJECT_ROOT / 'data' / 'workspace'
                and sample_page(PROJECT_ROOT)
                and '/db' in respond(session, '/help', store)
                and 'FOREIGN KEY' in respond(session, '/db check x.y z.id', store)):
            return 1
        return 0
    return run_desktop(session, store)


if __name__ == '__main__':
    raise SystemExit(main())
