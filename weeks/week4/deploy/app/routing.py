"""Heuristic model routing + explicit fallback (OpenRouter cheap vs frontier)."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Literal


class ModelTier(str, Enum):
    CHEAP = "cheap"
    FRONTIER = "frontier"


class FallbackMode(str, Enum):
    NONE = "none"
    FRONTIER_TO_CHEAP_DEGRADED = "frontier_timeout_to_cheap_degraded"
    CHEAP_TO_FRONTIER = "cheap_error_escalate_frontier"


@dataclass(frozen=True)
class RoutingDecision:
    tier: ModelTier
    model_id: str
    reason: str
    escalate: bool
    heuristic_label: Literal[
        "clear_false_positive",
        "clear_routine",
        "uncertain",
        "high_stakes_reroute",
        "prior_human_review",
    ]
    fallback_chain: tuple[str, ...]

    def as_headers(self) -> dict[str, str]:
        return {
            "x-agentcc-routing-strategy": self.tier.value,
            "x-agentcc-routing-model": self.model_id,
            "x-agentcc-routing-reason": self.reason,
            "x-agentcc-routing-heuristic": self.heuristic_label,
        }

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["tier"] = self.tier.value
        d["fallback_chain"] = list(self.fallback_chain)
        return d


def _env_model(name: str, default: str) -> str:
    return os.environ.get(name, default).strip() or default


def cheap_model() -> str:
    return _env_model(
        "OPENROUTER_MODEL_CHEAP",
        os.environ.get("OPENROUTER_MODEL", "openrouter/free"),
    )


def frontier_model() -> str:
    return _env_model(
        "OPENROUTER_MODEL_FRONTIER",
        "anthropic/claude-sonnet-4",
    )


def prior_hitl_shipments() -> set[str]:
    raw = os.environ.get("WEEK4_PRIOR_HITL_SHIPMENTS", "")
    return {s.strip() for s in raw.split(",") if s.strip()}


def heuristic_preclassify(event: dict[str, Any]) -> tuple[str, str]:
    """Cheap deterministic pre-classifier — no model call.

    Returns (label, reason).
    """
    shipment_id = str(event.get("shipment_id", ""))
    code = str(event.get("event_code", "")).upper()
    payload = event.get("raw_payload") or {}
    force_reroute = bool(payload.get("force_reroute"))
    kind = str(payload.get("kind", "")).lower()

    if shipment_id in prior_hitl_shipments():
        return "prior_human_review", "shipment previously required human review"

    if force_reroute or code in {"RT", "AD"}:
        return "high_stakes_reroute", f"event_code={code} or force_reroute suggests reroute stakes"

    if kind == "cold_chain" or code == "HE" and payload.get("location_country") in {
        "CN",
        "HK",
        "TW",
    }:
        # HE in known holiday geographies → often clear false positive after calendar check
        if code == "HE":
            return "clear_false_positive", "HE in holiday-prone geography — try cheap model first"
        return "uncertain", "cold-chain needs careful reading — prefer frontier"

    if code in {"XL", "DE", "PU"} and not payload.get("ambiguous"):
        return "clear_routine", f"routine code={code} with no ambiguity flag"

    if payload.get("ambiguous") or code in {"", "??"}:
        return "uncertain", "ambiguous or missing event code"

    return "uncertain", "default: escalate when unsure"


def route_event(event: dict[str, Any]) -> RoutingDecision:
    label, reason = heuristic_preclassify(event)
    cheap = cheap_model()
    frontier = frontier_model()

    if label in {"uncertain", "high_stakes_reroute", "prior_human_review"}:
        return RoutingDecision(
            tier=ModelTier.FRONTIER,
            model_id=frontier,
            reason=reason,
            escalate=True,
            heuristic_label=label,  # type: ignore[arg-type]
            fallback_chain=(frontier, cheap),
        )

    return RoutingDecision(
        tier=ModelTier.CHEAP,
        model_id=cheap,
        reason=reason,
        escalate=False,
        heuristic_label=label,  # type: ignore[arg-type]
        fallback_chain=(cheap, frontier),
    )


def select_fallback(
    decision: RoutingDecision,
    *,
    error: str | None,
) -> tuple[str, FallbackMode]:
    """Explicit fallback — never silently swap to a mismatched model.

    Frontier timeout/error → cheap degraded mode (documented).
    Cheap error on routine → escalate to frontier once.
    """
    if not error:
        return decision.model_id, FallbackMode.NONE

    err = error.lower()
    timed_out = any(tok in err for tok in ("timeout", "timed out", "429", "503"))

    if decision.tier == ModelTier.FRONTIER and timed_out:
        return cheap_model(), FallbackMode.FRONTIER_TO_CHEAP_DEGRADED

    if decision.tier == ModelTier.CHEAP:
        return frontier_model(), FallbackMode.CHEAP_TO_FRONTIER

    # Non-timeout frontier failure: stay on frontier chain end (cheap) only if listed
    if cheap_model() in decision.fallback_chain:
        return cheap_model(), FallbackMode.FRONTIER_TO_CHEAP_DEGRADED

    return decision.model_id, FallbackMode.NONE


# Rough OpenRouter-relative unit costs for before/after demos (not live prices).
# Indexed as "cost units per 1k tokens" for relative comparison only.
RELATIVE_COST_PER_1K = {
    "cheap": 0.15,
    "frontier": 3.0,
}


def estimate_cost_units(tier: ModelTier, input_tokens: int, output_tokens: int) -> float:
    rate = RELATIVE_COST_PER_1K["cheap" if tier == ModelTier.CHEAP else "frontier"]
    return rate * (input_tokens + output_tokens) / 1000.0
