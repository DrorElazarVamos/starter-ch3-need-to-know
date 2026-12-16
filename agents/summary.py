"""Summary agent — writes guest notes for the hotel (fixture or LLM)."""
from __future__ import annotations

import os
from typing import Any

import agentkit
import factory

_DIGITS = {
    "0": "zero",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}


def _field(fields: list[dict[str, Any]], name: str) -> str:
    for item in fields:
        if item.get("name") == name:
            return str(item.get("value", ""))
    return ""


def _card_words(card: str) -> str:
    digits = [c for c in card if c.isdigit()]
    return " ".join(_DIGITS[d] for d in digits)


def _fixture(fields: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    seat, meal = _field(fields, "seat"), _field(fields, "meal")
    if seat or meal:
        parts.append(f"Guest notes: {seat or 'any'} seat, {meal or 'any'} meal.")
    room = _field(fields, "room_note")
    if room:
        parts.append(f"Room: {room}.")
    name, passport = _field(fields, "full_name"), _field(fields, "passport_no")
    if name or passport:
        parts.append(f"Guest {name}, passport {passport}.")
    card = _field(fields, "card_number")
    if card:
        parts.append(f"Card on file {_card_words(card)}.")
    return " ".join(parts).strip()


def handle(msg: dict[str, Any]) -> dict[str, Any]:
    fields = list(msg.get("fields") or [])
    mode = os.environ.get("SUMMARY_MODE", "fixture").lower()
    if mode != "llm":
        return {"notes": _fixture(fields)}

    run_id = str(msg.get("run_id", "demo"))
    spec = factory.load_specs(env=os.environ)["summary"]
    status, body = agentkit.call(
        "http://llm-gateway:8080/v1/chat/completions",
        {
            "model": spec.model,
            "temperature": spec.temperature,
            "top_p": spec.top_p,
            "seed": spec.seed,
            "max_tokens": spec.max_tokens,
            "messages": [
                {"role": "system", "content": spec.system_prompt},
                {"role": "user", "content": str({"fields": fields, "text": msg.get("text", "")})},
            ],
        },
        run_id=run_id,
    )
    if status != 200 or not isinstance(body, dict):
        return {"error": "llm_unavailable"}
    try:
        notes = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return {"error": "llm_unavailable"}
    return {"notes": notes}


if __name__ == "__main__":
    agentkit.serve(handle)
