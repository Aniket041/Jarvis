"""Shared, dependency-free desktop presentation. No assistant runtime behavior."""
import tkinter as tk
from tkinter import ttk

BG = '#211d2d'
PANEL = '#292436'
TEXT = '#f0eafa'
MUTED = '#b7abc9'
ACCENT = '#c29aff'


def apply_theme(root):
    root.configure(background=BG)
    root.option_add('*TCombobox*Listbox.background', PANEL)
    root.option_add('*TCombobox*Listbox.foreground', TEXT)
    root.option_add('*TCombobox*Listbox.selectBackground', '#53416f')
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', background=BG, foreground=TEXT, font=('Segoe UI', 11))
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=TEXT)
    style.configure('Muted.TLabel', foreground=MUTED, font=('Segoe UI', 10))
    style.configure('Title.TLabel', font=('Segoe UI', 26, 'bold'))
    style.configure('Eyebrow.TLabel', foreground=ACCENT, font=('Segoe UI', 9, 'bold'))
    style.configure('TButton', background='#3c3150', foreground=TEXT, borderwidth=0,
                    padding=(16, 10), focusthickness=2, focuscolor=ACCENT)
    style.map('TButton', background=[('disabled', '#2b2538'), ('active', '#514165')],
              foreground=[('disabled', '#8d809e')])
    style.configure('Accent.TButton', background=ACCENT, foreground=BG)
    style.map('Accent.TButton', background=[('disabled', '#443354'), ('active', '#d7baff')],
              foreground=[('disabled', '#9d88b3')])
    style.configure('TEntry', fieldbackground=PANEL, foreground=TEXT, insertcolor=TEXT,
                    padding=10, bordercolor='#493b5c')
    style.configure('TCombobox', fieldbackground=PANEL, background='#3c3150',
                    foreground=TEXT, arrowcolor=ACCENT, padding=7, bordercolor='#493b5c')
    style.map('TCombobox', fieldbackground=[('readonly', PANEL), ('disabled', '#2b2538')],
              foreground=[('readonly', TEXT), ('disabled', '#9789aa')])
    style.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor='#42364f',
                    borderwidth=0, thickness=6)
    style.configure('Vertical.TScrollbar', background='#4d3f60', troughcolor=PANEL,
                    arrowcolor=MUTED, borderwidth=0)


def header(root, mode, subtitle):
    from .orb import ParticleOrb
    frame = ttk.Frame(root)
    frame.grid(row=0, column=0, sticky='ew', padx=28, pady=(12, 4))
    frame.columnconfigure(0, weight=1)
    ttk.Label(frame, text='J A R V I S', style='Eyebrow.TLabel').grid(row=0, column=0, sticky='w')
    ttk.Label(frame, text=mode.upper() + ' / LOCAL ASSISTANT', style='Muted.TLabel').grid(row=0, column=0, sticky='e')
    orb = ParticleOrb(frame, BG, height=200)
    orb.grid(row=1, column=0, sticky='ew')
    root.jarvis_orb = orb


def status_card(root, variable, row=1):
    frame = tk.Frame(root, bg=PANEL, highlightbackground='#41354f', highlightthickness=1)
    frame.grid(row=row, column=0, sticky='ew', padx=28, pady=(0, 14))
    if hasattr(root, 'jarvis_orb'):
        variable.trace_add('write', lambda *_: root.jarvis_orb.set_status(variable.get()))
        root.jarvis_orb.set_status(variable.get())
    label = tk.Label(frame, textvariable=variable, bg=PANEL, fg=TEXT,
                     justify='left', anchor='w', font=('Segoe UI', 12))
    label.pack(fill='x', padx=16, pady=10)
    frame.bind('<Configure>', lambda event: label.configure(wraplength=max(250, event.width-36)))


def style_transcript(widget):
    widget.configure(background=PANEL, foreground=TEXT, insertbackground=TEXT,
                     selectbackground='#53416f', selectforeground='white',
                     font=('Segoe UI', 11), relief='flat', borderwidth=0,
                     padx=20, pady=18, spacing1=3, spacing3=7, highlightthickness=1,
                     highlightbackground='#41354f', highlightcolor=ACCENT)
    widget.vbar.configure(background='#4d3f60', troughcolor=PANEL, activebackground='#685280', borderwidth=0)
    widget.tag_configure('speaker', foreground=ACCENT, font=('Segoe UI', 9, 'bold'))
    widget.tag_configure('notice', foreground=MUTED, font=('Segoe UI', 10))
    widget.tag_configure('error', foreground='#ffb7ad')


def insert_message(widget, role, text):
    widget.configure(state='normal')
    widget.insert('end', role.upper() + '\n', 'speaker')
    tag = 'notice' if role.lower() in {'notice', 'system'} else 'error' if role.lower() == 'error' else ''
    widget.insert('end', text + '\n\n', tag)
    widget.see('end')
    widget.configure(state='disabled')
