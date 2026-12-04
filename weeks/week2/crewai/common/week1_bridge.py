"""Import Week 1 tools + TriageResult."""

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


_WEEK1 = _week1_python()
if str(_WEEK1) not in sys.path:
    sys.path.insert(0, str(_WEEK1))

from schemas import TriageResult  # noqa: E402
from tools import check_customs_calendar, get_shipment_history  # noqa: E402

__all__ = ["TriageResult", "check_customs_calendar", "get_shipment_history"]
