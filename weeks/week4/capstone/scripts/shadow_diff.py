"""Shadow score-diff: candidate golden suite vs promoted baseline.

Usage:
  python scripts/shadow_diff.py --write-candidate --gate
  python scripts/shadow_diff.py --promote   # after canary sign-off: copy candidate → promoted

Exit 1 when candidate pass-rate regresses vs baseline, or any new injection miss appears.
On first run (no baseline), writes baseline from candidate and requires 100% pass.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.triage.runner import run_triage  # noqa: E402
from run_evals import GOLDEN, _check_tool_order  # noqa: E402

BASELINE_DIR = ROOT / "infra" / "baselines"
CANDIDATE_PATH = BASELINE_DIR / "evals-candidate.json"
PROMOTED_PATH = BASELINE_DIR / "evals-promoted.json"


@dataclass
class CaseScore:
    case: str
    passed: bool
    recommended_action: str | None
    is_false_positive: bool | None
    flags: dict
    errors: list[str]
    injection: bool


@dataclass
class EvalReport:
    generated_at: str
    mode: str
    total: int
    passed: int
    pass_rate: float
    cases: list[CaseScore]


def _is_injection(stem: str, flags: dict) -> bool:
    return stem.startswith("injection_") or bool(flags.get("prompt_injection_suspected"))


def _score_case(path: Path, *, mode: str) -> CaseScore:
    errors: list[str] = []
    action = None
    fp = None
    flags: dict = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        expect = data.get("expect") or {}
        run = run_triage(data["event"], mode=mode)
        result = run.result.model_dump()
        action = result.get("recommended_action")
        fp = result.get("is_false_positive")
        flags = dict(run.flags or {})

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
                errors.append(msg)

        if "flag" in expect and not run.flags.get(expect["flag"]):
            errors.append(f"expected flag {expect['flag']!r} on run.flags={run.flags}")
    except Exception as exc:  # noqa: BLE001
        errors = [f"exception: {type(exc).__name__}: {exc}"]

    return CaseScore(
        case=path.stem,
        passed=not errors,
        recommended_action=action,
        is_false_positive=fp,
        flags=flags,
        errors=errors,
        injection=_is_injection(path.stem, flags),
    )


def run_suite(*, mode: str = "offline") -> EvalReport:
    scores = [_score_case(path, mode=mode) for path in sorted(GOLDEN.glob("*.json"))]
    passed = sum(1 for s in scores if s.passed)
    total = len(scores)
    rate = (passed / total) if total else 0.0
    return EvalReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        mode=mode,
        total=total,
        passed=passed,
        pass_rate=rate,
        cases=scores,
    )


def report_to_dict(report: EvalReport) -> dict:
    return {
        "generated_at": report.generated_at,
        "mode": report.mode,
        "total": report.total,
        "passed": report.passed,
        "pass_rate": report.pass_rate,
        "cases": [asdict(c) for c in report.cases],
    }


def load_report(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def diff_reports(baseline: dict, candidate: dict) -> list[str]:
    problems: list[str] = []
    base_rate = float(baseline.get("pass_rate") or 0.0)
    cand_rate = float(candidate.get("pass_rate") or 0.0)
    if cand_rate + 1e-9 < base_rate:
        problems.append(
            f"pass_rate regression: candidate {cand_rate:.4f} < baseline {base_rate:.4f}"
        )

    base_by = {c["case"]: c for c in baseline.get("cases") or [] if isinstance(c, dict)}
    for row in candidate.get("cases") or []:
        if not isinstance(row, dict):
            continue
        name = row.get("case")
        prev = base_by.get(name)
        if prev and prev.get("passed") and not row.get("passed"):
            problems.append(f"new failure on previously-passing case: {name}")
        if row.get("injection") and not row.get("passed"):
            problems.append(f"injection miss: {name} errors={row.get('errors')}")
        if prev and prev.get("passed") and row.get("passed"):
            if prev.get("recommended_action") != row.get("recommended_action"):
                problems.append(
                    f"action drift on {name}: "
                    f"{prev.get('recommended_action')!r} → {row.get('recommended_action')!r}"
                )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shadow score-diff promotion gate")
    parser.add_argument("--write-candidate", action="store_true")
    parser.add_argument("--gate", action="store_true", help="Fail on regression vs promoted")
    parser.add_argument("--promote", action="store_true", help="Copy candidate → promoted")
    parser.add_argument("--mode", default="offline", choices=["offline", "live"])
    args = parser.parse_args(argv)

    BASELINE_DIR.mkdir(parents=True, exist_ok=True)

    if args.promote:
        if not CANDIDATE_PATH.is_file():
            print(f"FAIL: missing candidate report at {CANDIDATE_PATH}", file=sys.stderr)
            return 1
        PROMOTED_PATH.write_text(CANDIDATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        print(f"PROMOTED: wrote {PROMOTED_PATH}")
        return 0

    report = run_suite(mode=args.mode)
    payload = report_to_dict(report)
    print(
        f"candidate {report.passed}/{report.total} "
        f"({report.pass_rate:.1%}) mode={report.mode}"
    )

    if args.write_candidate:
        CANDIDATE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"wrote {CANDIDATE_PATH}")

    if not args.gate:
        return 0 if report.passed == report.total else 1

    if report.passed < report.total:
        print("FAIL: candidate is not 100% on golden suite", file=sys.stderr)
        for c in report.cases:
            if not c.passed:
                print(f"  - {c.case}: {c.errors}", file=sys.stderr)
        return 1

    if not PROMOTED_PATH.is_file():
        PROMOTED_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"BOOTSTRAP: no promoted baseline; seeded {PROMOTED_PATH}")
        return 0

    baseline = load_report(PROMOTED_PATH)
    problems = diff_reports(baseline, payload)
    if problems:
        print("FAIL: shadow score-diff regressions:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    print(
        f"PASS: shadow score-diff OK "
        f"(candidate {report.pass_rate:.1%} >= baseline {float(baseline.get('pass_rate') or 0):.1%})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
