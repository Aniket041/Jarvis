"""Windows-first local computer-control safety and execution primitives adapted from Freefall (MIT)."""

from .acting import AgentActing, LockUnavailable, acting
from .backend import live_backend, make_input_backend
from .background_win import WindowsBackgroundBackend, plan_background_messages
from .clock import ActionTiming, SessionClock
from .commands import (
    GUIDE_VERBS,
    MUTATING,
    Command,
    LineParser,
    Rejected,
    describe_command,
    parse_all,
    parse_line,
)
from .decide_local import LocalDecider, risky
from .elements import ElementStore, ElementTable, parse_table
from .events import DryRunBackend, HeldState, OSEvent, plan_events, release_all
from .executor import ExecResult, Executor
from .interrupt import UserInputMonitor
from .killswitch import KillSwitch
from .mapping import Mapping
from .prompt import (
    BACKGROUND_HINT,
    ELEMENT_PROMPT,
    GUIDE_COMMAND_PROMPT,
    WINDOWS_PLANNER_PROMPT,
)
from .safety_gate import SafetyGate, Verdict
from .stream_guard import Delta, StreamGuard
from .types import DisplayGeometry, Frame
from .uia_win import WinUiaReader

__all__ = [
    "ActionTiming",
    "AgentActing",
    "BACKGROUND_HINT",
    "Command",
    "Delta",
    "DisplayGeometry",
    "DryRunBackend",
    "ELEMENT_PROMPT",
    "ElementStore",
    "ElementTable",
    "ExecResult",
    "Executor",
    "Frame",
    "GUIDE_COMMAND_PROMPT",
    "GUIDE_VERBS",
    "HeldState",
    "KillSwitch",
    "LineParser",
    "LocalDecider",
    "LockUnavailable",
    "MUTATING",
    "Mapping",
    "OSEvent",
    "Rejected",
    "SafetyGate",
    "SessionClock",
    "StreamGuard",
    "UserInputMonitor",
    "Verdict",
    "WINDOWS_PLANNER_PROMPT",
    "WinUiaReader",
    "WindowsBackgroundBackend",
    "acting",
    "describe_command",
    "live_backend",
    "make_input_backend",
    "parse_all",
    "parse_line",
    "parse_table",
    "plan_background_messages",
    "plan_events",
    "release_all",
    "risky",
]
