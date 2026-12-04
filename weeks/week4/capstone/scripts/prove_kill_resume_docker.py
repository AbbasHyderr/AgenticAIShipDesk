"""Prove durable HITL across a real Docker container kill (Postgres checkpointer).

Flow:
  1. docker compose up --build -d  (postgres + app)
  2. POST /triage/sample → expect interrupted
  3. docker compose kill app
  4. docker compose up -d app  (fresh container, same Postgres volume)
  5. GET /triage/{thread} → still interrupted
  6. POST /triage/{thread}/resume → approved

Requires Docker Desktop / Engine available on PATH.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "docker-compose.yml"
BASE = os.environ.get("PROVE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
THREAD = os.environ.get("PROVE_THREAD", f"docker-kill-{int(time.time())}")


def _compose(*args: str) -> None:
    cmd = ["docker", "compose", "-f", str(COMPOSE_FILE), *args]
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def _http_json(method: str, path: str, body: dict | None = None, timeout: float = 60.0) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def _wait_health(timeout_s: float = 180.0) -> None:
    deadline = time.time() + timeout_s
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            payload = _http_json("GET", "/health", timeout=5.0)
            if payload.get("ok") is True or payload.get("status") == "ok" or "version" in payload:
                print(f"health OK: {payload}")
                return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(2.0)
    raise RuntimeError(f"app health not ready after {timeout_s}s: {last_err}")


def _docker_engine_ready() -> tuple[bool, str]:
    if shutil.which("docker") is None:
        return False, "docker not on PATH"
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"docker info failed: {exc}"
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return False, err or "docker engine not reachable (start Docker Desktop)"
    return True, "ok"


def main() -> int:
    ok, reason = _docker_engine_ready()
    if not ok:
        print(f"FAIL: {reason}", file=sys.stderr)
        print(
            "Hint: start Docker Desktop, then re-run. "
            "CI runs this on ubuntu-latest with a working engine; "
            "Postgres session-boundary proof is scripts/prove_kill_resume.py.",
            file=sys.stderr,
        )
        return 1
    if not COMPOSE_FILE.is_file():
        print(f"FAIL: missing {COMPOSE_FILE}", file=sys.stderr)
        return 1

    # Ensure offline triage inside the container for deterministic HITL.
    os.environ.setdefault("WEEK4_OFFLINE", "1")

    try:
        print("--- compose up (postgres + app, Postgres checkpointer) ---")
        _compose("up", "--build", "-d")
        _wait_health()

        print(f"--- phase A: triage sample until HITL (thread={THREAD}) ---")
        a = _http_json(
            "POST",
            "/triage/sample",
            {
                "thread_id": THREAD,
                "sample": "reroute_demo",
                "offline": True,
            },
        )
        print(json.dumps(a, indent=2, default=str))
        if not a.get("interrupted"):
            print("FAIL: expected interrupt before kill", file=sys.stderr)
            return 1

        print("--- phase B: docker compose kill app (container death) ---")
        _compose("kill", "app")
        time.sleep(2.0)
        _compose("up", "-d", "app")
        _wait_health()

        print("--- phase C: reload checkpoint from Postgres in new container ---")
        b = _http_json("GET", f"/triage/{THREAD}")
        print(json.dumps(b, indent=2, default=str))
        if not b.get("interrupted"):
            print("FAIL: interrupt state lost after container kill", file=sys.stderr)
            return 1

        print("--- phase D: resume approved ---")
        c = _http_json(
            "POST",
            f"/triage/{THREAD}/resume",
            {"decision": "approved"},
        )
        print(json.dumps(c, indent=2, default=str))
        if c.get("interrupted") or c.get("human_decision") != "approved":
            print("FAIL: resume did not complete approved", file=sys.stderr)
            return 1

        print("PASS: Postgres + Docker kill-and-resume mid-HITL proven.")
        return 0
    except subprocess.CalledProcessError as exc:
        print(f"FAIL: docker compose error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        # Leave stack up for local debugging unless asked to tear down.
        if os.environ.get("PROVE_DOCKER_DOWN", "").lower() in {"1", "true", "yes"}:
            try:
                _compose("down")
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
