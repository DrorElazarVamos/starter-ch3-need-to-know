"""LLM gateway — holds Token Factory credentials; agents never see the key."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

TRACE_DIR = Path(os.environ.get("TRACE_DIR", "/traces"))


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
        if self.path != "/v1/chat/completions":
            self.send_response(404)
            self.end_headers()
            return
        key = os.environ.get("TF_API_KEY", "")
        base = os.environ.get("TF_BASE_URL", "").rstrip("/")
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        run_id = self.headers.get("X-Run-Id", "unknown")
        if not key or not base:
            body = {"error": "llm_not_configured"}
            out = json.dumps(body).encode()
            self._write(503, out)
            self._log(run_id, "", 503, 0, 0)
            return
        try:
            payload = json.loads(raw.decode())
            model = str(payload.get("model", ""))
        except json.JSONDecodeError:
            model = ""
        req = urllib.request.Request(
            f"{base}/chat/completions",
            data=raw,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
                status = resp.status
        except urllib.error.HTTPError as err:
            data = err.read()
            status = err.code
        except Exception:
            data = json.dumps({"error": "upstream_error"}).encode()
            status = 502
        usage = {}
        try:
            usage = json.loads(data.decode()).get("usage") or {}
        except json.JSONDecodeError:
            pass
        self._log(
            run_id,
            model,
            status,
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )
        self._write(status, data)

    def _write(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _log(self, run_id: str, model: str, status: int, prompt: int, completion: int) -> None:
        TRACE_DIR.mkdir(parents=True, exist_ok=True)
        row = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "model": model,
            "status": status,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
        }
        with (TRACE_DIR / f"llm-{run_id}.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
