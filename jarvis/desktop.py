"""Silent Tk desktop chat; model calls run outside the UI thread."""

import queue
import threading

from .app_catalog import close_app, list_apps
from .actions import open_app
from .chat import ChatError
from .database_review import handle_database_command
from .memory import handle_memory_command, HELP as MEMORY_HELP
from .search import search_files


def respond(session, text, store):
    from .code_review import handle_code_command
    code_result = handle_database_command(text, session)
    if code_result is None:
        code_result = handle_code_command(session, text)
    if code_result is not None:
        return code_result
    result = handle_memory_command(text, store)
    if result is not None:
        return result
    verb, _, argument = text.strip().partition(' ')
    verb = verb.lower()
    if verb == '/reset':
        session.reset()
        return 'Conversation cleared. Saved preferences are retained.'
    if verb == '/open':
        answer = open_app(argument)
        session.record_local_action(text, answer)
        return answer
    if verb == '/close':
        answer = close_app(argument)
        session.record_local_action(text, answer)
        return answer
    if verb == '/apps':
        return list_apps(refresh=argument.strip().lower() == 'refresh')
    if verb == '/find':
        answer = search_files(argument)
        session.record_local_action(text, answer)
        return answer
    if verb == '/help':
        return ('Try "Create a sample sales report by region" to preview the local test workflow. '
                '/db for a SQLite tenant relationship check; /project for local projects and tasks; /code for reviewed code proposals; /apps; /apps refresh; /close APP; /reset; '
                '/open notepad; /open calculator; /open browser; /find README; ' + MEMORY_HELP)
    if verb.startswith('/') and verb != '/project':
        return 'Unknown command. Type /help.'
    return session.ask(text)


def run_desktop(session, store):
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText

    root = tk.Tk()
    root.title('JARVIS - Desktop')
    import sys
    if getattr(sys, 'frozen', False):
        from pathlib import Path
        root.iconbitmap(str(Path(sys._MEIPASS) / 'Jarvis.ico'))
    from .ui_theme import apply_theme, header, status_card, style_transcript, insert_message
    apply_theme(root)
    display_scale = max(1.0, root.winfo_fpixels('1i') / 96)
    root.geometry(f'{min(960, int((root.winfo_screenwidth()-80)/display_scale))}x{min(660, int((root.winfo_screenheight()-120)/display_scale))}')
    root.minsize(780, 540)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(2, weight=1)
    header(root, 'Text', 'A quiet space to think, ask and get things done.')
    status = tk.StringVar(value='Ready / Text mode / Microphone and speakers off')
    status_card(root, status)
    transcript = ScrolledText(root, wrap='word', state='disabled', font=('Segoe UI', 11))
    style_transcript(transcript)
    transcript.grid(row=2, column=0, sticky='nsew', padx=28)
    controls = ttk.Frame(root)
    controls.grid(row=3, column=0, sticky='ew', padx=28, pady=20)
    controls.columnconfigure(0, weight=1)
    entry = ttk.Entry(controls, font=('Segoe UI', 11))
    entry.grid(row=0, column=0, sticky='ew', padx=(0, 8))
    footer = ttk.Frame(root)
    footer.grid(row=4, column=0, sticky='ew', padx=28, pady=(0, 18))
    footer.columnconfigure(0, weight=1)
    ttk.Label(footer, text='Enter to send   /   /help for commands   /   Microphone off',
              style='Muted.TLabel').grid(row=0, column=0, sticky='w')
    report_panel = ttk.Frame(root)
    report_panel.grid(row=5, column=0, sticky='ew', padx=28, pady=(0, 18))
    report_panel.grid_remove()
    task_name = tk.StringVar()
    ttk.Label(report_panel, textvariable=task_name, style='Muted.TLabel').pack(side='left')
    results = queue.Queue()
    busy = False

    def append(label, text):
        insert_message(transcript, label, text)

    def worker(text):
        try:
            results.put(respond(session, text, store))
        except ChatError as exc:
            results.put(str(exc))
        except Exception:
            results.put('The request failed. Please retry or check the local service and data folder.')

    def stop_running_report():
        session.clear_task_context()
        task_buttons[0].configure(state='disabled')
        status.set('Stop requested. Checking completed work...')

    def submit(text=None, *, preserve_draft=False):
        nonlocal busy
        if busy:
            return
        text = entry.get().strip() if text is None else text
        if not text:
            return
        if len(text) > 2000:
            status.set('Please keep input to 2000 characters or fewer.')
            return
        if not preserve_draft:
            entry.delete(0, 'end')
        if text.lower() == '/reset':
            transcript.configure(state='normal')
            transcript.delete('1.0', 'end')
            transcript.configure(state='disabled')
        append('You', text)
        busy = True
        for button in buttons:
            button.configure(state='disabled')
        status.set('Working...')
        if session.pending_report and ' '.join(text.casefold().strip('.!? ').split()) in (
                'confirm report', 'next report step'):
            task_buttons[0].configure(state='normal', command=stop_running_report)
        threading.Thread(target=worker, args=(text,), daemon=True).start()

    buttons = []
    for column, (label, command) in enumerate([
        ('Send', lambda: submit()),
        ('Preferences', lambda: submit('/memory')),
        ('Reset chat', lambda: submit('/reset')),
    ], start=1):
        button = ttk.Button(controls, text=label, command=command, style='Accent.TButton' if label == 'Send' else 'TButton')
        button.grid(row=0, column=column, padx=3)
        buttons.append(button)
    entry.bind('<Return>', lambda event: submit())
    sample = ttk.Button(footer, text='Sample report',
                        command=lambda: submit('Create a sample sales report', preserve_draft=True))
    sample.grid(row=0, column=1, sticky='e')
    buttons.append(sample)
    projects = ttk.Button(footer, text='Projects',
                          command=lambda: submit('/project', preserve_draft=True))
    projects.grid(row=0, column=2, sticky='e', padx=(6, 0))
    buttons.append(projects)
    task_buttons = []
    for _ in range(5):
        button = ttk.Button(report_panel)
        button.pack(side='right', padx=3)
        task_buttons.append(button)
        buttons.append(button)

    def refresh_report():
        pending = session.pending_report
        if pending is None:
            report_panel.grid_remove()
            sample.configure(state='normal')
            return
        sample.configure(state='disabled')
        task_name.set('Sales by ' + pending.group + (' · paused' if pending.paused else ''))
        alternate = 'item' if pending.group == 'region' else 'region'
        commands = [('Stop', 'stop report'), ('Resume', 'resume report') if pending.paused
                    else ('Pause', 'pause report'), ('Run remaining', 'confirm report'),
                    ('One step', 'next report step'), ('By ' + alternate, 'group by ' + alternate)]
        for button, (label, command) in zip(task_buttons, commands):
            disabled = pending.paused and command in ('confirm report', 'next report step')
            button.configure(text=label, state='disabled' if disabled else 'normal',
                             command=lambda text=command: submit(text, preserve_draft=True))
        report_panel.grid()

    def poll():
        nonlocal busy
        try:
            answer = results.get_nowait()
        except queue.Empty:
            pass
        else:
            append('JARVIS', answer)
            busy = False
            for button in buttons:
                button.configure(state='normal')
            refresh_report()
            status.set('Ready - no microphone or speaker playback.')
            entry.focus_set()
        root.after(100, poll)

    def close():
        session.clear_task_context()
        root.destroy()

    root.protocol('WM_DELETE_WINDOW', close)
    append('JARVIS', 'Type a message or /help. Save preferences with /remember name=Your name. Use /memory to view them.')
    entry.focus_set()
    root.after(100, poll)
    root.mainloop()
    return 0
