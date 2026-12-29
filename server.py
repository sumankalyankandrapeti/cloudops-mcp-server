import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from mcp.server import MCPServer

# Create the MCP server instance
mcp = MCPServer("CloudOps Helper")

TICKETS_FILE = Path(__file__).parent / "tickets.json"

ACTIVE_INCIDENTS = [
    {
        "incident_id": "INC-1042",
        "service": "payments-api",
        "severity": "P1",
        "summary": "Elevated 502 errors and latency spike after deploy v2.5.0",
    },
    {
        "incident_id": "INC-1043",
        "service": "search-service",
        "severity": "P3",
        "summary": "Slight cache miss increase in us-east-1",
    },
]

SERVICE_METRICS = {
    "payments-api": {
        "status": "degraded",
        "error_rate_pct": 4.8,
        "p95_latency_ms": 1620,
        "cpu_pct": 78,
        "last_deploy": "v2.5.0 (18 minutes ago)",
    },
    "auth-api": {
        "status": "healthy",
        "error_rate_pct": 0.1,
        "p95_latency_ms": 95,
        "cpu_pct": 31,
        "last_deploy": "v1.12.4 (3 days ago)",
    },
    "search-service": {
        "status": "warning",
        "error_rate_pct": 0.9,
        "p95_latency_ms": 480,
        "cpu_pct": 64,
        "last_deploy": "v3.1.0 (6 hours ago)",
    },
}

RUNBOOKS = {
    "payments-api": (
        "# payments-api Runbook (502 & Latency)\n"
        "1. Confirm error_rate_pct > 2% and recent deploy within 30 minutes.\n"
        "2. Check DB connection pool saturation in CloudWatch.\n"
        "3. Shift ALB traffic back to previous Blue target group (v2.4.9).\n"
        "4. Open a P1 incident ticket with deploy version and metrics."
    ),
    "search-service": (
        "# search-service Runbook (Cache Misses)\n"
        "1. Check Redis eviction count and TTL settings.\n"
        "2. Monitor for 15 minutes; escalate only if error_rate_pct > 2%."
    ),
}


def _log(msg: str) -> None:
    # CRITICAL: Never print() to stdout in stdio MCP servers — use stderr!
    print(f"[cloudops-mcp] {msg}", file=sys.stderr, flush=True)


def _load_tickets() -> dict:
    if not TICKETS_FILE.exists():
        return {}
    return json.loads(TICKETS_FILE.read_text(encoding="utf-8"))


def _save_tickets(data: dict) -> None:
    TICKETS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ─────────────────────────────────────────────────────────────
# PRIMITIVE 1: TOOLS (Actions the AI can call)
# ─────────────────────────────────────────────────────────────

@mcp.tool()
def list_active_incidents() -> dict:
    """List all currently active production incidents. Call this first when asked what is broken."""
    _log("Called list_active_incidents")
    return {"count": len(ACTIVE_INCIDENTS), "incidents": ACTIVE_INCIDENTS}


@mcp.tool()
def get_service_metrics(service_name: str) -> dict:
    """Fetch health status, error rate, p95 latency, CPU, and last deploy for a microservice."""
    key = service_name.strip().lower()
    _log(f"Called get_service_metrics({key})")
    if key not in SERVICE_METRICS:
        return {
            "error": f"Unknown service '{service_name}'.",
            "valid_services": sorted(SERVICE_METRICS.keys()),
            "hint": "Retry using one of valid_services.",
        }
    return {"service": key, **SERVICE_METRICS[key]}


@mcp.tool()
def search_runbook(query: str) -> dict:
    """Search internal incident runbooks for troubleshooting and rollback instructions."""
    tokens = set(query.lower().split())
    matches = []
    for svc, content in RUNBOOKS.items():
        haystack = f"{svc} {content}".lower()
        score = sum(1 for t in tokens if t in haystack)
        if score > 0:
            matches.append((score, {"service": svc, "runbook": content}))
    matches.sort(key=lambda x: x[0], reverse=True)
    return {"matches": [m[1] for m in matches[:2]]}


@mcp.tool()
def create_ticket(service_name: str, severity: str, summary: str) -> dict:
    """Create an incident ticket. Respects server-side ALLOW_WRITE=true and SHA-256 idempotency."""
    allow_write = os.getenv("ALLOW_WRITE", "false").lower() == "true"
    if not allow_write:
        return {
            "status": "blocked_needs_approval",
            "message": "Write actions are disabled on this MCP server. Set ALLOW_WRITE=true to enable ticket creation.",
            "proposed_ticket": {
                "service_name": service_name,
                "severity": severity,
                "summary": summary,
            },
        }

    sev = severity.upper()
    if sev not in {"P1", "P2", "P3", "P4"}:
        return {"error": f"Invalid severity '{severity}'. Must be one of P1, P2, P3, P4."}

    raw = json.dumps(
        {"service": service_name.lower(), "severity": sev, "summary": summary.strip().lower()},
        sort_keys=True,
    )
    idem_key = hashlib.sha256(raw.encode()).hexdigest()[:12]

    tickets = _load_tickets()
    if idem_key in tickets:
        return {"status": "duplicate_prevented", "ticket": tickets[idem_key]}

    ticket = {
        "ticket_id": f"TKT-{len(tickets) + 101}",
        "idempotency_key": idem_key,
        "service_name": service_name.lower(),
        "severity": sev,
        "summary": summary.strip(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    tickets[idem_key] = ticket
    _save_tickets(tickets)
    _log(f"Created ticket {ticket['ticket_id']}")
    return {"status": "created", "ticket": ticket}


# ─────────────────────────────────────────────────────────────
# PRIMITIVE 2: RESOURCES (Read-only URI data)
# ─────────────────────────────────────────────────────────────

@mcp.resource("cloudops://services")
def list_services_resource() -> str:
    """JSON list of all monitored microservices and their current status."""
    summary = {name: data["status"] for name, data in SERVICE_METRICS.items()}
    return json.dumps(summary, indent=2)


@mcp.resource("cloudops://runbook/{service_name}")
def get_runbook_resource(service_name: str) -> str:
    """Fetch the full Markdown runbook for a specific microservice."""
    key = service_name.strip().lower()
    if key not in RUNBOOKS:
        return f"No runbook found for '{service_name}'. Available: {', '.join(RUNBOOKS.keys())}"
    return RUNBOOKS[key]


# ─────────────────────────────────────────────────────────────
# PRIMITIVE 3: PROMPTS (Reusable structured workflows)
# ─────────────────────────────────────────────────────────────

@mcp.prompt()
def incident_triage_brief(service_name: str) -> str:
    """Generate a standardized SRE triage prompt for investigating a service."""
    return (
        f"Investigate the current health of `{service_name}`.\n"
        f"1. Call `get_service_metrics` for `{service_name}`.\n"
        f"2. Read the runbook resource `cloudops://runbook/{service_name}` or call `search_runbook`.\n"
        "3. Produce a concise brief with: Status, Root-Cause Hypothesis, Immediate Rollback Steps, "
        "and whether a P1/P2 ticket should be created."
    )


if __name__ == "__main__":
    mcp.run()