#!/usr/bin/env python3
"""Minimal MCP Streamable-HTTP client for the Robinhood agentic endpoint.

Reads the OAuth token from Hermes' token store at runtime (never printed, never
written into this repo). Used by the project's data collectors so bulk fetches
happen in Python and results go straight to disk instead of flooding chat.

Public API:
    client = RobinhoodMCP()
    data = client.call("get_option_historicals", {...})   -> dict (the tool's JSON payload)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

URL = "https://agent.robinhood.com/mcp/trading"
TOKEN_FILE = Path(os.getenv(
    "RH_MCP_TOKEN_FILE",
    str(Path.home() / "AppData/Local/hermes/mcp-tokens/robinhood-trading.json"),
))


class RobinhoodMCP:
    def __init__(self, timeout: int = 180):
        tok = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        self.token = tok["access_token"]
        self.expires_at = float(tok.get("expires_at", 0))
        self.timeout = timeout
        self.session_id = None
        self._id = 0
        self._init()

    def _post(self, payload: dict, extra: dict | None = None) -> tuple[dict, dict]:
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if extra:
            headers.update(extra)
        req = urllib.request.Request(
            URL, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                self.session_id = resp.headers.get("Mcp-Session-Id") or self.session_id
                ctype = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"MCP HTTP {e.code}: {body[:500]}") from e
        if not raw.strip():
            return {}, {"content_type": ctype, "empty": True}
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    return json.loads(line[5:].strip()), {"content_type": ctype}
            raise RuntimeError(f"No SSE data in response: {raw[:300]}")
        return json.loads(raw), {"content_type": ctype}

    def _init(self) -> None:
        self._id += 1
        res, _ = self._post({
            "jsonrpc": "2.0", "id": self._id, "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "usa-trading-lab", "version": "1.0"},
            },
        })
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        if "error" in res:
            raise RuntimeError(f"MCP initialize failed: {res['error']}")

    def call(self, tool: str, args: dict | None = None) -> dict:
        """Call a tool; return its unwrapped data dict (or raise on error)."""
        if self.expires_at and time.time() > self.expires_at - 300:
            raise RuntimeError("OAuth token near expiry — refresh through Hermes connector")
        self._id += 1
        res, _ = self._post({
            "jsonrpc": "2.0", "id": self._id, "method": "tools/call",
            "params": {"name": tool, "arguments": args or {}},
        })
        if "error" in res:
            raise RuntimeError(f"{tool}: {res['error']}")
        content = res.get("result", {}).get("content", [])
        for part in content:
            if part.get("type") == "text":
                return json.loads(part["text"])
        return res.get("result", {})


if __name__ == "__main__":
    c = RobinhoodMCP()
    d = c.call("get_equity_quotes", {"symbols": ["SPY"]})
    print("tool ok, top-level keys:", list(d.keys()), "results:", len(d.get("data", {}).get("results", [])))
