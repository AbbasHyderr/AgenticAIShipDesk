from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "promptfoo" / "golden_cases"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def golden_dir() -> Path:
    return GOLDEN


@pytest.fixture
def load_golden():
    def _load(name: str) -> dict:
        path = GOLDEN / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    return _load
