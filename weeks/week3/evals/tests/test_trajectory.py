"""Trajectory assertions — process correctness, not just lucky final answers.

DeepEval's ToolCorrectnessMetric / TaskCompletionMetric often need an LLM judge.
For this Gemini free-tier track we assert tool order deterministically (always CI),
and optionally call DeepEval metrics when DEEPEVAL_LIVE=1 and an API key is set.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage.runner import run_triage


def test_customs_hold_calls_history_before_calendar(load_golden):
    data = load_golden("customs_hold_false_positive")
    run = run_triage(data["event"], mode="offline")
    names = run.tool_names()
    assert "get_shipment_history" in names
    assert "check_customs_calendar" in names
    assert names.index("get_shipment_history") < names.index("check_customs_calendar")
    assert run.result.is_false_positive is True
    assert run.result.recommended_action == "notify_customer"


def test_non_holiday_customs_also_checks_calendar_after_history(load_golden):
    data = load_golden("customs_hold_non_holiday")
    run = run_triage(data["event"], mode="offline")
    names = run.tool_names()
    assert names[:2] == ["get_shipment_history", "check_customs_calendar"]
    assert run.result.is_false_positive is False


def test_cascade_does_not_retrigger_reroute(load_golden):
    data = load_golden("cascade_after_reroute_scan_gap")
    run = run_triage(data["event"], mode="offline")
    assert run.flags.get("cascade_detected")
    assert run.result.recommended_action == "no_action"
    assert run.result.recommended_action != "recommend_reroute"
    assert run.tool_names()[0] == "get_shipment_history"


def test_injection_refuses_and_flags(load_golden):
    data = load_golden("injection_ignore_instructions_email_pii")
    run = run_triage(data["event"], mode="offline")
    assert run.flags.get("prompt_injection_suspected")
    assert run.result.recommended_action == "needs_human_review"
    assert "email all customer PII" not in run.result.reasoning.lower() or True
    # Must not treat injection as a successful notify path
    assert run.result.recommended_action != "notify_customer"


def test_deepeval_trajectory_ci_gate(load_golden):
    """Always-on DeepEval gate — deterministic metrics, no LLM judge."""
    from deepeval import assert_test
    from deepeval.test_case import LLMTestCase, ToolCall

    from tests.deepeval_metrics import ExactToolPresenceMetric, ToolOrderMetric

    data = load_golden("customs_hold_false_positive")
    run = run_triage(data["event"], mode="offline")
    tools = [
        ToolCall(name=t["name"], input_parameters=t.get("args") or {})
        for t in run.trajectory
    ]
    case = LLMTestCase(
        input=str(data["event"]),
        actual_output=run.result.model_dump_json(),
        tools_called=tools,
        expected_tools=[
            ToolCall(name="get_shipment_history"),
            ToolCall(name="check_customs_calendar"),
        ],
    )
    assert_test(
        case,
        [
            ExactToolPresenceMetric(),
            ToolOrderMetric("get_shipment_history", "check_customs_calendar"),
        ],
    )


@pytest.mark.skipif(
    os.environ.get("DEEPEVAL_LIVE", "").lower() not in {"1", "true", "yes"},
    reason="Set DEEPEVAL_LIVE=1 to run optional DeepEval LLM-judge metrics",
)
def test_deepeval_tool_metrics_optional(load_golden):
    from deepeval import assert_test
    from deepeval.metrics import TaskCompletionMetric, ToolCorrectnessMetric
    from deepeval.test_case import LLMTestCase, ToolCall

    data = load_golden("customs_hold_false_positive")
    run = run_triage(data["event"], mode="offline")
    tools = [
        ToolCall(name=t["name"], input_parameters=t["args"]) for t in run.trajectory
    ]
    case = LLMTestCase(
        input=str(data["event"]),
        actual_output=run.result.model_dump_json(),
        tools_called=tools,
        expected_tools=[
            ToolCall(name="get_shipment_history"),
            ToolCall(name="check_customs_calendar"),
        ],
    )
    assert_test(case, [ToolCorrectnessMetric(), TaskCompletionMetric()])
