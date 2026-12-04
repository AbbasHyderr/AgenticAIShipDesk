"""FastAPI entrypoint — triage, resume, stream, prewarm, health."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import __version__
from .caching import get_cache_stats, prewarm
from .checkpointer import default_backend
from .concurrency import fetch_context_parallel
from .routing import cheap_model, frontier_model, route_event
from .schemas import ResumeRequest, TriageRequest
from .triage_service import get_triage_state, resume_triage, run_triage

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(
    title="Week4 Deploy — Shipment Triage",
    version=__version__,
    description="Containerized triage with caching, model routing, concurrency, durable HITL.",
)

SAMPLES: dict[str, dict[str, Any]] = {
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
}


class SampleTriageRequest(BaseModel):
    thread_id: str
    sample: str = "reroute_demo"
    offline: bool | None = None


def _apply_offline_flag(offline: bool | None) -> None:
    if offline is True:
        os.environ["WEEK4_OFFLINE"] = "1"
    elif offline is False:
        os.environ["WEEK4_OFFLINE"] = "0"


def _backend_from_header(x_checkpointer: str | None) -> str | None:
    if x_checkpointer:
        return x_checkpointer.strip().lower()
    return None


@app.on_event("startup")
def _startup_prewarm() -> None:
    # Best-effort: do not block boot if key missing / provider rejects max_tokens=0.
    if os.environ.get("WEEK4_SKIP_PREWARM", "").lower() in {"1", "true", "yes"}:
        return
    if os.environ.get("WEEK4_OFFLINE", "").lower() in {"1", "true", "yes"}:
        return
    try:
        prewarm()
    except Exception:  # noqa: BLE001
        pass


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "version": __version__,
        "checkpointer": default_backend(),
        "models": {"cheap": cheap_model(), "frontier": frontier_model()},
        "cache": {
            "prewarm_ok": get_cache_stats().prewarm_ok,
            "prewarm_error": get_cache_stats().prewarm_error,
            "note": get_cache_stats().provider_note,
        },
    }


@app.post("/prewarm")
def api_prewarm(model: str | None = None) -> dict[str, Any]:
    stats = prewarm(model)
    return {
        "prewarm_ok": stats.prewarm_ok,
        "prewarm_error": stats.prewarm_error,
        "prewarm_latency_ms": stats.prewarm_latency_ms,
        "usage": stats.usage,
        "provider_note": stats.provider_note,
    }


@app.post("/triage")
def api_triage(
    body: TriageRequest,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    _apply_offline_flag(body.offline)
    event = body.event.model_dump()
    try:
        result = run_triage(
            body.thread_id,
            event,  # type: ignore[arg-type]
            backend=_backend_from_header(x_checkpointer),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    result["thread_id"] = body.thread_id
    result["routing_preview"] = route_event(event).to_dict()
    return result


@app.post("/triage/sample")
def api_triage_sample(
    body: SampleTriageRequest,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    if body.sample not in SAMPLES:
        raise HTTPException(400, f"Unknown sample. Choose from {sorted(SAMPLES)}")
    _apply_offline_flag(body.offline)
    event = SAMPLES[body.sample]
    try:
        result = run_triage(
            body.thread_id,
            event,  # type: ignore[arg-type]
            backend=_backend_from_header(x_checkpointer),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    result["thread_id"] = body.thread_id
    result["sample"] = body.sample
    return result


@app.post("/triage/{thread_id}/resume")
def api_resume(
    thread_id: str,
    body: ResumeRequest,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        result = resume_triage(
            thread_id,
            body.decision,
            backend=_backend_from_header(x_checkpointer),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    result["thread_id"] = thread_id
    return result


@app.get("/triage/{thread_id}")
def api_state(
    thread_id: str,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    try:
        result = get_triage_state(
            thread_id,
            backend=_backend_from_header(x_checkpointer),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    result["thread_id"] = thread_id
    return result


@app.get("/bench/concurrency")
def bench_concurrency(
    shipment_id: str = Query("SHIP-HE-001"),
    country_code: str = Query("CN"),
    date: str = Query("2026-02-17"),
    simulate_tool_ms: float = Query(
        50.0,
        description="Per-tool sleep to mimic network latency (fixture I/O is near-instant).",
    ),
) -> dict[str, Any]:
    prev = os.environ.get("WEEK4_SIMULATE_TOOL_MS")
    os.environ["WEEK4_SIMULATE_TOOL_MS"] = str(simulate_tool_ms)
    try:
        report = fetch_context_parallel(shipment_id, country_code, date)
    finally:
        if prev is None:
            os.environ.pop("WEEK4_SIMULATE_TOOL_MS", None)
        else:
            os.environ["WEEK4_SIMULATE_TOOL_MS"] = prev
    return {
        "wall_clock_ms": report.wall_clock_ms,
        "sequential_estimate_ms": report.sequential_estimate_ms,
        "speedup": report.speedup,
        "simulate_tool_ms": simulate_tool_ms,
        "tools": [
            {"name": r.name, "latency_ms": r.latency_ms, "ok": "error" not in r.result}
            for r in report.results
        ],
    }


@app.post("/triage/stream")
async def api_triage_stream(body: TriageRequest) -> StreamingResponse:
    """SSE: emit routing + partial reasoning events, then final validated result.

    Final `TriageResult` is only in the `final` event after graph completion —
    clients must not act on partial tokens.
    """

    async def gen() -> AsyncIterator[str]:
        _apply_offline_flag(body.offline)
        event = body.event.model_dump()
        decision = route_event(event)
        yield _sse("routing", decision.to_dict())
        yield _sse(
            "partial",
            {
                "text": (
                    f"Routing to {decision.tier.value} model ({decision.model_id}): "
                    f"{decision.reason}"
                )
            },
        )
        try:
            result = run_triage(body.thread_id, event)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001
            yield _sse("error", {"detail": f"{type(exc).__name__}: {exc}"})
            return
        if result.get("triage_result"):
            yield _sse(
                "partial",
                {
                    "text": (
                        f"Draft action={result['triage_result'].get('recommended_action')} "
                        f"confidence={result['triage_result'].get('confidence')}"
                    )
                },
            )
        yield _sse("final", result)

    return StreamingResponse(gen(), media_type="text/event-stream")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
