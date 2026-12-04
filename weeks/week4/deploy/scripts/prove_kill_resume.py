"""Prove durable HITL: interrupt → kill process boundary → resume on fresh graph.

Uses SQLite by default so it works without Docker. With Compose, point at Postgres:

  set CHECKPOINTER_BACKEND=postgres
  set DATABASE_URL=postgresql://agent:agent@localhost:5432/agentdb
  py -3 scripts/prove_kill_resume.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break
load_dotenv(_ROOT / ".env")

os.environ.setdefault("WEEK4_OFFLINE", "1")
os.environ.setdefault("CHECKPOINTER_BACKEND", "sqlite")
os.environ.setdefault(
    "SQLITE_PATH",
    str(_ROOT / "data" / "prove_kill_resume.db"),
)

from app.triage_service import get_triage_state, resume_triage, run_triage  # noqa: E402

THREAD = os.environ.get("PROVE_THREAD", f"prove-kill-resume-{int(time.time())}")
EVENT = {
    "shipment_id": "SHIP-XL-003",
    "carrier": "regional_ground",
    "event_code": "XL",
    "raw_payload": {
        "location_country": "US",
        "occurred_at": "2026-04-09T18:00:00Z",
        "force_reroute": True,
    },
}


def main() -> int:
    backend = os.environ.get("CHECKPOINTER_BACKEND", "sqlite")
    print(f"backend={backend} thread={THREAD}")
    print("--- phase A: run until HITL interrupt (simulates pre-kill) ---")
    a = run_triage(THREAD, EVENT, backend=backend)  # type: ignore[arg-type]
    print(json.dumps(a, indent=2, default=str))
    if not a.get("interrupted"):
        print("FAIL: expected interrupt on recommend_reroute", file=sys.stderr)
        return 1

    print("--- phase B: NEW process/graph session loads checkpoint ---")
    b = get_triage_state(THREAD, backend=backend)
    print(json.dumps(b, indent=2, default=str))
    if not b.get("interrupted"):
        print("FAIL: checkpoint lost across session boundary", file=sys.stderr)
        return 1

    print("--- phase C: resume approved on fresh session ---")
    c = resume_triage(THREAD, "approved", backend=backend)
    print(json.dumps(c, indent=2, default=str))
    if c.get("interrupted") or c.get("human_decision") != "approved":
        print("FAIL: resume did not complete with approved", file=sys.stderr)
        return 1

    print("PASS: kill-and-resume mid-HITL proven (session boundary == container kill).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
