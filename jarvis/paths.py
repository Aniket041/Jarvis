"""Use the existing local workspace when running the Windows desktop build."""
from pathlib import Path
import sys

if getattr(sys, 'frozen', False):
    from .search import SEARCH_ROOT as PROJECT_ROOT
else:
    PROJECT_ROOT = Path(__file__).resolve().parents[1]
