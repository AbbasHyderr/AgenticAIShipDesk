# Week 2 Phase 4 — Shipment MCP server

Exposes Week 1–2 shipment lookups over **Model Context Protocol** so LangGraph, CrewAI, Cursor, or Inspector can share one tool surface.

| Surface | Kind | Name / URI |
|---|---|---|
| Tool | action | `get_shipment_history` |
| Tool | action | `check_customs_calendar` |
| Resource | read-only | `carrier://{carrier}/scorecard` |
| Resource | read-only | `carrier://list` |

## Setup

```powershell
cd c:\AI-Agent-Track\week2-mcp-server
py -3 -m pip install -e .
# or: py -3 -m pip install mcp pydantic python-dotenv uvicorn pytest pytest-asyncio
# Set MCP_API_TOKEN in the track-root .env (see AI-Agent-Track/.env.example)
```

## Run

### Stdio (local Inspector / Cursor / Claude Desktop)

```powershell
py -3 -m server.main --transport stdio
```

Cursor example config: `configs/cursor-mcp.example.json`.

### Streamable HTTP (must be authenticated)

```powershell
py -3 -m server.main --transport http
# listens on http://127.0.0.1:8000/mcp
```

Unauthenticated HTTP is refused (bearer `MCP_API_TOKEN`). See `configs/inspector-http.example.md`.

## Auth model (teaching)

- HTTP MCP server = **OAuth resource server** (verifies bearer tokens; does not log users in).
- `server/auth.py` checks `Authorization: Bearer …` against `MCP_API_TOKEN`.
- `AuthSettings.issuer_url` is advertised for discovery (`iss` stand-in).
- `validate_issuer_claim()` shows how a JWT path would enforce RFC 9207 `iss` matching.
- **Stdio** is subprocess-local and does not use HTTP auth.

## Structured errors

Unknown shipment returns JSON the model can reason about:

```json
{
  "error": {
    "code": "shipment_not_found",
    "message": "Shipment 'SHIP-MISSING' was not found in the TMS fixtures.",
    "recoverable": true,
    "details": { "shipment_id": "SHIP-MISSING" }
  }
}
```

Not a raw stack trace / generic 500.

## Schema discipline

`server/schemas.py` defines JSON Schema 2020-12 `$defs` (`ShipmentID`, `CountryCode`, …) shared conceptually across tools.

## Tests

```powershell
py -3 -m pip install pytest pytest-asyncio
py -3 -m pytest -q
```

## Client checklist (curriculum)

| Client | How |
|---|---|
| MCP Inspector | `npx @modelcontextprotocol/inspector` → stdio command above, or HTTP + bearer |
| Cursor | Add `configs/cursor-mcp.example.json` (fix path) to MCP settings |
| Claude Code / Desktop | Same stdio command/args as Cursor config |

Mark Phase 4 done when Inspector (or Cursor) lists tools and a `get_shipment_history` call returns `SHIP-HE-001`.
