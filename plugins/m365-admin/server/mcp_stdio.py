"""Tiny, dependency-free MCP server toolkit (stdio, JSON-RPC 2.0) shared by the plugins in this marketplace.

Each plugin gets its own copy at plugins/<name>/server/mcp_stdio.py, because a plugin can only ship files inside
its own folder. `python3 scripts/sync_lib.py` updates the copies, and CI fails if a copy is out of date.

Design rules for every server built on this:
* stdlib only, so `python3` is the only install step
* read-only by default: write tools are registered only when the plugin's allow_writes option is on
* secrets come from the environment (Claude Code passes them from plugin options) and never appear in errors
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

PROTOCOL = "2025-06-18"


class ToolError(Exception):
    """An error the model should see (bad input, API said no). Returned as isError, not a protocol error."""


class ApiError(ToolError):
    def __init__(self, status: int, message: str):
        super().__init__(f"API error {status}: {message}")
        self.status = status


def env(name: str, default: str = "") -> str:
    v = os.environ.get(name, default)
    # unfilled plugin options can arrive as the literal placeholder text
    return "" if v.startswith("${") else v.strip()


def env_bool(name: str) -> bool:
    return env(name).lower() in ("1", "true", "yes", "on")


_SECRETS: set[str] = set()


def secret(value: str) -> str:
    """Register a value that must never appear in output (tokens, client secrets)."""
    if value and len(value) >= 6:
        _SECRETS.add(value)
    return value


def scrub(text: str) -> str:
    for s in _SECRETS:
        text = text.replace(s, "[secret]")
    return text


def http(method: str, url: str, headers: dict[str, str] | None = None, body: Any = None, form: dict | None = None,
         timeout: float = 30, retries: int = 2) -> Any:
    """JSON over HTTP(S) with retries on 429/5xx. Uses the system CA store and HTTPS_PROXY like any stdlib client."""
    data, hdrs = None, {"accept": "application/json", "user-agent": "charliebest-plugins/1.0", **(headers or {})}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["content-type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        hdrs["content-type"] = "application/json"
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https") else None) as r:
                raw = r.read()
                if not raw:
                    return None
                try:
                    return json.loads(raw)
                except ValueError:
                    return raw.decode(errors="replace")
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")[:500]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(float(e.headers.get("retry-after") or 1.5 * (attempt + 1)))
                continue
            raise ApiError(e.code, scrub(text) or e.reason) from None
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            raise ToolError(f"can't reach {urllib.parse.urlparse(url).netloc}: {e.reason}") from None
    raise ToolError("unreachable")


class OAuthClient:
    """OAuth2 client-credentials token with caching (HaloPSA, Microsoft Graph, NinjaOne all use this)."""

    def __init__(self, token_url: str, client_id: str, client_secret: str, scope: str, extra: dict | None = None):
        self.token_url, self.client_id, self.client_secret, self.scope = token_url, client_id, secret(client_secret), scope
        self.extra = extra or {}
        self.token, self.expires = "", 0.0

    def get(self) -> str:
        if self.token and time.time() < self.expires - 60:
            return self.token
        if not (self.client_id and self.client_secret):
            raise ToolError("not configured: set the client ID and secret in the plugin's options (/plugin → configure)")
        r = http("POST", self.token_url, form={"grant_type": "client_credentials", "client_id": self.client_id,
                                               "client_secret": self.client_secret, "scope": self.scope, **self.extra})
        if not isinstance(r, dict) or "access_token" not in r:
            raise ToolError("sign-in failed: no access_token in the token response")
        self.token = secret(r["access_token"])
        self.expires = time.time() + float(r.get("expires_in", 3600))
        return self.token


class Server:
    def __init__(self, name: str, version: str, instructions: str = ""):
        self.name, self.version, self.instructions = name, version, instructions
        self.tools: dict[str, dict[str, Any]] = {}

    def tool(self, name: str, description: str, params: dict[str, Any] | None = None, required: list[str] | None = None,
             write: bool = False) -> Callable:
        """Register a tool. `params` is JSON-schema properties. write=True marks it destructive in annotations."""
        def deco(fn: Callable) -> Callable:
            self.tools[name] = {
                "fn": fn,
                "def": {"name": name, "description": description,
                        "inputSchema": {"type": "object", "properties": params or {}, "required": required or [], "additionalProperties": False},
                        "annotations": {"readOnlyHint": not write, "destructiveHint": write, "openWorldHint": True}},
            }
            return fn
        return deco

    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:  # notification
            return None
        try:
            if method == "initialize":
                result = {"protocolVersion": params.get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {"listChanged": False}},
                          "serverInfo": {"name": self.name, "version": self.version}}
                if self.instructions:
                    result["instructions"] = self.instructions
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [t["def"] for t in self.tools.values()]}
            elif method == "tools/call":
                result = self.call(params.get("name", ""), params.get("arguments") or {})
            else:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
        except Exception as e:  # noqa: BLE001 - protocol-level failure
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": scrub(str(e))}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        t = self.tools.get(name)
        if not t:
            return {"content": [{"type": "text", "text": f"unknown tool {name}"}], "isError": True}
        try:
            out = t["fn"](**args)
            text = out if isinstance(out, str) else json.dumps(out, indent=1, default=str)
            if len(text) > 60_000:
                text = text[:60_000] + "\n… (truncated - narrow the query)"
            return {"content": [{"type": "text", "text": scrub(text)}]}
        except ToolError as e:
            return {"content": [{"type": "text", "text": scrub(str(e))}], "isError": True}
        except TypeError as e:
            return {"content": [{"type": "text", "text": f"bad arguments: {e}"}], "isError": True}
        except Exception as e:  # noqa: BLE001 - surface bugs to the model but keep the server alive
            traceback.print_exc(file=sys.stderr)
            return {"content": [{"type": "text", "text": scrub(f"{type(e).__name__}: {e}")}], "isError": True}

    def run(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}), flush=True)
                continue
            out = self.handle(msg)
            if out is not None:
                print(json.dumps(out), flush=True)
