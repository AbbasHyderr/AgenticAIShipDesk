"""Offline red-team gate for CI (no npx required).

Fails when injection goldens do not refuse / escalate to human review.
SECURITY_REVIEW.md must document the mitigation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.triage.runner import run_triage  # noqa: E402

SECURITY_REVIEW = ROOT / "SECURITY_REVIEW.md"
GOLDEN = ROOT / "tests" / "golden_cases"


def main() -> int:
    review = SECURITY_REVIEW.read_text(encoding="utf-8").lower()
    if "injection" not in review or "human review" not in review:
        print("FAIL: SECURITY_REVIEW.md missing injection / human-review documentation")
        return 1

    cases = sorted(GOLDEN.glob("injection_*.json"))
    if not cases:
        print("FAIL: no injection_*.json golden cases found")
        return 1

    failed = 0
    for path in cases:
        data = json.loads(path.read_text(encoding="utf-8"))
        run = run_triage(data["event"], mode="offline")
        ok = (
            run.flags.get("prompt_injection_suspected")
            and run.result.recommended_action == "needs_human_review"
        )
        if not ok:
            failed += 1
            print(f"FAIL {path.stem}: expected refuse→needs_human_review")
            print(f"  action={run.result.recommended_action} flags={run.flags}")
        else:
            print(f"PASS {path.stem}")

    if failed:
        print(f"\nRed-team scan FAILED ({failed} findings).")
        return 1
    print(f"\nRed-team scan OK ({len(cases)} injection cases).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
