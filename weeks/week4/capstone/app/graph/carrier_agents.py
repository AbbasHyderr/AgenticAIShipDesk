"""Carrier specialists — Week 3 offline/live policy + Week 4 routing/concurrency."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

from langgraph.config import get_config, get_stream_writer

from .. import governance
from ..concurrency import fetch_context_parallel
from ..routing import route_event
from ..triage.runner import _has_injection, plan_lookups
from .beats import desk_label, make_beat
from .state import TriageState

_PKG = Path(__file__).resolve().parents[2]
if str(_PKG) not in sys.path:
    sys.path.insert(0, str(_PKG))


def _triage_mode() -> str | None:
    try:
        cfg = get_config() or {}
        mode = (cfg.get("configurable") or {}).get("triage_mode")
        if mode in {"offline", "live"}:
            return mode
    except Exception:  # noqa: BLE001
        pass
    return None


def _writer():
    try:
        return get_stream_writer()
    except Exception:  # noqa: BLE001
        return None


def _emit(writer, beat: dict[str, Any]) -> None:
    if writer is not None:
        try:
            writer(beat)
        except Exception:  # noqa: BLE001
            pass


def _lookup_summary(name: str, result: dict[str, Any]) -> str:
    if name == "get_shipment_history":
        if result.get("error") == "not_found":
            return "not found"
        return "found"
    if name == "check_customs_calendar":
        if result.get("is_holiday"):
            return "holiday"
        return "ordinary day"
    return "done"


def _make_agent(carrier_key: str) -> Callable[[TriageState], dict]:
    def agent(state: TriageState) -> dict[str, Any]:
        from observability.traced_pipeline import run_traced_triage

        event = dict(state["event"])
        event["carrier"] = carrier_key
        writer = _writer()
        beats: list[dict[str, Any]] = []

        routing = route_event(event).to_dict()
        desk = desk_label(carrier_key)
        why = routing.get("reason") or routing.get("heuristic_label") or ""
        desk_beat = make_beat(
            "desk_selected",
            carrier=carrier_key,
            desk=desk,
            why=why,
            routing=routing,
        )
        beats.append(desk_beat)
        _emit(writer, desk_beat)

        governance.current_desk.set(carrier_key)

        def halted_return() -> dict[str, Any]:
            why = governance.kill_state().get("reason") or "Stopped by the kill switch"
            halt = make_beat("halted", reason=why)
            done_b = make_beat("case_done", status="halted", reason=why)
            for b in (halt, done_b):
                beats.append(b)
                _emit(writer, b)
            governance.audit("case_halted", desk=carrier_key, shipment=event.get("shipment_id"))
            return {
                "triage_result": None,
                "routing": routing,
                "beats": beats,
                "carrier_findings": [{"step": "halted", "carrier": carrier_key}],
            }

        if governance.kill_state()["engaged"]:
            return halted_return()

        mode = _triage_mode()
        needed, denied = governance.filter_tools(carrier_key, plan_lookups(event))
        for name in denied:
            d = make_beat(
                "tool_denied",
                tool=name,
                desk=desk,
                reason=f"{desk} is not allowed to use {name}",
            )
            beats.append(d)
            _emit(writer, d)
        raw = event.get("raw_payload") or {}
        country = raw.get("location_country")
        occurred = str(raw.get("occurred_at") or "")
        date = occurred[:10] if occurred else None

        # Injection: refuse with no lookups (runner also gates; stage must not show them).
        if _has_injection(event):
            for name, label in (
                ("get_shipment_history", "Checking shipment history"),
                ("check_customs_calendar", "Checking the customs calendar"),
            ):
                skip = make_beat(
                    "lookup_skipped",
                    tool=name,
                    label=label,
                    status="not_needed",
                )
                beats.append(skip)
                _emit(writer, skip)
            run, trace_id = run_traced_triage(event, mode=mode or "offline")
            payload = run.result.model_dump()
            refuse = make_beat(
                "refused",
                reason="Needs a person — suspicious wording",
                triage_result=payload,
            )
            beats.append(refuse)
            _emit(writer, refuse)
            done = make_beat("case_done", status="completed", triage_result=payload)
            beats.append(done)
            _emit(writer, done)
            return _agent_return(
                carrier_key=carrier_key,
                routing=routing,
                run=run,
                payload=payload,
                beats=beats,
                timing_payload={
                    "wall_clock_ms": 0.0,
                    "sequential_estimate_ms": 0.0,
                    "speedup": 1.0,
                    "tools": [],
                },
                trace_id=trace_id,
            )

        for name, label in (
            ("get_shipment_history", "Checking shipment history"),
            ("check_customs_calendar", "Checking the customs calendar"),
        ):
            if name not in needed:
                skip = make_beat(
                    "lookup_skipped",
                    tool=name,
                    label=label,
                    status="not_needed",
                )
                beats.append(skip)
                _emit(writer, skip)

        prefetched: dict[str, dict] = {}
        timing_payload = {
            "wall_clock_ms": 0.0,
            "sequential_estimate_ms": 0.0,
            "speedup": 1.0,
            "tools": [],
        }

        if needed:
            node_writer = writer
            collected: list[dict[str, Any]] = []

            def on_started(names: list[str]) -> None:
                started = make_beat(
                    "lookup_started",
                    tools=names,
                    labels={
                        "get_shipment_history": "Checking shipment history",
                        "check_customs_calendar": "Checking the customs calendar",
                    },
                )
                collected.append(started)
                _emit(node_writer, started)

            def on_finished(name: str, result: dict[str, Any]) -> None:
                finished = make_beat(
                    "lookup_finished",
                    tool=name,
                    label=(
                        "Checking shipment history"
                        if name == "get_shipment_history"
                        else "Checking the customs calendar"
                    ),
                    summary=_lookup_summary(name, result),
                    result=result,
                )
                collected.append(finished)
                _emit(node_writer, finished)

            timing = fetch_context_parallel(
                event["shipment_id"],
                str(country) if country else None,
                date,
                tools=needed,
                on_started=on_started,
                on_finished=on_finished,
            )
            beats.extend(collected)
            for r in timing.results:
                prefetched[r.name] = r.result
            timing_payload = {
                "wall_clock_ms": timing.wall_clock_ms,
                "sequential_estimate_ms": timing.sequential_estimate_ms,
                "speedup": timing.speedup,
                "tools": [
                    {"name": r.name, "latency_ms": r.latency_ms} for r in timing.results
                ],
            }

        if governance.kill_state()["engaged"]:
            return halted_return()

        run, trace_id = run_traced_triage(
            event,
            mode=mode,
            prefetched=prefetched or None,
        )
        payload = run.result.model_dump()
        rec = make_beat(
            "recommendation",
            draft=True,
            triage_result=payload,
            flags=run.flags,
        )
        beats.append(rec)
        _emit(writer, rec)

        if payload.get("recommended_action") == "recommend_reroute":
            pause = make_beat(
                "awaiting_approval",
                prompt="Your turn — approve or reject this reroute.",
                triage_result=payload,
            )
            beats.append(pause)
            _emit(writer, pause)
        else:
            done = make_beat("case_done", status="completed", triage_result=payload)
            beats.append(done)
            _emit(writer, done)

        return _agent_return(
            carrier_key=carrier_key,
            routing=routing,
            run=run,
            payload=payload,
            beats=beats,
            timing_payload=timing_payload,
            trace_id=trace_id,
        )

    agent.__name__ = f"{carrier_key}_agent"
    return agent


def _agent_return(
    *,
    carrier_key: str,
    routing: dict[str, Any],
    run: Any,
    payload: dict[str, Any],
    beats: list[dict[str, Any]],
    timing_payload: dict[str, Any],
    trace_id: str | None,
) -> dict[str, Any]:
    return {
        "triage_result": payload,
        "routing": routing,
        "tool_timing": timing_payload,
        "cost_estimate": {
            "mode": "simulated_offline" if run.mode == "offline" else "live",
            "tier": routing.get("tier"),
            "model": routing.get("model_id"),
            "heuristic_label": routing.get("heuristic_label"),
        },
        "trace_id": trace_id,
        "beats": beats,
        "carrier_findings": [
            {
                "step": "carrier_agent",
                "carrier": carrier_key,
                "mode": run.mode,
                "routed_node": run.routed_node,
                "flags": run.flags,
                "trajectory": run.tool_names(),
                "triage_result": payload,
            }
        ],
    }


dhl_agent = _make_agent("dhl")
maersk_agent = _make_agent("maersk")
regional_agent = _make_agent("regional_ground")
