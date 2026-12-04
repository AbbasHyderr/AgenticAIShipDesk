# Week 2 — Memory, Multi-Agent Orchestration & MCP

**Track adaptation:** Python + OpenRouter (same as Week 1). Claude Agent SDK / Microsoft Agent Framework columns below are curriculum context only — not built firsthand this week.

## What this week produced

| Repo | Role |
|---|---|
| [`langgraph/`](../langgraph/) | Explicit graph: code router → carrier specialists → HITL on `recommend_reroute` (SQLite/Postgres checkpoints) |
| [`crewai/`](../crewai/) | Same problem in hierarchical **Crew** + deterministic **Flow** |
| [`mcp-server/`](../mcp-server/) | Shared tool/resource surface (stdio + authenticated Streamable HTTP) |
| [`CONTEXT.md`](CONTEXT.md) | Phase notes and status |

Domain: multi-carrier shipment exception triage. Recommend only; pause for a human before costly reroutes.

---

## 2.6 Platform comparison — filled from this checkout

Curriculum claims vs **what we actually felt** building the same multi-carrier triage twice.

| Dimension | LangGraph *(built)* | CrewAI Crew *(built)* | CrewAI Flow *(built)* | Claude Agent SDK | Microsoft Agent Framework |
|---|---|---|---|---|---|
| Coordination | We wrote every edge (`route` → dhl/maersk/regional → HITL) | Manager *should* delegate; offline mode we **simulated** routing in Python because hierarchical needs a live LLM | `@router` on `event.carrier` — same idea as LangGraph conditional edges | Parent → subagents-as-tools *(not built)* | Agent or Workflow *(not built)* |
| Determinism | High — carrier field maps 1:1 to node | Low if live manager chooses; high in our offline shim | High — decorator routes are code | Medium (model picks subagent) | Depends on mode |
| Token / cost feel | Offline path: zero tokens; live = one specialist ReAct loop | Live hierarchical: manager + specialist → **more** turns/tokens than Flow for the same known carrier | Offline cheap; live = one specialist only | Efficient shallow fan-out (reported) | Comparable to graph Workflow (reported) |
| Durability / HITL | **Proven:** interrupt → kill process → resume same `thread_id` via SQLite (Postgres when Docker up) | Crew itself not durable; we didn’t rely on Crew pause | **Proven differently:** pause writes `.flow_state/{thread}.json`, resume in new process | Session-store adapter (you wire storage) | Built-in workflow checkpointing |
| Right for *this* problem | Yes — known carrier + hard approval gate | Better when “who should handle this?” is fuzzy | Yes — closest CrewAI shape to LangGraph | Claude-native shallow fan-out | Azure-native shops |
| Wrong for *this* problem | Overkill only if you have a single tool and no HITL | Extra ceremony when carrier is already on the event | Less “role theater” than Crew (not a bug here) | Complex graph HITL at scale | Off-Azure / need longest track record |

### Firsthand ranking for multi-carrier + HITL

1. **LangGraph** — clearest durable interrupt story (`interrupt` + checkpointer).  
2. **CrewAI Flow** — fastest CrewAI path to the same correctness bar (see [`crewai/COMPARISON.md`](../crewai/COMPARISON.md)).  
3. **CrewAI Crew (hierarchical)** — useful pedagogy for roles; heavier and LLM-dependent for real delegation.

**Design-review one-liner:** If the router input is already structured (`carrier: dhl|maersk|regional_ground`), prefer **code routing** (LangGraph or Flow). Spend model tokens on specialist judgment, not on re-deriving the carrier.

### Rough effort (same offline correctness)

| Build | Feel |
|---|---|
| LangGraph | Medium — state reducers, compile, checkpointer APIs |
| CrewAI Flow | **Lowest** once Flow decorators clicked |
| CrewAI Crew | Highest ceremony for this narrow problem |
| MCP server | Separate concern — tools/auth/transport, not orchestration |

---

## MCP note (Phase 4 → comparison)

MCP is **not** an orchestrator. It is the shared socket for tools/data:

- LangGraph specialists and CrewAI tools both *could* call `week2-mcp-server` instead of importing Week 1 Python modules.
- Control-tower UI or NL-to-SQL agent = another MCP client on the same surface (`get_shipment_history`, `check_customs_calendar`, `carrier://…/scorecard`).
- HTTP left unauthenticated is a real risk; this repo requires `MCP_API_TOKEN` bearer on Streamable HTTP.

---

## 2.7 Industry variations (same architecture, different slices)

| Domain | “Specialist” axis | Example tools / resources | False-positive / risk twist |
|---|---|---|---|
| **Logistics** *(this week)* | Carrier (DHL / Maersk / regional) | Shipment history, customs calendar, carrier scorecard | Holiday `HE` treated as real customs failure |
| **Retail** | Region / DC | Sales velocity, supplier lead time | Promo spike misread as structural stockout |
| **Manufacturing** | Supplier tier (strategic vs commodity) | Scorecard, alternate sourcing | One noisy quarter → unnecessary dual-source |
| **Control tower** | Same MCP server, new client | Schema-constrained query plan (not raw SQL) | Highest security stake — sandbox + validate plan |

Supervisor → specialist → HITL-before-money stays constant; only tool schemas and risk thresholds change.

---

## 2.8 Week 2 checkpoint (self-assessment)

| Skill | Status | Evidence |
|---|---|---|
| Explain context-window vs cross-run vs durable execution memory | **Met** | [`CONTEXT.md`](CONTEXT.md) Phase 1; rule-of-thumb failure modes |
| HITL interrupt that survives process restart | **Met** | LangGraph SQLite resume; CrewAI Flow `.flow_state/` resume |
| Same multi-agent workflow in graph + role frameworks; articulate tradeoffs | **Met** | LangGraph + Crew + Flow; table above + `COMPARISON.md` |
| Build / secure / test MCP server; multi-client path | **Mostly met** | Unit tests green; stdio + authed HTTP; Inspector/Cursor configs documented — full three-GUI-client live pass is manual follow-up |
| Cross-run long-term memory (RedisStore etc.) | **Not built** | Called out as stretch; not required to finish Week 2 HITL lesson |

**Ready for Week 3?** Yes for evals / observability / security on this stack. Bring MCP + LangGraph HITL into the threat model (lethal trifecta, unauthenticated MCP = known failure mode).

---

## How to re-demo quickly

```powershell
# LangGraph HITL durability
cd c:\AI-Agent-Track\weeks\week2\langgraph
py -3 main.py --checkpointer sqlite run --sample reroute_demo --thread t-w2 --offline
py -3 main.py --checkpointer sqlite resume --thread t-w2 --decision approved

# CrewAI Flow HITL
cd c:\AI-Agent-Track\weeks\week2\crewai
py -3 main.py flow --sample reroute_demo --thread t-w2f --offline
py -3 main.py flow-resume --thread t-w2f --decision approved

# MCP unit tests
cd c:\AI-Agent-Track\weeks\week2\mcp-server
py -3 -m pytest -q
```
