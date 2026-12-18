"""Minimal Matrix (SecMatrix) MCP client over JSON-RPC 2.0.

The MCP endpoint is a plain JSON POST to ``<base_url>/mcp`` (no SSE, no session
header). Authentication is a Personal Access Token (PAT) sent as a Bearer token;
the PAT's user and scope decide what every tool may do — the MCP server reuses
the same REST API views, serializers and permissions.

Usage::

    from mcp_client import MatrixMCP
    mcp = MatrixMCP("https://matrix.example.com", "sm_pat_xxx")
    mcp.initialize()
    companies = mcp.call("companies_list")          # read tool
    mcp.call("activity_create", {                   # write tool
        "pentest_id": "...",
        "data": {"name": "SQLi no login", ...},
    })

No third-party dependencies (standard library only).
"""

import json
import os
import urllib.error
import urllib.request


class MCPError(RuntimeError):
    """A JSON-RPC error, a transport error, or a tool call that returned a
    non-2xx HTTP status from the underlying API."""


class MatrixMCP:
    def __init__(self, base_url=None, token=None, timeout=60):
        base_url = base_url or os.environ.get("MATRIX_URL")
        token = token or os.environ.get("MATRIX_PAT")
        if not base_url or not token:
            raise ValueError(
                "Provide base_url + token, or set MATRIX_URL and MATRIX_PAT."
            )
        self.url = base_url.rstrip("/") + "/mcp"
        self.token = token
        self.timeout = timeout
        self._id = 0

    # -- low-level JSON-RPC ------------------------------------------------
    def _rpc(self, method, params=None):
        self._id += 1
        body = json.dumps(
            {"jsonrpc": "2.0", "id": self._id, "method": method,
             "params": params or {}}
        ).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, method="POST")
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            raise MCPError(f"HTTP {e.code} on {method}: {detail}") from None
        if isinstance(payload, dict) and payload.get("error"):
            raise MCPError(f"JSON-RPC error on {method}: {payload['error']}")
        return payload["result"]

    # -- MCP handshake ----------------------------------------------------
    def initialize(self):
        return self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "matrix-mcp-example", "version": "1.0"},
        })

    def list_tools(self):
        return self._rpc("tools/list").get("tools", [])

    # -- tool call --------------------------------------------------------
    def call(self, name, arguments=None):
        """Call a tool and return the API payload's ``data``.

        Raises MCPError if the tool reported an error or the underlying API
        returned a non-2xx status. Use ``call_raw`` to inspect the full result.
        """
        status, data = self.call_raw(name, arguments)
        if status is not None and not (200 <= status < 300):
            raise MCPError(f"{name} -> HTTP {status}: {json.dumps(data, ensure_ascii=False)}")
        return data

    def call_raw(self, name, arguments=None):
        """Call a tool; return ``(status, data)`` where status is the underlying
        API HTTP status (or None for a tool-level error, which raises)."""
        result = self._rpc("tools/call",
                            {"name": name, "arguments": arguments or {}})
        content = (result or {}).get("content") or []

        # File-returning tools embed a base64 resource instead of text.
        for item in content:
            if item.get("type") == "resource":
                return 200, item["resource"]

        text = next((c.get("text") for c in content if c.get("type") == "text"), None)
        if text is None:
            raise MCPError(f"{name}: unexpected result shape: {result}")
        payload = json.loads(text)
        if result.get("isError") and "status" not in payload:
            # Tool-level error (unknown tool, read-only token, bad argument, ...)
            raise MCPError(f"{name}: {payload.get('error', payload)}")
        return payload.get("status"), payload.get("data")


def file_to_base64(path):
    import base64
    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode("ascii")
