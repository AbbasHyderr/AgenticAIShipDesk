# Week 1 — Raw Agent Loop, Tool Use & Structured Outputs

Shipment-exception **triage** agent: one EDI-style exception in → one recommendation out. The agent does **not** notify, escalate, or reroute.

This checkout is a **Python + OpenRouter** adaptation of the curriculum (TypeScript loop and Claude Agent SDK builds were skipped).

## What’s in this folder

| Path | Role |
|---|---|
| `python/tools.py` | `get_shipment_history`, `check_customs_calendar`, `DISPATCH` |
| `python/fixtures/` | Three shipments + customs calendar |
| `python/agent.py` | Raw ReAct loop (free-text recommendation) |
| `python/schemas.py` | `TriageResult` Pydantic model |
| `python/structured.py` | Phase 5 Path A (submit tool) + Path B (instructor) |
| `CONTEXT.md` | Implementation notes and phase status |
| `README.md` | This file — comparison, industry notes, checkpoint |

## Setup

```powershell
cd week1-raw-loop/python
py -3 -m pip install -r requirements.txt
# Set OPENROUTER_API_KEY in the track-root .env (copy AI-Agent-Track/.env.example)
```

Optional: `OPENROUTER_MODEL=...` in the same root `.env` (default `openrouter/free`). Examples: `openai/gpt-4o-mini`, `google/gemma-4-26b-a4b-it:free`.

## How to run

```powershell
# Phase 2 — free-text ReAct loop
py -3 agent.py customs
py -3 agent.py cold_chain
py -3 agent.py missed_scan
py -3 agent.py missing

# Phase 5 — structured TriageResult
py -3 structured.py path_a customs
py -3 structured.py path_b missing
py -3 structured.py compare customs
```

### Fixture expectations

| Sample | Expected judgment |
|---|---|
| `customs` (`SHIP-HE-001`) | Lunar New Year hold → false-positive-ish; `no_action` or `notify_customer`, not reroute |
| `cold_chain` (`SHIP-CC-002`) | 14.2°C vs 2–8°C → real breach; escalate |
| `missed_scan` (`SHIP-XL-003`) | Past SLA, no holiday explanation |
| `missing` | Not found → schema-valid `needs_human_review` |

---

## 1.6 Platform comparison — architecture philosophy

Grounded in building the raw OpenRouter loop + structured paths here. Framework columns that were **not** built this week (SDK, LangGraph, CrewAI, MAF) are filled from the curriculum comparison table and marked as **not firsthand**.

| Dimension | Raw loop *(this week)* | Claude Agent SDK | LangGraph | CrewAI | Microsoft Agent Framework |
|---|---|---|---|---|---|
| State model | Flat contents/message list you append yourself | Flat list + auto context compaction | Typed `StateGraph` | Crew (roles) or Flow (events) | Agent or Workflow |
| Who decides next step | Your loop + model tool calls | Model, with hooks/permissions | Your conditional edges (or supervisor tools) | Model (Crew) or your code (Flow) | Model or Workflow graph |
| Durability | None — process dies, state dies | Session store adapter | Postgres/Redis checkpointers | Flow state; Crews not inherently durable | Built-in workflow checkpointing |
| Multi-agent | Manual | Subagents-as-tools | Subgraphs / supervisors | Crew of specialists / Flow over Crews | Multi-agent Workflows |
| Right when | Learning; 1–2 tools; full control | Claude-native shallow agents | Cyclic/HITL/durable production graphs | Fast role-based prototypes | Azure-native dual Agent+Workflow |
| Wrong when | Production durability, multi-hop ops | Complex graph control at scale | Tiny 1-tool demos (boilerplate) | Tight token budgets / need determinism | Off-Azure / need longest track record |

### What the raw loop taught firsthand

1. **Tool result wiring is the hard part.** You must append the model turn before tool results, and every result must match the call the model made. Get that wrong and the API rejects the next turn — frameworks exist partly to hide this.
2. **`max_turns` is not optional.** Without a turn budget, a confused model (or a bad tool) can spend forever. Returning `needs_human_review` at the cap is the first production control.
3. **Free text is not an interface.** Phase 2’s prose recommendations are useful for humans reading a terminal; they are useless for code that must branch on `recommended_action`. Phase 5 fixed that.

### What we did *not* feel (skipped Phase 4)

Claude Agent SDK would have added context compaction, `canUseTool` / permission modes, hooks, and in-process MCP. We did not implement those — note as a gap before arguing “SDK vs raw” in a real design review. For this track, OpenRouter (no Anthropic key) was the constraint.

### When I would not reach for a framework

Keep a raw loop when: one agent, few tools, recommendation-only, no crash-resume, and you want to own every token in the transcript. Reach for a graph framework (Week 2+) when you need HITL interrupts that survive restart, multi-carrier routing, or durable state.

---

## Path A vs Path B — which structured path for production?

| | Path A — `submit_triage_result` | Path B — instructor |
|---|---|---|
| Mechanism | Final answer is a tool call; `TriageResult.model_validate` | Gather with tools, then instructor `Mode.JSON` + retries |
| Strength | Same loop as the agent; one transcript; schema on the “submit” surface | Automatic retry on `ValidationError`; clean separation of gather vs extract |
| Weakness | Model must remember to call submit; nudge turns if it replies in prose | Extra model call after gather; two phases to observe/debug |
| OpenRouter note | Stand-in for Anthropic `strict: true` tool use | Uses instructor’s OpenAI-compatible client |

**Choice for a ~20-tool production surface:** prefer **native submit / schema-constrained tool** (Path A style) for the high-traffic “commit decision” tool, and keep instructor (or a final JSON schema call) for **offline extraction / batch** jobs where retry cost is fine and you are not mid-loop. Grammar/schema compile cost and cross-language reuse matter more as tool count grows — don’t mark every trivial lookup as strict.

On `missing`, both paths should still emit **schema-valid** JSON (e.g. `needs_human_review`) even when the semantic answer is “we don’t know.” Shape ≠ truth; evals catch wrong fields later.

---

## 1.7 Industry variations

Same triage shape; different tools and false-positive economics.

| Domain | Exception input | Example tools | False-positive risk |
|---|---|---|---|
| **Logistics** *(this week)* | EDI `HE` / `XL` / cold-chain reading | `get_shipment_history`, `check_customs_calendar` | Holiday hold treated as a real customs failure → wasted escalation |
| **Retail replenishment** | Stockout / overstock signal | `get_sales_velocity`, `check_supplier_lead_time` | Promo spike misread as structural demand → bad PO |
| **Manufacturing supplier risk** | Financial / quality / geo signal | `get_supplier_scorecard`, `check_alternate_sourcing` | One noisy quarter treated as systemic failure → unnecessary dual-source cost |
| **Supply-chain control tower** | NL question over warehouse data | Schema-constrained **query plan** tool (not raw SQL) | Invalid or overly broad SQL; highest security stakes — validate plan, sandbox execute |

Architecture stays: ingest exception → call scoped tools → emit structured recommendation → human gate before costly actions.

---

## 1.8 Week 1 checkpoint (self-assessment)

| Skill | Status | Evidence |
|---|---|---|
| Explain / implement ReAct from a raw API | **Met (Python + OpenRouter)** | `agent.py` — messages list, tool calls, turn cap |
| Same loop in a second language | **Skipped** | TS intentionally deferred |
| What a framework buys vs costs | **Partial** | Understood from raw-loop pain; SDK not built |
| Schema-valid structured output (native + instructor) | **Met (OpenRouter)** | `structured.py` Path A + Path B |
| Defend “no framework” in a design review | **Met** | See comparison section above |
| Unbounded loop as production risk | **Met** | `max_turns` → `needs_human_review` / structured fallback |

**Ready for Week 2?** Yes for memory / multi-agent / MCP topics, with the caveat that Claude Agent SDK mechanics were not practiced firsthand.

---

## Notes for later weeks

- Capstone still expects durable HITL, evals, and observability — this week only produces recommendations.
- Keep fixture IDs (`SHIP-HE-001`, etc.) stable; later eval golden cases reuse them.
- Provider pin for this repo: OpenRouter via `OPENROUTER_API_KEY`. Swap to Anthropic if/when continuing the SDK exercise.
