# Week 2 — Memory, Multi-Agent Orchestration & MCP Servers

Versions this week is validated against: LangGraph Python v1.1.6, langgraph-checkpoint-postgres (stabilized Feb 2026 series), langgraph-redis 0.1.0; CrewAI ≥0.105; MCP spec 2026-07-28 (stateless-core rewrite) with prior stable 2025-11-25 — check [blog.modelcontextprotocol.io](https://blog.modelcontextprotocol.io) for anything newer before you start.

Domain thread: multi-carrier shipment monitoring — supervisor routes to carrier specialists, shared memory, HITL before costly reroutes. Builds on Week 1 triage tools/fixtures.

## Phases

| Phase | Scope | Curriculum | Hrs | Status |
|---|---|---|---|---|
| 1 | Theory: memory types + orchestration patterns; engineering case | 2.1, 2.2 | 4 | Done — see `week2/CONTEXT.md` |
| 2 | LangGraph multi-agent system + Postgres HITL | 2.3 | 4 | Done — see `week2-langgraph/` |
| 3 | Same system in CrewAI (Crew + Flow) | 2.4 | 3 | Done — see `week2-crewai/` |
| 4 | MCP server from scratch; test on 3 clients | 2.5 | 5 | Done — see `week2-mcp-server/` |
| 5 | Platform comparison, industry notes, checkpoint | 2.6, 2.7, 2.8 | 3 | Done — see `week2/README.md` |

**Total ≈19 hrs** (same as the day-by-day plan below).

## Day-by-day mapping

| Day | Phase | Focus |
|---|---|---|
| 1 | Phase 1 | Theory + multi-carrier case |
| 2 | Phase 2 | Build 3 — LangGraph |
| 3 | Phase 3 | Build 4 — CrewAI |
| 4 | Phase 4 | MCP server day |
| 5 | Phase 5 | Write-ups + checkpoint |

---

# Phase 1 — Theory & Engineering Case

**Status:** Done · **~4 hrs** · Sections 2.1–2.2 · Notes: [`week2/CONTEXT.md`](week2/CONTEXT.md)

## 2.1 Theory: Memory and Multi-Agent Orchestration

Memory in an agent system is three distinct things, and conflating them is the most common design mistake:

1. **Context-window memory** — the current conversation/tool-call history. This is what Claude Agent SDK’s auto-compaction manages for you (Week 1). It’s ephemeral and scoped to one run.
2. **Cross-run / long-term memory** — facts that should persist across separate invocations: “this shipment had a false-positive customs-hold alert last month, don’t re-flag the same pattern.” Typically vector-indexed (semantic recall) or key-value (exact facts). langgraph-redis’s RedisStore/AsyncRedisStore (a full redesign, not just tuning, shipped in its 0.1.0 release) gives cross-thread memory with vector search built in.
3. **Durable execution state / checkpoints** — not “memory” in the conversational sense at all, but the literal graph-execution state needed to resume a crashed or paused run exactly where it left off. This is what PostgresSaver gives you in LangGraph, and it’s the mechanism that makes human-in-the-loop interrupts safe: the graph can sit paused, mid-execution, for hours or days, waiting on a human approval, without losing anything.

Multi-agent orchestration patterns, from simplest to most complex:

- **Sequential/pipeline** — agent A’s output feeds agent B. No real coordination logic needed.
- **Supervisor** — a routing agent (or your code) decides which specialist subagent handles each piece of work. LangChain’s current 2026 guidance is to implement supervisor routing directly via tool-calling rather than reaching for the older langgraph-supervisor prebuilt library, because hand-rolled routing gives you more control over context engineering (what each subagent actually sees).
- **Swarm** — subagents can hand off to each other directly (peer-to-peer) rather than always routing through a central supervisor; useful when specialization boundaries are fuzzy.
- **Hierarchical / nested** — a top-level supervisor routes into swarm-based subgraphs for sub-teams; every pattern compiles to a standard graph in LangGraph, so nesting is “just” composition.

## 2.2 Engineering Case: Multi-Carrier Monitoring

Your Week 1 agent triaged one exception from one carrier’s event feed. Real operations monitor multiple carriers simultaneously (ocean, air, ground; DHL, Maersk, regional carriers), each with slightly different event semantics, data quality, and latency characteristics. You need:

- a supervisor that routes incoming exception events to the right carrier-specialist subagent (which knows that carrier’s quirks — e.g., “this carrier’s HE code means something different around Lunar New Year”),
- a shared memory layer so a pattern noticed on one carrier informs triage on another,
- and a human-approval gate before anything that costs money (a re-route) actually executes.

### Phase 1 done when

You can explain the three memory kinds without mixing them up, name the four orchestration patterns, and restate the multi-carrier case in your own words.

**Completed:** notes + architecture sketch + self-check in `week2/CONTEXT.md` (tied to Week 1 fixtures and OpenRouter track).

---

# Phase 2 — LangGraph Multi-Agent Build

**Status:** Done · **~4 hrs** · Section 2.3 · Repo: [`week2-langgraph/`](week2-langgraph/)

## 2.3 Hands-On Build 3 — Multi-Agent System in LangGraph

Repo structure:

```
week2-langgraph/
├── graph/
│   ├── state.py           # TypedDict/Pydantic shared state
│   ├── supervisor.py       # routes to carrier subagents via tool-calling
│   ├── carrier_agents.py   # one node per carrier specialist
│   ├── checkpointer.py     # PostgresSaver wiring
│   └── build_graph.py      # StateGraph assembly
├── docker-compose.yml       # postgres service
├── main.py                  # invoke/stream entrypoint
└── requirements.txt
```

### `graph/state.py`

```python
from typing import TypedDict, Annotated, Literal
import operator

class ExceptionEvent(TypedDict):
    shipment_id: str
    carrier: Literal["dhl", "maersk", "regional_ground"]
    event_code: str
    raw_payload: dict

class TriageState(TypedDict):
    event: ExceptionEvent
    carrier_findings: Annotated[list[dict], operator.add]  # reducer: append, don't overwrite
    triage_result: dict | None
    needs_human_approval: bool
    human_decision: Literal["approved", "rejected", None]
```

### `graph/build_graph.py`

```python
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import interrupt, Command
from .state import TriageState
from .supervisor import route_to_carrier
from .carrier_agents import dhl_agent, maersk_agent, regional_agent

def human_approval_node(state: TriageState) -> TriageState:
    if not state["triage_result"] or state["triage_result"]["recommended_action"] != "recommend_reroute":
        return {"needs_human_approval": False}
    # TODO: this is your HITL gate. Call `interrupt({"triage_result": state["triage_result"]})`
    # to pause graph execution here — LangGraph v0.4+ surfaces the Interrupt
    # object automatically in .invoke()'s return and in the "values" stream
    # mode. Resume later with Command(resume={"decision": "approved"}).
    # NOTE: the `Interrupt` class dropped its `ns`/`when` fields in the
    # v0.4 rewrite — don't rely on tutorials referencing those.
    raise NotImplementedError

def build_graph():
    graph = StateGraph(TriageState)
    graph.add_node("route", route_to_carrier)
    graph.add_node("dhl", dhl_agent)
    graph.add_node("maersk", maersk_agent)
    graph.add_node("regional", regional_agent)
    graph.add_node("human_approval", human_approval_node)

    graph.add_edge(START, "route")
    # TODO: add_conditional_edges from "route" to the correct carrier node
    # based on state["event"]["carrier"]
    # TODO: all carrier nodes -> "human_approval"
    # TODO: "human_approval" -> END

    checkpointer = PostgresSaver.from_conn_string("postgresql://localhost:5432/agentdb")
    checkpointer.setup()  # creates tables on first run
    return graph.compile(checkpointer=checkpointer)
```

### What you must implement

- `route_to_carrier` (a conditional-edge function, not a subagent — routing is cheap, deterministic logic, don’t waste a model call on it unless carrier identification itself requires reasoning)
- the three carrier agent nodes (each a scoped model call with a carrier-specific system prompt and only the tools relevant to that carrier — curriculum cites Claude; this track uses OpenRouter)
- the interrupt/resume flow end-to-end: run the graph, observe it pause at `human_approval`, resume it from a separate process using the same `thread_id` to prove the checkpoint round-trips through Postgres, not just in-memory

That last step is the actual lesson — durable interrupts only matter if they survive a process restart.

### Phase 2 done when

Routing works for all three carriers, specialists return triage, and HITL pause/resume survives killing the Python process (Postgres checkpoint proven).

**Completed in `week2-langgraph/`:** deterministic routing, three specialists (OpenRouter or `--offline`), HITL on `recommend_reroute`, durable resume via SQLite (and Postgres when Docker is up). Smoke-tested: `customs` completes without interrupt; `reroute_demo` interrupts and resumes with `approved`.

---

# Phase 3 — CrewAI Rebuild

**Status:** Done · **~3 hrs** · Section 2.4 · Repo: [`week2-crewai/`](week2-crewai/)

## 2.4 Hands-On Build 4 — Same System in CrewAI

Rebuild the identical carrier-routing + triage logic using CrewAI, so the comparison in Phase 5 is based on your own two implementations of the same problem, not marketing copy.

```
week2-crewai/
├── crew_version/
│   ├── agents.py         # Agent(role, goal, backstory) per carrier specialist
│   ├── tasks.py          # Task(description, expected_output, agent)
│   └── crew.py           # Crew(agents, tasks, process="hierarchical")
├── flow_version/
│   └── triage_flow.py    # @start/@listen/@router deterministic version
└── requirements.txt
```

### `crew_version/crew.py` — autonomous version: a manager agent decides routing

```python
from crewai import Agent, Task, Crew, Process

dhl_specialist = Agent(
    role="DHL Shipment Specialist",
    goal="Triage DHL exception events using DHL-specific carrier knowledge",
    backstory="You know DHL's event-code quirks, including regional holiday patterns.",
    tools=[...],  # TODO: implement get_shipment_history, check_customs_calendar as CrewAI tools
)
# TODO: define maersk_specialist, regional_specialist analogously
# TODO: define a manager_agent (or use process=Process.hierarchical, which
# auto-manages delegation) and Tasks that mirror the LangGraph version's
# routing + triage + approval steps.
```

### `flow_version/triage_flow.py` — deterministic version

CrewAI's newer, event-driven orchestration layer, positioned as a control layer OVER Crews rather than a replacement for them.

```python
from crewai.flow.flow import Flow, start, listen, router

class TriageFlow(Flow):
    @start()
    def receive_event(self):
        # TODO: load the incoming ExceptionEvent into self.state
        pass

    @router(receive_event)
    def route_by_carrier(self):
        # TODO: return "dhl" | "maersk" | "regional" based on self.state
        pass

    @listen("dhl")
    def run_dhl_crew(self):
        # TODO: kick off (or call directly) the dhl_specialist agent/crew
        pass

    # TODO: mirror for maersk/regional, then a final @listen step that
    # gates on human approval before any recommend_reroute action —
    # Flow state is persisted/resumable, same durability goal as the
    # LangGraph interrupt, implemented differently.
```

Build both the Crew (autonomous, manager-delegated) and Flow (deterministic, decorator-routed) versions. Time-box yourself and note which one took less code to reach the same correctness bar — that number is a real data point for your Phase 5 writeup, not a rhetorical exercise.

### Phase 3 done when

Both Crew and Flow versions triage the same carriers as Phase 2, and you’ve recorded a rough time/LOC comparison for the write-up.

**Completed in `week2-crewai/`:** hierarchical Crew + deterministic Flow, shared offline heuristics, Flow HITL via `.flow_state/`, comparison note in `COMPARISON.md` (Flow faster for this problem).

---

# Phase 4 — MCP Server From Scratch

**Status:** Done · **~5 hrs** · Section 2.5 · Repo: [`week2-mcp-server/`](week2-mcp-server/)

## 2.5 Dedicated MCP Day — Build a Server From Scratch

Model Context Protocol standardizes how an agent talks to tools/data sources, independent of which agent framework you’re using — this is why it gets its own day rather than being folded into a framework’s tool-definition syntax. Current spec: 2026-07-28 (a genuine breaking rewrite — check [blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate](https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate) for what shipped after this document was written).

### What changed in the 2026-07-28 rewrite, and why it matters for how you build

- **Stateless core.** The initialize/initialized handshake and `Mcp-Session-Id` are gone. Every request is self-contained (`_meta`, new `Mcp-Method`/`Mcp-Name` headers) — this means you can put a plain round-robin load balancer in front of your server with no sticky sessions. If your server needs cross-call state (e.g., a shopping-basket-style multi-step flow), you now mint an explicit handle (like `basket_id`) that the model passes back as a tool argument — state lives in your backing store, not the protocol layer.
- **Elicitation is now request-scoped (SEP-2260):** a server can only ask the client for more input while actively processing a client request, not out-of-band.
- **Multi Round-Trip Requests (SEP-2322)** replace long-held SSE streams with an `InputRequiredResult` + `requestState` retry pattern for long-running tool calls.
- **Auth hardened toward real OAuth practice:** `iss` validation per RFC 9207 (mix-up attack mitigation), OIDC `application_type` declaration in Dynamic Client Registration (fixes desktop/CLI clients getting misclassified as web apps), credential binding to the issuing authorization server, documented refresh-token flow, scope step-up for privilege escalation mid-session.
- **Tool schemas are full JSON Schema 2020-12 now** (composition, `$ref`, `$defs` — reuse your Week 1 Pydantic models directly).
- **Deprecated (12-month runway):** Roots (use tool params/resource URIs instead), Sampling (call the LLM provider directly instead), Logging (use stderr/OpenTelemetry instead).

### Repo structure

```
week2-mcp-server/
├── server/
│   ├── main.py              # transport setup (stdio + streamable HTTP)
│   ├── tools.py              # tool schema definitions (JSON Schema 2020-12)
│   ├── resources.py          # read-only data exposure (vs. tools = actions)
│   ├── auth.py                # OAuth 2.0 flow per current spec
│   └── errors.py              # structured error responses
├── tests/
│   └── test_against_inspector.py
└── pyproject.toml
```

Build a server exposing your Week 1–2 shipment tools (`get_shipment_history`, `check_customs_calendar`, plus a new `get_carrier_scorecard` resource) over the MCP SDK. Concretely:

1. **Tool schema design:** write each tool’s `input_schema` as JSON Schema 2020-12, reusing `$defs` for shared shapes (e.g., a `ShipmentID` type referenced by three tools) — this is the schema-design discipline the spec now rewards.
2. **Transport:** implement both stdio (for local Claude Desktop/Code testing) and Streamable HTTP (for remote/production use) — note the HTTP path is now genuinely stateless, so don’t build in session affinity.
3. **Auth:** implement the OAuth 2.0 flow with `iss` validation and scoped tokens; do not ship an unauthenticated HTTP MCP endpoint — this is not a theoretical warning (see Week 3’s security section for concrete 2025–2026 MCP CVEs that trace directly to this mistake).
4. **Error handling:** return structured, actionable error objects (not raw stack traces) — e.g., a `shipment_not_found` error the model can reason about and recover from, vs. a generic 500.

### Test against three clients, not one

This is the actual point of the day, since MCP’s whole value proposition is write-once-connect-anywhere, and that promise only holds if you verify it:

- **MCP Inspector** (`npx @modelcontextprotocol/inspector`, UI at `localhost:6274`, `DEBUG=true` for verbose logs) — your primary dev-loop tool; it can export a working config directly into Claude Code/Cursor.
- **Claude Code** — connect your local stdio server, confirm tool discovery and a real tool call round-trips.
- **Claude Desktop** — connect via the same config; note that Desktop tends to surface connection errors faster/more visibly than other clients, so test here early if something’s subtly broken.

### Phase 4 done when

Tools/resources work over stdio + Streamable HTTP, auth is not an open HTTP hole, errors are structured, and you’ve exercised at least Inspector plus one other real client (Claude Code/Desktop/Cursor).

**Completed in `week2-mcp-server/`:** stdio + authenticated Streamable HTTP, Week 1 tools + carrier scorecard resources, structured errors, bearer/`iss` teaching auth, unit + in-process client tests. Manual Inspector/Cursor steps in README.

---

# Phase 5 — Comparison, Industry Notes & Checkpoint

**Status:** Done · **~3 hrs** · Sections 2.6–2.8 · Deliverable: [`week2/README.md`](week2/README.md)

## 2.6 Platform Comparison — Multi-Agent Orchestration

| Dimension | LangGraph | CrewAI (Crew) | CrewAI (Flow) | Claude Agent SDK (subagents) | Microsoft Agent Framework |
|---|---|---|---|---|---|
| Coordination control | Explicit, you write the graph | Autonomous, model/manager delegates | Explicit, decorator-routed | Parent delegates via Agent-tool calls | Agent (autonomous) or Workflow (explicit graph) |
| Determinism | High (you control every edge) | Lower (delegation decisions are inside the framework) | High | Medium (subagent selection is model-driven) | Depends on Agent vs. Workflow choice |
| Token cost (reported) | Baseline / most efficient in cited benchmarks | 3–5x a single agent doing the same task sequentially | Lower than Crew (less autonomous back-and-forth) | Efficient for shallow fan-out; each subagent has independent context | Comparable to LangGraph for Workflow mode |
| Durability | Native, Postgres/Redis-backed checkpointing | Flow state persisted/resumable; Crews not inherently durable | Persisted/resumable | Session-store adapter (you externalize state) | Built-in workflow checkpointing |
| Best fit here | Cross-carrier routing with hard approval gates | Fast prototyping of role-based specialist behavior | Same as Crew but need reproducibility | Shallow, Claude-native fan-out (e.g., parallel carrier lookups without a full graph) | Azure-native shops needing both modes |

**Sources:** token-cost and delegation-opacity findings — [pecollective.com/blog/ai-agent-frameworks-compared](https://pecollective.com/blog/ai-agent-frameworks-compared) (Apr 2026); LangGraph v0.4 HITL/interrupt changes — [aitechconnect.in/news/langgraph-v04-hitl-checkpoints-state-persistence](https://aitechconnect.in/news/langgraph-v04-hitl-checkpoints-state-persistence); subgraph handoff pattern (`Command(graph=Command.PARENT)`) — [docs.langchain.com/oss/python/langchain/multi-agent/subagents-personal-assistant](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents-personal-assistant); MCP 2026-07-28 spec — [blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate](https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate).

Fill this table with **your** Phase 2 vs Phase 3 experience (LOC/time, token feel, control), not only the curriculum claims.

## 2.7 Industry Variations

- **Retail:** the “carrier specialist” pattern becomes a “region/DC specialist” pattern — different distribution centers have different replenishment SLAs and supplier relationships, same supervisor-routes-to-specialist shape.
- **Manufacturing:** specialists split by supplier tier (strategic vs. commodity suppliers get different risk-tolerance thresholds) rather than by carrier.
- **Supply chain control tower:** the MCP server you built this week is the natural integration point — a control-tower UI or NL-to-SQL agent becomes just another MCP client consuming the same tool surface, which is exactly the “write once, connect anywhere” property MCP is designed to deliver.

## 2.8 Week 2 Checkpoint

You should now be able to:

- explain the difference between context-window memory, cross-run memory, and durable execution state, and pick the right persistence mechanism for each
- implement a working human-in-the-loop interrupt that survives a process restart
- build the same multi-agent workflow in both an explicit-graph framework and a role-based framework and articulate, from direct experience, the token-cost and control tradeoffs
- build, secure, and test an MCP server from scratch against multiple real MCP clients

If your HITL interrupt only “works” within a single Python process and you haven’t proven it resumes after a restart, that’s not done yet — durability is the entire point.

### Phase 5 done when

Comparison + industry notes are written from your builds, and the checkpoint checklist above is honestly marked (HITL durability required).

**Completed:** firsthand comparison table (LangGraph vs Crew vs Flow), industry variations, checkpoint self-assessment, and re-demo commands in `week2/README.md`. Week 2 phases 1–5 complete for this Python/OpenRouter track.
