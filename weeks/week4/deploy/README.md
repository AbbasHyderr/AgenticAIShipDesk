# Week 4 Build 8 — `week4-deploy`

Containerized shipment triage with **prompt-cache controls**, **cheap/frontier model routing**, **parallel read-only tools**, and **Postgres-backed HITL** (kill container → resume).

Curriculum: Phase 1 of Week 4 · tracker [`../week4/IMPLEMENTATION_STATUS.md`](../week4/IMPLEMENTATION_STATUS.md)

## Quick start

```powershell
# From track root — Compose builds app + Postgres
cd week4-deploy
$env:WEEK4_OFFLINE = "1"
docker compose up --build -d

# Health
curl http://localhost:8080/health

# HITL demo (interrupt)
curl -X POST http://localhost:8080/triage/sample `
  -H "Content-Type: application/json" `
  -d '{"thread_id":"t-hitl-1","sample":"reroute_demo","offline":true}'

# Kill the app container (checkpoint stays in Postgres)
docker compose kill app
docker compose up -d app

# State still interrupted
curl http://localhost:8080/triage/t-hitl-1

# Resume on the fresh container
curl -X POST http://localhost:8080/triage/t-hitl-1/resume `
  -H "Content-Type: application/json" `
  -d '{"decision":"approved"}'
```

### Without Docker (SQLite)

```powershell
cd week4-deploy
py -3 -m pip install -r requirements.txt
$env:WEEK4_OFFLINE = "1"
$env:CHECKPOINTER_BACKEND = "sqlite"
$env:SQLITE_PATH = "$PWD\data\checkpoints.db"
py -3 scripts\prove_kill_resume.py
py -3 -m uvicorn app.main:app --reload --port 8080
```

## Layout

```
week4-deploy/
├── Dockerfile                 # non-root, ephemeral /tmp, healthcheck
├── docker-compose.yml         # app + postgres (durability unit)
├── app/
│   ├── main.py                # FastAPI: /triage, /resume, /stream, /prewarm
│   ├── caching.py             # stable system+tools + pre-warm
│   ├── routing.py             # heuristic → cheap/frontier + fallback
│   ├── concurrency.py         # parallel read-only tools
│   ├── checkpointer.py
│   └── graph/                 # LangGraph specialist + HITL interrupt
├── scripts/prove_kill_resume.py
├── scripts/bench_routing.py
└── .env.example
```

## Cost / latency before & after

Relative **cost units** (not billed USD) — frontier = 3.0 / 1k tokens, cheap = 0.15 / 1k. Same prompt/completion token budget per call.

| Sample | Heuristic | Tier | Before (all frontier) | After (routed) | Savings |
|---|---|---|---|---|---|
| customs (HE/CN) | clear_false_positive | cheap | 2.259 | 0.113 | **95%** |
| cold_chain | uncertain | frontier | 2.259 | 2.259 | 0% |
| reroute_demo | high_stakes_reroute | frontier | 2.259 | 2.259 | 0% |
| routine XL | clear_routine | cheap | 2.259 | 0.113 | **95%** |

Average savings on this mix ≈ **47.5%** vs always-frontier (regenerate with `py -3 scripts/bench_routing.py`).

**Concurrency:** `GET /bench/concurrency?simulate_tool_ms=50` (fixture I/O is near-instant, so the bench adds optional per-tool latency). Measured ≈ **1.97×** speedup (seq ~106 ms → wall ~54 ms for two 50 ms tools).

**Caching:** `POST /prewarm` loads the stable system+tools prefix. OpenRouter cache hits depend on upstream model support; we always attach `cache_control` when the wire format allows and log usage.

## API sketch

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness + cache/routing config |
| POST | `/prewarm` | Cache pre-warm |
| POST | `/triage` | Start triage (`thread_id` + event) |
| POST | `/triage/sample` | Built-in samples |
| GET | `/triage/{thread_id}` | Checkpoint state |
| POST | `/triage/{thread_id}/resume` | HITL decision |
| POST | `/triage/stream` | SSE partials + final validated result |
| GET | `/bench/concurrency` | Parallel tool timing |

## Env

See [`.env.example`](.env.example). Reuses track-root `OPENROUTER_API_KEY`. Set `OPENROUTER_MODEL_CHEAP` / `OPENROUTER_MODEL_FRONTIER` for live routing.
