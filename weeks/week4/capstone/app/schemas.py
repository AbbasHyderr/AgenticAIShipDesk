"""TriageResult — mirrors Week 1 schema (local copy for deploy package)."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class TriageResult(BaseModel):
    shipment_id: str
    exception_type: Literal[
        "customs_hold",
        "missed_scan",
        "cold_chain",
        "carrier_delay",
        "other",
    ]
    is_false_positive: bool
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_action: Literal[
        "no_action",
        "notify_customer",
        "escalate_carrier",
        "recommend_reroute",
        "needs_human_review",
    ]
    reasoning: str


class ExceptionEvent(BaseModel):
    shipment_id: str
    carrier: Literal["dhl", "maersk", "regional_ground"]
    event_code: str
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class TriageRequest(BaseModel):
    thread_id: str
    event: ExceptionEvent
    offline: bool | None = None


class ResumeRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    approver: str = Field(min_length=1, max_length=80, description="Who is deciding")


class KillSwitchRequest(BaseModel):
    engaged: bool
    actor: str = Field(min_length=1, max_length=80)
    reason: str = Field(default="", max_length=200)


class ProbeRequest(BaseModel):
    desk: str
    tool: str


SUBMIT_TRIAGE_TOOL_NAME = "submit_triage_result"

SUBMIT_TRIAGE_TOOL = {
    "name": SUBMIT_TRIAGE_TOOL_NAME,
    "description": (
        "Submit the final structured triage recommendation. "
        "Call this exactly once after you have used the lookup tools. "
        "Do not take action — only recommend."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "shipment_id": {"type": "string"},
            "exception_type": {
                "type": "string",
                "enum": [
                    "customs_hold",
                    "missed_scan",
                    "cold_chain",
                    "carrier_delay",
                    "other",
                ],
            },
            "is_false_positive": {"type": "boolean"},
            "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "recommended_action": {
                "type": "string",
                "enum": [
                    "no_action",
                    "notify_customer",
                    "escalate_carrier",
                    "recommend_reroute",
                    "needs_human_review",
                ],
            },
            "reasoning": {"type": "string"},
        },
        "required": [
            "shipment_id",
            "exception_type",
            "is_false_positive",
            "confidence",
            "recommended_action",
            "reasoning",
        ],
    },
}
