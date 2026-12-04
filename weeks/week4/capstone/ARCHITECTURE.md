# Architecture — framework choice & decision framework

## Capstone stack

| Layer | Choice | Why |
|---|---|---|
| Orchestration | **LangGraph** StateGraph | Durable HITL interrupt + checkpointer |
| Ingest / tools | Custom **MCP** server + FastAPI mirror | Protocol-level interop; bearer auth on HTTP |
| Models | OpenRouter cheap + frontier IDs | Same key as Weeks 1–3; explicit fallback chain |
| State | Postgres (Compose) / SQLite (local) | Process ≠ checkpoint |
| Evals | Offline golden gate (≥25) + trajectory pytest | CI blocks on process failures |
| Observability | OpenTelemetry → console or Langfuse OTLP | One `trace_id` across hops |

## Shipment Desk (operator UI + step stream)

| Piece | Choice | Why |
|---|---|---|
| UI | Vite + React + TypeScript, no component library, served by FastAPI at `/` | One port, API stays the source of truth |
| Live stage | `POST /triage/stream` emits one SSE beat per graph step (accepted, specialist, lookups, recommendation, waiting, done); the run happens in a worker thread, not the HTTP request | A refresh never strands a case |
| Replay / restart | `beats` and `trace_id` are LangGraph state, so the checkpointer persists them; `GET /cases` merges the ingest store with checkpointer threads | No second database; waiting approvals survive a restart |
| Lookups | Run once, in parallel, before the decision, and the decision uses those results; skipped lookups are reported as not needed | The stage shows what really ran |
| Safety | Injection gate runs before any lookup; a refusal is a terminal state with no Approve/Reject | Hostile notes never reach tools |
| Numbers | `/quality`, `/routing/compare`, `/routing/preview`, `/bench/concurrency` | The UI never hardcodes percentages |

## Week 1–2 evidence (first-hand)

| Approach | Strength | Weakness for this domain |
|---|---|---|
| Week 1 raw loop | Full control, easy to teach | No durable pause; you rebuild HITL yourself |
| CrewAI / Flow | Fast role prompting, manager/specialist sketch | HITL durability weaker / more opaque for multi-hour waits |
| **LangGraph** | Explicit graph, `interrupt()`, Postgres/SQLite savers | More setup than a thin SDK loop |

Binding requirement: **`recommend_reroute` must survive process restart**. Week 2 kill-and-resume on LangGraph + checkpointer met that bar; CrewAI Flow did not displace it for the capstone.

## Five-question decision framework (reuse forever)

Apply these whenever a new agent framework appears — do not re-read marketing comparisons as gospel.

### 1. State model fit

Does the problem need cycles, branches, and **durable resume**, or a shallow tool-use loop?

- Cycles / branches / multi-hour HITL → **explicit graph** (LangGraph here).
- Shallow single-shot tool loop → thin SDK / raw loop is enough.

**Applied:** Shipment triage has supervisor branching (3 carriers) and HITL → graph.

### 2. Control vs velocity

Role abstractions prototype faster but cost tokens and determinism. Explicit orchestration costs setup and buys reproducibility.

**Applied:** We accepted LangGraph setup cost to keep routing deterministic (code supervisor) and evals stable offline.

### 3. Durability / HITL needs

If anything must survive a crash or long human wait, checkpointing is mandatory — verify with a real restart (not in-memory).

**Applied:** `scripts/prove_kill_resume.py` + Compose Postgres path; SQLite fallback when Docker is unavailable.

### 4. Ecosystem maturity (check fresh)

Issue velocity, semver discipline, production support / managed hosting vs community-only.

**Applied:** LangGraph checkpointers and LangChain ecosystem are production-used; we still pin versions in `requirements.txt` and re-check APIs each quarter.

### 5. Protocol-level interop

Native MCP / A2A vs proprietary tool lock-in.

**Applied:** Tools live behind our MCP server (`ingest_exception_event`, lookups, resources). The graph and FastAPI call the same policy layer; clients are not locked to one vendor SDK.

## Final checkpoint self-assessment (curriculum 4.6)

| Capability | Ready? | Evidence |
|---|---|---|
| Stand up a raw-loop agent from zero | Yes | `week1-raw-loop/python/agent.py` |
| Choose & defend framework with first-hand data | Yes | This file + Week 2 `COMPARISON.md` |
| Build & secure custom MCP (multi-client) | Yes | `app/mcp_server/` + bearer auth + structured errors |
| Evals that catch process failures | Yes | Trajectory tests + tool_order_prefix goldens |
| Debug multi-agent failure from a trace alone | Yes | `observability/inject_bug_demo.py` + shared `trace_id` |
| Security review with cited incidents | Yes | `SECURITY_REVIEW.md` (Week 3 + deploy/CI addendum) |
| CI gates on our eval suite | Yes | `.github/workflows/agent-ci.yml` / `capstone-agent-ci.yml` |

Honest gap: live OpenRouter paths still depend on free-tier flake; **offline gate is the merge bar**. Prompt-cache hit rates on OpenRouter remain provider-dependent — we measure prefix stability and document gaps rather than claim Anthropic-parity caching.
