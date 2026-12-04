# Week 2 context

Curriculum: Memory, multi-agent orchestration & MCP. Python + OpenRouter track (same provider as Week 1).

## Phases

| Phase | Scope | Status |
|---|---|---|
| 1 | Theory: memory + orchestration; multi-carrier case | Done |
| 2 | LangGraph multi-agent + Postgres HITL + OTel/Langfuse spans | Done — see `week2-langgraph/` |
| 3 | CrewAI Crew + Flow | Done — see `week2-crewai/` |
| 4 | MCP server + multi-client tests | Done — see `week2-mcp-server/` |
| 5 | Comparison, industry notes, checkpoint | Done — see `week2/README.md` |

Provider: reuse `OPENROUTER_API_KEY` from the track-root `.env`. Week 1 fixtures/tools (`SHIP-HE-001`, etc.) carry into carrier specialists.

---

## Phase 1 — Theory & engineering case (done)

### Three kinds of “memory” (do not conflate)

| Kind | What it is | Lifetime | Week 1 / Week 2 hook |
|---|---|---|---|
| **Context-window** | Current run’s messages + tool results | One `run_agent` / graph invoke | Week 1 flat `contents` list. Dies when the process ends. No compaction in our raw OpenRouter loop. |
| **Cross-run / long-term** | Facts across separate invocations | Days–months | e.g. “SHIP-HE-001 Lunar New Year hold was a false positive last month.” Not built in Week 1. Week 2: RedisStore-style or your own KV/vector store. |
| **Durable execution / checkpoints** | Graph position + state so a pause/crash can resume | Until thread completes or is purged | Not memory “about the world” — memory “where the workflow stopped.” Week 2 LangGraph + PostgresSaver. Needed for HITL on `recommend_reroute`. |

**Rule of thumb**

- Model forgot the last tool result mid-run → context-window problem.
- Model re-escalates a known holiday false positive next week → cross-run memory missing.
- Human approved a reroute after lunch and the process had restarted → need checkpoints, not a longer prompt.

### Orchestration patterns (simplest → richest)

1. **Sequential / pipeline** — A’s output → B. No routing policy.
2. **Supervisor** — one router (code or model) picks a specialist. LangChain 2026 guidance: prefer **deterministic / tool-calling routing you control** over opaque prebuilt supervisors when context per specialist matters. For carrier IDs we already have on the event (`dhl` / `maersk` / `regional_ground`), **code routing is enough** — don’t spend a model call.
3. **Swarm** — specialists hand off to each other (peer-to-peer). Useful when boundaries are fuzzy.
4. **Hierarchical / nested** — supervisor → subgraphs/swarms. In LangGraph this is graph composition.

**Week 2 target shape:** supervisor (code) → one of three carrier specialists → HITL if action is costly. Shared cross-run memory is a stretch goal on top; durable checkpoints are required for the HITL lesson.

### Engineering case — multi-carrier monitoring

Week 1 solved: **one** exception → tools → recommend.

Ops reality: many carriers at once, each with quirks (DHL `HE` near Lunar New Year ≠ Maersk cold-chain XL). So we need:

1. **Route** by `event.carrier` to a specialist with a carrier-specific system prompt and scoped tools.
2. **Share patterns** across carriers when useful (cross-run memory) — e.g. a regional holiday pattern learned on DHL informing another CN hold.
3. **Gate money moves** — anything like `recommend_reroute` pauses for human approval; resume must work after process restart (checkpoint).

```
ExceptionEvent
      │
      ▼
 ┌─────────┐
 │  route  │  (deterministic: carrier field → node)
 └────┬────┘
      ├──────────┬──────────┐
      ▼          ▼          ▼
    dhl       maersk    regional
      │          │          │
      └────┬─────┴────┬─────┘
           ▼          │
     triage_result    │
           │          │
           ▼          │
   human_approval ◄───┘
   (interrupt if recommend_reroute)
           │
           ▼
          END
```

Maps to Week 1 fixtures:

| Carrier | Fixture | Specialist focus |
|---|---|---|
| `dhl` | `SHIP-HE-001` | Customs / holiday false positives |
| `maersk` | `SHIP-CC-002` | Cold-chain breach |
| `regional_ground` | `SHIP-XL-003` | Missed scan / SLA |

### Self-check (Phase 1 gate)

- [x] Can name three memory kinds and give a failure mode for mixing them up
- [x] Can name four orchestration patterns; pick supervisor+code-route for this case
- [x] Can restate the multi-carrier case and sketch the graph above

### Carry into Phase 2

- Reuse Week 1 tools (`get_shipment_history`, `check_customs_calendar`) inside carrier nodes
- Reuse `TriageResult` shape from `week1-raw-loop/python/schemas.py`
- Implement `route_to_carrier` as **pure code**, not an LLM
- Prove HITL with kill-process + resume on same `thread_id`

---

## Phase 2 — LangGraph build (done)

Repo: `week2-langgraph/`

| Piece | Implementation |
|---|---|
| Routing | `graph/supervisor.py` — `route_to_carrier` maps `event.carrier` → node (no LLM) |
| Specialists | `graph/carrier_agents.py` — DHL / Maersk / regional; OpenRouter ReAct or `--offline` heuristics |
| HITL | `human_approval_node` → `interrupt` only when `recommend_reroute` |
| Checkpoints | `postgres` (Docker), `sqlite` (local durable file), or `memory` (ephemeral) |
| CLI | `main.py run|resume|state` |

How to prove durability (SQLite — no Docker required):

```powershell
cd week2-langgraph
py -3 -m pip install -r requirements.txt
py -3 main.py --checkpointer sqlite run --sample reroute_demo --thread t-durable --offline
# new shell / kill process, then:
py -3 main.py --checkpointer sqlite resume --thread t-durable --decision approved
```

With Docker Desktop: `docker compose up -d` then use `--checkpointer postgres`.

Details: `week2-langgraph/README.md`.

---

## Phase 3 — CrewAI rebuild (done)

Repo: `week2-crewai/`

| Piece | Role |
|---|---|
| `crew_version/` | Hierarchical Crew (manager + 3 specialists); live OpenRouter or `--offline` code route |
| `flow_version/` | Deterministic `@router` Flow; HITL pause/resume via `.flow_state/` |
| `COMPARISON.md` | Flow reached correctness bar with less ceremony than hierarchical Crew |

```powershell
cd week2-crewai
py -3 -m pip install -r requirements.txt
py -3 main.py crew --sample customs --offline
py -3 main.py flow --sample reroute_demo --thread t-hitl --offline
py -3 main.py flow-resume --thread t-hitl --decision approved
```

---

## Phase 4 — MCP server (done)

Repo: `week2-mcp-server/`

| Piece | Role |
|---|---|
| `server/tools.py` | `get_shipment_history`, `check_customs_calendar` |
| `server/resources.py` | `carrier://{carrier}/scorecard`, `carrier://list` |
| `server/auth.py` | HTTP bearer + `iss` teaching helper (no open HTTP) |
| `server/main.py` | `--transport stdio` or `http` |

```powershell
cd week2-mcp-server
py -3 -m pip install -e .
# set MCP_API_TOKEN in track-root .env
py -3 -m pytest -q
py -3 -m server.main --transport stdio
```

---

## Phase 5 — Comparison, industry notes, checkpoint (done)

Deliverable: [`README.md`](README.md)

- Firsthand platform table (LangGraph vs Crew vs Flow; SDK/MAF marked not built)
- Industry variations (retail / manufacturing / control tower)
- Checkpoint self-assessment (HITL durability met; cross-run memory not built)
- Re-demo commands for LangGraph, Flow, MCP

**Week 2 complete** for this Python + OpenRouter track. Next curriculum block: Week 3 (evals, observability, security).
