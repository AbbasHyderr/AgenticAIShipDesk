# Week 1 context

Curriculum: AI Agent Engineering — Developer Track, Week 1 (agent loop, tool use, structured outputs).

Domain: one shipment-exception event in, one recommendation out. The agent does not notify, escalate, or reroute.

## Phases

| Phase | Scope | Status |
|---|---|---|
| 1 | Python fixtures and the two tools | Done |
| 2 | Raw agent loop in Python | Done (OpenRouter) |
| 3 | The same loop in TypeScript | Skipped (Python-only track) |
| 4 | Claude Agent SDK rebuild | Skipped (no Anthropic key; OpenRouter) |
| 5 | `TriageResult` via submit tool + instructor | Done (OpenRouter) |
| 6 | README comparison, industry notes, checkpoint | Done |

## Provider note (local override)

This checkout runs Phase 2 against **OpenRouter** (OpenAI-compatible chat completions, default `openrouter/free`) instead of Anthropic/Gemini. Put the key in the track-root `.env` as `OPENROUTER_API_KEY` (see root `.env.example`). The Claude Agent SDK phase still requires Anthropic later.

## Phase 1 — what is implemented

`week1-raw-loop/python/tools.py` and two JSON fixtures. The tools do not call a model. The Phase 2 loop does.

### Files

- `python/tools.py` — tool schemas, implementations, and `DISPATCH`.
- `python/fixtures/shipments.json` — three shipments.
- `python/fixtures/customs_calendar.json` — country, then ISO date, then holiday flags.
- `python/requirements.txt` — `openai`, `python-dotenv`, `pydantic`, `instructor`.
- Track-root `.env` / `.env.example` — `OPENROUTER_API_KEY` (gitignored; shared across weeks).
- `python/schemas.py` — `TriageResult` + `submit_triage_result` tool schema.
- `python/structured.py` — Phase 5 Path A / Path B entrypoint.

### How the tools work

`TOOLS` is the Anthropic Messages API tool list. Two tools:

- `get_shipment_history(shipment_id)` reads `shipments.json` and returns that shipment. An unknown id returns `{"error": "not_found"}`.
- `check_customs_calendar(country_code, date)` reads `customs_calendar.json`. Country codes are matched in uppercase. A missing country or date returns `is_holiday: false`, `known_delay_window: false`, and the note `"Date is not on the customs calendar."` A hit returns those two booleans plus the fixture note.

`DISPATCH` maps each tool name to its function. The Phase 2 loop calls `DISPATCH[name](**tool_input)`.

Fixture paths are `Path(__file__).parent / "fixtures"`, so the tools work from any working directory.

### Fixture cases later phases reuse

| Id | What it is | Calendar |
|---|---|---|
| `SHIP-HE-001` | DHL, EDI `HE`, held at Shanghai customs on 2026-02-17 | `CN` / `2026-02-17` is Lunar New Year: holiday and known delay window. False-positive candidate. |
| `SHIP-CC-002` | Maersk reefer, reading 14.2C against a 2–8C range on 2026-03-04 | `NL` / `2026-03-04` is an ordinary day. Genuine cold-chain breach. |
| `SHIP-XL-003` | Regional ground, last scan 54 hours ago, SLA 48 hours, flagged 2026-04-09 | `US` / `2026-04-09` is an ordinary day. Missed scan with no holiday explanation. |

Any other shipment id is a not-found. `US` / `2026-01-01` is absent from the calendar, so it takes the not-on-calendar path.

## Phase 2 — what is implemented

`python/agent.py` is the ReAct loop with no framework. This checkout calls OpenRouter via the OpenAI SDK (`OPENROUTER_API_KEY`, default model `openrouter/free`). The curriculum originally pinned Anthropic `claude-sonnet-4-6`; swap back when you have an Anthropic key.

### How the loop works

`run_agent(user_message, max_turns=8)` keeps a flat `messages` list, starting with system + user.

Each turn:

1. `chat.completions.create` with `MODEL`, `tools`, and `messages`.
2. Append the assistant message (including any `tool_calls`) before doing anything else.
3. If there are `tool_calls`, run each through `DISPATCH` and append `role: tool` messages with matching `tool_call_id`. An unknown tool or a raised exception becomes an error JSON body, so a bad call does not kill the loop.
4. If there are no tool calls, the assistant text is the final answer.
5. If 8 turns pass with no final answer, return the string `needs_human_review`. The loop does not continue.

The client is created inside `run_agent` from `OPENROUTER_API_KEY`, not at import time. Tests pass a `client` keyword so the control flow can run with no key and no network. A normal call ignores that argument.

`py -3 agent.py` takes one of `customs`, `cold_chain`, `missed_scan`, `missing`, or freeform text. Those four samples point at `SHIP-HE-001`, `SHIP-CC-002`, `SHIP-XL-003`, and a shipment id that is not in the fixture. The system prompt tells the model to recommend only.

## Phase 5 — what is implemented

`python/schemas.py` defines `TriageResult`. `python/structured.py` runs two paths on OpenRouter:

| Path | How it works |
|---|---|
| A (`path_a`) | ReAct loop with lookup tools plus `submit_triage_result`. Arguments are validated with `TriageResult.model_validate` (stand-in for Anthropic `strict` tool use). |
| B (`path_b`) | Lookup-only gather loop, then `instructor` + `Mode.JSON` returns a validated `TriageResult` (retry-on-validation). |

```powershell
py -3 -m pip install -r requirements.txt
py -3 structured.py path_a customs
py -3 structured.py path_b missing
py -3 structured.py compare customs
```

On a missing shipment, expect schema-valid JSON with `recommended_action: "needs_human_review"` (shape stays valid even when content is uncertain).

## Phase 6 — what is implemented

`README.md` holds the platform comparison (1.6), Path A vs Path B production note, industry variations (1.7), and Week 1 checkpoint self-assessment (1.8). Written for this Python + OpenRouter track; SDK/TS called out as skipped gaps.

## What was skipped

- TypeScript loop and tools (Phase 3) — Python-only track.
- Claude Agent SDK agent (Phase 4) — needs Anthropic.

## How to test Phase 2

The loop control flow was checked with a fake client: sequential tool calls, two tools in one turn, an unknown tool, a not-found shipment, and the turn cap. That check does not call Anthropic.

A live run needs `OPENROUTER_API_KEY` in the track-root `.env` (see root `.env.example`). From `week1-raw-loop/python`:

```powershell
py -3 -m pip install -r requirements.txt
# set OPENROUTER_API_KEY in track-root .env (https://openrouter.ai/keys)
py -3 agent.py customs
py -3 agent.py cold_chain
py -3 agent.py missed_scan
py -3 agent.py missing
```

`customs` should use the shipment history and the Lunar New Year calendar and recommend no action or a customer notify, not a reroute. `cold_chain` should treat 14.2C as a real breach. `missed_scan` has no holiday explanation. `missing` should say the shipment was not found. Every command must finish on its own; a run that never stops asking for tools comes back as `needs_human_review`.

`py -3 agent.py --help` prints usage and does not call the API.

## How to test Phase 1

From `week1-raw-loop/python` (no API key). On this machine `python` is not on PATH; use the Windows launcher:

```powershell
py -3 -c "from tools import get_shipment_history, check_customs_calendar; print(get_shipment_history('SHIP-HE-001')['shipment_id']); print(check_customs_calendar('CN', '2026-02-17')); print(get_shipment_history('missing')); print(check_customs_calendar('US', '2026-01-01'))"
```

Expected:

- `SHIP-HE-001`
- `{'is_holiday': True, 'known_delay_window': True, 'note': 'Lunar New Year. Shanghai customs is closed; a hold on this date is a known low-risk delay.'}`
- `{'error': 'not_found'}`
- `{'is_holiday': False, 'known_delay_window': False, 'note': 'Date is not on the customs calendar.'}`
