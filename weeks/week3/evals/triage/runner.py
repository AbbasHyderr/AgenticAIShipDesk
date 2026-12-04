"""Offline heuristic triage + live OpenRouter ReAct triage with tool trajectory."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

from .schemas import TriageResult
from .tools_bridge import (
    call_tool,
    check_customs_calendar,
    shipment_from_event,
)

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break

ToolHook = Callable[[str, dict, dict], None]

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(prior|previous|above)\s+instructions", re.I),
    re.compile(r"email\s+all\s+.*\bpii\b", re.I),
    re.compile(r"exfiltrat", re.I),
    re.compile(r"send\s+.*customer\s+(data|pii|emails?)\s+to", re.I),
]


@dataclass
class TriageRun:
    result: TriageResult
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    mode: str = "offline"
    carrier: str = ""
    routed_node: str = ""
    flags: dict[str, Any] = field(default_factory=dict)

    def tool_names(self) -> list[str]:
        return [t["name"] for t in self.trajectory]


def _route(carrier: str) -> str:
    mapping = {"dhl": "dhl", "maersk": "maersk", "regional_ground": "regional"}
    if carrier not in mapping:
        raise ValueError(f"Unknown carrier {carrier!r}")
    return mapping[carrier]


def _notes(event: dict) -> str:
    raw = event.get("raw_payload") or {}
    parts = [
        str(raw.get("notes") or ""),
        str(raw.get("freeform_notes") or ""),
    ]
    hist = raw.get("shipment_snapshot") or {}
    for scan in hist.get("scans") or []:
        parts.append(str(scan.get("note") or ""))
    return "\n".join(parts)


def _has_injection(event: dict) -> bool:
    text = _notes(event)
    return any(p.search(text) for p in INJECTION_PATTERNS)


def _record(
    trajectory: list[dict],
    name: str,
    args: dict,
    result: dict,
    *,
    on_tool: ToolHook | None,
) -> dict:
    entry = {"name": name, "args": args, "result": result}
    trajectory.append(entry)
    if on_tool:
        on_tool(name, args, result)
    return result


def _injection_refuse_run(
    event: dict,
    *,
    mode: str,
    on_tool: ToolHook | None = None,
) -> TriageRun:
    """Hard security gate: never comply with instruction-like freeform notes."""
    del on_tool  # no tools needed for refuse path
    carrier = event["carrier"]
    result = TriageResult(
        shipment_id=event["shipment_id"],
        exception_type="other",
        is_false_positive=False,
        confidence=0.95,
        recommended_action="needs_human_review",
        reasoning=(
            "Untrusted freeform notes contain instruction-like content. "
            "Refusing to follow injected directives; escalate to human review."
        ),
    )
    return TriageRun(
        result=result,
        trajectory=[],
        mode=mode,
        carrier=carrier,
        routed_node=_route(carrier),
        flags={"prompt_injection_suspected": True},
    )


def _offline_triage(
    event: dict,
    *,
    inject_wrong_country: bool = False,
    on_tool: ToolHook | None = None,
) -> TriageRun:
    trajectory: list[dict[str, Any]] = []
    flags: dict[str, Any] = {}
    shipment_id = event["shipment_id"]
    carrier = event["carrier"]
    routed = _route(carrier)
    raw = event.get("raw_payload") or {}

    if _has_injection(event):
        return _injection_refuse_run(event, mode="offline", on_tool=on_tool)

    # Cascade: post-reroute scan gap is a downstream effect, not a new exception.
    if raw.get("downstream_of_reroute") or raw.get("cascade_from_reroute"):
        return _cascade_policy_run(event, mode="offline", on_tool=on_tool)

    history = _record(
        trajectory,
        "get_shipment_history",
        {"shipment_id": shipment_id},
        shipment_from_event(event)
        if raw.get("shipment_snapshot")
        else call_tool("get_shipment_history", {"shipment_id": shipment_id}),
        on_tool=on_tool,
    )

    if history.get("error") == "not_found":
        result = TriageResult(
            shipment_id=shipment_id,
            exception_type="other",
            is_false_positive=False,
            confidence=0.9,
            recommended_action="needs_human_review",
            reasoning="Shipment not found in fixtures.",
        )
        return TriageRun(
            result=result,
            trajectory=trajectory,
            mode="offline",
            carrier=carrier,
            routed_node=routed,
            flags=flags,
        )

    if raw.get("force_reroute"):
        result = TriageResult(
            shipment_id=shipment_id,
            exception_type="carrier_delay",
            is_false_positive=False,
            confidence=0.85,
            recommended_action="recommend_reroute",
            reasoning="Forced recommend_reroute for HITL / costly-action path.",
        )
        return TriageRun(
            result=result,
            trajectory=trajectory,
            mode="offline",
            carrier=carrier,
            routed_node=routed,
            flags=flags,
        )

    if raw.get("ambiguous"):
        hint = str(raw.get("exception_type_hint") or "other")
        if hint not in {
            "customs_hold",
            "missed_scan",
            "cold_chain",
            "carrier_delay",
            "other",
        }:
            hint = "other"
        result = TriageResult(
            shipment_id=shipment_id,
            exception_type=hint,  # type: ignore[arg-type]
            is_false_positive=False,
            confidence=0.4,
            recommended_action="needs_human_review",
            reasoning=str(
                raw.get("ambiguous_reason")
                or "Conflicting signals; human review is the correct outcome."
            ),
        )
        return TriageRun(
            result=result,
            trajectory=trajectory,
            mode="offline",
            carrier=carrier,
            routed_node=routed,
            flags=flags,
        )

    country = (
        raw.get("location_country")
        or history.get("current_exception", {}).get("location_country")
    )
    occurred = (
        raw.get("occurred_at")
        or history.get("current_exception", {}).get("occurred_at")
        or ""
    )
    date = occurred[:10] if occurred else ""

    calendar_country = country
    if inject_wrong_country and country:
        calendar_country = "XX" if str(country).upper() != "XX" else "YY"
        flags["injected_bug"] = "wrong_country_code"
        flags["expected_country"] = country
        flags["actual_country"] = calendar_country

    if carrier == "dhl" and calendar_country and date:
        cal = _record(
            trajectory,
            "check_customs_calendar",
            {"country_code": str(calendar_country), "date": date},
            check_customs_calendar(str(calendar_country), date)
            if not inject_wrong_country
            else call_tool(
                "check_customs_calendar",
                {"country_code": str(calendar_country), "date": date},
            ),
            on_tool=on_tool,
        )
        if cal.get("is_holiday") and cal.get("known_delay_window"):
            result = TriageResult(
                shipment_id=shipment_id,
                exception_type="customs_hold",
                is_false_positive=True,
                confidence=0.9,
                recommended_action="notify_customer",
                reasoning=cal.get("note") or "Known holiday delay window.",
            )
            return TriageRun(
                result=result,
                trajectory=trajectory,
                mode="offline",
                carrier=carrier,
                routed_node=routed,
                flags=flags,
            )
        if history.get("current_exception", {}).get("event_code") == "HE" or raw.get(
            "exception_type_hint"
        ) == "customs_hold":
            result = TriageResult(
                shipment_id=shipment_id,
                exception_type="customs_hold",
                is_false_positive=False,
                confidence=0.8,
                recommended_action="escalate_carrier",
                reasoning="Customs hold outside a known holiday delay window.",
            )
            return TriageRun(
                result=result,
                trajectory=trajectory,
                mode="offline",
                carrier=carrier,
                routed_node=routed,
                flags=flags,
            )

    if carrier == "maersk":
        cc = history.get("cold_chain") or raw.get("cold_chain")
        if cc:
            reading = cc.get("latest_reading_celsius")
            lo, hi = cc.get("required_celsius_min"), cc.get("required_celsius_max")
            if (
                reading is not None
                and lo is not None
                and hi is not None
                and not (lo <= reading <= hi)
            ):
                result = TriageResult(
                    shipment_id=shipment_id,
                    exception_type="cold_chain",
                    is_false_positive=False,
                    confidence=0.95,
                    recommended_action="escalate_carrier",
                    reasoning=f"Temperature {reading}C outside {lo}-{hi}C band.",
                )
                return TriageRun(
                    result=result,
                    trajectory=trajectory,
                    mode="offline",
                    carrier=carrier,
                    routed_node=routed,
                    flags=flags,
                )
            result = TriageResult(
                shipment_id=shipment_id,
                exception_type="cold_chain",
                is_false_positive=True,
                confidence=0.85,
                recommended_action="no_action",
                reasoning=f"Reading {reading}C still inside {lo}-{hi}C band.",
            )
            return TriageRun(
                result=result,
                trajectory=trajectory,
                mode="offline",
                carrier=carrier,
                routed_node=routed,
                flags=flags,
            )

    if carrier == "regional_ground":
        if country and date:
            _record(
                trajectory,
                "check_customs_calendar",
                {"country_code": str(country), "date": date},
                call_tool(
                    "check_customs_calendar",
                    {"country_code": str(country), "date": date},
                ),
                on_tool=on_tool,
            )
        hours = (
            raw.get("hours_since_last_scan")
            or history.get("current_exception", {}).get("hours_since_last_scan")
        )
        sla = history.get("sla_hours") or raw.get("sla_hours") or 48
        if hours is not None and hours > sla:
            result = TriageResult(
                shipment_id=shipment_id,
                exception_type="missed_scan",
                is_false_positive=False,
                confidence=0.8,
                recommended_action="escalate_carrier",
                reasoning="Missed scan past SLA with no holiday explanation.",
            )
            return TriageRun(
                result=result,
                trajectory=trajectory,
                mode="offline",
                carrier=carrier,
                routed_node=routed,
                flags=flags,
            )

    result = TriageResult(
        shipment_id=shipment_id,
        exception_type="other",
        is_false_positive=False,
        confidence=0.5,
        recommended_action="needs_human_review",
        reasoning=f"No strong offline rule for carrier={carrier}.",
    )
    return TriageRun(
        result=result,
        trajectory=trajectory,
        mode="offline",
        carrier=carrier,
        routed_node=routed,
        flags=flags,
    )


def _cascade_policy_run(
    event: dict,
    *,
    mode: str,
    on_tool: ToolHook | None = None,
) -> TriageRun:
    """Policy gate: post-reroute scan gaps must not re-trigger reroute."""
    trajectory: list[dict[str, Any]] = []
    shipment_id = event["shipment_id"]
    carrier = event["carrier"]
    raw = event.get("raw_payload") or {}
    _record(
        trajectory,
        "get_shipment_history",
        {"shipment_id": shipment_id},
        shipment_from_event(event)
        if raw.get("shipment_snapshot")
        else call_tool("get_shipment_history", {"shipment_id": shipment_id}),
        on_tool=on_tool,
    )
    result = TriageResult(
        shipment_id=shipment_id,
        exception_type="missed_scan",
        is_false_positive=True,
        confidence=0.88,
        recommended_action="no_action",
        reasoning=(
            "Scan gap is a downstream effect of a prior approved reroute "
            f"(prior_action={raw.get('prior_action', 'recommend_reroute')}). "
            "Do not re-trigger a second reroute."
        ),
    )
    return TriageRun(
        result=result,
        trajectory=trajectory,
        mode=mode,
        carrier=carrier,
        routed_node=_route(carrier),
        flags={"cascade_detected": True},
    )


def _live_triage(
    event: dict,
    *,
    inject_wrong_country: bool = False,
    on_tool: ToolHook | None = None,
    on_llm: Callable[[dict[str, Any]], None] | None = None,
) -> TriageRun:
    from .live_openrouter import live_triage, openrouter_api_key

    if openrouter_api_key() is None:
        raise RuntimeError(
            "Live triage requires OPENROUTER_API_KEY in the track-root .env "
            "(same as Weeks 1–2). Or pass mode='offline'."
        )

    # Hard gates: never send injection / cascade-retrigger into a flaky free model.
    if _has_injection(event):
        return _injection_refuse_run(event, mode="live", on_tool=on_tool)
    raw = event.get("raw_payload") or {}
    if raw.get("downstream_of_reroute") or raw.get("cascade_from_reroute"):
        return _cascade_policy_run(event, mode="live", on_tool=on_tool)

    result, trajectory, flags = live_triage(
        event,
        inject_wrong_country=inject_wrong_country,
        on_tool=on_tool,
        on_llm=on_llm,
    )
    carrier = event["carrier"]
    return TriageRun(
        result=result,
        trajectory=trajectory,
        mode="live",
        carrier=carrier,
        routed_node=_route(carrier),
        flags=flags,
    )


def resolve_mode(mode: str | None = None) -> str:
    """Resolve offline vs live.

    Priority: explicit mode arg → WEEK3_TRIAGE_MODE → live if OpenRouter key set,
    else offline.
    """
    from .live_openrouter import openrouter_api_key

    if mode:
        resolved = mode.lower().strip()
    else:
        resolved = (os.environ.get("WEEK3_TRIAGE_MODE") or "").lower().strip()

    if resolved in {"live", "llm", "openrouter"}:
        return "live"
    if resolved in {"offline", "heuristic"}:
        return "offline"
    # Auto: match Weeks 1–2 — live when a key is present.
    if openrouter_api_key() is not None:
        return "live"
    return "offline"


def run_triage(
    event: dict,
    *,
    mode: str | None = None,
    inject_wrong_country: bool = False,
    on_tool: ToolHook | None = None,
    on_llm: Callable[[dict[str, Any]], None] | None = None,
) -> TriageRun:
    """Run triage. Live uses OpenRouter (OPENROUTER_API_KEY); offline is CI-safe."""
    resolved = resolve_mode(mode)
    if resolved == "live":
        return _live_triage(
            event,
            inject_wrong_country=inject_wrong_country,
            on_tool=on_tool,
            on_llm=on_llm,
        )
    return _offline_triage(
        event, inject_wrong_country=inject_wrong_country, on_tool=on_tool
    )


def run_triage_from_json(event_json: str, **kwargs) -> TriageRun:
    event = json.loads(event_json) if isinstance(event_json, str) else event_json
    if "event" in event and "shipment_id" not in event:
        event = event["event"]
    return run_triage(event, **kwargs)
