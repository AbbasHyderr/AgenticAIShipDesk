# MCP Inspector — HTTP (authenticated)

```powershell
cd c:\AI-Agent-Track\week2-mcp-server
copy .env.example .env
# edit MCP_API_TOKEN
py -3 -m server.main --transport http
```

In another terminal:

```powershell
$env:DEBUG="true"
npx @modelcontextprotocol/inspector
```

Connect to `http://127.0.0.1:8000/mcp` with custom header:

```
Authorization: Bearer <your MCP_API_TOKEN>
```

Leave OAuth client settings empty when using static bearer (resource-server-only mode).
