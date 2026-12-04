"""Assemble the multi-carrier triage StateGraph with durable HITL."""

from __future__ import annotations

import time
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .beats import make_beat
from .carrier_agents import dhl_agent, maersk_agent, regional_agent
from .state import TriageState
from .supervisor import route_node, route_to_carrier


def human_approval_node(state: TriageState) -> dict[str, Any]:
    """HITL gate: interrupt only when the specialist recommended a reroute."""
    result = state.get("triage_result")
    if not result or result.get("recommended_action") != "recommend_reroute":
        return {
            "needs_human_approval": False,
            "human_decision": None,
            "carrier_findings": [
                {
                    "step": "human_approval",
                    "skipped": True,
                    "reason": "recommended_action is not recommend_reroute",
                }
            ],
        }

    decision = interrupt(
        {
            "type": "approve_reroute",
            "triage_result": result,
            "prompt": "Your turn — approve or reject this reroute.",
        }
    )

    approver = None
    decided_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if isinstance(decision, dict):
        human: Any = decision.get("decision", decision)
        approver = decision.get("approver")
        decided_at = decision.get("decided_at") or decided_at
    else:
        human = decision

    if human not in ("approved", "rejected"):
        human = str(human)

    recorded = make_beat(
        "decision_recorded",
        decision=human,
        approver=approver,
        decided_at=decided_at,
        triage_result=result,
    )
    done = make_beat(
        "case_done",
        status="completed",
        decision=human,
        approver=approver,
        decided_at=decided_at,
        triage_result=result,
        final=True,
    )
    return {
        "needs_human_approval": True,
        "human_decision": human,  # type: ignore[typeddict-item]
        "beats": [recorded, done],
        "carrier_findings": [
            {
                "step": "human_approval",
                "skipped": False,
                "decision": human,
                "approver": approver,
                "decided_at": decided_at,
            }
        ],
    }


def build_graph(checkpointer):
    graph = StateGraph(TriageState)
    graph.add_node("route", route_node)
    graph.add_node("dhl", dhl_agent)
    graph.add_node("maersk", maersk_agent)
    graph.add_node("regional", regional_agent)
    graph.add_node("human_approval", human_approval_node)

    graph.add_edge(START, "route")
    graph.add_conditional_edges(
        "route",
        route_to_carrier,
        {
            "dhl": "dhl",
            "maersk": "maersk",
            "regional": "regional",
        },
    )
    graph.add_edge("dhl", "human_approval")
    graph.add_edge("maersk", "human_approval")
    graph.add_edge("regional", "human_approval")
    graph.add_edge("human_approval", END)

    return graph.compile(checkpointer=checkpointer)
