# AI Agent Track

Python + OpenRouter shipment-exception triage: raw loop → multi-agent + MCP → evals → deploy + capstone.

## Layout

```
AI-Agent-Track/
├── README.md
├── docs/curriculum/          official week extracts
├── .github/workflows/        capstone CI
└── weeks/
    ├── week1/raw-loop/       raw tool loop + fixtures
    ├── week2/
    │   ├── notes/
    │   ├── langgraph/
    │   ├── crewai/
    │   └── mcp-server/
    ├── week3/
    │   ├── notes/
    │   └── evals/
    └── week4/
        ├── notes/
        ├── deploy/           Build 8 (cache, route, concurrency)
        └── capstone/         portfolio system
```

Shared env: copy [`.env.example`](.env.example) to `.env`.

## Capstone

```powershell
cd weeks\week4\capstone
py -3 -m pip install -r requirements.txt
$env:WEEK4_OFFLINE = "1"
$env:CHECKPOINTER_BACKEND = "sqlite"
py -3 scripts\prove_kill_resume.py

# Docker (from this folder; build context is the track root)
docker compose up --build -d
```

Details: [`weeks/week4/capstone/README.md`](weeks/week4/capstone/README.md).
