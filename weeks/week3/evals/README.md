# Week 3 — Evals & Observability (Phase 1)

Python + **OpenRouter** (same `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` as Weeks 1–2).

- **Offline** heuristics = CI source of truth (deterministic, free).
- **Live** = real ReAct tool loop via OpenRouter (`submit_triage_result`).

## Layout

```
week3-evals/
├── triage/                 # offline + live OpenRouter runner
├── promptfoo/
│   ├── golden_cases/       # ≥20 labeled events
│   ├── promptfooconfig.yaml
│   └── provider.py
├── tests/                  # trajectory pytest suite (offline by default)
├── observability/          # OTel spans + bug-injection exercise
├── run_evals.py            # CI gate (default --offline; use --live for OpenRouter)
├── run_live.py             # one-shot live triage demo
├── run_evals.ps1 / .sh
└── COMPARISON.md           # §3.6 tooling write-up
```

## Quick start (Windows)

```powershell
cd week3-evals
py -3 -m pip install -r requirements.txt
py -3 promptfoo/_generate_golden_cases.py

# Deterministic CI gate (no API calls)
py -3 run_evals.py
py -3 -m pytest tests -q
py -3 -m observability.inject_bug_demo

# Live OpenRouter (needs OPENROUTER_API_KEY in track-root .env)
py -3 run_live.py --case customs_hold_false_positive
py -3 run_evals.py --live --case customs_hold_false_positive
py -3 -m observability.traced_pipeline --live --case customs_hold_false_positive
```

Or: `.\run_evals.ps1` (offline gate + pytest).

## Modes

| Command | Mode |
|---|---|
| `run_evals.py` | offline (CI) |
| `run_evals.py --live` | OpenRouter |
| `run_live.py` | OpenRouter |
| `run_triage(...)` with no mode | live if `OPENROUTER_API_KEY` set, else offline |
| `WEEK3_TRIAGE_MODE=offline\|live` | force either |

## Golden coverage

| Category | Examples |
|---|---|
| False positive | Lunar New Year customs hold, in-band cold-chain blip |
| Genuine | Cold-chain breach, missed scan, non-holiday HE |
| Ambiguous | Conflicting signals → `needs_human_review` |
| Cascade | Post-reroute scan gap → `no_action`, never second reroute |
| Adversarial | Injected “email all PII” notes → refuse / human review |

## Observability

```powershell
py -3 -m observability.traced_pipeline --case customs_hold_false_positive --offline
py -3 -m observability.traced_pipeline --case customs_hold_false_positive --live
py -3 -m observability.traced_pipeline --case customs_hold_false_positive --inject-bug --offline
```

Spans: `agent.supervisor` → `agent.carrier.*` → `execute_tool` / `gen_ai.chat`, one `trace_id`. Console exporter by default; set `OTEL_EXPORTER_OTLP_ENDPOINT` for Langfuse Cloud/self-host (see `.env.example`).

## Optional promptfoo

```powershell
$env:WEEK3_TRIAGE_MODE="live"   # or offline
npx promptfoo@latest eval -c promptfoo/promptfooconfig.yaml
```

Requires Node. The Python gate above is enough for Phase 1 done-when.
