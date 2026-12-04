# Week 2 Phase 3 — CrewAI multi-carrier triage

Same problem as LangGraph Phase 2: route by carrier → specialist triage → human gate if `recommend_reroute`.

Two implementations:

| Command | Style |
|---|---|
| `crew` | Hierarchical Crew — manager delegates to specialists (live OpenRouter) |
| `flow` | Deterministic Flow — `@router` by `event.carrier` |

## Setup

```powershell
cd c:\AI-Agent-Track\week2-crewai
py -3 -m pip install -r requirements.txt
# Live runs: set OPENROUTER_API_KEY in the track-root .env
```

## Offline tests (no API)

```powershell
py -3 main.py crew --sample customs --offline
py -3 main.py flow --sample customs --thread t-customs --offline

# HITL pause + resume (Flow persists under .flow_state/)
py -3 main.py flow --sample reroute_demo --thread t-hitl --offline
py -3 main.py flow-resume --thread t-hitl --decision approved

py -3 main.py compare --sample cold_chain --offline
```

## Live OpenRouter

Omit `--offline` (requires `OPENROUTER_API_KEY` in track-root `.env`):

```powershell
py -3 main.py crew --sample customs
py -3 main.py flow --sample maersk --thread t-live

# Live HITL: force_reroute still pauses (deterministic), then resume
py -3 main.py flow --sample reroute_demo --thread t-live-hitl
py -3 main.py flow-resume --thread t-live-hitl --decision approved
```

## Layout

```
week2-crewai/
├── common/           # samples, Week 1 tools, offline triage, OpenRouter LLM helper
├── crew_version/     # agents.py, tasks.py, crew.py
├── flow_version/     # triage_flow.py
├── main.py
├── COMPARISON.md     # Crew vs Flow effort note
└── requirements.txt
```
