"""Week 3 promptfoo eval + static red-team CI runner."""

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
    merged["PYTHONPATH"] = str(ROOT) if not py_path else f"{ROOT}{os.pathsep}{py_path}"
    merged.setdefault("PROMPTFOO_FAILED_TEST_EXIT_CODE", "1")
    return merged


def _eval_config(config_name: str) -> int:
    out = PROMPTFOO_DIR / f".promptfoo-out-{Path(config_name).stem}.json"
    if out.exists():
        out.unlink()
    print("+", "npx", PROMPTFOO_PKG, "eval", "-c", config_name, flush=True)
    proc = subprocess.run(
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
        ],
        cwd=str(PROMPTFOO_DIR),
        env=_env(),
    )
    if not out.is_file():
        print(f"FAIL: no output for {config_name} (exit {proc.returncode})", file=sys.stderr)
        return proc.returncode or 1
    data = json.loads(out.read_text(encoding="utf-8"))
    failures = 0
    maybe = data.get("results") if isinstance(data, dict) else None
    rows: list = []
    if isinstance(maybe, list):
        rows = maybe
    elif isinstance(maybe, dict) and isinstance(maybe.get("results"), list):
        rows = maybe["results"]
    for row in rows:
        if isinstance(row, dict) and row.get("success") is False:
            failures += 1
    stats = None
    if isinstance(data, dict):
        stats = data.get("stats")
        if stats is None and isinstance(data.get("results"), dict):
            stats = data["results"].get("stats")
    if isinstance(stats, dict):
        failures = max(failures, int(stats.get("failures") or 0))
    if failures or proc.returncode not in {0}:
        if failures:
            print(f"FAIL: promptfoo {config_name}: {failures} failure(s)")
            return 1
        return int(proc.returncode)
    print(f"PASS: promptfoo eval -c {config_name}")
    return 0


def main() -> int:
    if not shutil.which(_npx()) and _npx() == "npx":
        print("FAIL: npx not found — install Node 20+", file=sys.stderr)
        return 1
    for cfg in ("promptfooconfig.yaml", "redteam-ci.yaml"):
        code = _eval_config(cfg)
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
