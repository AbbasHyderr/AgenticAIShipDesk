"""Resolve Week 1 fixtures/tools without hard-coding one parent depth."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def week1_python() -> Path:
    env = os.environ.get("WEEK1_PYTHON_PATH", "").strip()
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "weeks" / "week1" / "raw-loop" / "python"
        if (candidate / "tools.py").is_file():
            return candidate
    raise FileNotFoundError(
        "weeks/week1/raw-loop/python not found; set WEEK1_PYTHON_PATH"
    )


def ensure_week1_on_path() -> Path:
    path = week1_python()
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    return path
