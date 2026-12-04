"""Find the track root and Week 1 tools from any nested week package."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


def track_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        tools = parent / "weeks" / "week1" / "raw-loop" / "python" / "tools.py"
        if tools.is_file():
            return parent
    raise FileNotFoundError("Could not find track root (weeks/week1/raw-loop/python)")


def week1_python() -> Path:
    env = os.environ.get("WEEK1_PYTHON_PATH", "").strip()
    if env:
        return Path(env)
    return track_root() / "weeks" / "week1" / "raw-loop" / "python"


def load_track_dotenv() -> Path:
    root = track_root()
    load_dotenv(root / ".env")
    return root
