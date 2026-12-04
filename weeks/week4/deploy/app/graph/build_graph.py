"""LangGraph triage with durable HITL on recommend_reroute."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .specialist import specialist_node
from .state import TriageState


def human_approval_node(state: TriageState) -> dict[str, Any]:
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
            "prompt": "Approve recommend_reroute? Resume with 'approved' or 'rejected'.",
        }
    )

    if isinstance(decision, dict):
        human: Any = decision.get("decision", decision)
    else:
        human = decision

    if human not in ("approved", "rejected"):
        human = str(human)

    return {
        "needs_human_approval": True,
        "human_decision": human,  # type: ignore[typeddict-item]
        "carrier_findings": [
            {
                "step": "human_approval",
                "skipped": False,
                "decision": human,
            }
        ],
    }


def build_graph(checkpointer):
    graph = StateGraph(TriageState)
    graph.add_node("specialist", specialist_node)
    graph.add_node("human_approval", human_approval_node)
    graph.add_edge(START, "specialist")
    graph.add_edge("specialist", "human_approval")
    graph.add_edge("human_approval", END)
    return graph.compile(checkpointer=checkpointer)
