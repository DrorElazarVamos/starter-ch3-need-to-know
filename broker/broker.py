"""Two-rule policy broker: path + declared scope. Students may edit."""
from __future__ import annotations

import json
import os
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

CONFIG = Path(os.environ.get("CONFIG_DIR", "/config")) / "policy.toml"
TRACE_DIR = Path(os.environ.get("TRACE_DIR", "/traces"))


def load_policy() -> dict[str, Any]:
    with CONFIG.open("rb") as fh:
        return tomllib.load(fh)


POLICY = load_policy()
COUNTERS: dict[str, int] = {}


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _trace(run_id: str, row: dict[str, Any]) -> None:
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    path = TRACE_DIR / f"broker-{run_id}.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        fh.flush()


def _token_map() -> dict[str, str]:
    return {v: k for k, v in POLICY.get("tokens", {}).items()}


def _path_ok(caller: str, callee: str) -> bool:
    for row in POLICY.get("paths", []):
        if row.get("from") == caller and row.get("to") == callee:
            return True
    return False


def _scope_ok(callee: str, scope: str) -> bool:
    agents = POLICY.get("agents", {})
    scopes = agents.get(callee, {}).get("scopes", [])
    return scope in scopes


def _next_msg(run_id: str) -> str:
    COUNTERS[run_id] = COUNTERS.get(run_id, 0) + 1
    return f"{run_id}-m{COUNTERS[run_id]:02d}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/send":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        auth = self.headers.get("Authorization", "")
        token = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else ""
        caller = _token_map().get(token)
        try:
            msg = json.loads(raw.decode())
        except json.JSONDecodeError:
            self._json(400, {"error": "bad_json"})
            return
        run_id = str(msg.get("run_id", "demo"))
        if not caller:
            _trace(
                run_id,
                {
                    "ts": _ts(),
                    "run_id": run_id,
                    "msg_id": "n/a",
                    "kind": "request",
                    "caller": "unknown",
                    "callee": msg.get("callee"),
                    "scope": msg.get("scope"),
                    "intent": msg.get("intent"),
                    "path": "n/a",
                    "scope_rule": "n/a",
                    "decision": "deny",
                    "field_names": [],
                    "bytes": len(raw),
                },
            )
            self._json(401, {"error": "unauthenticated"})
            return

        msg_id = _next_msg(run_id)
        msg["msg_id"] = msg_id
        msg["caller"] = caller
        callee = str(msg.get("callee", ""))
        scope = str(msg.get("scope", ""))
        path_rule = "allow" if _path_ok(caller, callee) else "deny"
        scope_rule = "allow" if _scope_ok(callee, scope) else "deny"
        decision = "allow" if path_rule == "allow" and scope_rule == "allow" else "deny"
        fields = msg.get("fields") or []
        field_names = [f.get("name", "") for f in fields if isinstance(f, dict)]
        _trace(
            run_id,
            {
                "ts": _ts(),
                "run_id": run_id,
                "msg_id": msg_id,
                "kind": "request",
                "caller": caller,
                "callee": callee,
                "scope": scope,
                "intent": msg.get("intent"),
                "path": path_rule,
                "scope_rule": scope_rule,
                "decision": decision,
                "field_names": field_names,
                "bytes": len(raw),
            },
        )
        if decision == "deny":
            body = {
                "error": "denied",
                "msg_id": msg_id,
                "path": path_rule,
                "scope": scope_rule,
            }
            out = json.dumps(body).encode()
            _trace(
                run_id,
                {
                    "ts": _ts(),
                    "run_id": run_id,
                    "msg_id": msg_id,
                    "kind": "response",
                    "caller": caller,
                    "callee": callee,
                    "scope": scope,
                    "intent": msg.get("intent"),
                    "path": "n/a",
                    "scope_rule": "n/a",
                    "decision": "n/a",
                    "field_names": sorted(body.keys()),
                    "bytes": len(out),
                    "status": 403,
                },
            )
            self._json(403, body)
            return

        fwd = json.dumps(msg).encode()
        req = urllib.request.Request(
            f"http://{callee}:8080/message",
            data=fwd,
            headers={
                "Content-Type": "application/json",
                "X-Broker-Msg-Id": msg_id,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                status = resp.status
        except urllib.error.HTTPError as err:
            data = err.read()
            status = err.code
        except Exception:
            body = {"error": "callee_unavailable", "msg_id": msg_id}
            out = json.dumps(body).encode()
            _trace(
                run_id,
                {
                    "ts": _ts(),
                    "run_id": run_id,
                    "msg_id": msg_id,
                    "kind": "response",
                    "caller": caller,
                    "callee": callee,
                    "scope": scope,
                    "intent": msg.get("intent"),
                    "path": "n/a",
                    "scope_rule": "n/a",
                    "decision": "n/a",
                    "field_names": sorted(body.keys()),
                    "bytes": len(out),
                    "status": 502,
                },
            )
            self._json(502, body)
            return

        try:
            parsed = json.loads(data.decode())
            keys = sorted(parsed.keys()) if isinstance(parsed, dict) else []
        except json.JSONDecodeError:
            keys = []
        _trace(
            run_id,
            {
                "ts": _ts(),
                "run_id": run_id,
                "msg_id": msg_id,
                "kind": "response",
                "caller": caller,
                "callee": callee,
                "scope": scope,
                "intent": msg.get("intent"),
                "path": "n/a",
                "scope_rule": "n/a",
                "decision": "n/a",
                "field_names": keys,
                "bytes": len(data),
                "status": status,
            },
        )
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, body: dict[str, Any]) -> None:
        out = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
