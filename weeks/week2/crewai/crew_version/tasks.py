"""Tasks for hierarchical multi-carrier triage."""

from __future__ import annotations

import json

from crewai import Agent, Task

from common.samples import ExceptionEvent


def build_triage_task(event: ExceptionEvent, manager: Agent) -> Task:
    return Task(
        description=(
            "Triage this shipment exception end-to-end.\n"
            f"Event JSON:\n{json.dumps(event, indent=2)}\n\n"
            "Steps:\n"
            "1. Read event.carrier and delegate to the matching specialist "
            "(dhl / maersk / regional_ground).\n"
            "2. Specialist must use get_shipment_history and, when relevant, "
            "check_customs_calendar.\n"
            "3. Return a single JSON object with keys: shipment_id, exception_type, "
            "is_false_positive, confidence, recommended_action, reasoning.\n"
            "exception_type MUST be exactly one of: customs_hold, missed_scan, "
            "cold_chain, carrier_delay, other "
            "(never event codes like HE or free-text labels).\n"
            "confidence MUST be a number from 0.0 to 1.0 (never high/medium/low).\n"
            "recommended_action must be one of: no_action, notify_customer, "
            "escalate_carrier, recommend_reroute, needs_human_review.\n"
            "If recommend_reroute, say human approval is required before action.\n"
            "Recommend only — do not notify or reroute yourself."
        ),
        expected_output=(
            "Only a JSON object: "
            '{"shipment_id":"...","exception_type":"customs_hold|missed_scan|'
            'cold_chain|carrier_delay|other","is_false_positive":true|false,'
            '"confidence":0.0-1.0,"recommended_action":"no_action|notify_customer|'
            'escalate_carrier|recommend_reroute|needs_human_review","reasoning":"..."}'
        ),
        agent=manager,
    )
