"""Platform selection helper adapted from Freefall (MIT)."""

from __future__ import annotations

import sys

PLATFORMS = ("macos", "windows", "linux")
PLATFORM_NAMES = {"macos": "macOS", "windows": "Windows", "linux": "Linux"}


def local_platform() -> str:
    """JARVIS runs Windows-first; return 'windows' on win32."""
    return "windows" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else "macos"


def resolve_platform(platform: str | None) -> str:
    if platform is None:
        return local_platform()
    if platform not in PLATFORMS:
        raise ValueError(f"unknown platform {platform!r}")
    return platform
