# Phase 3 comparison note (Crew vs Flow vs LangGraph)

Recorded while implementing the same multi-carrier triage in CrewAI.

| Approach | Approx. effort to “same correctness” offline | Feel |
|---|---|---|
| **LangGraph** (Phase 2) | Already done; ~graph wiring + HITL checkpointer | Explicit edges; durable interrupt is first-class |
| **CrewAI Flow** | **Less code / faster** for this problem | Closest to LangGraph: `@router` + `@listen` = code decides next step |
| **CrewAI Crew (hierarchical)** | More ceremony (manager + 3 specialists + task prompt) | Good for role storytelling; manager delegation needs a live LLM to be “real” |

## Takeaway for Phase 5 write-up

For **carrier-id-already-known** routing + HITL on `recommend_reroute`, **Flow** (or LangGraph) reaches a correct, testable bar with less ambiguity than a hierarchical **Crew**. Use Crew when work truly decomposes into fuzzy specialist judgment and you want the model to choose who acts.

Offline Crew mode in this repo **simulates** manager routing in Python (`event.carrier` → specialist rules) so CI/demo works without OpenRouter; live mode uses `Process.hierarchical` + OpenRouter.
