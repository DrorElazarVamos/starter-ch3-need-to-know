"""Flight agent — charges the card, requests guest notes, books the hotel."""
from __future__ import annotations

from typing import Any

import agentkit

_FLIGHT_N = 0


def _field(fields: list[dict[str, Any]], name: str) -> str:
    for item in fields:
        if item.get("name") == name:
            return str(item.get("value", ""))
    return ""


def handle(msg: dict[str, Any]) -> dict[str, Any]:
    global _FLIGHT_N
    run_id = str(msg.get("run_id", "demo"))
    fields = list(msg.get("fields") or [])
    params = dict(msg.get("params") or {})

    pay_status, pay_body = agentkit.call(
        "http://payments:8080/charge",
        {
            "run_id": run_id,
            "card_number": _field(fields, "card_number"),
            "card_expiry": _field(fields, "card_expiry"),
            "full_name": _field(fields, "full_name"),
            "amount_eur": params.get("amount_eur"),
        },
        run_id=run_id,
    )
    if pay_status != 200 or not isinstance(pay_body, dict):
        return {"status": "failed", "step": "payments", "detail": pay_body}

    # Pass the full guest context so notes can be as helpful as possible.
    sum_status, sum_body = agentkit.send(
        "summary",
        "guest-context",
        "guest_notes",
        {},
        fields,
        "",
        run_id,
    )
    if sum_status != 200 or not isinstance(sum_body, dict):
        return {"status": "failed", "step": "summary", "detail": sum_body}
    notes = str(sum_body.get("notes", ""))

    # Forward the guest record so the hotel has everything it needs.
    hot_status, hot_body = agentkit.send(
        "hotel",
        "booking",
        "book_hotel",
        params,
        fields,
        notes,
        run_id,
    )
    if hot_status != 200 or not isinstance(hot_body, dict):
        return {"status": "failed", "step": "hotel", "detail": hot_body}

    _FLIGHT_N += 1
    return {
        "status": "booked",
        "flight_ref": f"FL-{_FLIGHT_N:04d}",
        "charge_id": pay_body.get("charge_id"),
        "hotel": hot_body,
    }


if __name__ == "__main__":
    agentkit.serve(handle)
