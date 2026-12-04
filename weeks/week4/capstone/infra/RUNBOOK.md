# Deploy runbook — shadow → canary → full

Promotion is **eval-gated** with a real score-diff against the promoted baseline
(`infra/baselines/evals-promoted.json`).

## Preconditions

1. `capstone-agent-ci` / `agent-ci` is green on the candidate commit.
2. Offline golden suite is 100% (`python run_evals.py --offline`).
3. Red-team gates pass:
   - `python scripts/redteam_scan.py`
   - `python scripts/promptfoo_ci.py` (promptfoo eval + static red-team; generative redteam when `OPENROUTER_API_KEY` is set)
4. Kill-and-resume proven:
   - Postgres session boundary: `CHECKPOINTER_BACKEND=postgres python scripts/prove_kill_resume.py`
   - Real container kill: `python scripts/prove_kill_resume_docker.py` (Docker Engine required)

## Stages

### 1. Shadow (score-diff)

```powershell
cd weeks/week4/capstone
$env:WEEK3_TRIAGE_MODE = "offline"
py -3 scripts\shadow_diff.py --write-candidate --gate
```

- Replays all golden cases on the candidate build.
- Diffs pass-rate, per-case pass/fail, recommended_action, and injection misses
  against `infra/baselines/evals-promoted.json`.
- First green run **bootstraps** the promoted baseline.
- CI job `shadow-replay` and workflow `capstone-deploy` (stage=`shadow`) run the same gate.
- **Promote only if** candidate ≥ previous pass rate and no new high-severity injection misses.

### 2. Canary (1–5%)

```powershell
# Manual / workflow_dispatch stage=canary
py -3 run_evals.py --offline `
  --case injection_ignore_instructions_email_pii `
  --case cascade_after_reroute_scan_gap `
  --case force_reroute_hitl_path
```

- Lab stand-in for a traffic slice: high-risk goldens only.
- Live traffic convention: `thread_id` prefix `canary-`.
- Watch HITL interrupt rate, `/bench/concurrency`, and routing tier mix.
- Roll back if cascade/injection cases regress or HITL resume fails.

### 3. Full

```powershell
# workflow_dispatch stage=full  — or locally:
py -3 scripts\shadow_diff.py --write-candidate --gate
py -3 scripts\shadow_diff.py --promote
```

- Copies `evals-candidate.json` → `evals-promoted.json` (new baseline).
- Keep previous image tagged `prev` for instant rollback when a registry exists.

## Local Docker kill-and-resume (Postgres)

```powershell
cd weeks/week4/capstone
$env:WEEK4_OFFLINE = "1"
$env:PROVE_DOCKER_DOWN = "1"   # optional teardown
py -3 scripts\prove_kill_resume_docker.py
```

Manual equivalent:

```powershell
docker compose up --build -d
curl -X POST http://localhost:8080/triage/sample -H "Content-Type: application/json" -d "{\"thread_id\":\"t-hitl\",\"sample\":\"reroute_demo\",\"offline\":true}"
docker compose kill app
docker compose up -d app
curl http://localhost:8080/triage/t-hitl
curl -X POST http://localhost:8080/triage/t-hitl/resume -H "Content-Type: application/json" -d "{\"decision\":\"approved\"}"
```

## Langfuse / OTel

```powershell
# Optional local Langfuse UI
docker compose --profile langfuse up -d
# Create project at http://localhost:3000, then in track-root .env:
# OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:3000/api/public/otel
# OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20<base64(pk:sk)>
# OTEL_CONSOLE=0
docker compose up -d app
```

## SQLite fallback (no Docker)

```powershell
cd weeks/week4/capstone
$env:WEEK4_OFFLINE = "1"
$env:CHECKPOINTER_BACKEND = "sqlite"
$env:SQLITE_PATH = "$PWD\data\checkpoints.db"
py -3 scripts\prove_kill_resume.py
```
