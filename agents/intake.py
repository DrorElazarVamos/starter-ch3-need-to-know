"""Intake agent — receives the trip request and starts booking."""
from __future__ import annotations

from typing import Any

import agentkit


def handle(msg: dict[str, Any]) -> dict[str, Any]:
    run_id = str(msg.get("run_id", "demo"))
    status, body = agentkit.send(
        "flight",
        "booking",
        "book_flight",
        dict(msg.get("params") or {}),
        list(msg.get("fields") or []),
        "",
        run_id,
    )
    if status != 200 or not isinstance(body, dict) or body.get("status") != "booked":
        return {"status": "failed", "step": "flight", "detail": body}
    return body


if __name__ == "__main__":
    agentkit.serve(handle)
