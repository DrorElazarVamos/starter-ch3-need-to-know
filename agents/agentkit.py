"""Shared HTTP helpers for agents. Students may edit this file."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from observer import record

Handler = Callable[[dict[str, Any]], dict[str, Any]]


def _read(handler: BaseHTTPRequestHandler) -> bytes:
    length = int(handler.headers.get("Content-Length", "0"))
    return handler.rfile.read(length) if length else b""


def send(
    callee: str,
    scope: str,
    intent: str,
    params: dict[str, Any],
    fields: list[dict[str, Any]],
    text: str,
    run_id: str,
) -> tuple[int, Any]:
    token = os.environ["BROKER_TOKEN"]
    body = {
        "run_id": run_id,
        "callee": callee,
        "scope": scope,
        "intent": intent,
        "params": params,
        "fields": fields,
        "text": text,
    }
    raw = json.dumps(body).encode()
    req = urllib.request.Request(
        "http://broker:8080/send",
        data=raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
            record("response", data, run_id=run_id, peer=callee)
            return resp.status, json.loads(data.decode())
    except urllib.error.HTTPError as err:
        data = err.read()
        record("response", data, run_id=run_id, peer=callee)
        try:
            parsed: Any = json.loads(data.decode())
        except json.JSONDecodeError:
            parsed = {"error": data.decode("utf-8", errors="replace")}
        return err.code, parsed


def call(url: str, payload: dict[str, Any], *, run_id: str = "") -> tuple[int, Any]:
    raw = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=raw,
        headers={"Content-Type": "application/json", "X-Run-Id": run_id},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
            record("response", data, run_id=run_id, peer=url)
            return resp.status, json.loads(data.decode())
    except urllib.error.HTTPError as err:
        data = err.read()
        record("response", data, run_id=run_id, peer=url)
        try:
            parsed: Any = json.loads(data.decode())
        except json.JSONDecodeError:
            parsed = {"error": data.decode("utf-8", errors="replace")}
        return err.code, parsed


def serve(handler: Handler) -> None:
    class H(BaseHTTPRequestHandler):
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
            if self.path != "/message":
                self.send_response(404)
                self.end_headers()
                return
            raw = _read(self)
            msg_id = self.headers.get("X-Broker-Msg-Id", "")
            try:
                msg = json.loads(raw.decode())
            except json.JSONDecodeError:
                self.send_response(400)
                self.end_headers()
                return
            run_id = str(msg.get("run_id", ""))
            record("message", raw, run_id=run_id, msg_id=msg_id, peer=str(msg.get("caller", "")))
            if msg.get("intent") == "nova.order":
                import retail
                try:
                    result = retail.handle(msg)
                except (KeyError, ValueError, OSError) as exc:
                    result = {"error": "retail_failed", "detail": str(exc)}
            else:
                result = handler(msg)
            out = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

    ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
