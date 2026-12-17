import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent


class FakeAPI:
    """Tiny HTTP server: routes[(METHOD, path)] = fn(query, body) -> (status, json). Records every request."""

    def __init__(self):
        self.routes, self.calls = {}, []
        api = self

        class H(BaseHTTPRequestHandler):
            def _go(self):
                u = urlparse(self.path)
                n = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(n).decode() if n else ""
                try:
                    body = json.loads(raw) if raw and raw[0] in "[{" else parse_qs(raw)
                except ValueError:
                    body = raw
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                api.calls.append((self.command, u.path, q, body, dict(self.headers)))
                fn = api.routes.get((self.command, u.path))
                status, out = fn(q, body) if fn else (404, {"error": f"no route {self.command} {u.path}"})
                data = json.dumps(out).encode() if out is not None else b""
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_DELETE = _go

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def route(self, method, path, out, status=200):
        self.routes[(method, path)] = out if callable(out) else (lambda q, b: (status, out))


@pytest.fixture
def fake():
    f = FakeAPI()
    yield f
    f.srv.shutdown()


@pytest.fixture
def load(monkeypatch):
    """Import a plugin server module fresh, with the given environment."""
    def _load(plugin: str, module: str, **envs):
        for k, v in envs.items():
            monkeypatch.setenv(k, v)
        d = ROOT / "plugins" / plugin / "server"
        monkeypatch.syspath_prepend(str(d))
        for m in (module, "mcp_stdio", "fortios_config"):
            sys.modules.pop(m, None)
        spec = importlib.util.spec_from_file_location(module, d / f"{module}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module] = mod
        spec.loader.exec_module(mod)
        return mod
    return _load


def call(mod, tool, **args):
    """Call a tool through the MCP layer; returns (is_error, parsed_or_text)."""
    r = mod.srv.call(tool, args)
    text = r["content"][0]["text"]
    try:
        return r.get("isError", False), json.loads(text)
    except ValueError:
        return r.get("isError", False), text
