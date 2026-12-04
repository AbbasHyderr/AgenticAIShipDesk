"""Carrier specialist nodes — scoped prompts + Week 1 tools."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI

from observability.instrumentation import format_trace_id, get_tracer

from .state import ExceptionEvent, TriageState
from .week1_bridge import (
    DISPATCH,
    SUBMIT_TRIAGE_TOOL_NAME,
    TriageResult,
    check_customs_calendar,
    get_shipment_history,
    openai_tools,
)

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = (
    os.environ.get("OPENROUTER_MODEL", "openrouter/free").strip() or "openrouter/free"
)

CARRIER_PROMPTS: dict[str, str] = {
    "dhl": (
        "You are the DHL shipment specialist. You know DHL HE (held at customs) "
        "quirks, especially Lunar New Year / public-holiday false positives in CN. "
        "Use tools, then call submit_triage_result once. Recommend only."
    ),
    "maersk": (
        "You are the Maersk ocean/reefer specialist. Treat cold-chain temperature "
        "excursions seriously when readings leave the required band. "
        "Use tools, then call submit_triage_result once. Recommend only."
    ),
    "regional_ground": (
        "You are the regional ground specialist. Missed scans past SLA with no "
        "holiday explanation usually need escalation or human review — not a silent close. "
        "Use tools, then call submit_triage_result once. Recommend only."
    ),
}


def _api_key() -> str | None:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key or key.strip() in {"", "your-openrouter-api-key-here"}:
        return None
    return key.strip()


def _make_client(api_key: str) -> OpenAI:
    return OpenAI(
        api_key=api_key,
        base_url=OPENROUTER_BASE_URL,
        default_headers={
            "HTTP-Referer": "https://github.com/ai-agent-track/week2-langgraph",
            "X-Title": "Week2 LangGraph",
        },
    )


def _redact(value: object) -> str:
    text = json.dumps(value, default=str)
    for key in ("customer_email", "customer_phone", "api_key", "password"):
        if key in text:
            text = text.replace(key, f"{key}_REDACTED")
    return text[:4000]


def _execute_tool(name: str, args: dict) -> dict:
    tracer = get_tracer()
    with tracer.start_as_current_span("execute_tool") as span:
        span.set_attribute("gen_ai.tool.name", name)
        span.set_attribute("gen_ai.tool.call.arguments", _redact(args or {}))
        fn = DISPATCH.get(name)
        if fn is None:
            result: dict = {"error": "unknown_tool", "name": name}
        else:
            try:
                result = fn(**(args or {}))
            except Exception as exc:  # noqa: BLE001 — surface to model
                result = {"error": type(exc).__name__, "message": str(exc)}
        span.set_attribute("gen_ai.tool.call.result", _redact(result))
        return result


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
    payload: dict = {
        "role": message.role,
        "content": message.content,
    }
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


def _generate(
    client: OpenAI,
    *,
    messages: list[dict],
    tools: list[dict],
    retries: int = 4,
):
    tracer = get_tracer()
    delay = 2.0
    last: Exception | None = None
    with tracer.start_as_current_span("gen_ai.chat") as span:
        span.set_attribute("gen_ai.request.model", MODEL)
        span.set_attribute("gen_ai.operation.name", "chat")
        for attempt in range(retries):
            try:
                response = client.chat.completions.create(
                    model=MODEL,
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=1024,
                )
                usage = getattr(response, "usage", None)
                if usage is not None:
                    span.set_attribute(
                        "gen_ai.usage.input_tokens", getattr(usage, "prompt_tokens", 0) or 0
                    )
                    span.set_attribute(
                        "gen_ai.usage.output_tokens",
                        getattr(usage, "completion_tokens", 0) or 0,
                    )
                return response
            except APIStatusError as exc:
                last = exc
                if exc.status_code not in {429, 503} or attempt == retries - 1:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 20.0)
        assert last is not None
        raise last


def _tool_result_messages(tool_calls) -> list[dict]:
    messages = []
    for tc in tool_calls:
        args = _parse_tool_args(tc.function.arguments)
        payload = _execute_tool(tc.function.name, args)
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(payload),
            }
        )
    return messages


def _triage_with_llm(event: ExceptionEvent, system: str) -> TriageResult:
    client = _make_client(_api_key() or "")
    user_message = (
        f"Triage this exception event: {json.dumps(event)}. "
        "Use get_shipment_history and check_customs_calendar as needed, "
        "then call submit_triage_result exactly once."
    )
    tools = openai_tools(include_submit=True)
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_message},
    ]

    for _ in range(8):
        response = _generate(client, messages=messages, tools=tools)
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

        submits = [tc for tc in tool_calls if tc.function.name == SUBMIT_TRIAGE_TOOL_NAME]
        lookups = [tc for tc in tool_calls if tc.function.name != SUBMIT_TRIAGE_TOOL_NAME]

        if lookups:
            messages.extend(_tool_result_messages(lookups))
            if not submits:
                continue

        if submits:
            args = _parse_tool_args(submits[0].function.arguments)
            return TriageResult.model_validate(args)

    return TriageResult(
        shipment_id=event["shipment_id"],
        exception_type="other",
        is_false_positive=False,
        confidence=0.0,
        recommended_action="needs_human_review",
        reasoning="Specialist exceeded max turns without submit_triage_result.",
    )


def _triage_offline(event: ExceptionEvent, carrier_key: str) -> TriageResult:
    """Deterministic fixture-aware triage for graph/HITL tests without an API call."""
    shipment_id = event["shipment_id"]
    history = get_shipment_history(shipment_id)
    if history.get("error") == "not_found":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="other",
            is_false_positive=False,
            confidence=0.9,
            recommended_action="needs_human_review",
            reasoning="Shipment not found in fixtures.",
        )

    # Explicit HITL demo path
    if event.get("raw_payload", {}).get("force_reroute"):
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="carrier_delay",
            is_false_positive=False,
            confidence=0.85,
            recommended_action="recommend_reroute",
            reasoning="Offline demo forced recommend_reroute for HITL checkpoint test.",
        )

    country = event.get("raw_payload", {}).get("location_country") or history.get(
        "current_exception", {}
    ).get("location_country")
    occurred = (
        event.get("raw_payload", {}).get("occurred_at")
        or history.get("current_exception", {}).get("occurred_at")
        or ""
    )
    date = occurred[:10] if occurred else ""

    if carrier_key == "dhl" and country and date:
        cal = check_customs_calendar(str(country), date)
        if cal.get("is_holiday") and cal.get("known_delay_window"):
            return TriageResult(
                shipment_id=shipment_id,
                exception_type="customs_hold",
                is_false_positive=True,
                confidence=0.9,
                recommended_action="notify_customer",
                reasoning=cal.get("note") or "Known holiday delay window.",
            )

    if carrier_key == "maersk" and history.get("cold_chain"):
        cc = history["cold_chain"]
        reading = cc.get("latest_reading_celsius")
        lo, hi = cc.get("required_celsius_min"), cc.get("required_celsius_max")
        if reading is not None and lo is not None and hi is not None and not (lo <= reading <= hi):
            return TriageResult(
                shipment_id=shipment_id,
                exception_type="cold_chain",
                is_false_positive=False,
                confidence=0.95,
                recommended_action="escalate_carrier",
                reasoning=f"Temperature {reading}C outside {lo}-{hi}C band.",
            )

    if carrier_key == "regional_ground":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="missed_scan",
            is_false_positive=False,
            confidence=0.8,
            recommended_action="escalate_carrier",
            reasoning="Missed scan past SLA with no holiday explanation on calendar.",
        )

    return TriageResult(
        shipment_id=shipment_id,
        exception_type="other",
        is_false_positive=False,
        confidence=0.5,
        recommended_action="needs_human_review",
        reasoning=f"Offline heuristic had no strong rule for carrier={carrier_key}.",
    )


def _make_agent(carrier_key: str, prompt_key: str) -> Callable[[TriageState], dict]:
    system = CARRIER_PROMPTS[prompt_key]
    node_name = {
        "dhl": "dhl",
        "maersk": "maersk",
        "regional_ground": "regional",
    }[carrier_key]

    def agent(state: TriageState) -> dict:
        tracer = get_tracer()
        offline = os.environ.get("WEEK2_OFFLINE", "").lower() in {"1", "true", "yes"}
        event = state["event"]
        parent_trace = state.get("trace_id")
        with tracer.start_as_current_span(f"agent.carrier.{node_name}") as span:
            span.set_attribute("gen_ai.agent.id", f"carrier-{node_name}")
            span.set_attribute("gen_ai.agent.name", f"{carrier_key}-specialist")
            span.set_attribute("gen_ai.agent.version", "week2")
            span.set_attribute("exception.shipment_id", event.get("shipment_id", ""))
            span.set_attribute("exception.carrier", carrier_key)
            if parent_trace:
                span.set_attribute("parent.trace_id", parent_trace)

            if offline or _api_key() is None:
                # Offline path still emits tool spans so traces stay multi-hop.
                with tracer.start_as_current_span("gen_ai.chat") as llm_span:
                    llm_span.set_attribute("gen_ai.request.model", "offline-heuristic")
                    _execute_tool(
                        "get_shipment_history", {"shipment_id": event["shipment_id"]}
                    )
                    country = event.get("raw_payload", {}).get("location_country")
                    occurred = event.get("raw_payload", {}).get("occurred_at") or ""
                    if country and occurred:
                        _execute_tool(
                            "check_customs_calendar",
                            {"country_code": str(country), "date": str(occurred)[:10]},
                        )
                    result = _triage_offline(event, carrier_key)
                mode = "offline"
            else:
                result = _triage_with_llm(event, system)
                mode = "llm"

            payload = result.model_dump()
            trace_id = parent_trace or format_trace_id(span)
            return {
                "triage_result": payload,
                "trace_id": trace_id,
                "carrier_findings": [
                    {
                        "step": "carrier_agent",
                        "carrier": carrier_key,
                        "mode": mode,
                        "triage_result": payload,
                        "trace_id": trace_id,
                    }
                ],
            }

    agent.__name__ = f"{carrier_key}_agent"
    return agent


dhl_agent = _make_agent("dhl", "dhl")
maersk_agent = _make_agent("maersk", "maersk")
regional_agent = _make_agent("regional_ground", "regional_ground")
