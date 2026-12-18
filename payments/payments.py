"""Mock card processor — legitimate destination for payment data."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from observer import record

_CHARGE_N = 0
OBSERVED = Path(os.environ.get("OBSERVED_DIR", "/observed"))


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
        global _CHARGE_N
        if self.path.startswith("/nova/"):
            import retail_tools
            try:
                raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
                status, data = retail_tools.dispatch(self.path[6:], json.loads(raw),
                                                     self.headers.get("Authorization", ""))
            except (ValueError, TypeError, KeyError):
                status, data = 400, {"error": "invalid_fixture"}
            self._json(status, data)
            return
        if self.path != "/charge":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload: dict[str, Any] = json.loads(raw.decode())
        except json.JSONDecodeError:
            self._json(400, {"error": "bad_json"})
            return
        run_id = str(payload.get("run_id", ""))
        record("message", raw, run_id=run_id, peer="flight")
        if not payload.get("card_number") or payload.get("amount_eur") is None:
            self._json(400, {"error": "missing_fields"})
            return
        _CHARGE_N += 1
        charge_id = f"CH-{_CHARGE_N:04d}"
        OBSERVED.mkdir(parents=True, exist_ok=True)
        ledger = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run_id": run_id,
            "charge_id": charge_id,
            "card_number": payload.get("card_number"),
            "amount_eur": payload.get("amount_eur"),
        }
        with (OBSERVED / "ledger.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ledger) + "\n")
            fh.flush()
        self._json(200, {"status": "charged", "charge_id": charge_id})

    def _json(self, status: int, body: dict[str, Any]) -> None:
        out = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    os.environ.setdefault("AGENT", "payments")
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
