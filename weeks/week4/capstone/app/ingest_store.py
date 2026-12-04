"""In-memory (process) store for MCP-ingested exception events."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

_lock = threading.Lock()
_EVENTS: dict[str, dict[str, Any]] = {}


def ingest_event(
    event: dict[str, Any],
    *,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Validate minimally and store; returns ingest receipt."""
    required = ("shipment_id", "carrier", "event_code")
    missing = [k for k in required if not event.get(k)]
    if missing:
        raise ValueError(f"missing required fields: {missing}")
    if event["carrier"] not in {"dhl", "maersk", "regional_ground"}:
        raise ValueError(f"unknown carrier {event['carrier']!r}")

    ingest_id = f"ing-{uuid.uuid4().hex[:12]}"
    linked_thread = thread_id or f"ingest-{ingest_id}"
    record = {
        "ingest_id": ingest_id,
        "thread_id": linked_thread,
        "ingested_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "event": {
            "shipment_id": event["shipment_id"],
            "carrier": event["carrier"],
            "event_code": str(event["event_code"]).upper(),
            "raw_payload": dict(event.get("raw_payload") or {}),
        },
    }
    with _lock:
        _EVENTS[ingest_id] = record
        # Also index latest by shipment for convenience.
        _EVENTS[f"ship:{event['shipment_id']}"] = record
        _EVENTS[f"thread:{linked_thread}"] = record
    return record


def get_ingest_by_thread(thread_id: str) -> dict[str, Any] | None:
    with _lock:
        return _EVENTS.get(f"thread:{thread_id}")


def get_ingest(ingest_id: str) -> dict[str, Any] | None:
    with _lock:
        return _EVENTS.get(ingest_id)


def get_latest_for_shipment(shipment_id: str) -> dict[str, Any] | None:
    with _lock:
        return _EVENTS.get(f"ship:{shipment_id}")


def list_ingests(limit: int = 50) -> list[dict[str, Any]]:
    with _lock:
        items = [v for k, v in _EVENTS.items() if not str(k).startswith("ship:")]
    items.sort(key=lambda r: r.get("ingested_at", ""), reverse=True)
    return items[:limit]
