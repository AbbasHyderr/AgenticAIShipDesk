# 3.6 Platform comparison — eval & observability tooling

Written for this Python + OpenRouter track after wiring Build 5–6.

| Tool | Model | Best for | Notes for this repo |
|---|---|---|---|
| **Promptfoo** | OSS core (OpenAI acquisition Mar 2026; staying open source) | CI-gated regression + red-team YAML | `scripts/promptfoo_ci.py` runs `promptfooconfig.yaml` + `redteam-ci.yaml` in CI (`week3-evals-ci` / `capstone-agent-ci`). Generative `redteam run` when `OPENROUTER_API_KEY` is set. |
| **DeepEval** | OSS, pytest-native | Trajectory / process metrics in pytest | Suite in `tests/` (avoids shadowing the package). **Always-on** `ExactToolPresenceMetric` / `ToolOrderMetric` CI gate; LLM-judge metrics still behind `DEEPEVAL_LIVE=1`. |
| **Langfuse** | Hobby free / self-host MIT | OTel-native traces, data residency | Cloud via `OTEL_*` env, or `docker compose --profile langfuse`. Week 2 LangGraph now emits supervisor→carrier→tool spans with `TRACE_ID`. |
| **LangSmith** | Free tier + paid seats | Teams already deep in LangGraph wanting integrated online+offline evals | Strong product, more proprietary callback tracing than OTel-native ingest — higher lock-in if you standardize on it. |

## Recommendation used here

1. **promptfoo** (+ `run_evals.py`) for golden regression and red-team CI gates  
2. **DeepEval / pytest** for trajectory assertions (deterministic CI + optional LLM judge)  
3. **Langfuse via OTel** (or console spans) for multi-hop debug  

We did **not** adopt LangSmith for Build 6 so the curriculum’s vendor-lock-in contrast stays visible: the same `gen_ai.*` attributes export to any OTLP backend.
