"""Print before/after cost units for sample events under model routing."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break
os.environ.setdefault("WEEK4_OFFLINE", "1")
os.environ.setdefault("CHECKPOINTER_BACKEND", "memory")

from app.routing_bench import compare_routing  # noqa: E402


def main() -> int:
    report = compare_routing()
    print(json.dumps(report["rows"], indent=2))
    print(f"\nAverage savings vs all-frontier: {report['average_savings_pct']:.1f}%")
    print(report["mix"]["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
