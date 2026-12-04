"""Beat helpers for the live agent stage (stored in graph state)."""

from __future__ import annotations

import time
import uuid
from typing import Any


def make_beat(kind: str, **payload: Any) -> dict[str, Any]:
    return {
        "id": f"beat-{uuid.uuid4().hex[:10]}",
        "kind": kind,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "payload": payload,
    }


def desk_label(carrier: str) -> str:
    return {
        "dhl": "DHL",
        "maersk": "Maersk",
        "regional_ground": "Regional ground",
    }.get(carrier, carrier)
