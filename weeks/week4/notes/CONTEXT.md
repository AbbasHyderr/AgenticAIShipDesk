# Week 4 context

Curriculum: AI Agent Engineering — Developer Track, Week 4 (deployment, cost/latency, capstone).

Domain: ship the multi-carrier shipment-monitoring system — containerized, CI-gated on Week 3 evals, cost-optimized, portfolio-documented.

Full extract: [`../docs/curriculum/week4.md`](../docs/curriculum/week4.md)

## Phases

**Implementation tracker:** [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md)

| Phase | Scope | Status |
|---|---|---|
| **1 — Deploy & Optimize** | Theory (4.1) + Build 8 containerize / cache / route / parallelize (4.2) | Done — see `week4-deploy/` |
| **2 — Ship & Capstone** | Build 9 CI/CD (4.3) + capstone (4.4) + decision framework & checkpoint (4.5–4.6) | Done — see `shipment-monitoring-agents/` |

## Provider note (local override)

This track uses **OpenRouter** (same as Weeks 1–3): `OPENROUTER_API_KEY` + optional `OPENROUTER_MODEL` in the track-root `.env`.

Curriculum samples that mention Anthropic prompt caching / Claude model IDs should be adapted:

| Curriculum default | This track |
|---|---|
| Claude `cache_control: ephemeral` + pre-warm | Use OpenRouter models that support provider caching where available; otherwise document “stable system+tools prefix + measured token deltas” as the lab stand-in and note cache API gaps |
| Cheap vs frontier Claude models | Two OpenRouter model IDs (e.g. free/small vs paid frontier) via `OPENROUTER_MODEL_CHEAP` / `OPENROUTER_MODEL_FRONTIER` (add when implementing) |
| Optional second provider key | Optional; routing can stay OpenRouter-only with two model IDs |
| Langfuse self-host in Compose | Langfuse Cloud free tier if Docker Desktop is unavailable (same as Week 3) |
| Postgres for checkpoints | Prefer Postgres in Compose; SQLite fallback OK if Docker blocked (Week 2 pattern) |

Reuse:

- Week 1 tools/fixtures + `TriageResult`
- Week 2 LangGraph (preferred for HITL durability) or CrewAI Flow — pick one and defend in `ARCHITECTURE.md`
- Week 2 MCP server (ingest + tools)
- Week 3 golden cases / trajectory tests / OTel + `week3/SECURITY_REVIEW.md`

---

## Phase 1A — Theory (done)

**Curriculum:** 4.1 · **~3 hrs**

### Restated (own words)

**Deployment follows state.** A one-shot tool-calling agent can die after the response — serverless is fine. Our Week 2 graph parks on a human interrupt for `recommend_reroute`, possibly for hours. The *process* can vanish; the *checkpoint* in Postgres/SQLite must not. Containers should treat the local disk as ephemeral and reload from that external store on every cold start.

**Agent CI/CD ≠ unit CI.** One green trace is noise. Promote with scored distributions: **shadow** (fork traffic / golden replay, no user impact) → **canary** (1–5% real traffic) → **percentage** → **full**. Put routing/guardrail metadata on the same spans as eval scores so promotion is evidence-based against the Week 3 suite.

**Cost/latency levers (reach for in this order)**

1. **Prompt caching** — stable system prompt + tool defs across a triage session; pre-warm on deploy so the first real request is not a cold cache-write.
2. **Model routing** — cheap heuristic pre-classifier → cheap model for clear false positives; frontier for uncertainty / `recommend_reroute` / prior HITL; always an *explicit* fallback (never a silent wrong-model swap).
3. **Concurrency** — parallelize read-only tools (`get_shipment_history`, `check_customs_calendar`); keep stateful writes sequential.
4. **Streaming** — stream partial reasoning for perceived latency; do not act on `TriageResult` until the full object validates.

### Build 8 plan (this codebase)

| Lever | Where in `week4-deploy/` | Measurement |
|---|---|---|
| Caching | `app/caching.py` + `/prewarm` | Stable prefix marked; token/usage fields logged; note OpenRouter cache gaps |
| Routing | `app/routing.py` | Cheap vs frontier model IDs; before/after estimated cost in README |
| Concurrency | `app/concurrency.py` | Parallel read-only tool wall-clock vs sequential |
| Streaming | `app/main.py` `GET/POST …/stream` | SSE partial tokens; final event is validated JSON |
| Durability | Postgres in Compose + LangGraph checkpointer | Kill mid-HITL → resume on fresh container |

---

## Phase 1B — Build 8 (done)

**Note:** Docker Desktop was not running on the implementer’s machine at verify time; SQLite checkpointer + `scripts/prove_kill_resume.py` and local uvicorn proved durability and APIs. Compose files are ready — `docker compose up --build` when the engine is available.

**Curriculum:** 4.2 · **~4 hrs** · Target: `week4-deploy/`

```
week4-deploy/
├── Dockerfile
├── docker-compose.yml     # app + postgres (+ langfuse optional)
├── app/
│   ├── main.py            # FastAPI + streaming
│   ├── routing.py
│   ├── caching.py
│   └── concurrency.py
└── .env.example
```

### Build checklist

- [x] Container resource limits + ephemeral filesystem
- [x] Checkpoints externalized; kill container mid-HITL → resume on fresh container
- [x] `caching.py` — mark stable prompt/tools; pre-warm on deploy if provider supports it
- [x] `routing.py` — heuristic pre-classifier → cheap model; escalate on uncertainty / `recommend_reroute` / prior human review; explicit fallback chain
- [x] `concurrency.py` — parallelize read-only tool calls only
- [x] Before/after token or latency numbers captured for README

### Phase 1B done when

Compose (or documented fallback) runs; kill-and-resume proven; at least one cost lever measured.

---

## Phase 3 — Build 9 (done)

**Curriculum:** 4.3 · **~4 hrs**

Shipped in `shipment-monitoring-agents/.github/workflows/` and track-root `.github/workflows/capstone-*.yml`:

1. Schema tests (`tests/schema/`)
2. Trajectory + `run_evals.py` offline regression (≥25 goldens)
3. `scripts/redteam_scan.py` injection refuse gate
4. Shadow replay job + `infra/RUNBOOK.md` shadow → canary → full

### Phase 3 done when

Merge is blocked on eval/red-team failure; shadow promotion path is documented — **met**.

---

## Phase 4 — Capstone (done)

**Curriculum:** 4.4 · **~8 hrs** · Target: `shipment-monitoring-agents/`

All eight functional requirements and docs bar are in the capstone README / ARCHITECTURE / SECURITY_REVIEW. Golden set expanded to **27** cases.

---

## Phase 5 — Decision framework & checkpoint (done)

**Curriculum:** 4.5–4.6 · **~2 hrs**

Five-question framework + LangGraph vs CrewAI application + 4.6 self-assessment: `shipment-monitoring-agents/ARCHITECTURE.md`.

---

## What we will adapt (Python + OpenRouter track)

- Prompt caching → OpenRouter/provider-supported cache or documented prefix + token measurement stand-in
- Model routing → two OpenRouter model IDs + explicit fallback (not Anthropic-only)
- Orchestration core → Week 2 **LangGraph** (default recommendation for durable HITL) unless you defend Flow in `ARCHITECTURE.md`
- Observability → reuse Week 3 OTel; Langfuse Cloud if Compose self-host blocked
- CI regression → reuse `week3-evals/run_evals.py` offline gate + expand to ≥25 goldens in the capstone repo
- Security → start from `week3/SECURITY_REVIEW.md`; update for container, CI secrets, and any new notify/exfil paths
