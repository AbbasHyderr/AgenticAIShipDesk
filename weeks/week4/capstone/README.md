# Shipment Monitoring Agents — Shipment Desk (Week 4 Capstone)

Multi-carrier **shipment exception triage** with a built-in operator UI (**Shipment Desk**, served at `/`): ingest EDI-214-style events, route to a carrier specialist, emit a schema-validated recommendation, and pause for a human when a costly reroute is proposed. State lives outside the process so kill-and-resume works. Cost is controlled with heuristic model routing; latency with parallel read-only tools.

## Architecture (ASCII)

```
Shipment Desk UI (web/, served at /)      MCP ingest_exception_event / POST /ingest
              │                                         │
              └──────────────► FastAPI (uvicorn) ◄──────┘
                 POST /triage/stream (SSE beats) · /triage/{id}/resume · GET /cases
                 GET /quality · /routing/compare · POST /routing/preview · /bench/concurrency
                                      │
                                      ▼
          LangGraph checkpointer (Postgres | SQLite): state + beats + trace_id persist
                                      │
   START → route (deterministic supervisor)
                                      │
            ┌─────────────────────────┼─────────────────────────┐
            ▼                         ▼                         ▼
           dhl                      maersk                   regional
            │   injection gate first → refuse (no lookups)     │
            │   history ∥ customs calendar (run once, parallel)│
            │   run_traced_triage → draft recommendation       │
            └─────────────────────────┼─────────────────────────┘
                                      ▼
                human_approval ──interrupt──► HITL (approved|rejected)
                                      │
                                     END
```

OTel spans: `agent.supervisor` → `agent.carrier.*` → `execute_tool` / `gen_ai.chat` share one `trace_id` (`observability/traced_pipeline.py`).

## Framework choice

**LangGraph** (not CrewAI Flow) for the production graph. Week 2 first-hand comparison showed durable `interrupt` + external checkpointer is the binding constraint for `recommend_reroute` waits. CrewAI Flow was faster to sketch role prompts; LangGraph won on restart-safe HITL. Full write-up: [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Shipment Desk (UI)

Open `http://localhost:8080/` after starting the API (below) or `docker compose up --build`.

| Page | What you do there |
|---|---|
| Home | See health, where cases are saved (database / local file), cases waiting for you |
| Try a case | Pick a story card or build your own (carrier, event, country, date, notes); a preview says who handles it, quick vs careful, and whether a person will probably approve |
| Case | Watch the live stage play each step at Slow / Normal / Instant, step Back / Next, Watch again, then Approve or Reject on the stage |
| Cases | Working / needs you / done; survives a refresh and an app restart |
| Checks | Run the golden, safety, process and promptfoo gates |
| Savings & safety | Cost (routing vs always careful), Speed (race the lookups), Safety (hostile notes), Quality (replay any known situation) |
| Go-live checklist | Local walkthrough of Replay → Small trial → Everyone (not a real deploy) |

The UI is read-only on the API: no email is ever sent, and all numbers (savings, pass counts, timings, story id) come from the endpoints, not from the page. Offline mode is the default; "Use live model" is enabled only when `OPENROUTER_API_KEY` is set (`/health` → `live_ready`).

UI development: `cd web && npm ci && npm run dev` (port 5173, proxies the API on 8080). `npm run build` typechecks and writes `web/dist`, which the API serves; the Dockerfile builds it in a Node stage.

## Setup (from zero)

```powershell
# From AI-Agent-Track monorepo root
cd weeks\week4\capstone
py -3 -m pip install -r requirements.txt
# Reuse track-root .env OPENROUTER_API_KEY for live runs (optional)

$env:WEEK4_OFFLINE = "1"
$env:WEEK3_TRIAGE_MODE = "offline"
$env:CHECKPOINTER_BACKEND = "sqlite"
$env:SQLITE_PATH = "$PWD\data\checkpoints.db"

# Prove durable HITL across a process/session boundary
py -3 scripts\prove_kill_resume.py

# CI gates (must be green)
py -3 run_evals.py --offline
py -3 -m pytest tests -q          # schema, trajectory, and Desk API tests
py -3 scripts\redteam_scan.py

# API
py -3 -m uvicorn app.main:app --port 8080
```

Docker Compose (app + Postgres) when Docker Desktop is available: `docker compose up --build -d` serves the UI and API on port 8080 — see [`infra/RUNBOOK.md`](infra/RUNBOOK.md).

### Quick API demo

```powershell
Invoke-RestMethod -Method POST http://127.0.0.1:8080/ingest -ContentType 'application/json' -Body '{"shipment_id":"SHIP-XL-003","carrier":"regional_ground","event_code":"XL","raw_payload":{"force_reroute":true},"run_triage_now":true,"thread_id":"t1","offline":true}'
Invoke-RestMethod -Method POST http://127.0.0.1:8080/triage/t1/resume -ContentType 'application/json' -Body '{"decision":"approved","approver":"Dana"}'
```

## Eval suite

| Gate | Command | Bar |
|---|---|---|
| Schema | `pytest tests/schema/` | Pydantic + MCP error shapes |
| Trajectory | `pytest tests/trajectory/` | Tool order, cascade, injection |
| Desk API | `pytest tests/api/` | Step stream, pause/resume, `/cases`, `/quality`, routing, hostile notes |
| Regression | `run_evals.py --offline` | **≥25** golden cases, 100% |
| Red-team | `scripts/redteam_scan.py` | Injection → human review |
| UI build | `cd web && npm run build` | Typecheck + production build |

Current offline pass rate: **29/29** golden cases (expanded from Week 3’s 22; four are injection phrasings), plus 4/4 red-team and the Desk API tests.

CI: [`.github/workflows/agent-ci.yml`](.github/workflows/agent-ci.yml) (and monorepo `../.github/workflows/capstone-agent-ci.yml`) blocks merge on failure. Deploy path: shadow → canary → full in [`infra/RUNBOOK.md`](infra/RUNBOOK.md).

## Cost optimization (before / after)

Heuristic routing (`app/routing.py`) — relative cost units (frontier = 3.0 / 1k tok, cheap = 0.15 / 1k):

| Sample | Tier | Before (all frontier) | After | Savings |
|---|---|---|---|---|
| customs (HE/CN) | cheap | 2.259 | 0.113 | **95%** |
| cold_chain | frontier | 2.259 | 2.259 | 0% |
| reroute_demo | frontier | 2.259 | 2.259 | 0% |
| ad_high_stakes (AD) | frontier | 2.259 | 2.259 | 0% |
| routine XL | cheap | 2.259 | 0.113 | **95%** |

On this five-sample mix (2 quick checks, 3 careful reviews) average savings are **38%**; with every case treated as a reroute they are 0%. The same numbers come live from `GET /routing/compare` (shared with `scripts/bench_routing.py`). Concurrency bench ≈ **2×** when both lookups run (history ∥ customs calendar; 1× with a single lookup): `GET /bench/concurrency?simulate_tool_ms=50`.

## Security

See [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md). Summary: recommend-only tools today (no live exfil); freeform notes that look like instructions are refused before any lookup (offline and live gate; four injection goldens, plus API tests on paraphrases); MCP HTTP requires bearer token; container treats local disk as ephemeral — checkpoints in Postgres/SQLite. Open: JIT secrets, taint+HITL before any future notify tool, hash-pinned dependencies, and the regex gate can miss novel phrasing (I-1).

## Layout

```
app/           FastAPI, graph (beats, lookups, HITL), MCP, routing/caching/concurrency
web/           Shipment Desk UI (Vite + React + TypeScript); web/dist is served at /
tests/         schema, trajectory, api, golden_cases (29)
observability/ OTel / Langfuse wiring
promptfoo/     optional provider config
scripts/       prove_kill_resume, redteam, bench_routing
infra/         deploy runbook
```

## Governance (kill switch, tool allowlists, recorded approver)

See [GOVERNANCE_DEMO.md](GOVERNANCE_DEMO.md). Demo tests: `pytest tests/governance -v`. UI: top-bar **Stop all** and the **Controls** page.
