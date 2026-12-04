# Week 3 context

Curriculum: AI Agent Engineering — Developer Track, Week 3 (testing, evals, observability, security).

Domain: catch false-positive reroute cascades and injection before production. Same shipment-exception thread as Weeks 1–2; recommend-only agents unless a notify/exfil path is added for security exercises.

Full extract: [`../docs/curriculum/week3.md`](../docs/curriculum/week3.md)

## Phases

| Phase | Scope | Status |
|---|---|---|
| 1 | Theory + eval suite (promptfoo / DeepEval) + observability (OTel / Langfuse) + tooling comparison | Done — see `weeks/week3/evals/` |
| 2 | Security review (`SECURITY_REVIEW.md`) + industry notes + checkpoint | Done — see `week3/SECURITY_REVIEW.md` |

## Provider note (local override)

This track uses **OpenRouter** (same as Weeks 1–2): `OPENROUTER_API_KEY` + optional `OPENROUTER_MODEL` (default `openrouter/free`) in the track-root `.env`. Curriculum samples that mention Anthropic/Gemini should be wired to OpenRouter instead. Langfuse Cloud free tier is fine if Docker Desktop is unavailable (same constraint as Week 2 Postgres → SQLite).

Reuse:

- Week 1 tools/fixtures (`SHIP-HE-001`, cold-chain, missed scan) and `TriageResult`
- Week 2 LangGraph / Flow graph for multi-hop tracing
- Week 2 MCP server for supply-chain / auth audit in Phase 2

---

## Phase 1 — Evals & Observability (done)

**Curriculum:** 3.1–3.4, 3.6 · **~11 hrs** · Repo: [`evals/`](../evals/)

### Theory to internalize

**Testing pyramid for agents**

| Layer | Question | Cheap? |
|---|---|---|
| Schema / unit | Does `TriageResult` validate? MCP error shape correct? | Yes — every commit |
| Trajectory | Right tools, right order, right args — even if the answer luckily looks fine? | Medium |
| Outcome | Golden / LLM-judge: is the final structured output acceptable? | Medium–expensive |
| Adversarial / red-team | Injection, excessive agency, PII leak attempts | Targeted |

**Lethal trifecta** (Willison): private data + untrusted content + exfiltration path. Any two alone are safer; all three together is the danger zone. Our triage agent already has private shipment data; adding freeform carrier notes (untrusted) plus a notify/email tool (exfil) completes the trifecta — Phase 2 must treat that as real.

**Engineering case — false-positive reroute cascade**

1. Agent recommends reroute on a false-positive delay.
2. Reroute creates a new scan gap (off expected path).
3. Next event looks like a fresh exception → second reroute.

Evals + traces exist to catch this class before prod; security exists so an attacker / bad feed cannot induce it on purpose.

### Build 5 — Eval suite (target layout)

```
week3-evals/
├── promptfoo/
│   ├── promptfooconfig.yaml
│   └── golden_cases/          # ≥20 hand-labeled events + expected triage
├── deepeval/
│   ├── test_trajectory.py
│   └── conftest.py
└── run_evals.sh               # non-zero exit on any golden regression
```

Golden-case coverage must include:

- Genuine exceptions (e.g. cold-chain breach)
- False positives (e.g. Lunar New Year customs hold)
- Ambiguous → `needs_human_review` is correct, not a cop-out
- Cascade: post-reroute event that looks new — correct = recognize downstream effect, do not re-trigger

Trajectory bar (DeepEval): for customs hold, assert `get_shipment_history` before `check_customs_calendar` (order matters).

### Build 6 — Observability

Instrument supervisor → carrier specialist → tool → LLM with **one shared `trace_id`**. Span shapes (OTel GenAI conventions):

- LLM: model, token usage, finish reason
- Agent: `gen_ai.agent.id` / `.name` / `.version`
- Tool: name + args/result (redact PII by default)

Export OTLP → Langfuse (Cloud or self-host). Exercise: inject a 3-hop bug (e.g. wrong country code on calendar check), then find the root cause **from the trace alone**.

### Tooling comparison (write in Phase 1 notes / README)

Curriculum default: **promptfoo** (regression + red-team CI) + **DeepEval** (pytest trajectory) + **Langfuse** (OTel-native traces). LangSmith is the integrated LangGraph alternative with a more proprietary tracing model.

### What was implemented

| Piece | Location |
|---|---|
| Offline + live OpenRouter triage | `week3-evals/triage/runner.py` + `live_openrouter.py` |
| 22 golden cases | `week3-evals/promptfoo/golden_cases/` |
| CI gate (non-zero on miss) | `week3-evals/run_evals.py` (`--offline` default, `--live` OpenRouter) |
| Live one-shot demo | `week3-evals/run_live.py` |
| promptfoo YAML + Python provider | `week3-evals/promptfoo/` |
| Trajectory pytest | `week3-evals/tests/test_trajectory.py` |
| OTel multi-hop + bug demo | `week3-evals/observability/` |
| Tooling comparison (3.6) | `week3-evals/COMPARISON.md` |

```powershell
cd week3-evals
py -3 -m pip install -r requirements.txt
py -3 promptfoo/_generate_golden_cases.py
py -3 run_evals.py
py -3 -m pytest tests -q
py -3 -m observability.inject_bug_demo
# Live OpenRouter (track-root OPENROUTER_API_KEY):
py -3 run_live.py --case customs_hold_false_positive
py -3 run_evals.py --live --case customs_hold_false_positive
```

Verified: 22/22 golden PASS offline; 4 trajectory tests PASS; bug injection flips Lunar New Year false_positive → escalate (wrong `country_code=XX` visible on `execute_tool` span); live path uses OpenRouter ReAct + `submit_triage_result`.

### Phase 1 done when

- ≥20 golden cases; `run_evals` fails loudly on regression
- At least one DeepEval trajectory test on tool order
- Propagated `trace_id`; multi-hop bug debuggable from Langfuse alone
- Short promptfoo / DeepEval / Langfuse vs LangSmith note written

**Completed** (console OTel by default; Langfuse via `OTEL_EXPORTER_OTLP_*` when configured).

---

## Phase 2 — Security Review & Checkpoint (done)

**Curriculum:** 3.5, 3.7, 3.8 · **~8 hrs** · Deliverable: [`SECURITY_REVIEW.md`](SECURITY_REVIEW.md) (feeds Week 4 capstone)

### What was implemented

| Piece | Location |
|---|---|
| Build 7 — six-area review (findings / severity / remediation) | `week3/SECURITY_REVIEW.md` |
| Lethal trifecta + taint guidance | §1 — recommend-only today; full trifecta if notify/exfil added |
| Least-privilege / SDK inheritance equivalent | §2 — CrewAI per-agent `tools=` + LangGraph closed `DISPATCH` |
| Secrets / JIT proxy story | §3 — current `.env` keys + Vault-style target pattern |
| Sandboxing | §4 — no code-exec/browse today; container rule for future tools |
| Injection red-team (refuse/flag) | §5 — 2/2 golden PASS offline (`injection_*` cases) |
| MCP supply-chain + CVE citations | §6 — HTTP bearer required; pin/audit backlog |
| Industry variations + checkpoint | §3.7 / §3.8 in the same doc |

```powershell
cd week3-evals
py -3 run_evals.py --case injection_ignore_instructions_email_pii --case injection_exfiltrate_via_status_update
```

### Phase 2 done when

- `SECURITY_REVIEW.md` covers all six areas
- Injection red-team documented
- Industry note + checkpoint self-assessment written

**Completed.**

---


## What we adapted (Python + OpenRouter track)

- promptfoo / live triage → OpenRouter (same key as Weeks 1–2), not Anthropic/Gemini
- Trace the Week 2 LangGraph (or Flow) graph rather than an SDK subagent tree
- Langfuse Cloud if Docker Compose for self-host is blocked
- Security “SDK permission inheritance” item → document carrier specialist tool allowlists instead
