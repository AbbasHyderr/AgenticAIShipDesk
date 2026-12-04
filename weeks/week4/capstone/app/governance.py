"""Governance: kill switch, per-desk tool allowlists, audit trail.

Three small controls, all enforced server-side (never in the UI alone):

* **Kill switch** - one flag that stops new work and halts running cases at
  their next step. Persisted to disk so a restart does not silently re-arm it.
* **Tool allowlists** - each desk may call only the tools listed for it.
  Anything else is refused at the tool boundary and written to the audit log.
* **Audit trail** - bounded in-memory record of every denial, kill-switch
  change and human decision (also sent to the "shipment_desk" logger).
"""

from __future__ import annotations

import contextvars
import json
import os
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import logging

log = logging.getLogger("shipment_desk")

# Every desk gets read-only lookups only. Write / admin tools are in nobody's list.
_READ_ONLY = frozenset({"get_shipment_history", "check_customs_calendar"})
DESK_TOOLS: dict[str, frozenset[str]] = {
    "dhl": _READ_ONLY,
    "maersk": _READ_ONLY,
    "regional_ground": _READ_ONLY,
}


class ToolDenied(PermissionError):
    def __init__(self, desk: str, tool: str):
        super().__init__(f"desk '{desk}' is not allowed to call '{tool}'")
        self.desk, self.tool = desk, tool


class KillSwitchEngaged(RuntimeError):
    pass


current_desk: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "current_desk", default=None
)

_AUDIT: deque[dict[str, Any]] = deque(maxlen=200)
_LOCK = threading.Lock()


def audit(kind: str, **fields: Any) -> dict[str, Any]:
    entry = {"at": time.time(), "kind": kind, **fields}
    with _LOCK:
        _AUDIT.appendleft(entry)
    log.warning("audit %s %s", kind, json.dumps(fields, default=str))
    return entry


def audit_entries(limit: int = 50) -> list[dict[str, Any]]:
    with _LOCK:
        return list(_AUDIT)[:limit]


def clear_audit() -> None:
    with _LOCK:
        _AUDIT.clear()


# ---- allowlists -----------------------------------------------------------

def allowed_tools(desk: str) -> frozenset[str]:
    return DESK_TOOLS.get(desk, frozenset())


def is_allowed(desk: str, tool: str) -> bool:
    return tool in allowed_tools(desk)


def authorize(desk: str | None, tool: str) -> None:
    """Raise ToolDenied (and audit it) when ``desk`` may not call ``tool``."""
    if desk is None:
        return  # no desk context (direct library use); nothing to enforce
    if not is_allowed(desk, tool):
        audit("tool_denied", desk=desk, tool=tool)
        raise ToolDenied(desk, tool)


def filter_tools(desk: str | None, tools: list[str]) -> tuple[list[str], list[str]]:
    """Split ``tools`` into (allowed, denied) for ``desk``; denials are audited."""
    ok: list[str] = []
    denied: list[str] = []
    for t in tools:
        try:
            authorize(desk, t)
            ok.append(t)
        except ToolDenied:
            denied.append(t)
    return ok, denied


# ---- kill switch ----------------------------------------------------------

def _state_path() -> Path:
    override = os.environ.get("KILL_SWITCH_FILE")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "data" / "killswitch.json"


def _read() -> dict[str, Any]:
    try:
        return json.loads(_state_path().read_text())
    except Exception:  # noqa: BLE001
        return {}


def kill_state() -> dict[str, Any]:
    env = os.environ.get("KILL_SWITCH", "").strip().lower() in {"1", "true", "on", "yes"}
    st = _read()
    engaged = env or bool(st.get("engaged"))
    return {
        "engaged": engaged,
        "reason": st.get("reason") or ("set by KILL_SWITCH env" if env else ""),
        "actor": st.get("actor") or "",
        "since": st.get("since"),
    }


def set_kill(engaged: bool, *, actor: str, reason: str = "") -> dict[str, Any]:
    st = {
        "engaged": engaged,
        "reason": reason if engaged else "",
        "actor": actor,
        "since": time.time(),
    }
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(st))
    audit("kill_switch", engaged=engaged, actor=actor, reason=reason)
    return kill_state()


def check_kill() -> None:
    st = kill_state()
    if st["engaged"]:
        raise KillSwitchEngaged(st["reason"] or "kill switch engaged")


def snapshot() -> dict[str, Any]:
    return {
        "kill_switch": kill_state(),
        "allowlists": {d: sorted(t) for d, t in DESK_TOOLS.items()},
        "audit": audit_entries(30),
    }
