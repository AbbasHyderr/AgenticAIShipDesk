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
    trace_id: NotRequired[str | None]
