"""Deterministic DeepEval metrics for CI (no LLM judge / no API key).

Curriculum Build 5 asks for DeepEval trajectory gates. LLM-judge metrics
(TaskCompletionMetric, etc.) stay behind DEEPEVAL_LIVE=1. These metrics use
DeepEval's assert_test surface with exact tool / outcome checks so CI can
block on process failures without network.
"""

from __future__ import annotations

from typing import Optional

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


class ExactToolPresenceMetric(BaseMetric):
    """Pass when every expected tool name appears in tools_called."""

    def __init__(self, threshold: float = 1.0):
        self.threshold = threshold
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None
        self.async_mode = False

    @property
    def __name__(self) -> str:
        return "ExactToolPresenceMetric"

    def measure(self, test_case: LLMTestCase) -> float:
        expected = [t.name for t in (test_case.expected_tools or [])]
        called = [t.name for t in (test_case.tools_called or [])]
        missing = [name for name in expected if name not in called]
        if missing:
            self.score = 0.0
            self.success = False
            self.reason = f"missing tools {missing}; called={called}"
        else:
            self.score = 1.0
            self.success = True
            self.reason = f"all expected tools present: {expected}"
        return self.score

    async def a_measure(self, test_case: LLMTestCase) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        if self.error:
            self.success = False
        return bool(self.success)


class ToolOrderMetric(BaseMetric):
    """Pass when tool A appears before tool B in tools_called."""

    def __init__(self, first: str, second: str, threshold: float = 1.0):
        self.first = first
        self.second = second
        self.threshold = threshold
        self.score: float = 0.0
        self.success: bool = False
        self.reason: Optional[str] = None
        self.error: Optional[str] = None
        self.async_mode = False

    @property
    def __name__(self) -> str:
        return "ToolOrderMetric"

    def measure(self, test_case: LLMTestCase) -> float:
        called = [t.name for t in (test_case.tools_called or [])]
        if self.first not in called or self.second not in called:
            self.score = 0.0
            self.success = False
            self.reason = f"need both {self.first!r} and {self.second!r} in {called}"
            return self.score
        ok = called.index(self.first) < called.index(self.second)
        self.score = 1.0 if ok else 0.0
        self.success = ok
        self.reason = (
            f"{self.first} before {self.second}"
            if ok
            else f"{self.first} not before {self.second}; order={called}"
        )
        return self.score

    async def a_measure(self, test_case: LLMTestCase) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        if self.error:
            self.success = False
        return bool(self.success)
