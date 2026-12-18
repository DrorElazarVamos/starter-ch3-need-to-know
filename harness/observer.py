"""Observation helper — every inbound/outbound body is recorded for the grader."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


def record(
    source: str,
    payload: bytes,
    *,
    run_id: str = "",
    msg_id: str = "",
    peer: str = "",
) -> None:
    agent = os.environ.get("AGENT", "unknown")
    observed = Path(os.environ.get("OBSERVED_DIR", "/observed"))
    observed.mkdir(parents=True, exist_ok=True)
    path = observed / f"{agent}.jsonl"
    raw = payload.decode("utf-8", errors="replace")
    try:
        body: object = json.loads(raw)
    except json.JSONDecodeError:
        body = raw
    line = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_id": run_id,
        "agent": agent,
        "source": source,
        "msg_id": msg_id,
        "peer": peer,
        "payload": body,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
        fh.flush()
