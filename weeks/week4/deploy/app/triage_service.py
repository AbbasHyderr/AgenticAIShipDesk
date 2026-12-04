"""Graph invoke / resume helpers shared by FastAPI and CLI scripts."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from langgraph.types import Command

from .checkpointer import open_checkpointer
from .graph.build_graph import build_graph
from .graph.state import ExceptionEvent, TriageState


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
    }


def config_for(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def interrupt_values(snapshot) -> list[Any]:
    values: list[Any] = []
    for task in getattr(snapshot, "tasks", None) or ():
        for intr in getattr(task, "interrupts", None) or ():
            values.append(getattr(intr, "value", intr))
    return values


def snapshot_payload(snapshot) -> dict[str, Any]:
    payloads = interrupt_values(snapshot)
    interrupted = bool(payloads) or bool(snapshot.next)
    values = snapshot.values or {}
    return {
        "status": "interrupted" if interrupted else "completed",
        "interrupted": interrupted,
        "next": list(snapshot.next or ()),
        "interrupts": payloads,
        "triage_result": values.get("triage_result"),
        "needs_human_approval": values.get("needs_human_approval"),
        "human_decision": values.get("human_decision"),
        "routing": values.get("routing"),
        "tool_timing": values.get("tool_timing"),
        "cost_estimate": values.get("cost_estimate"),
        "carrier_findings": values.get("carrier_findings"),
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
) -> dict[str, Any]:
    with graph_session(backend=backend) as graph:
        graph.invoke(initial_state(event), config_for(thread_id))
        return snapshot_payload(graph.get_state(config_for(thread_id)))


def resume_triage(
    thread_id: str,
    decision: str,
    *,
    backend: str | None = None,
) -> dict[str, Any]:
    with graph_session(backend=backend) as graph:
        graph.invoke(Command(resume=decision), config_for(thread_id))
        return snapshot_payload(graph.get_state(config_for(thread_id)))


def get_triage_state(thread_id: str, *, backend: str | None = None) -> dict[str, Any]:
    with graph_session(backend=backend) as graph:
        return snapshot_payload(graph.get_state(config_for(thread_id)))
