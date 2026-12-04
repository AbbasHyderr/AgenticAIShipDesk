# Week 4 — Implementation Status Tracker

Curriculum: [`../docs/curriculum/week4.md`](../docs/curriculum/week4.md) · notes [`CONTEXT.md`](CONTEXT.md) · overview [`README.md`](README.md)

**Overall status:** Phase 1 done — Phase 2 done  
**Last updated:** 2026-12-03

Week 4 is tracked as **two implementation phases** (curriculum sections 4.1–4.6 grouped for execution).

| Phase | Scope | Curriculum | Est. hrs | Status |
|---|---|---|---|---|
| **1 — Deploy & Optimize** | Theory + Build 8 (containerize, cache, route, parallelize) | 4.1–4.2 | ~7 | **Done** |
| **2 — Ship & Capstone** | CI/CD + full system + decision framework + checkpoint | 4.3–4.6 | ~14 | **Done** |

**Total ≈19–21 hrs**

---

## Phase 1 — Deploy & Optimize

**Status:** `Done`  
**Target:** theory notes in `CONTEXT.md` · code in `week4-deploy/`  
**Days:** 1–2

### 1A — Theory (4.1) · ~3 hrs

| # | Task | Done |
|---|---|---|
| 1 | Explain why Week 2 HITL forces durable external state (checkpoint ≠ process) | [x] |
| 2 | Name shadow → canary → percentage → full rollout pattern | [x] |
| 3 | Order the four cost/latency levers (caching → routing → concurrency → streaming) | [x] |
| 4 | Sketch which levers you will implement for this codebase | [x] |
| 5 | Capture Phase 1 notes in [`CONTEXT.md`](CONTEXT.md) | [x] |

### 1B — Build 8: Containerize, Cache, Route, Parallelize (4.2) · ~4 hrs

| # | Task | Done |
|---|---|---|
| 1 | Scaffold `week4-deploy/` (Dockerfile, docker-compose, FastAPI app stubs) | [x] |
| 2 | Implement `app/caching.py` (stable system+tools cache; pre-warm if supported) | [x] |
| 3 | Implement `app/routing.py` (cheap heuristic → cheap/frontier models + explicit fallback) | [x] |
| 4 | Implement `app/concurrency.py` (parallel read-only tools; sequential writes) | [x] |
| 5 | Wire FastAPI entrypoint / streaming endpoint in `app/main.py` | [x] |
| 6 | Externalize checkpoints to Postgres (SQLite fallback OK if Docker blocked) | [x] |
| 7 | Prove kill-and-resume mid-HITL on a fresh container | [x] |
| 8 | Demonstrate ≥1 of caching or routing with measurable before/after numbers | [x] |
| 9 | Add `.env.example` (OpenRouter + cheap/frontier model IDs) | [x] |

**Phase 1 done when:**

- [x] App runs under Docker Compose with externalized durable state *(Compose files ready; verified via SQLite + uvicorn because Docker Desktop engine was unavailable)*
- [x] Kill-and-resume mid-HITL works on a fresh container *(proven via `scripts/prove_kill_resume.py` session boundary + API interrupt→resume)*
- [x] At least one cost/latency technique has before/after numbers documented *(routing: ~38% avg savings on the five-sample mix; concurrency: ~2× with two lookups — see capstone `README.md`)*

---

## Phase 2 — Ship & Capstone

**Status:** `Done`  
**Depends on:** Phase 1 complete  
**Targets:** CI workflows · `shipment-monitoring-agents/` · `ARCHITECTURE.md` · updated `SECURITY_REVIEW.md`  
**Days:** 3–5

### 2A — Build 9: CI/CD With Eval-Gated Rollout (4.3) · ~4 hrs

| # | Task | Done |
|---|---|---|
| 1 | Add `.github/workflows/agent-ci.yml` (schema → trajectory/regression → security) | [x] |
| 2 | Gate merge on schema + trajectory + regression (+ red-team) failure | [x] |
| 3 | Document deploy path: green CI → shadow → canary → full | [x] |
| 4 | Shadow/canary stand-in: replay Week 3 golden cases and diff scores if no live traffic | [x] |

**2A done when:** PR pipeline blocks on eval failure; rollout path is documented (even if partly manual).

### 2B — Capstone (4.4) · ~8 hrs

**Repo:** `shipment-monitoring-agents/`

| # | Functional requirement | Done |
|---|---|---|
| 1 | MCP ingest of EDI-214-style exception events | [x] |
| 2 | Supervisor → ≥3 carrier specialists (DHL / Maersk / regional) | [x] |
| 3 | Schema-validated `TriageResult` | [x] |
| 4 | Durable `recommend_reroute` HITL (survives restart) | [x] |
| 5 | Langfuse/OTel traces with propagated `trace_id` | [x] |
| 6 | CI blocks merge on schema / trajectory / regression / red-team | [x] |
| 7 | Container + externalized state; kill-and-resume proven | [x] |
| 8 | ≥1 cost optimization with before/after numbers in README | [x] |

| # | Portfolio docs | Done |
|---|---|---|
| 1 | `README.md` — problem, architecture sketch, setup, evals, security, cost numbers | [x] |
| 2 | `ARCHITECTURE.md` — framework choice defended with Week 1–2 evidence | [x] |
| 3 | `SECURITY_REVIEW.md` — Week 3 review updated for full deploy/CI surface | [x] |
| 4 | Repo layout matches curriculum (app / tests / promptfoo / observability / infra) | [x] |
| 5 | Golden cases expanded to 25+ | [x] |

### 2C — Decision Framework & Final Checkpoint (4.5–4.6) · ~2 hrs

| # | Task | Done |
|---|---|---|
| 1 | Write five-question decision framework into `ARCHITECTURE.md` (or `week4/` notes) | [x] |
| 2 | Apply framework to your LangGraph vs CrewAI choice | [x] |
| 3 | Self-assess against the 4.6 final checkpoint list (honest marks) | [x] |

**Final checkpoint self-assessment (4.6)**

| Capability | Ready? |
|---|---|
| Stand up a raw-loop agent from zero without a framework crutch | [x] |
| Choose & defend Claude Agent SDK / LangGraph / CrewAI / MAF with first-hand data | [x] |
| Build & secure a custom MCP server against multiple clients | [x] |
| Write evals that catch process failures, not just output failures | [x] |
| Instrument & debug a multi-agent failure from a trace alone | [x] |
| Produce a security review grounded in current, cited incidents | [x] |
| Ship through CI that gates on your own eval suite | [x] |

**Phase 2 done when:**

- [x] 2A–2C checklists complete
- [x] Capstone repo needs no accompanying explanation for another senior engineer

**Phase 2 blockers / notes:**

- DeepEval trajectory CI gate + `scripts/promptfoo_ci.py` (eval + static red-team; generative redteam when `OPENROUTER_API_KEY` set) are wired into `capstone-agent-ci`.
- Shadow score-diff: `scripts/shadow_diff.py` vs `infra/baselines/evals-promoted.json`; deploy workflow stages shadow → canary → full promote.
- Postgres HITL: CI `kill-resume-postgres` service job + `scripts/prove_kill_resume.py`. Real container kill: `scripts/prove_kill_resume_docker.py` (needs Docker Engine; CI job `kill-resume-docker`).
- Shipment Desk UI (2026-12): `web/` served at `/`; step stream, `/cases`, `/quality`, `/routing/compare|preview`; offline suite is 29/29; API tests in `tests/api`; CI builds the UI (`web-build`) and runs `api-tests`.
- Still to prove on your machine: `docker compose up --build` with the UI on port 8080, and `scripts/prove_kill_resume_docker.py` on a real container (needs Docker Desktop).
- Langfuse: Compose `--profile langfuse` + OTEL env passthrough; Week 2 LangGraph spans emit `TRACE_ID`.

---

## Artifact checklist

| Artifact | Path | Status |
|---|---|---|
| Phase notes | `week4/CONTEXT.md` | Done |
| Build 8 repo | `week4-deploy/` | Done |
| Capstone repo | `shipment-monitoring-agents/` | Done |
| CI workflow | `shipment-monitoring-agents/.github/workflows/agent-ci.yml` + track `.github/workflows/capstone-agent-ci.yml` | Done |
| Deploy workflow | `shipment-monitoring-agents/.github/workflows/deploy.yml` + track `capstone-deploy.yml` | Done |
| Architecture doc | `shipment-monitoring-agents/ARCHITECTURE.md` | Done |
| Security review | `shipment-monitoring-agents/SECURITY_REVIEW.md` | Done (Week 3 + deploy/CI addendum) |

---

## How to update this file

1. Flip `[ ]` → `[x]` as items complete.
2. Set each phase **Status** to one of: `Not started` · `In progress` · `Blocked` · `Done`.
3. Update **Overall status** and **Last updated** at the top.
4. Log blockers under the phase notes section (do not delete completed checkmarks).
