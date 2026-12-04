"""Governance demo tests: kill switch, per-desk tool allowlists, recorded approver.

Run just these for the team demo:   pytest tests/governance -v
Each test name reads as one sentence of the demo script.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

REROUTE = {
    "shipment_id": "SHIP-XL-003",
    "carrier": "regional_ground",
    "event_code": "XL",
    "raw_payload": {
        "location_country": "US",
        "occurred_at": "2026-04-09T18:00:00Z",
        "force_reroute": True,
    },
}
HOLIDAY = {
    "shipment_id": "SHIP-HE-001",
    "carrier": "dhl",
    "event_code": "HE",
    "raw_payload": {"location_country": "CN", "occurred_at": "2026-02-17T09:30:00Z"},
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WEEK4_OFFLINE", "1")
    monkeypatch.setenv("WEEK3_TRIAGE_MODE", "offline")
    monkeypatch.setenv("OTEL_CONSOLE", "0")
    monkeypatch.setenv("CHECKPOINTER_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "checkpoints.db"))
    monkeypatch.setenv("WEEK4_SKIP_PREWARM", "1")
    monkeypatch.setenv("KILL_SWITCH_FILE", str(tmp_path / "killswitch.json"))
    monkeypatch.delenv("KILL_SWITCH", raising=False)
    from app import governance
    from app.main import app

    governance.clear_audit()
    with TestClient(app) as c:
        yield c


def _stream(client, thread_id, event, expect=200):
    beats, final = [], {}
    with client.stream(
        "POST",
        "/triage/stream",
        json={"thread_id": thread_id, "event": event, "offline": True},
    ) as res:
        assert res.status_code == expect
        if expect != 200:
            return res, [], {}
        kind = None
        for line in res.iter_lines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                if kind == "beat":
                    beats.append(data)
                elif kind == "final":
                    final = data
    return res, beats, final


def _kinds(beats):
    return [b["kind"] for b in beats]


# ---- 1. Kill switch -------------------------------------------------------


def test_kill_switch_blocks_new_cases(client):
    r = client.post("/governance/killswitch", json={"engaged": True, "actor": "Sam", "reason": "demo"})
    assert r.json()["engaged"] is True
    _stream(client, "k-new", HOLIDAY, expect=423)
    assert client.post("/triage", json={"thread_id": "k-new2", "event": HOLIDAY, "offline": True}).status_code == 423
    assert client.get("/health").json()["live_ready"] is False


def test_kill_switch_blocks_approvals_too(client):
    _stream(client, "k-wait", REROUTE)
    client.post("/governance/killswitch", json={"engaged": True, "actor": "Sam", "reason": "demo"})
    res = client.post("/triage/k-wait/resume", json={"decision": "approved", "approver": "Dana"})
    assert res.status_code == 423


def test_kill_switch_halts_a_case_that_is_already_running(client, monkeypatch):
    """Engaged mid-run: the desk stops before its next step and says so."""
    from app import governance

    real = governance.kill_state
    calls = {"n": 0}

    def flip():
        calls["n"] += 1
        st = real()
        if calls["n"] >= 2:  # first check (case start) passes, the next one trips
            return {**st, "engaged": True, "reason": "stop everything", "actor": "Sam"}
        return st

    monkeypatch.setattr(governance, "kill_state", flip)
    _, beats, _ = _stream(client, "k-run", HOLIDAY)
    kinds = _kinds(beats)
    assert "halted" in kinds
    assert "recommendation" not in kinds
    done = [b for b in beats if b["kind"] == "case_done"][-1]
    assert done["payload"]["status"] == "halted"
    assert any(e["kind"] == "case_halted" for e in governance.audit_entries())


def test_releasing_the_kill_switch_restores_service(client):
    client.post("/governance/killswitch", json={"engaged": True, "actor": "Sam", "reason": "demo"})
    client.post("/governance/killswitch", json={"engaged": False, "actor": "Sam"})
    _, beats, _ = _stream(client, "k-back", HOLIDAY)
    assert "case_done" in _kinds(beats)


def test_kill_switch_survives_a_restart(client, tmp_path):
    from app import governance

    client.post("/governance/killswitch", json={"engaged": True, "actor": "Sam", "reason": "demo"})
    # "Restart": nothing in memory, the state is read back from disk.
    assert governance.kill_state()["engaged"] is True
    assert json.loads((tmp_path / "killswitch.json").read_text())["actor"] == "Sam"


# ---- 2. Per-desk tool allowlists -----------------------------------------


def test_every_desk_is_limited_to_read_only_lookups():
    from app import governance

    for desk in ("dhl", "maersk", "regional_ground"):
        assert governance.is_allowed(desk, "get_shipment_history")
        assert governance.is_allowed(desk, "check_customs_calendar")
        for risky in ("apply_reroute", "notify_customer", "ingest_exception_event"):
            assert not governance.is_allowed(desk, risky)


def test_a_desk_calling_an_unlisted_tool_is_refused_and_logged(client):
    r = client.post("/governance/probe", json={"desk": "dhl", "tool": "apply_reroute"}).json()
    assert r["allowed"] is False
    audit = client.get("/governance").json()["audit"]
    assert audit[0]["kind"] == "tool_denied" and audit[0]["tool"] == "apply_reroute"


def test_tool_boundary_enforces_the_allowlist_for_the_live_model_path():
    """Even if a model asks for a write tool, call_tool refuses it for that desk."""
    from app import governance
    from app.tools_bridge import call_tool

    token = governance.current_desk.set("maersk")
    try:
        out = call_tool("apply_reroute", {"shipment_id": "X"})
    finally:
        governance.current_desk.reset(token)
    assert out["error"] == "tool_denied"


def test_narrowing_a_desk_removes_the_lookup_and_shows_it_on_the_case(client, monkeypatch):
    from app import governance

    monkeypatch.setitem(governance.DESK_TOOLS, "dhl", frozenset({"get_shipment_history"}))
    _, beats, _ = _stream(client, "a-narrow", HOLIDAY)
    denied = [b for b in beats if b["kind"] == "tool_denied"]
    assert [b["payload"]["tool"] for b in denied] == ["check_customs_calendar"]
    finished = [b["payload"]["tool"] for b in beats if b["kind"] == "lookup_finished"]
    assert "check_customs_calendar" not in finished


# ---- 3. Approver on every decision ---------------------------------------


def test_approval_records_who_decided_and_when(client):
    _stream(client, "d-ok", REROUTE)
    done = client.post("/triage/d-ok/resume", json={"decision": "approved", "approver": "Dana Okafor"}).json()
    rec = [b for b in done["beats"] if b["kind"] == "decision_recorded"][-1]["payload"]
    assert rec["approver"] == "Dana Okafor"
    assert rec["decided_at"].endswith("Z")


def test_rejection_records_the_approver_too(client):
    _stream(client, "d-no", REROUTE)
    done = client.post("/triage/d-no/resume", json={"decision": "rejected", "approver": "Lee Park"}).json()
    rec = [b for b in done["beats"] if b["kind"] == "decision_recorded"][-1]["payload"]
    assert rec["decision"] == "rejected" and rec["approver"] == "Lee Park"


def test_a_decision_without_a_name_is_refused(client):
    _stream(client, "d-anon", REROUTE)
    assert client.post("/triage/d-anon/resume", json={"decision": "approved"}).status_code == 422
    assert client.post("/triage/d-anon/resume", json={"decision": "approved", "approver": ""}).status_code == 422
    # still waiting: nothing was decided
    assert client.get("/triage/d-anon").json()["status"] == "interrupted"


def test_decisions_appear_in_the_audit_trail(client):
    _stream(client, "d-aud", REROUTE)
    client.post("/triage/d-aud/resume", json={"decision": "approved", "approver": "Dana Okafor"})
    audit = client.get("/governance").json()["audit"]
    assert any(e["kind"] == "decision" and e["approver"] == "Dana Okafor" for e in audit)
