"""CrewAI Flow: deterministic carrier routing + optional HITL pause on disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from crewai.flow.flow import Flow, listen, router, start
from pydantic import BaseModel, Field, ValidationError

from common.llm import make_llm, openrouter_api_key
from common.offline_triage import triage_offline
from common.samples import ExceptionEvent
from common.tools import shipment_tools
from common.triage_parse import parse_triage_result
from common.week1_bridge import TriageResult

_PERSIST_DIR = Path(__file__).resolve().parents[1] / ".flow_state"


class TriageFlowState(BaseModel):
    event: dict[str, Any] = Field(default_factory=dict)
    route: str = ""
    triage_result: dict[str, Any] | None = None
    needs_human_approval: bool = False
    human_decision: str | None = None
    status: str = "new"
    offline: bool = True
    thread_id: str = "default"


def _persist_path(thread_id: str) -> Path:
    _PERSIST_DIR.mkdir(parents=True, exist_ok=True)
    return _PERSIST_DIR / f"{thread_id}.json"


def save_flow_state(state: TriageFlowState) -> None:
    _persist_path(state.thread_id).write_text(
        state.model_dump_json(indent=2), encoding="utf-8"
    )


def load_flow_state(thread_id: str) -> TriageFlowState:
    path = _persist_path(thread_id)
    if not path.exists():
        raise FileNotFoundError(f"No saved flow state for thread {thread_id!r}")
    return TriageFlowState.model_validate_json(path.read_text(encoding="utf-8"))


def _run_specialist(event: ExceptionEvent, *, offline: bool) -> TriageResult:
    # force_reroute is a deterministic HITL demo flag (live or offline).
    if (
        offline
        or openrouter_api_key() is None
        or event.get("raw_payload", {}).get("force_reroute")
    ):
        return triage_offline(event)

    from crewai import Agent, Crew, Process, Task

    llm = make_llm()
    carrier = event["carrier"]
    roles = {
        "dhl": (
            "DHL Shipment Specialist",
            "Triage DHL exceptions; watch holiday customs false positives.",
        ),
        "maersk": (
            "Maersk Shipment Specialist",
            "Triage Maersk exceptions; treat cold-chain breaches seriously.",
        ),
        "regional_ground": (
            "Regional Ground Specialist",
            "Triage regional ground missed scans past SLA.",
        ),
    }
    role, goal = roles[carrier]
    agent = Agent(
        role=role,
        goal=goal,
        backstory=f"You only handle {carrier} events. Recommend only.",
        tools=shipment_tools(),
        llm=llm,
        allow_delegation=False,
        verbose=False,
    )
    task = Task(
        description=(
            f"Triage event:\n{json.dumps(event)}\n"
            "Use tools. Return JSON TriageResult only. "
            "exception_type must be customs_hold|missed_scan|cold_chain|"
            "carrier_delay|other; confidence must be a 0.0-1.0 number. "
            f"shipment_id must be {event['shipment_id']!r}."
        ),
        expected_output="JSON TriageResult with enum exception_type and numeric confidence",
        agent=agent,
    )
    crew = Crew(
        agents=[agent], tasks=[task], process=Process.sequential, verbose=False
    )
    raw = crew.kickoff()
    text = getattr(raw, "raw", str(raw))
    try:
        result = parse_triage_result(text)
        if not result.shipment_id.strip():
            result = result.model_copy(update={"shipment_id": event["shipment_id"]})
        if not result.reasoning.strip():
            raise ValueError("Incomplete TriageResult: empty reasoning")
        return result
    except (ValueError, json.JSONDecodeError, ValidationError):
        return triage_offline(event)


class TriageFlow(Flow[TriageFlowState]):
    """Deterministic Flow: start → route by carrier → specialist (+ HITL gate)."""

    @start()
    def receive_event(self):
        self.state.status = "received"

    @router(receive_event)
    def route_by_carrier(self) -> Literal["dhl", "maersk", "regional"]:
        carrier = self.state.event.get("carrier")
        mapping = {
            "dhl": "dhl",
            "maersk": "maersk",
            "regional_ground": "regional",
        }
        if carrier not in mapping:
            raise ValueError(f"Unknown carrier: {carrier!r}")
        self.state.route = mapping[carrier]
        return mapping[carrier]  # type: ignore[return-value]

    @listen("dhl")
    def run_dhl(self):
        self._specialize_and_gate()

    @listen("maersk")
    def run_maersk(self):
        self._specialize_and_gate()

    @listen("regional")
    def run_regional(self):
        self._specialize_and_gate()

    def _specialize_and_gate(self) -> None:
        event: ExceptionEvent = self.state.event  # type: ignore[assignment]
        result = _run_specialist(event, offline=self.state.offline)
        self.state.triage_result = result.model_dump()

        if result.recommended_action != "recommend_reroute":
            self.state.needs_human_approval = False
            self.state.status = "completed"
            save_flow_state(self.state)
            return

        self.state.needs_human_approval = True
        self.state.status = "interrupted"
        save_flow_state(self.state)


def run_flow(
    event: ExceptionEvent,
    *,
    thread_id: str,
    offline: bool = True,
) -> dict[str, Any]:
    flow = TriageFlow()
    flow.state.event = dict(event)
    flow.state.thread_id = thread_id
    flow.state.offline = offline
    flow.kickoff()

    out: dict[str, Any] = {
        "mode": "offline" if offline or openrouter_api_key() is None else "live",
        "version": "flow",
        "thread_id": thread_id,
        "route": flow.state.route,
        "status": flow.state.status,
        "triage_result": flow.state.triage_result,
        "needs_human_approval": flow.state.needs_human_approval,
        "human_decision": flow.state.human_decision,
    }
    if flow.state.status == "interrupted":
        out["resume_hint"] = (
            f"py -3 main.py flow-resume --thread {thread_id} "
            "--decision approved|rejected"
        )
    return out


def resume_flow(
    thread_id: str, decision: Literal["approved", "rejected"]
) -> dict[str, Any]:
    state = load_flow_state(thread_id)
    if state.status != "interrupted":
        raise RuntimeError(
            f"Thread {thread_id!r} is status={state.status!r}, expected 'interrupted'"
        )
    state.human_decision = decision
    state.status = "completed"
    save_flow_state(state)
    return {
        "mode": "resume",
        "version": "flow",
        "thread_id": thread_id,
        "status": state.status,
        "triage_result": state.triage_result,
        "needs_human_approval": True,
        "human_decision": decision,
    }
