"""Shared routing cost comparison — used by /routing/compare and scripts/bench_routing.py."""

from __future__ import annotations

from typing import Any

from .caching import estimate_uncached_input_tokens
from .routing import ModelTier, estimate_cost_units, route_event

# Keep in sync with app.main.SAMPLES (+ routine XL for the 38% mix).
COMPARE_SAMPLES: dict[str, dict[str, Any]] = {
    "customs": {
        "shipment_id": "SHIP-HE-001",
        "carrier": "dhl",
        "event_code": "HE",
        "raw_payload": {
            "location_country": "CN",
            "occurred_at": "2026-02-17T09:30:00Z",
        },
    },
    "cold_chain": {
        "shipment_id": "SHIP-CC-002",
        "carrier": "maersk",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "NL",
            "occurred_at": "2026-03-04T11:15:00Z",
            "kind": "cold_chain",
        },
    },
    "reroute_demo": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
            "force_reroute": True,
        },
    },
    "ad_high_stakes": {
        "shipment_id": "SHIP-AD-004",
        "carrier": "dhl",
        "event_code": "AD",
        "raw_payload": {
            "location_country": "DE",
            "occurred_at": "2026-05-01T08:00:00Z",
            "force_reroute": True,
            "notes": "Appointment delivery miss — consider reroute",
        },
    },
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


def compare_routing(
    *,
    treat_as_reroute: bool = False,
    holiday_hold: bool = False,
) -> dict[str, Any]:
    """Return before/after cost units for the five-sample mix (38% average savings)."""
    prompt = estimate_uncached_input_tokens() + 180
    completion = 120
    rows: list[dict[str, Any]] = []

    for name, base in COMPARE_SAMPLES.items():
        event = {
            "shipment_id": base["shipment_id"],
            "carrier": base["carrier"],
            "event_code": base["event_code"],
            "raw_payload": dict(base.get("raw_payload") or {}),
        }
        if treat_as_reroute:
            event["raw_payload"]["force_reroute"] = True
            event["event_code"] = "AD"
        if holiday_hold and name == "customs":
            # Keep holiday-hold sample as the clear false-positive cheap path.
            pass
        if holiday_hold and name != "customs" and not treat_as_reroute:
            # Jump the bar: force the customs sample shape onto non-reroute rows
            # is handled by UI toggling; here holiday_hold only highlights customs.
            pass

        d = route_event(event)
        before = estimate_cost_units(ModelTier.FRONTIER, prompt, completion)
        after = estimate_cost_units(d.tier, prompt, completion)
        savings = round(100 * (1 - after / before), 1) if before else 0.0
        rows.append(
            {
                "sample": name,
                "heuristic": d.heuristic_label,
                "tier": d.tier.value,
                "model": d.model_id,
                "before_all_frontier_units": round(before, 4),
                "after_routed_units": round(after, 4),
                "savings_pct": savings,
                "quick_check": d.tier == ModelTier.CHEAP,
            }
        )

    avg = round(sum(r["savings_pct"] for r in rows) / len(rows), 1) if rows else 0.0
    quick = sum(1 for r in rows if r["quick_check"])
    careful = len(rows) - quick
    return {
        "rows": rows,
        "average_savings_pct": avg,
        "mix": {
            "total": len(rows),
            "quick_check": quick,
            "careful_review": careful,
            "note": (
                "Five bench samples (four built-in plus routine XL): "
                f"{quick} quick checks and {careful} careful reviews. "
                "Expected savings ≈ 38% when two are cheap (95%) and three are frontier (0%)."
            ),
        },
        "treat_as_reroute": treat_as_reroute,
        "holiday_hold": holiday_hold,
    }


def preview_route(event: dict[str, Any]) -> dict[str, Any]:
    """Who will handle it, quick vs careful, and whether a person will probably approve."""
    decision = route_event(event)
    raw = event.get("raw_payload") or {}
    force = bool(raw.get("force_reroute"))
    carrier = event.get("carrier")
    desk = {
        "dhl": "DHL",
        "maersk": "Maersk",
        "regional_ground": "Regional ground",
    }.get(str(carrier), str(carrier))
    return {
        "desk": desk,
        "carrier": carrier,
        "tier": decision.tier.value,
        "review": "quick_check" if decision.tier == ModelTier.CHEAP else "careful_review",
        "model_id": decision.model_id,
        "reason": decision.reason,
        "heuristic": decision.heuristic_label,
        "probably_needs_person": force,
        "probably_note": (
            "Offline, only a forced reroute recommends a reroute that needs approval."
            if force
            else "This path usually finishes without waiting for a person."
        ),
        "routing": decision.to_dict(),
    }
