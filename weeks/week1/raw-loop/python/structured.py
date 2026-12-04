"""Week 1 Phase 5 — structured TriageResult via two paths (OpenRouter).

Path A: native function-calling with a submit_triage_result tool (schema-validated).
Path B: instructor + Pydantic (retry-on-validation).

Curriculum Anthropic `strict=True` maps here to a dedicated submit tool whose
arguments must validate as TriageResult. Instructor is the same Path B idea.
"""

from __future__ import annotations

import json
import sys
import time
from typing import Literal

from openai import APIStatusError, OpenAI

from agent import MODEL, SAMPLES, _execute_tool, _message_dict, _parse_tool_args, make_client
from schemas import SUBMIT_TRIAGE_TOOL_NAME, TriageResult
from tools import openai_tools


def _generate(
    client: OpenAI,
    *,
    messages: list[dict],
    tools: list[dict],
    retries: int = 4,
):
    """Chat completions with short backoff on transient 429/503."""
    delay = 2.0
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                max_tokens=1024,
            )
        except APIStatusError as exc:
            last_exc = exc
            if exc.status_code not in {429, 503} or attempt == retries - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 20.0)
    assert last_exc is not None
    raise last_exc


SYSTEM_STRUCTURED = """You are a shipment-exception triage assistant.
Use get_shipment_history and check_customs_calendar to gather context.
Then call submit_triage_result exactly once with your final recommendation.
Do not take action yourself — only recommend.
If the shipment is not found, still call submit_triage_result with
exception_type "other", recommended_action "needs_human_review", and
is_false_positive false, explaining that the shipment was not found."""

NEEDS_HUMAN_REVIEW = "needs_human_review"


def _tool_result_messages(tool_calls) -> list[dict]:
    messages = []
    for tc in tool_calls:
        args = _parse_tool_args(tc.function.arguments)
        payload = _execute_tool(tc.function.name, args)
        messages.append(
            {
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(payload),
            }
        )
    return messages


def gather_tool_findings(
    user_message: str,
    max_turns: int = 6,
    *,
    client: OpenAI | None = None,
) -> list[dict]:
    """Run a lookup-only ReAct loop; return [{name, args, result}, ...]."""
    if client is None:
        client = make_client()

    tools = openai_tools(include_submit=False)
    messages: list[dict] = [
        {
            "role": "system",
            "content": (
                "You are a shipment-exception triage assistant. "
                "Use the available tools to gather all relevant context. "
                "When you have enough information, stop calling tools and "
                "reply with a short plain-text note that you are done gathering."
            ),
        },
        {"role": "user", "content": user_message},
    ]
    findings: list[dict] = []

    for _ in range(max_turns):
        response = _generate(client, messages=messages, tools=tools)
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.message is None:
            break

        message = choice.message
        messages.append(_message_dict(message))

        tool_calls = list(message.tool_calls or [])
        if not tool_calls:
            break

        for tc in tool_calls:
            args = _parse_tool_args(tc.function.arguments)
            result = _execute_tool(tc.function.name, args)
            findings.append({"name": tc.function.name, "args": args, "result": result})

        messages.extend(_tool_result_messages(tool_calls))

    return findings


def run_path_a(
    user_message: str,
    max_turns: int = 8,
    *,
    client: OpenAI | None = None,
) -> TriageResult:
    """Path A: force a schema-shaped final answer via submit_triage_result."""
    if client is None:
        client = make_client()

    tools = openai_tools(include_submit=True)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_STRUCTURED},
        {"role": "user", "content": user_message},
    ]

    for _ in range(max_turns):
        response = _generate(client, messages=messages, tools=tools)
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.message is None:
            break

        message = choice.message
        messages.append(_message_dict(message))
        tool_calls = list(message.tool_calls or [])

        if not tool_calls:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "You must finish by calling submit_triage_result "
                        "with your structured recommendation."
                    ),
                }
            )
            continue

        submits = [tc for tc in tool_calls if tc.function.name == SUBMIT_TRIAGE_TOOL_NAME]
        lookups = [tc for tc in tool_calls if tc.function.name != SUBMIT_TRIAGE_TOOL_NAME]

        if lookups:
            messages.extend(_tool_result_messages(lookups))
            if not submits:
                continue

        if submits:
            args = _parse_tool_args(submits[0].function.arguments)
            return TriageResult.model_validate(args)

    return TriageResult(
        shipment_id="unknown",
        exception_type="other",
        is_false_positive=False,
        confidence=0.0,
        recommended_action="needs_human_review",
        reasoning="Exceeded max turns without submit_triage_result.",
    )


def run_path_b(
    user_message: str,
    *,
    client: OpenAI | None = None,
) -> TriageResult:
    """Path B: gather with tools, then instructor validates TriageResult."""
    import instructor

    if client is None:
        client = make_client()

    findings = gather_tool_findings(user_message, client=client)
    findings_json = json.dumps(findings, indent=2)

    patched = instructor.from_openai(client, mode=instructor.Mode.JSON)
    return patched.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a shipment-exception triage assistant. "
                    "Given the exception event and tool findings, produce a "
                    "TriageResult. Recommend only; do not take action. "
                    "If tools report not_found, use exception_type other and "
                    "recommended_action needs_human_review."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Exception event:\n{user_message}\n\n"
                    f"Tool findings (JSON):\n{findings_json}\n\n"
                    "Return the triage decision."
                ),
            },
        ],
        response_model=TriageResult,
    )


PathName = Literal["path_a", "path_b", "compare"]


def _resolve_message(argv: list[str]) -> tuple[PathName, str]:
    if len(argv) < 3 or argv[1] in {"-h", "--help"}:
        samples = ", ".join(SAMPLES)
        print(
            "Usage: py -3 structured.py <path_a|path_b|compare> "
            f"<{samples}|freeform...>"
        )
        print(
            "Path A = submit_triage_result tool (OpenRouter function calling).\n"
            "Path B = instructor + Pydantic after a tool-gathering loop."
        )
        raise SystemExit(0 if len(argv) > 1 else 1)

    path = argv[1]
    if path not in {"path_a", "path_b", "compare"}:
        print(f"Unknown path: {path!r}. Use path_a, path_b, or compare.")
        raise SystemExit(1)

    rest = argv[2:]
    if len(rest) == 1 and rest[0] in SAMPLES:
        message = SAMPLES[rest[0]]
    else:
        message = " ".join(rest)
    return path, message  # type: ignore[return-value]


def main() -> None:
    path, message = _resolve_message(sys.argv)

    if path == "path_a":
        result = run_path_a(message)
        print(result.model_dump_json(indent=2))
        return

    if path == "path_b":
        result = run_path_b(message)
        print(result.model_dump_json(indent=2))
        return

    a = run_path_a(message)
    b = run_path_b(message)
    print("=== Path A (submit tool) ===")
    print(a.model_dump_json(indent=2))
    print("\n=== Path B (instructor) ===")
    print(b.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
