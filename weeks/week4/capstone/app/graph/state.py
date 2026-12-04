from typing import Annotated, Any, Literal, NotRequired, TypedDict

import operator


class ExceptionEvent(TypedDict):
    shipment_id: str
    carrier: Literal["dhl", "maersk", "regional_ground"]
    event_code: str
    raw_payload: dict[str, Any]


class TriageState(TypedDict):
    event: ExceptionEvent
    carrier_findings: Annotated[list[dict[str, Any]], operator.add]
    triage_result: dict[str, Any] | None
    needs_human_approval: bool
    human_decision: NotRequired[Literal["approved", "rejected"] | None]
    routing: NotRequired[dict[str, Any] | None]
    tool_timing: NotRequired[dict[str, Any] | None]
    cost_estimate: NotRequired[dict[str, Any] | None]
    beats: Annotated[list[dict[str, Any]], operator.add]
    trace_id: NotRequired[str | None]
