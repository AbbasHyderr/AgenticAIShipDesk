# Week 4 — Deployment, Cost/Latency Optimization & Capstone

**Track adaptation:** Python + OpenRouter (same as Weeks 1–3). Claude-specific cache APIs and model IDs map to OpenRouter equivalents where possible — see [`CONTEXT.md`](CONTEXT.md).

Full curriculum extract: [`../docs/curriculum/week4.md`](../docs/curriculum/week4.md)

## What this week produces

| Artifact | Role | Status |
|---|---|---|
| [`CONTEXT.md`](CONTEXT.md) | Phase notes, OpenRouter adaptations, done-when checklists | Done |
| [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) | Two-phase checklist tracker | Phase 1 + 2 done |
| [`../deploy/`](../deploy/) | Build 8 — FastAPI + Docker + caching / routing / concurrency | Done (SQLite verified; Compose ready) |
| Capstone [`../capstone/`](../capstone/) | Deployed, CI-gated, portfolio-ready system | Done |
| Updated `SECURITY_REVIEW.md` | Week 3 review extended for deploy/CI surfaces | Capstone copy updated |
| `ARCHITECTURE.md` (in capstone) | Framework choice + five-question decision framework | Done |

Domain: multi-carrier shipment exception triage, end to end — MCP ingest → supervisor → specialist → durable HITL → OTel traces → eval-gated CI → container with kill-and-resume.

## Carry-in from Weeks 1–3

| Week | Reuse |
|---|---|
| 1 | Fixtures, tools, `TriageResult`, raw-loop fluency |
| 2 | LangGraph HITL graph (or CrewAI Flow), MCP server |
| 3 | ≥22 golden cases, trajectory tests, OTel/Langfuse, `SECURITY_REVIEW.md` |

## Phase map

**Status tracker:** [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) (checkboxes for every deliverable).

| Phase | Hrs | Focus |
|---|---|---|
| **1 — Deploy & Optimize** | ~7 | Theory (4.1) + Build 8 `week4-deploy/` (4.2) — **Done** |
| **2 — Ship & Capstone** | ~14 | Build 9 CI/CD (4.3) + capstone (4.4) + decision framework & checkpoint (4.5–4.6) — **Done** |

## Capstone functional bar (preview)

1. MCP ingest (EDI-214-style events)
2. ≥3 carrier specialists via supervisor
3. Schema-validated `TriageResult`
4. Durable `recommend_reroute` HITL
5. Propagated `trace_id` end-to-end
6. CI blocks merge on schema / trajectory / regression / red-team failure
7. Container + externalized state; kill-and-resume proven
8. ≥1 cost optimization with before/after numbers in README

## Suggested start

1. Read Phase 1 theory in the curriculum extract + mark Phase 1 notes in `CONTEXT.md`.
2. Scaffold `week4-deploy/` from the Build 8 layout (FastAPI + Compose + routing/caching stubs).
3. Prefer **LangGraph** as the capstone graph unless you explicitly defend CrewAI Flow in `ARCHITECTURE.md` (Week 2 ranking already favored LangGraph for durable HITL).

**Ready to implement?** Switch to Agent mode and ask to start **Phase 1 (Deploy & Optimize)** — or open [`IMPLEMENTATION_STATUS.md`](IMPLEMENTATION_STATUS.md) and work the checklists.
