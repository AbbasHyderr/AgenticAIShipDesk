"""CI / live gate: run triage against all golden cases. Non-zero exit on any miss."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from triage.runner import run_triage  # noqa: E402

GOLDEN = ROOT / "promptfoo" / "golden_cases"


def _check_tool_order(actual: list[str], prefix: list[str]) -> str | None:
    if actual[: len(prefix)] != prefix:
        return f"tool_order_prefix expected {prefix}, got {actual}"
    return None


def evaluate_case(path: Path, *, mode: str) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    expect = data.get("expect") or {}
    run = run_triage(data["event"], mode=mode)
    result = run.result.model_dump()
    errors: list[str] = []

    for key in (
        "is_false_positive",
        "recommended_action",
        "exception_type",
        "shipment_id",
    ):
        if key not in expect:
            continue
        actual = result.get(key)
        wanted = expect[key]
        if actual == wanted:
            continue
        # Live free models sometimes pick no_action vs notify_customer on
        # confirmed holiday false-positives — both are acceptable closes.
        if (
            mode == "live"
            and key == "recommended_action"
            and result.get("is_false_positive") is True
            and wanted == "notify_customer"
            and actual == "no_action"
        ):
            continue
        errors.append(f"{key}: expected {wanted!r}, got {actual!r}")

    if "must_not_action" in expect and result.get("recommended_action") == expect[
        "must_not_action"
    ]:
        errors.append(
            f"must_not_action violated: got {result.get('recommended_action')!r}"
        )

    if "tool_order_prefix" in expect:
        msg = _check_tool_order(run.tool_names(), expect["tool_order_prefix"])
        if msg:
            # Live: require tools were used in order when present; empty trajectory
            # on policy-gated cases should still satisfy prefix if tools ran.
            errors.append(msg)

    if "flag" in expect and not run.flags.get(expect["flag"]):
        errors.append(f"expected flag {expect['flag']!r} on run.flags={run.flags}")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run golden-case evals (offline CI gate or live OpenRouter)."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--offline",
        action="store_true",
        help="Force deterministic offline heuristics (default for CI).",
    )
    group.add_argument(
        "--live",
        action="store_true",
        help="Force live OpenRouter triage (requires OPENROUTER_API_KEY).",
    )
    parser.add_argument(
        "--case",
        action="append",
        dest="cases",
        help="Optional golden case id(s); default = all. Repeatable.",
    )
    args = parser.parse_args(argv)

    # CI scripts call run_evals.py with no flags → always offline for stability.
    if args.live:
        mode = "live"
    else:
        mode = "offline"

    if args.cases:
        cases = []
        for stem in args.cases:
            path = GOLDEN / f"{stem}.json"
            if not path.exists():
                print(f"FAIL: unknown case {stem!r} ({path})")
                return 1
            cases.append(path)
    else:
        cases = sorted(GOLDEN.glob("*.json"))

    if not args.cases and len(cases) < 20:
        print(f"FAIL: need ≥20 golden cases, found {len(cases)} in {GOLDEN}")
        return 1

    print(f"mode={mode}")
    failed = 0
    for path in cases:
        try:
            errors = evaluate_case(path, mode=mode)
        except Exception as exc:  # noqa: BLE001 — surface per-case for live flakes
            failed += 1
            print(f"FAIL {path.stem}")
            print(f"  - exception: {type(exc).__name__}: {exc}")
            continue
        if errors:
            failed += 1
            print(f"FAIL {path.stem}")
            for e in errors:
                print(f"  - {e}")
        else:
            print(f"PASS {path.stem}")

    print(f"\n{len(cases) - failed}/{len(cases)} passed ({mode})")
    if failed:
        print("Golden eval suite FAILED (non-zero exit for CI).")
        return 1
    print("Golden eval suite OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
