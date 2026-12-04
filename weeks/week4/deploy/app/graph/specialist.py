"""Carrier-aware specialist: routing + parallel tools + optional LLM."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from openai import APIStatusError

from ..caching import SYSTEM_PROMPT, build_messages, make_client, tools_with_optional_cache
from ..concurrency import fetch_context_parallel
from ..routing import (
    FallbackMode,
    ModelTier,
    estimate_cost_units,
    route_event,
    select_fallback,
)
from ..schemas import SUBMIT_TRIAGE_TOOL_NAME, TriageResult
from ..tools_bridge import get_shipment_history
from .state import TriageState


def _offline_enabled() -> bool:
    return os.environ.get("WEEK4_OFFLINE", "").lower() in {"1", "true", "yes"}


def _triage_offline(event: dict[str, Any], tool_ctx: dict[str, Any]) -> TriageResult:
    shipment_id = event["shipment_id"]
    history = tool_ctx.get("get_shipment_history") or get_shipment_history(shipment_id)
    if history.get("error") == "not_found":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="other",
            is_false_positive=False,
            confidence=0.9,
            recommended_action="needs_human_review",
            reasoning="Shipment not found in fixtures.",
        )

    if (event.get("raw_payload") or {}).get("force_reroute"):
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="carrier_delay",
            is_false_positive=False,
            confidence=0.85,
            recommended_action="recommend_reroute",
            reasoning="Demo forced recommend_reroute for HITL checkpoint test.",
        )

    carrier = event.get("carrier")
    cal = tool_ctx.get("check_customs_calendar") or {}
    if carrier == "dhl" and cal.get("is_holiday") and cal.get("known_delay_window"):
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="customs_hold",
            is_false_positive=True,
            confidence=0.9,
            recommended_action="notify_customer",
            reasoning=cal.get("note") or "Known holiday delay window.",
        )

    if carrier == "maersk" and history.get("cold_chain"):
        cc = history["cold_chain"]
        reading = cc.get("latest_reading_celsius")
        lo, hi = cc.get("required_celsius_min"), cc.get("required_celsius_max")
        if (
            reading is not None
            and lo is not None
            and hi is not None
            and not (lo <= reading <= hi)
        ):
            return TriageResult(
                shipment_id=shipment_id,
                exception_type="cold_chain",
                is_false_positive=False,
                confidence=0.95,
                recommended_action="escalate_carrier",
                reasoning=f"Temperature {reading}C outside {lo}-{hi}C band.",
            )

    if carrier == "regional_ground":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="missed_scan",
            is_false_positive=False,
            confidence=0.8,
            recommended_action="escalate_carrier",
            reasoning="Missed scan past SLA — escalate carrier.",
        )

    return TriageResult(
        shipment_id=shipment_id,
        exception_type="other",
        is_false_positive=False,
        confidence=0.5,
        recommended_action="needs_human_review",
        reasoning="Offline heuristic had no strong rule.",
    )


def _parse_tool_args(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"error": "invalid_json_arguments", "raw": raw}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def _message_dict(message) -> dict:
    tool_calls = getattr(message, "tool_calls", None) or []
    payload: dict = {"role": message.role, "content": message.content}
    if tool_calls:
        payload["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments or "{}",
                },
            }
            for tc in tool_calls
        ]
    return payload


def _triage_with_llm(
    event: dict[str, Any],
    *,
    model: str,
) -> tuple[TriageResult, dict[str, Any]]:
    client = make_client()
    if client is None:
        raise RuntimeError("OPENROUTER_API_KEY required for live triage")

    messages = build_messages(event, attach_cache_control=True)
    tools = tools_with_optional_cache()
    usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    fallback_mode = FallbackMode.NONE
    active_model = model

    def _generate(messages_local, model_id: str):
        nonlocal fallback_mode, active_model
        delay = 2.0
        last: Exception | None = None
        for attempt in range(4):
            try:
                return client.chat.completions.create(
                    model=model_id,
                    messages=messages_local,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=1024,
                )
            except APIStatusError as exc:
                last = exc
                if exc.status_code not in {429, 503} or attempt == 3:
                    fb_model, fb_mode = select_fallback(
                        route_event(event),
                        error=f"{exc.status_code} {exc}",
                    )
                    if fb_model != model_id:
                        fallback_mode = fb_mode
                        active_model = fb_model
                        model_id = fb_model
                        continue
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 20.0)
        assert last is not None
        raise last

    for _ in range(8):
        response = _generate(messages, active_model)
        usage = getattr(response, "usage", None)
        if usage is not None:
            usage_totals["prompt_tokens"] += getattr(usage, "prompt_tokens", 0) or 0
            usage_totals["completion_tokens"] += (
                getattr(usage, "completion_tokens", 0) or 0
            )
            usage_totals["total_tokens"] += getattr(usage, "total_tokens", 0) or 0

        choice = response.choices[0] if response.choices else None
        if choice is None or choice.message is None:
            break
        message = choice.message
        messages.append(_message_dict(message))
        tool_calls = list(message.tool_calls or [])
        if not tool_calls:
            messages.append(
                {
                    "role": "user",
                    "content": "Call submit_triage_result with your final recommendation.",
                }
            )
            continue

        from ..concurrency import execute_tool_calls

        lookups = [
            (tc.function.name, _parse_tool_args(tc.function.arguments))
            for tc in tool_calls
            if tc.function.name != SUBMIT_TRIAGE_TOOL_NAME
        ]
        submits = [
            tc for tc in tool_calls if tc.function.name == SUBMIT_TRIAGE_TOOL_NAME
        ]

        if lookups:
            results = execute_tool_calls(lookups, parallel_readonly=True)
            for tc, result in zip(
                [t for t in tool_calls if t.function.name != SUBMIT_TRIAGE_TOOL_NAME],
                results,
            ):
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    }
                )
            if not submits:
                continue

        if submits:
            args = _parse_tool_args(submits[0].function.arguments)
            meta = {
                "usage": usage_totals,
                "model": active_model,
                "fallback_mode": fallback_mode.value,
                "system_prompt_chars": len(SYSTEM_PROMPT),
            }
            return TriageResult.model_validate(args), meta

    return (
        TriageResult(
            shipment_id=event["shipment_id"],
            exception_type="other",
            is_false_positive=False,
            confidence=0.0,
            recommended_action="needs_human_review",
            reasoning="Exceeded max turns without submit_triage_result.",
        ),
        {
            "usage": usage_totals,
            "model": active_model,
            "fallback_mode": fallback_mode.value,
        },
    )


def specialist_node(state: TriageState) -> dict[str, Any]:
    event = dict(state["event"])
    decision = route_event(event)

    payload = event.get("raw_payload") or {}
    country = payload.get("location_country")
    occurred = payload.get("occurred_at") or ""
    date = occurred[:10] if occurred else None

    batch = fetch_context_parallel(event["shipment_id"], country, date)
    tool_ctx = {r.name: r.result for r in batch.results}
    tool_timing = {
        "wall_clock_ms": batch.wall_clock_ms,
        "sequential_estimate_ms": batch.sequential_estimate_ms,
        "speedup": batch.speedup,
        "tools": [
            {"name": r.name, "latency_ms": r.latency_ms} for r in batch.results
        ],
    }

    # Enrich calendar from history if caller omitted country/date
    history = tool_ctx.get("get_shipment_history") or {}
    if "check_customs_calendar" not in tool_ctx:
        country = country or (history.get("current_exception") or {}).get(
            "location_country"
        )
        occurred = occurred or (history.get("current_exception") or {}).get(
            "occurred_at", ""
        )
        date = occurred[:10] if occurred else None
        if country and date:
            batch2 = fetch_context_parallel(event["shipment_id"], country, date)
            tool_ctx = {r.name: r.result for r in batch2.results}
            tool_timing = {
                "wall_clock_ms": batch2.wall_clock_ms,
                "sequential_estimate_ms": batch2.sequential_estimate_ms,
                "speedup": batch2.speedup,
                "tools": [
                    {"name": r.name, "latency_ms": r.latency_ms} for r in batch2.results
                ],
            }

    offline = _offline_enabled() or make_client() is None
    llm_meta: dict[str, Any] = {}
    if offline:
        result = _triage_offline(event, tool_ctx)
        mode = "offline"
        # Simulated token use for cost demo (stable prefix ≈ cacheable input)
        from ..caching import estimate_uncached_input_tokens

        prompt_tokens = estimate_uncached_input_tokens() + 180
        completion_tokens = 120
        # "before": always frontier; "after": routed tier
        before = estimate_cost_units(ModelTier.FRONTIER, prompt_tokens, completion_tokens)
        after = estimate_cost_units(decision.tier, prompt_tokens, completion_tokens)
        cost_estimate = {
            "mode": "simulated_offline",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "before_all_frontier_units": round(before, 4),
            "after_routed_units": round(after, 4),
            "savings_pct": round(100.0 * (1 - after / before), 1) if before else 0.0,
            "tier": decision.tier.value,
            "model": decision.model_id,
        }
    else:
        result, llm_meta = _triage_with_llm(event, model=decision.model_id)
        mode = "llm"
        usage = llm_meta.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        before = estimate_cost_units(ModelTier.FRONTIER, prompt_tokens, completion_tokens)
        after = estimate_cost_units(decision.tier, prompt_tokens, completion_tokens)
        cost_estimate = {
            "mode": "live",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "before_all_frontier_units": round(before, 4),
            "after_routed_units": round(after, 4),
            "savings_pct": round(100.0 * (1 - after / before), 1) if before else 0.0,
            "tier": decision.tier.value,
            "model": llm_meta.get("model") or decision.model_id,
            "fallback_mode": llm_meta.get("fallback_mode"),
        }

    payload_result = result.model_dump()
    return {
        "triage_result": payload_result,
        "routing": decision.to_dict(),
        "tool_timing": tool_timing,
        "cost_estimate": cost_estimate,
        "carrier_findings": [
            {
                "step": "specialist",
                "carrier": event.get("carrier"),
                "mode": mode,
                "routing": decision.to_dict(),
                "triage_result": payload_result,
            }
        ],
    }
