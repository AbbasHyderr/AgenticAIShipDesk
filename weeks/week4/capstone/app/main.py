"""FastAPI entrypoint — Shipment Desk API + static UI."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .caching import get_cache_stats, prewarm
from .checkpointer import default_backend
from .concurrency import fetch_context_parallel
from .ingest_store import (
    get_ingest,
    get_ingest_by_thread,
    ingest_event,
    list_ingests,
)
from .mcp_server import tools as mcp_tools
from .evals_board import (
    enrich_quality,
    run_board,
    run_redteam,
    run_trajectory,
    suite_catalog,
)
from .quality import run_quality
from .routing import cheap_model, frontier_model, route_event
from .routing_bench import compare_routing, preview_route
from .schemas import KillSwitchRequest, ProbeRequest, ResumeRequest, TriageRequest
from . import governance
from .triage.live_openrouter import openrouter_api_key
from .triage_service import (
    dismiss_stopped_case,
    get_triage_state,
    list_thread_ids,
    resume_triage,
    run_triage,
    stream_triage_beats,
)
from observability.instrumentation import setup_tracing

_PKG_ROOT = Path(__file__).resolve().parents[1]
logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break
load_dotenv(_PKG_ROOT / ".env")

import collections as _collections


class _RingHandler(logging.Handler):
    """Keep the last few hundred app log lines so they can be read at /debug/logs."""

    def __init__(self, size: int = 400) -> None:
        super().__init__(level=logging.INFO)
        self.lines: _collections.deque[str] = _collections.deque(maxlen=size)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record))
        except Exception:  # noqa: BLE001
            pass


_RING = _RingHandler()
logging.getLogger("shipment_desk").addHandler(_RING)
logging.getLogger("shipment_desk").setLevel(logging.INFO)

WEB_DIST = _PKG_ROOT / "web" / "dist"

app = FastAPI(
    title="Shipment Desk",
    version=__version__,
    description=(
        "Shipment Desk — ingest exceptions, watch the agent work, "
        "approve reroutes, and check quality."
    ),
)

# Dev Vite server on another port.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
}

KNOWN_SHIPMENTS = [
    "SHIP-HE-001",
    "SHIP-CC-002",
    "SHIP-XL-003",
    "SHIP-AD-004",
    "SHIP-MS-001",
]


class SampleTriageRequest(BaseModel):
    thread_id: str
    sample: str = "reroute_demo"
    offline: bool | None = None


class IngestRequest(BaseModel):
    shipment_id: str
    carrier: str
    event_code: str
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    thread_id: str | None = None
    run_triage_now: bool = False
    offline: bool | None = True


class PreviewRequest(BaseModel):
    event: dict[str, Any]


def _mode_from_offline(offline: bool | None) -> str | None:
    """Per-call mode — never mutates process env."""
    if offline is True:
        return "offline"
    if offline is False:
        return "live"
    return None


def _backend_from_header(x_checkpointer: str | None) -> str | None:
    if x_checkpointer:
        return x_checkpointer.strip().lower()
    return None


def _normalize_event(event: dict[str, Any]) -> dict[str, Any]:
    out = dict(event)
    out.setdefault("event_code", (out.get("raw_payload") or {}).get("event_code") or "XL")
    out.setdefault("raw_payload", {})
    return out


def _storage_label(backend: str) -> str:
    if backend == "postgres":
        return "database"
    if backend == "sqlite":
        return "local file"
    return "memory — lost on restart"


@app.on_event("startup")
def _startup() -> None:
    setup_tracing(service_name="shipment-desk-capstone")
    if os.environ.get("WEEK4_SKIP_PREWARM", "").lower() in {"1", "true", "yes"}:
        return
    if os.environ.get("WEEK4_OFFLINE", "").lower() in {"1", "true", "yes"}:
        return
    try:
        prewarm()
    except Exception:  # noqa: BLE001
        pass


@app.get("/debug/logs")
def debug_logs(lines: int = Query(200, ge=1, le=400)):
    """Recent app log lines (newest last) as plain text."""
    from fastapi.responses import PlainTextResponse

    return PlainTextResponse("\n".join(list(_RING.lines)[-lines:]) or "(no log lines yet)\n")


def _refuse_if_killed() -> None:
    st = governance.kill_state()
    if st["engaged"]:
        raise HTTPException(
            status_code=423,
            detail=f"Stopped by the kill switch ({st['actor'] or 'operator'}): {st['reason'] or 'no reason given'}",
        )


@app.get("/governance")
def api_governance() -> dict[str, Any]:
    return governance.snapshot()


@app.post("/governance/killswitch")
def api_killswitch(body: KillSwitchRequest) -> dict[str, Any]:
    return governance.set_kill(body.engaged, actor=body.actor.strip(), reason=body.reason.strip())


@app.post("/governance/probe")
def api_probe(body: ProbeRequest) -> dict[str, Any]:
    """Demo helper: ask whether a desk may call a tool (denials are audited)."""
    try:
        governance.authorize(body.desk, body.tool)
        return {"allowed": True, "desk": body.desk, "tool": body.tool}
    except governance.ToolDenied as exc:
        return {"allowed": False, "desk": body.desk, "tool": body.tool, "reason": str(exc)}


@app.get("/health")
def health() -> dict[str, Any]:
    backend = default_backend()
    live_ready = openrouter_api_key() is not None and not governance.kill_state()["engaged"]
    return {
        "kill_switch": governance.kill_state()["engaged"],
        "ok": True,
        "version": __version__,
        "checkpointer": backend,
        "storage": _storage_label(backend),
        "live_ready": live_ready,
        "models": {"cheap": cheap_model(), "frontier": frontier_model()},
        "cache": {
            "prewarm_ok": get_cache_stats().prewarm_ok,
            "prewarm_error": get_cache_stats().prewarm_error,
            "note": get_cache_stats().provider_note,
        },
        "mcp_tools": [t["name"] for t in mcp_tools.tool_specs()],
    }


@app.get("/meta/shipments")
def meta_shipments() -> dict[str, Any]:
    return {"shipments": KNOWN_SHIPMENTS, "samples": list(SAMPLES.keys())}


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


@app.post("/ingest")
def api_ingest(body: IngestRequest, x_checkpointer: str | None = Header(default=None)):
    """HTTP mirror of MCP ingest_exception_event (+ optional immediate triage)."""
    mode = _mode_from_offline(body.offline)
    try:
        record = ingest_event(
            {
                "shipment_id": body.shipment_id,
                "carrier": body.carrier,
                "event_code": body.event_code,
                "raw_payload": body.raw_payload,
            },
            thread_id=body.thread_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    response: dict[str, Any] = {"ingest": record}
    if body.run_triage_now:
        thread_id = body.thread_id or record["thread_id"]
        try:
            result = run_triage(
                thread_id,
                record["event"],  # type: ignore[arg-type]
                backend=_backend_from_header(x_checkpointer),
                triage_mode=mode,
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, f"{type(exc).__name__}: {exc}") from exc
        result["thread_id"] = thread_id
        response["triage"] = result
    return response


@app.get("/ingest")
def api_list_ingests(limit: int = Query(20, ge=1, le=200)) -> dict[str, Any]:
    return {"events": list_ingests(limit=limit)}


@app.get("/ingest/{ingest_id}")
def api_get_ingest(ingest_id: str) -> dict[str, Any]:
    record = get_ingest(ingest_id)
    if record is None:
        raise HTTPException(404, "ingest_not_found")
    return record


@app.get("/cases")
def api_cases(
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    x_checkpointer: str | None = Header(default=None),
):
    """Ingest records merged with checkpointer threads (survives restart).

    /cases is also a UI route: a browser navigation (Accept: text/html) gets the
    app shell so refresh/deep-link works; fetch() calls still get JSON.
    """
    if "text/html" in request.headers.get("accept", "") and (WEB_DIST / "index.html").is_file():
        return FileResponse(WEB_DIST / "index.html")
    backend = _backend_from_header(x_checkpointer)
    ingest_rows = list_ingests(limit=limit)
    by_thread: dict[str, dict[str, Any]] = {}
    for row in ingest_rows:
        tid = row.get("thread_id")
        if tid:
            by_thread[tid] = {
                "thread_id": tid,
                "ingest_id": row.get("ingest_id"),
                "ingested_at": row.get("ingested_at"),
                "event": row.get("event"),
                "source": "ingest",
            }

    try:
        thread_ids = list_thread_ids(backend=backend, limit=limit)
    except Exception:  # noqa: BLE001
        thread_ids = []

    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for tid in list(by_thread.keys()) + thread_ids:
        if tid in seen:
            continue
        seen.add(tid)
        base = by_thread.get(tid) or {
            "thread_id": tid,
            "ingest_id": None,
            "ingested_at": None,
            "event": None,
            "source": "checkpointer",
        }
        if base.get("event") is None:
            linked = get_ingest_by_thread(tid)
            if linked:
                base["ingest_id"] = linked.get("ingest_id")
                base["ingested_at"] = linked.get("ingested_at")
                base["event"] = linked.get("event")
                base["source"] = "ingest+checkpointer"
        try:
            snap = get_triage_state(tid, backend=backend)
            base["status"] = snap.get("status")
            base["interrupted"] = snap.get("interrupted")
            base["stalled"] = snap.get("stalled")
            base["triage_result"] = snap.get("triage_result")
            base["beats"] = snap.get("beats") or []
            base["trace_id"] = snap.get("trace_id")
            if base.get("event") is None:
                base["event"] = snap.get("event")
        except Exception:  # noqa: BLE001
            base.setdefault("status", "unknown")
            base.setdefault("interrupted", False)
            base.setdefault("triage_result", None)
            base.setdefault("beats", [])
        cases.append(base)
        if len(cases) >= limit:
            break

    def _bucket(c: dict[str, Any]) -> str:
        if c.get("stalled"):
            return "stalled"
        if (
            c.get("interrupted")
            and not c.get("triage_result")
            and not any(b.get("kind") == "awaiting_approval" for b in c.get("beats") or [])
        ):
            return "working"
        if c.get("interrupted"):
            return "waiting"
        if c.get("status") == "completed":
            return "done"
        if c.get("status") == "interrupted":
            return "waiting"
        if c.get("triage_result") is None and not c.get("beats"):
            return "working"
        return "working" if c.get("status") not in {"completed"} else "done"

    for c in cases:
        c["bucket"] = _bucket(c)

    return {"cases": cases, "count": len(cases)}


@app.get("/quality")
def api_quality(force: bool = Query(False)) -> dict[str, Any]:
    return enrich_quality(run_quality(force=force))


@app.get("/evals")
def api_evals(force: bool = Query(False)) -> dict[str, Any]:
    """Full evaluation board: goldens, red-team, trajectory, promptfoo catalog."""
    return run_board(force=force)


@app.get("/evals/redteam")
def api_evals_redteam(force: bool = Query(False)) -> dict[str, Any]:
    return run_redteam(force=force)


@app.get("/evals/trajectory")
def api_evals_trajectory(force: bool = Query(False)) -> dict[str, Any]:
    return run_trajectory(force=force)


@app.get("/evals/catalog")
def api_evals_catalog() -> dict[str, Any]:
    return suite_catalog()


@app.get("/routing/compare")
def api_routing_compare(
    treat_as_reroute: bool = Query(False),
    holiday_hold: bool = Query(False),
) -> dict[str, Any]:
    return compare_routing(
        treat_as_reroute=treat_as_reroute,
        holiday_hold=holiday_hold,
    )


@app.post("/routing/preview")
def api_routing_preview(body: PreviewRequest) -> dict[str, Any]:
    event = _normalize_event(body.event)
    return preview_route(event)


@app.post("/triage")
def api_triage(
    body: TriageRequest,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    _refuse_if_killed()
    mode = _mode_from_offline(body.offline)
    event = _normalize_event(body.event.model_dump())
    try:
        # Link ingest if the client already ingested under this thread.
        try:
            ingest_event(event, thread_id=body.thread_id)
        except ValueError:
            pass
        result = run_triage(
            body.thread_id,
            event,  # type: ignore[arg-type]
            backend=_backend_from_header(x_checkpointer),
            triage_mode=mode,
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
    mode = _mode_from_offline(body.offline)
    event = SAMPLES[body.sample]
    try:
        result = run_triage(
            body.thread_id,
            event,  # type: ignore[arg-type]
            backend=_backend_from_header(x_checkpointer),
            triage_mode=mode,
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
    _refuse_if_killed()
    if not body.approver.strip():
        raise HTTPException(422, "approver name is required")
    governance.audit("decision", thread=thread_id, decision=body.decision, approver=body.approver.strip())
    try:
        result = resume_triage(
            thread_id,
            body.decision,
            approver=body.approver.strip(),
            backend=_backend_from_header(x_checkpointer),
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    result["thread_id"] = thread_id
    # Surface the decision beat for the stage.
    beats = result.get("beats") or []
    decision_beats = [b for b in beats if b.get("kind") == "decision_recorded"]
    if decision_beats:
        result["decision_beat"] = decision_beats[-1]
    return result


@app.delete("/triage/{thread_id}")
def api_dismiss(
    thread_id: str,
    x_checkpointer: str | None = Header(default=None),
) -> dict[str, Any]:
    """Remove a stopped (cut-off) case. Finished, waiting and running cases are kept."""
    try:
        ok = dismiss_stopped_case(thread_id, backend=_backend_from_header(x_checkpointer))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc
    if not ok:
        raise HTTPException(status_code=409, detail="Only stopped cases can be dismissed.")
    return {"dismissed": thread_id}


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
    simulate_tool_ms: float = Query(50.0),
) -> dict[str, Any]:
    # Per-call delay — do not mutate process env.
    report = fetch_context_parallel(
        shipment_id,
        country_code or None,
        date or None,
        simulate_tool_ms=simulate_tool_ms,
    )
    return {
        "wall_clock_ms": report.wall_clock_ms,
        "sequential_estimate_ms": report.sequential_estimate_ms,
        "speedup": report.speedup,
        "simulate_tool_ms": simulate_tool_ms,
        "tools": [
            {"name": r.name, "latency_ms": r.latency_ms, "ok": "error" not in r.result}
            for r in report.results
        ],
        "note": (
            "About 2× when both lookups run together. "
            "With one lookup, speedup is 1×."
            if len(report.results) >= 2
            else "Only one lookup ran — speedup is 1×."
        ),
    }


@app.post("/triage/stream")
async def api_triage_stream(
    body: TriageRequest,
    x_checkpointer: str | None = Header(default=None),
) -> StreamingResponse:
    _refuse_if_killed()
    mode = _mode_from_offline(body.offline)
    event = _normalize_event(body.event.model_dump())
    try:
        ingest_event(event, thread_id=body.thread_id)
    except ValueError:
        pass

    q = stream_triage_beats(
        body.thread_id,
        event,  # type: ignore[arg-type]
        backend=_backend_from_header(x_checkpointer),
        triage_mode=mode,
    )

    async def gen() -> AsyncIterator[str]:
        seen: set[str] = set()
        while True:
            try:
                kind, payload = await asyncio.to_thread(q.get, True, 0.25)
            except Exception:
                await asyncio.sleep(0.05)
                continue
            if kind == "beat":
                bid = str(payload.get("id") or "")
                if bid and bid in seen:
                    continue
                if bid:
                    seen.add(bid)
                yield _sse("beat", payload)
            elif kind == "final":
                yield _sse("final", {**payload, "thread_id": body.thread_id})
            elif kind == "error":
                yield _sse("error", payload)
            elif kind == "done":
                break

    return StreamingResponse(gen(), media_type="text/event-stream")


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


# --- Static UI (built Vite app) ---
_API_PREFIXES = (
    "governance",
    "debug",
    "health",
    "triage",
    "ingest",
    "cases",
    "quality",
    "evals",
    "routing",
    "bench",
    "meta",
    "prewarm",
    "docs",
    "openapi.json",
    "redoc",
)

if WEB_DIST.is_dir():
    assets = WEB_DIST / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def ui_index() -> FileResponse:
        return FileResponse(WEB_DIST / "index.html")

    @app.get("/{full_path:path}")
    def ui_spa(full_path: str) -> FileResponse:
        first = full_path.split("/", 1)[0]
        if first in _API_PREFIXES:
            raise HTTPException(404, "not_found")
        candidate = WEB_DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
