# Week 4 — Deployment, Cost/Latency Optimization & Capstone

Versions/pricing this week is validated against: Claude prompt caching pricing and workspace-level cache isolation (effective Feb 5, 2026) per platform.claude.com/docs/en/build-with-claude/prompt-caching; LangSmith Deployment (renamed from “LangGraph Platform,” Oct 2025) pricing tiers; confirm current pricing before budgeting your own deployment, as usage-based pricing pages change more often than API surfaces.

**This track:** Python + OpenRouter (same as Weeks 1–3). Claude-specific cache APIs become OpenRouter/provider equivalents where possible; model routing uses cheap vs frontier model IDs on OpenRouter. See [`week4/CONTEXT.md`](week4/CONTEXT.md) · overview [`week4/README.md`](week4/README.md).

Domain thread: ship the multi-carrier shipment-monitoring system — containerized, CI-gated on Week 3 evals, cost-optimized, portfolio-documented. Builds on Weeks 1–3 tools, LangGraph/Flow, MCP, evals, observability, and `SECURITY_REVIEW.md`.

## Phases (this track)

Week 4 is executed as **two implementation phases**. Track progress in [`week4/IMPLEMENTATION_STATUS.md`](week4/IMPLEMENTATION_STATUS.md).

| Phase | Scope | Curriculum | Hrs | Status |
|---|---|---|---|---|
| **1 — Deploy & Optimize** | Theory + Build 8 (containerize; caching, routing, concurrency) | 4.1–4.2 | ~7 | Done — `week4-deploy/` · tracker `week4/IMPLEMENTATION_STATUS.md` |
| **2 — Ship & Capstone** | Build 9 CI/CD + full system + decision framework + checkpoint | 4.3–4.6 | ~14 | Done — `weeks/week4/capstone/` (incl. Shipment Desk UI) · tracker `week4/IMPLEMENTATION_STATUS.md` |

**Total ≈19–21 hrs** (same as the day-by-day plan below).

Curriculum sections 4.1–4.6 below remain the detailed source of truth; the two phases above are the execution/tracking grouping.

## Day-by-day mapping

| Day | Phase | Focus |
|---|---|---|
| 1 | Phase 1 | Theory: deployment models, CI/CD gating, cost/latency techniques (4.1) |
| 2 | Phase 1 | Build 8 — containerize + deploy; caching, routing, concurrency (4.2) |
| 3 | Phase 2 | Build 9 — CI/CD pipeline with eval-gated rollout (4.3) |
| 4–5 | Phase 2 | Capstone + decision framework + final checkpoint (4.4–4.6) |

---

# Phase 1 — Theory: Deployment & Cost/Latency

**Status:** Not started · **~3 hrs** · Section 4.1 · Notes: [`week4/CONTEXT.md`](week4/CONTEXT.md)

## 4.1 Theory: Deployment Models and Cost/Latency Techniques

Deployment shape follows **state**, not preference. A stateless, single-turn tool-calling agent fits serverless (Lambda, Vercel Functions) fine. Your Week 2 system does not: it has long-lived interrupts (a human might approve a reroute hours later), so it needs either:

- a long-running process with durable checkpointing (what you built with PostgresSaver / SQLite), or
- a serverless architecture that externalizes all state to Postgres/Redis and treats every invocation as a fresh cold start reconnecting to that state.

The **checkpoint is the actual unit of durability**, not the process. Anthropic’s Agent SDK hosting guidance is explicit: default local disk/session state is lost on restart/scale-down, so resumable sessions need a SessionStore adapter to durable storage; containers should run with process isolation, resource limits, network control, and ephemeral filesystems (platform.claude.com/docs/en/agent-sdk/secure-deployment).

### CI/CD for agents ≠ CI for deterministic code

A single passing trace proves nothing about a non-deterministic system — you need **scored distributions** over real or replayed traffic, not a single green checkmark.

2026 rollout pattern (widely echoed; e.g. futureagi.com/blog/agent-rollout-strategies-2026):

1. **Shadow** — fork live (or replayed) traffic to the candidate version; score both with a shared correlation ID; no user-facing impact.
2. **Canary** — 1–5% of real traffic, stratified by tenant/carrier.
3. **Percentage rollout** → **full**.

Eval scores should land on the same trace/span as the routing decision (e.g. headers like `x-agentcc-routing-strategy`, `x-agentcc-guardrail-triggered`) so a promotion decision is evidence-based against your Week 3 eval suite, not a vibe check.

### Cost/latency levers (reach for in this order)

1. **Prompt caching** — cache writes cost 1.25× base input (5-min TTL) or 2× (1-hour TTL); cache reads cost 0.1× base input (~90% discount). Default TTL 5 minutes, refreshed free on each hit. New as of Feb 2026: cache pre-warming (`max_tokens: 0` to load system prompt/tools before real traffic) and beta cache diagnostics. Minimum cacheable length varies by model. Important 2026 change: cache isolation moved from org-level to workspace-level on Claude API/AWS/Microsoft Foundry as of Feb 5, 2026 (Bedrock/Google Cloud remain org-level). Full pricing: platform.claude.com/docs/en/build-with-claude/prompt-caching. *OpenRouter track: use provider-supported cache headers / model IDs that advertise caching; document what actually works for your chosen models.*

2. **Model routing / fallback** — route routine triage (clear false positive / clear genuine exception) to a cheaper/faster model; escalate ambiguous or high-stakes cases (`recommend_reroute`) to a frontier model. Teams report 40–85% bill reduction with tuned routing, commonly targeting ~80% cheap / 20% frontier. Always implement **explicit fallback chains** (never silently degrade to a mismatched model on a provider outage).

3. **Concurrency** — read-only tool calls (`get_shipment_history`, `check_customs_calendar`) can run in parallel within a turn; stateful writes must run sequentially. Subagent fan-out has independent context windows (default parallelism ~10) — but each subagent summary returns into the coordinator’s context, so large fan-out can reconsume the context budget you were trying to protect. Parallel execution often cuts wall-clock 60–80% for genuinely independent tasks.

4. **Streaming** — stream partial triage reasoning to a human-review UI for perceived latency; the structured final `TriageResult` cannot be acted on until the full object validates.

### Phase 1 done when

You can explain why Week 2 HITL forces durable external state, name the shadow→canary→full pattern, and order the four cost/latency levers with one concrete plan for this codebase.

---

# Phase 2 — Build 8: Containerize, Cache, Route, Parallelize

**Status:** Not started · **~4 hrs** · Section 4.2 · Target repo: [`week4-deploy/`](week4-deploy/) (create when implementing)

## 4.2 Hands-On Build 8 — Containerize, Cache, Route, Parallelize

Repo structure:

```
week4-deploy/
├── Dockerfile
├── docker-compose.yml          # app + postgres + langfuse (from Week 3)
├── app/
│   ├── main.py                 # FastAPI entrypoint, streaming endpoint
│   ├── routing.py              # model-routing / fallback logic
│   ├── caching.py              # cache-control / pre-warm
│   └── concurrency.py          # parallel tool-call orchestration
└── .env.example
```

### Caching (`app/caching.py`)

- Mark the stable, repeated part of every request (system prompt + tool definitions) with cache controls so they are cached across calls within a triage session. Confirm current minimum-token thresholds per model before assuming a short system prompt is cacheable.
- Implement a pre-warm call (`max_tokens=0`) triggered on deploy/scale-up so the **first** real request does not eat the cache-write latency penalty.

### Routing (`app/routing.py`)

Implement a router that sends “routine” events (based on a **cheap heuristic pre-classifier**, not a full model call) to a smaller/faster model, and escalates to the frontier model when:

- the pre-classifier is uncertain, **or**
- the recommended action would be `recommend_reroute`, **or**
- a prior attempt at this `shipment_id` already needed human review.

Always implement an explicit fallback (e.g. frontier timeout/error → documented degraded mode, never a silent wrong-model swap).

### Container + durability proof

Containerize with resource limits and an ephemeral filesystem (mirroring Anthropic secure-deployment guidance from 4.1). Wire checkpoint / SessionStore to Postgres so a container restart mid-interrupt does not lose state — prove this the same way you proved LangGraph checkpoint durability in Week 2: **kill the container and resume from a fresh one**.

### Phase 2 done when

- App runs under Docker Compose with externalized Postgres (or documented SQLite fallback if Docker Desktop blocked)
- Kill-and-resume mid-HITL works on a fresh container
- At least one of caching or model routing is demonstrated with measurable before/after numbers

---

# Phase 3 — Build 9: CI/CD With Eval-Gated Rollout

**Status:** Not started · **~4 hrs** · Section 4.3

## 4.3 Hands-On Build 9 — CI/CD With Eval-Gated Rollout

Example workflow skeleton:

```yaml
# .github/workflows/agent-ci.yml
name: agent-ci
on: [pull_request]
jobs:
  schema-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install -r requirements.txt
      - run: pytest tests/schema/ -v          # Week 1 Pydantic validation

  trajectory-and-regression-evals:
    needs: schema-tests
    runs-on: ubuntu-latest
    steps:
      - run: pytest deepeval/test_trajectory.py -v     # Week 3 Build 5
      - run: npx promptfoo eval -c promptfoo/promptfooconfig.yaml --fail-on-error
      # This track may also gate on: py -3 run_evals.py (week3-evals offline CI)

  security-scan:
    needs: schema-tests
    runs-on: ubuntu-latest
    steps:
      - run: npx promptfoo redteam run -c promptfoo/promptfooconfig.yaml
      # Fail the build if any red-team plugin finds a high-severity
      # finding SECURITY_REVIEW.md does not already document as accepted/mitigated.

  # Deploy job, gated on the above three, ships to a "shadow" environment first
  # (fork a sample of real/replayed traffic, score it, compare against current
  # production scores on the same golden set) before promoting to canary.
  # Replaying Week 3 golden cases through both versions and diffing scores is a
  # legitimate smaller-scale version of the same practice.
```

### Phase 3 done when

- PR pipeline runs schema + trajectory + regression (+ red-team) and **blocks merge on failure**
- A deploy path (even manual + documented) is gated on green CI and describes shadow → canary → full using golden-case replay if live traffic is unavailable

---

# Phase 4 — Capstone

**Status:** Not started · **~8 hrs** · Section 4.4 · Target: `shipment-monitoring-agents/`

## 4.4 Capstone — Deployed, Tested, Version-Controlled Shipment-Monitoring System

This is the deliverable: a real repository, structured and documented as though you were handing it to another engineer or putting it in a portfolio — not a one-off demo.

### Required repo structure

```
shipment-monitoring-agents/
├── README.md                    # architecture, setup, decisions — see below
├── SECURITY_REVIEW.md           # from Week 3, updated for the full system
├── ARCHITECTURE.md              # framework choice + why (Weeks 1–2 comparison evidence)
├── docker-compose.yml
├── Dockerfile
├── .github/workflows/
│   ├── agent-ci.yml
│   └── deploy.yml
├── app/
│   ├── graph/                   # Week 2 LangGraph (or CrewAI Flow — pick & defend)
│   ├── mcp_server/              # Week 2 custom MCP server
│   ├── routing.py, caching.py   # Week 4 cost/latency work
│   └── main.py
├── tests/
│   ├── schema/
│   ├── trajectory/              # DeepEval / pytest trajectory
│   └── golden_cases/            # 25+ cases, expanded from Week 3
├── promptfoo/
├── observability/
│   └── otel_config.py           # Week 3 Langfuse wiring
└── infra/
    └── (Terraform/Pulumi optional — documented manual runbook is acceptable)
```

### Functional requirements (must work end to end)

1. Ingest a shipment exception event (EDI-214-style: PU/DE/AR/DL/RT/HE/AD/XL at minimum HE/XL/AD plus a synthetic cold-chain-breach type) through your MCP server.
2. Route through a supervisor to the correct carrier specialist (minimum 3 carriers: DHL / Maersk / regional).
3. Produce a schema-validated `TriageResult` (Week 1 Pydantic model, extended if needed).
4. Gate any `recommend_reroute` behind a durable human-approval interrupt that survives process restart.
5. Log every decision as a Langfuse/OTel trace with propagated `trace_id` across supervisor → specialist → tool.
6. Pass a CI pipeline that runs schema tests, trajectory evals, regression evals, and a red-team scan on every PR, and blocks merge on failure.
7. Run in a container with externalized durable state (prove with kill-and-resume from 4.2).
8. Include at least one demonstrated cost-optimization technique (prompt caching or model routing) with before/after token-cost numbers in the README.

### README.md requirements (portfolio artifact)

Write as if a hiring engineer will read **only** this file:

- One-paragraph problem statement (reuse/trim engineering case from Weeks 1–2 — full context, not an assumption the reader has the curriculum)
- Architecture diagram or ASCII sketch of supervisor / specialist / MCP / human-approval flow
- Specific framework choice and why (your Week 1–2 comparison data, not marketing claims)
- Setup instructions a stranger could follow from zero
- Summary of the eval suite and current pass rate
- Link to / summary of `SECURITY_REVIEW.md` findings and remediation status
- Before/after cost numbers from requirement 8

### Phase 4 done when

All eight functional requirements work; README / ARCHITECTURE / updated SECURITY_REVIEW are hand-off quality.

---

# Phase 5 — Decision Framework & Final Checkpoint

**Status:** Not started · **~2 hrs** · Sections 4.5–4.6

## 4.5 Platform Comparison — A Decision Framework You Can Reuse

The frameworks named in this document will not be the frameworks you’re choosing between in a year. What should survive is the **evaluation framework** itself:

1. **State model fit** — cycles/branches/durable-resume → explicit graph; shallow tool-use loop → thin SDK.
2. **Control vs. velocity** — role-based abstractions prototype faster and cost more tokens with less determinism; explicit orchestration costs more setup and buys control/reproducibility.
3. **Durability requirements** — if anything must survive a crash or multi-hour HITL wait, checkpointing is not optional — verify round-trip through a restart (as in Week 2).
4. **Ecosystem maturity signals (check fresh)** — issue velocity, semver/breaking-change discipline, production-support story (enterprise tier / SLA / managed hosting vs community-only).
5. **Protocol-level interop** — native MCP and/or A2A vs proprietary tool lock-in. Increasingly the right tiebreaker: your Week 2 tool server stays portable.

Apply this five-question framework the next time a new framework launches, rather than re-reading a comparison article.

## 4.6 Final Checkpoint

You are at the target 6–7/10 level when you can:

- Stand up a new agent from zero using the raw loop (Python or TypeScript) without a framework as a crutch
- Choose correctly among Claude Agent SDK, LangGraph, CrewAI, and Microsoft Agent Framework for stated requirements, and defend the choice with **your** first-hand comparison data
- Build and secure a custom MCP server against multiple real clients
- Write evals that catch process failures, not just output failures
- Instrument and debug a multi-agent failure from a trace alone
- Produce a real security review grounded in current, cited incidents
- Ship the whole thing through a CI pipeline that gates on your own eval suite

Your capstone repository is the evidence — it should need no accompanying explanation to be understood by another senior engineer.

### Phase 5 done when

- Five-question decision framework written into `ARCHITECTURE.md` (or `week4/` notes) with your LangGraph vs CrewAI choice applied
- Final checkpoint self-assessment honestly marked against the list above

---

## Primary sources (Week 4 slice)

Deployment / cost: platform.claude.com/docs/en/agent-sdk/hosting · platform.claude.com/docs/en/agent-sdk/secure-deployment · docs.langchain.com/oss/python/langgraph/persistence · futureagi.com/blog/agent-rollout-strategies-2026 · platform.claude.com/docs/en/build-with-claude/prompt-caching · digitalapplied.com/blog/llm-model-routing-2026-cost-quality-optimization-engineering-guide · platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use

Domain: cleo.com/edi-transactions/edi-214 · group.dhl.com · newsroom.fedex.com · maersk.com/insights · alconedo.com/shipment-exception-management-process-steps

Note: framework APIs, pricing, and spec versions move quickly — re-check linked sources before relying on exact signatures or pricing in production.
