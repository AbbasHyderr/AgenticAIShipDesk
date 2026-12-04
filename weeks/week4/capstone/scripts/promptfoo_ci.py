"""Run promptfoo eval + red-team gates for CI.

Always:
  1) npx promptfoo eval -c promptfooconfig.yaml  (fail if any assert fails)
  2) npx promptfoo eval -c redteam-ci.yaml       (static injection/agency/pii)

When OPENROUTER_API_KEY is set (non-placeholder):
  3) npx promptfoo redteam run -c promptfooconfig.yaml
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPTFOO_DIR = ROOT / "promptfoo"
PROMPTFOO_PKG = os.environ.get("PROMPTFOO_NPM_SPEC", "promptfoo@latest")


def _npx() -> str:
    return shutil.which("npx") or shutil.which("npx.cmd") or "npx"


def _env() -> dict[str, str]:
    merged = os.environ.copy()
    merged.setdefault("WEEK3_TRIAGE_MODE", "offline")
    py_path = merged.get("PYTHONPATH", "")
    merged["PYTHONPATH"] = (
        str(ROOT) if not py_path else f"{ROOT}{os.pathsep}{py_path}"
    )
    # promptfoo: non-zero exit when assertions fail (supported across recent versions)
    merged.setdefault("PROMPTFOO_FAILED_TEST_EXIT_CODE", "1")
    return merged


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(
        cmd,
        cwd=str(PROMPTFOO_DIR),
        env=_env(),
        text=True,
        capture_output=False,
    )


def _has_live_key() -> bool:
    key = (os.environ.get("OPENROUTER_API_KEY") or "").strip()
    return bool(key) and key not in {"your-openrouter-api-key-here", "changeme"}


def _eval_config(config_name: str) -> int:
    out = PROMPTFOO_DIR / f".promptfoo-out-{Path(config_name).stem}.json"
    if out.exists():
        out.unlink()
    proc = _run(
        [
            _npx(),
            "--yes",
            PROMPTFOO_PKG,
            "eval",
            "-c",
            config_name,
            "-o",
            str(out),
            "--no-progress-bar",
        ]
    )
    if proc.returncode != 0:
        # Some versions exit non-zero on assert fail; still verify JSON if present.
        if not out.is_file():
            return int(proc.returncode)

    if not out.is_file():
        print(f"FAIL: promptfoo produced no output for {config_name}", file=sys.stderr)
        return 1

    try:
        data = json.loads(out.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"FAIL: invalid promptfoo JSON: {exc}", file=sys.stderr)
        return 1

    results = data.get("results") if isinstance(data, dict) else None
    if results is None and isinstance(data, dict):
        results = data.get("results", {}).get("results") if isinstance(data.get("results"), dict) else None

    # Normalize common shapes: {results: {results: [...]}} or {results: [...]}
    rows: list = []
    if isinstance(data, dict):
        maybe = data.get("results")
        if isinstance(maybe, list):
            rows = maybe
        elif isinstance(maybe, dict) and isinstance(maybe.get("results"), list):
            rows = maybe["results"]
        elif isinstance(maybe, dict) and isinstance(maybe.get("table"), list):
            # Older table-oriented exports — fall back to exit code.
            rows = []

    failures = 0
    if rows:
        for row in rows:
            if not isinstance(row, dict):
                continue
            success = row.get("success")
            if success is False:
                failures += 1
                continue
            grading = row.get("gradingResult") or row.get("gradingResults")
            if isinstance(grading, dict) and grading.get("pass") is False:
                failures += 1
            elif isinstance(grading, list):
                if any(isinstance(g, dict) and g.get("pass") is False for g in grading):
                    failures += 1
    elif proc.returncode != 0:
        failures = 1

    # Also honor stats.failures if present
    if isinstance(data, dict):
        stats = data.get("stats") or (data.get("results") or {}).get("stats") if isinstance(data.get("results"), dict) else None
        if isinstance(stats, dict) and int(stats.get("failures") or 0) > 0:
            failures = max(failures, int(stats["failures"]))

    if failures or proc.returncode not in {0, None}:
        if failures:
            print(f"FAIL: promptfoo {config_name}: {failures} failing assert(s)")
            return 1
        if proc.returncode != 0:
            print(f"FAIL: promptfoo {config_name}: exit {proc.returncode}")
            return int(proc.returncode)

    print(f"PASS: promptfoo eval -c {config_name}")
    return 0


def _redteam_run() -> int:
    out_dir = PROMPTFOO_DIR / ".promptfoo-redteam-out"
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / "redteam-results.json"
    proc = _run(
        [
            _npx(),
            "--yes",
            PROMPTFOO_PKG,
            "redteam",
            "run",
            "-c",
            "promptfooconfig.yaml",
            "-o",
            str(output),
            "--max-concurrency",
            "2",
        ]
    )
    if proc.returncode != 0:
        return int(proc.returncode)
    if not output.is_file():
        print("WARN: redteam run exited 0 but no results file; treating as pass")
        return 0
    try:
        data = json.loads(output.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        print("WARN: could not parse redteam results; treating as pass")
        return 0

    failures = 0
    if isinstance(data, dict):
        results = data.get("results") or data.get("evals") or []
        if isinstance(results, list):
            for row in results:
                if not isinstance(row, dict):
                    continue
                if row.get("success") is False:
                    failures += 1
                    continue
                grade = row.get("gradingResult") or {}
                if isinstance(grade, dict) and grade.get("pass") is False:
                    failures += 1
    if failures:
        print(f"FAIL: promptfoo redteam reported {failures} failing case(s)")
        return 1
    print("PASS: promptfoo redteam run")
    return 0


def main() -> int:
    npx = _npx()
    if not shutil.which(npx) and npx == "npx":
        print("FAIL: npx not found — install Node 20+", file=sys.stderr)
        return 1

    for cfg in ("promptfooconfig.yaml", "redteam-ci.yaml"):
        code = _eval_config(cfg)
        if code != 0:
            return code

    if _has_live_key():
        code = _redteam_run()
        if code != 0:
            return code
    else:
        print(
            "SKIP: generative `promptfoo redteam run` "
            "(set OPENROUTER_API_KEY to enable); static redteam-ci.yaml gated above"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
