# Week 2 Phase 2 — LangGraph multi-carrier triage

Supervisor (deterministic code) → DHL / Maersk / regional specialist → HITL interrupt when `recommended_action == recommend_reroute`. Checkpoints land in Postgres so pause/resume survives a process restart.

## Setup

```powershell
cd c:\AI-Agent-Track\week2-langgraph
py -3 -m pip install -r requirements.txt
# Live runs: set OPENROUTER_API_KEY in the track-root .env
```

**Checkpointers**

| Flag | When to use |
|---|---|
| `--checkpointer sqlite` | Local durable file (`checkpoints.db`) — works without Docker |
| `--checkpointer postgres` | Curriculum default — needs `docker compose up -d` (Docker Desktop) |
| `--checkpointer memory` | Ephemeral only — **not** a durability proof |

`DATABASE_URL` default: `postgresql://agent:agent@localhost:5432/agentdb`

## Run (offline heuristics — no OpenRouter required)

```powershell
# Ordinary customs false-positive path (no interrupt)
py -3 main.py --checkpointer sqlite run --sample customs --thread t-customs --offline

# Force recommend_reroute → graph pauses at human_approval
py -3 main.py --checkpointer sqlite run --sample reroute_demo --thread t-hitl --offline
```

When interrupted, resume **in a new process** with the same `--thread`:

```powershell
py -3 main.py --checkpointer sqlite resume --thread t-hitl --decision approved
# or
py -3 main.py --checkpointer sqlite resume --thread t-hitl --decision rejected
```

Inspect checkpoint:

```powershell
py -3 main.py --checkpointer sqlite state --thread t-hitl
```

### Durability proof (the Phase 2 lesson)

1. `py -3 main.py --checkpointer sqlite run --sample reroute_demo --thread t-durable --offline` → interrupted  
2. Close that terminal / kill the Python process  
3. `py -3 main.py --checkpointer sqlite resume --thread t-durable --decision approved`  
4. Confirm `human_decision: approved` and `STATUS: completed`

Same flow with `--checkpointer postgres` after `docker compose up -d` when Docker Desktop is available.

If step 3 only works with `--checkpointer memory`, durability is **not** done.

## Live OpenRouter specialists

Omit `--offline` (and set `OPENROUTER_API_KEY`). Each carrier node runs a scoped ReAct loop with Week 1 tools + `submit_triage_result`.

```powershell
py -3 main.py run --sample cold_chain --thread t-cc
```

## Graph shape

```
START → route → (dhl | maersk | regional) → human_approval → END
```

- `route_to_carrier` is pure code on `event.carrier`
- Carrier nodes reuse `week1-raw-loop/python` tools/fixtures
- `human_approval` calls `interrupt(...)` only for `recommend_reroute`
