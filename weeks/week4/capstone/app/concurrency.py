"""Parallelize read-only tool calls; keep stateful writes sequential."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable

from .tools_bridge import call_tool, check_customs_calendar, get_shipment_history

READ_ONLY_TOOLS = frozenset({"get_shipment_history", "check_customs_calendar"})
# Placeholders for future write tools — must never fan out.
WRITE_TOOLS = frozenset({"submit_triage_result", "notify_customer", "apply_reroute"})


@dataclass
class ParallelToolResult:
    name: str
    args: dict[str, Any]
    result: dict[str, Any]
    latency_ms: float


@dataclass
class ParallelBatchReport:
    results: list[ParallelToolResult]
    wall_clock_ms: float
    sequential_estimate_ms: float
    speedup: float


def is_read_only(name: str) -> bool:
    return name in READ_ONLY_TOOLS


def run_tool_sequential(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name in WRITE_TOOLS and name != "submit_triage_result":
        # Writes must stay single-threaded when added.
        return call_tool(name, args)
    return call_tool(name, args)


def _simulated_latency_s(simulate_tool_ms: float | None = None) -> float:
    """Optional sleep to mimic network tool latency (fixture I/O is near-instant)."""
    if simulate_tool_ms is not None:
        try:
            return max(0.0, float(simulate_tool_ms) / 1000.0)
        except (TypeError, ValueError):
            return 0.0
    import os

    raw = os.environ.get("WEEK4_SIMULATE_TOOL_MS", "").strip()
    if not raw:
        return 0.0
    try:
        return max(0.0, float(raw) / 1000.0)
    except ValueError:
        return 0.0


def fetch_context_parallel(
    shipment_id: str,
    country_code: str | None,
    date: str | None,
    *,
    max_workers: int = 4,
    simulate_tool_ms: float | None = None,
    tools: list[str] | None = None,
    on_started: Callable[[list[str]], None] | None = None,
    on_finished: Callable[[str, dict[str, Any]], None] | None = None,
) -> ParallelBatchReport:
    """Run independent read-only lookups concurrently.

    Prefer ``simulate_tool_ms`` over mutating ``WEEK4_SIMULATE_TOOL_MS``.
    """
    delay = _simulated_latency_s(simulate_tool_ms)
    wanted = set(tools) if tools is not None else None

    def _hist() -> dict:
        if delay:
            time.sleep(delay)
        return get_shipment_history(shipment_id)

    def _cal() -> dict:
        if delay:
            time.sleep(delay)
        return check_customs_calendar(country_code, date)  # type: ignore[arg-type]

    jobs: list[tuple[str, dict[str, Any], Callable[[], dict]]] = []
    if wanted is None or "get_shipment_history" in wanted:
        jobs.append(
            (
                "get_shipment_history",
                {"shipment_id": shipment_id},
                _hist,
            )
        )
    if (wanted is None or "check_customs_calendar" in wanted) and country_code and date:
        jobs.append(
            (
                "check_customs_calendar",
                {"country_code": country_code, "date": date},
                _cal,
            )
        )

    if on_started and jobs:
        on_started([name for name, _, _ in jobs])

    # Sequential baseline (same calls, timed individually)
    seq_total = 0.0
    for _, _, fn in jobs:
        t0 = time.perf_counter()
        fn()
        seq_total += (time.perf_counter() - t0) * 1000.0

    if not jobs:
        return ParallelBatchReport(
            results=[],
            wall_clock_ms=0.0,
            sequential_estimate_ms=0.0,
            speedup=1.0,
        )

    results: list[ParallelToolResult] = []
    wall_start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {}
        for name, args, fn in jobs:
            futures[pool.submit(_timed, name, args, fn)] = name
        for fut in as_completed(futures):
            item = fut.result()
            results.append(item)
            if on_finished:
                on_finished(item.name, item.result)
    wall_ms = (time.perf_counter() - wall_start) * 1000.0
    speedup = (seq_total / wall_ms) if wall_ms > 0 else 1.0
    return ParallelBatchReport(
        results=sorted(results, key=lambda r: r.name),
        wall_clock_ms=wall_ms,
        sequential_estimate_ms=seq_total,
        speedup=speedup,
    )


def _timed(
    name: str,
    args: dict[str, Any],
    fn: Callable[[], dict],
) -> ParallelToolResult:
    t0 = time.perf_counter()
    result = fn()
    return ParallelToolResult(
        name=name,
        args=args,
        result=result,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
    )


def execute_tool_calls(
    tool_calls: list[tuple[str, dict[str, Any]]],
    *,
    parallel_readonly: bool = True,
) -> list[dict[str, Any]]:
    """Execute a mixed batch: parallelize contiguous read-only calls."""
    if not parallel_readonly:
        return [run_tool_sequential(n, a) for n, a in tool_calls]

    out: list[dict[str, Any] | None] = [None] * len(tool_calls)
    i = 0
    while i < len(tool_calls):
        name, args = tool_calls[i]
        if not is_read_only(name):
            out[i] = run_tool_sequential(name, args)
            i += 1
            continue
        # Gather contiguous read-only segment
        j = i
        while j < len(tool_calls) and is_read_only(tool_calls[j][0]):
            j += 1
        segment = tool_calls[i:j]
        with ThreadPoolExecutor(max_workers=min(8, len(segment) or 1)) as pool:
            futs = {
                pool.submit(run_tool_sequential, n, a): idx
                for idx, (n, a) in enumerate(segment)
            }
            for fut in as_completed(futs):
                out[i + futs[fut]] = fut.result()
        i = j
    return [r if r is not None else {"error": "missing"} for r in out]
