"""Import Week 1 tools + TriageResult without packaging ceremony."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _week1_python() -> Path:
    env = os.environ.get("WEEK1_PYTHON_PATH", "").strip()
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "weeks" / "week1" / "raw-loop" / "python"
        if (candidate / "tools.py").is_file():
            return candidate
    raise FileNotFoundError("Set WEEK1_PYTHON_PATH")


_WEEK1_PYTHON = _week1_python()
if str(_WEEK1_PYTHON) not in sys.path:
    sys.path.insert(0, str(_WEEK1_PYTHON))

from schemas import SUBMIT_TRIAGE_TOOL, SUBMIT_TRIAGE_TOOL_NAME, TriageResult  # noqa: E402
from tools import (  # noqa: E402
    DISPATCH,
    check_customs_calendar,
    get_shipment_history,
    openai_tools,
)

__all__ = [
    "DISPATCH",
    "SUBMIT_TRIAGE_TOOL",
    "SUBMIT_TRIAGE_TOOL_NAME",
    "TriageResult",
    "check_customs_calendar",
    "get_shipment_history",
    "openai_tools",
]
