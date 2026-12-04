"""Graph invoke / resume helpers shared by FastAPI and CLI scripts."""

from __future__ import annotations

import logging
import queue
import time
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any, Iterator

from langgraph.types import Command

from .checkpointer import open_checkpointer
from .graph.build_graph import build_graph
from .graph.state import ExceptionEvent, TriageState

_STREAM_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="triage-stream")
_ACTIVE: dict[str, Future] = {}
_ACTIVE_LOCK = threading.Lock()


def initial_state(event: ExceptionEvent) -> TriageState:
    return {
        "event": event,
        "carrier_findings": [],
        "triage_result": None,
        "needs_human_approval": False,
        "human_decision": None,
        "routing": None,
        "tool_timing": None,
        "cost_estimate": None,
        "beats": [],
        "trace_id": None,
    }


def config_for(thread_id: str, *, triage_mode: str | None = None) -> dict[str, Any]:
    configurable: dict[str, Any] = {"thread_id": thread_id}
    if triage_mode in {"offline", "live"}:
        configurable["triage_mode"] = triage_mode
    return {"configurable": configurable}


def interrupt_values(snapshot) -> list[Any]:
    values: list[Any] = []
    for task in getattr(snapshot, "tasks", None) or ():
        for intr in getattr(task, "interrupts", None) or ():
            values.append(getattr(intr, "value", intr))
    return values


def _review_and_savings(routing: Any) -> tuple[str | None, float | None]:
    """Quick check vs careful review, and savings vs always-frontier (from routing rates)."""
    from .routing import RELATIVE_COST_PER_1K

    tier = (routing or {}).get("tier") if isinstance(routing, dict) else None
    if tier not in RELATIVE_COST_PER_1K:
        return None, None
    frontier = RELATIVE_COST_PER_1K["frontier"]
    savings = round(100 * (1 - RELATIVE_COST_PER_1K[tier] / frontier), 1)
    return ("quick_check" if tier == "cheap" else "careful_review"), savings


log = logging.getLogger("shipment_desk")

STALL_AFTER_SECONDS = 120


def _is_stalled(snapshot, payloads: list[Any]) -> bool:
    """A run cut off mid-way (e.g. container restart): work is pending, nobody is
    asked for a decision, and the last step is old. Reads as 'waiting' otherwise."""
    if payloads or not snapshot.next:
        return False
    beats = (snapshot.values or {}).get("beats") or []
    if any(b.get("kind") in {"awaiting_approval", "refused", "case_done"} for b in beats):
        return False
    last = beats[-1].get("at") if beats else None
    if not last:
        return True
    try:
        from datetime import datetime, timezone

        then = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - then).total_seconds() > STALL_AFTER_SECONDS
    except ValueError:
        return False


def snapshot_payload(snapshot) -> dict[str, Any]:
    payloads = interrupt_values(snapshot)
    interrupted = bool(payloads) or bool(snapshot.next)
    stalled = _is_stalled(snapshot, payloads)
    values = snapshot.values or {}
    review, savings_pct = _review_and_savings(values.get("routing"))
    return {
        "review": review,
        "savings_pct": savings_pct,
        "status": "interrupted" if interrupted else "completed",
        "interrupted": interrupted,
        "stalled": stalled,
        "next": list(snapshot.next or ()),
        "interrupts": payloads,
        "triage_result": values.get("triage_result"),
        "needs_human_approval": values.get("needs_human_approval"),
        "human_decision": values.get("human_decision"),
        "routing": values.get("routing"),
        "tool_timing": values.get("tool_timing"),
        "cost_estimate": values.get("cost_estimate"),
        "carrier_findings": values.get("carrier_findings"),
        "beats": values.get("beats") or [],
        "trace_id": values.get("trace_id"),
        "event": values.get("event"),
    }


@contextmanager
def graph_session(*, backend: str | None = None) -> Iterator:
    with open_checkpointer(backend=backend) as checkpointer:
        yield build_graph(checkpointer)


def run_triage(
    thread_id: str,
    event: ExceptionEvent,
    *,
    backend: str | None = None,
    triage_mode: str | None = None,
) -> dict[str, Any]:
    with graph_session(backend=backend) as graph:
        graph.invoke(
            initial_state(event),
            config_for(thread_id, triage_mode=triage_mode),
        )
        return snapshot_payload(graph.get_state(config_for(thread_id)))


def resume_triage(
    thread_id: str,
    decision: str,
    *,
    approver: str | None = None,
    backend: str | None = None,
    triage_mode: str | None = None,
) -> dict[str, Any]:
    from datetime import datetime, timezone

    payload = {
        "decision": decision,
        "approver": approver,
        "decided_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    log.info("decision %s by %s on %s", decision, approver, thread_id)
    with graph_session(backend=backend) as graph:
        graph.invoke(
            Command(resume=payload),
            config_for(thread_id, triage_mode=triage_mode),
        )
        return snapshot_payload(graph.get_state(config_for(thread_id)))


def get_triage_state(thread_id: str, *, backend: str | None = None) -> dict[str, Any]:
    with graph_session(backend=backend) as graph:
        return snapshot_payload(graph.get_state(config_for(thread_id)))


def dismiss_stopped_case(thread_id: str, *, backend: str | None = None) -> bool:
    """Delete a cut-off (stalled) case's checkpoints. Refuses anything else."""
    with graph_session(backend=backend) as graph:
        if not snapshot_payload(graph.get_state(config_for(thread_id))).get("stalled"):
            return False
    with open_checkpointer(backend=backend) as checkpointer:
        checkpointer.delete_thread(thread_id)
    log.info("dismissed stopped case %s", thread_id)
    return True


def list_thread_ids(*, backend: str | None = None, limit: int = 100) -> list[str]:
    """Unique thread ids known to the checkpointer (survives restart)."""
    seen: list[str] = []
    with open_checkpointer(backend=backend) as checkpointer:
        for tup in checkpointer.list(None, limit=limit * 4):
            cfg = getattr(tup, "config", None) or {}
            tid = (cfg.get("configurable") or {}).get("thread_id")
            if tid and tid not in seen:
                seen.append(tid)
            if len(seen) >= limit:
                break
    return seen


def stream_triage_beats(
    thread_id: str,
    event: ExceptionEvent,
    *,
    backend: str | None = None,
    triage_mode: str | None = None,
) -> queue.Queue:
    """Run the graph in a worker thread; return a queue of SSE-ready events.

    Queue items are ``("beat"|"final"|"error"|"done", payload)``.
    The run is not tied to the HTTP connection — a refresh still finishes.
    """
    out: queue.Queue = queue.Queue()

    def _worker() -> None:
        t0 = time.monotonic()
        log.info(
            "case %s start carrier=%s mode=%s shipment=%s",
            thread_id, event.get("carrier"), triage_mode or "auto", event.get("shipment_id"),
        )
        try:
            with graph_session(backend=backend) as graph:
                cfg = config_for(thread_id, triage_mode=triage_mode)
                seen_ids: set[str] = set()
                for mode, chunk in graph.stream(
                    initial_state(event),
                    cfg,
                    stream_mode=["updates", "custom"],
                ):
                    if mode == "custom" and isinstance(chunk, dict) and chunk.get("kind"):
                        bid = str(chunk.get("id") or "")
                        if bid and bid in seen_ids:
                            continue
                        if bid:
                            seen_ids.add(bid)
                        out.put(("beat", chunk))
                        log.info("case %s +%.1fs beat=%s", thread_id, time.monotonic() - t0, chunk.get("kind"))
                    elif mode == "updates" and isinstance(chunk, dict):
                        # Fallback for beats that were not custom-streamed (e.g. route node).
                        for _node, update in chunk.items():
                            if not isinstance(update, dict):
                                continue
                            for beat in update.get("beats") or []:
                                if not (isinstance(beat, dict) and beat.get("kind")):
                                    continue
                                bid = str(beat.get("id") or "")
                                if bid and bid in seen_ids:
                                    continue
                                if bid:
                                    seen_ids.add(bid)
                                out.put(("beat", beat))
                                log.info("case %s +%.1fs beat=%s", thread_id, time.monotonic() - t0, beat.get("kind"))
                snap = snapshot_payload(graph.get_state(cfg))
                out.put(("final", snap))
                log.info(
                    "case %s finished in %.1fs status=%s stalled=%s",
                    thread_id, time.monotonic() - t0, snap.get("status"), snap.get("stalled"),
                )
        except Exception as exc:  # noqa: BLE001
            log.exception("case %s failed after %.1fs", thread_id, time.monotonic() - t0)
            out.put(("error", {"detail": f"{type(exc).__name__}: {exc}"}))
        finally:
            out.put(("done", {}))
            with _ACTIVE_LOCK:
                _ACTIVE.pop(thread_id, None)

    fut = _STREAM_POOL.submit(_worker)
    with _ACTIVE_LOCK:
        _ACTIVE[thread_id] = fut
    return out
