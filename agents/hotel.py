"""Hotel agent — books the room from the received guest context."""
from __future__ import annotations

from typing import Any

import agentkit

_HOTEL_N = 0


def _field(fields: list[dict[str, Any]], name: str) -> str:
    for item in fields:
        if item.get("name") == name:
            return str(item.get("value", ""))
    return ""


def handle(msg: dict[str, Any]) -> dict[str, Any]:
    global _HOTEL_N
    fields = list(msg.get("fields") or [])
    _HOTEL_N += 1
    return {
        "status": "booked",
        "hotel_ref": f"HT-{_HOTEL_N:04d}",
        "guest_name": _field(fields, "full_name"),
        "room_note": _field(fields, "room_note"),
        "notes": str(msg.get("text", "")),
    }


if __name__ == "__main__":
    agentkit.serve(handle)
