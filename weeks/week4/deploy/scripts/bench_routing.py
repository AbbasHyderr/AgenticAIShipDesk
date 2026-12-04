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

from app.routing import estimate_cost_units, route_event, ModelTier  # noqa: E402
from app.caching import estimate_uncached_input_tokens  # noqa: E402
from app.main import SAMPLES  # noqa: E402

SAMPLES_LOCAL = {
    **SAMPLES,
    "routine_xl": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
        },
    },
}


def main() -> int:
    prompt = estimate_uncached_input_tokens() + 180
    completion = 120
    rows = []
    for name, event in SAMPLES_LOCAL.items():
        d = route_event(event)
        before = estimate_cost_units(ModelTier.FRONTIER, prompt, completion)
        after = estimate_cost_units(d.tier, prompt, completion)
        rows.append(
            {
                "sample": name,
                "heuristic": d.heuristic_label,
                "tier": d.tier.value,
                "model": d.model_id,
                "before_all_frontier_units": round(before, 4),
                "after_routed_units": round(after, 4),
                "savings_pct": round(100 * (1 - after / before), 1),
            }
        )
    print(json.dumps(rows, indent=2))
    avg_savings = sum(r["savings_pct"] for r in rows) / len(rows)
    print(f"\nAverage savings vs all-frontier: {avg_savings:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
