# CloudOps MCP Server (Model Context Protocol + FastMCP)

A standardized **Model Context Protocol (MCP)** server built with **Python** and **FastMCP**—exposing CloudOps diagnostics so **any** MCP host (Claude Desktop, Cursor, Antigravity, or custom Python clients) can discover and use them dynamically.

## Features (All 3 MCP Primitives)
- **Tools (`@mcp.tool()`):**
  - `list_active_incidents`
  - `get_service_metrics` (structured error hints for self-correction)
  - `search_runbook`
  - `create_ticket` (`ALLOW_WRITE` server lock + SHA-256 idempotency keys)
- **Resources (`@mcp.resource()`):**
  - `cloudops://services`
  - `cloudops://runbook/{service_name}`
- **Prompts (`@mcp.prompt()`):**
  - `incident_triage_brief(service_name)`

## Run & Test Locally
```bash
git clone https://github.com/sumankalyankandrapeti/cloudops-mcp-server.git
cd cloudops-mcp-server
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Option 1: Standalone Python stdio client test
python test_client.py

# Option 2: Visual MCP Inspector UI
mcp dev server.py
```

> **Windows Tip (if Inspector says `'uv' is not recognized`):**  
> Either change **Command** in the Inspector sidebar to `.\.venv\Scripts\python.exe` with **Arguments** `server.py`, or run `pip install uv` once inside your venv.

## Notes
- All logging writes to `sys.stderr` so `stdout` remains clean JSON-RPC.
- Uses mock CloudOps data; `tickets.json` and `.venv/` are gitignored.

![Demo](docs/demo.png)