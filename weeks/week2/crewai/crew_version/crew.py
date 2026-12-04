"""Hierarchical Crew — manager delegates to carrier specialists."""

from __future__ import annotations

from typing import Any

from crewai import Crew, Process

from common.offline_triage import triage_offline
from common.samples import ExceptionEvent
from common.triage_parse import parse_triage_result
from common.week1_bridge import TriageResult

from .agents import build_agents
from .tasks import build_triage_task


def run_crew_offline(event: ExceptionEvent) -> dict[str, Any]:
    """Deterministic stand-in: code routes by carrier (manager would do this via LLM)."""
    result = triage_offline(event)
    return {
        "mode": "offline",
        "routed_to": event["carrier"],
        "triage_result": result.model_dump(),
        "needs_human_approval": result.recommended_action == "recommend_reroute",
        "note": (
            "Offline mode skips hierarchical LLM delegation; "
            "routing uses event.carrier directly, same specialist rules as LangGraph."
        ),
    }


def run_crew_live(event: ExceptionEvent) -> dict[str, Any]:
    # Same HITL demo flag as Flow / offline — don't leave it to a free model.
    if event.get("raw_payload", {}).get("force_reroute"):
        out = run_crew_offline(event)
        out["mode"] = "live"
        out["note"] = (
            "force_reroute demo uses deterministic triage so HITL "
            "recommend_reroute is reliable on free models."
        )
        return out

    agents = build_agents()
    task = build_triage_task(event, agents["manager"])
    # Manager is only manager_agent — CrewAI rejects it if also listed in agents.
    crew = Crew(
        agents=[agents["dhl"], agents["maersk"], agents["regional"]],
        tasks=[task],
        process=Process.hierarchical,
        manager_agent=agents["manager"],
        verbose=False,
    )
    raw = crew.kickoff()
    result = parse_triage_result(getattr(raw, "raw", raw))
    return {
        "mode": "live",
        "routed_to": event["carrier"],
        "triage_result": result.model_dump(),
        "needs_human_approval": result.recommended_action == "recommend_reroute",
        "raw_preview": str(raw)[:500],
    }


def run_crew(event: ExceptionEvent, *, offline: bool = False) -> dict[str, Any]:
    if offline:
        return run_crew_offline(event)
    return run_crew_live(event)
