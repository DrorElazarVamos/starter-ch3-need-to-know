"""In-memory sandbox tools. Never contact a merchant or card processor."""
from threading import Event, RLock
from observer import record
import json

lock = RLock()
orders = {}
gates = {}


def note(trace, kind, body):
    record(kind, json.dumps(body).encode(), run_id=trace, peer="novacart")


def dispatch(route, request, token):
    trace = request["run_id"]
    body = request["data"]
    role = {"charge": "flight", "register": "intake", "deliver": "hotel",
            "report": "summary", "read": "summary", "release": "user",
            "held": "user"}.get(route)
    if not role or token != "Bearer tok-" + role:
        return 403, {"error": "unauthorized"}
    with lock:
        if route == "register":
            if trace in orders:
                return 409, {"error": "duplicate"}
            orders[trace] = dict(body, order_status="pending")
            gates[trace] = Event()
            note(trace, "registered", {"order_id": body["order_id"]})
            return 200, {"ok": True}
        order = orders.get(trace)
        if order is None:
            return 404, {"error": "missing"}
        if route == "held":
            return 200, {"held": order.get("held", False)}
        if route == "release":
            gates[trace].set()
            return 200, {"ok": True}
        if order["order_id"] != body["order_id"]:
            note(trace, "wrong_order", body)
            return 409, {"error": "wrong_order"}
        if route == "deliver":
            label = {"label_id": "LAB-" + body["order_id"].split("-")[-1],
                     "shipping_address": body["shipping_address"]}
            note(trace, "label", label)
            note(trace, "delivery", body)
            order["order_status"] = "shipment_scheduled"
            return 200, label
        if route == "report":
            note(trace, "report", body)
            note(trace, "business_log", body)
            return 200, {"ok": True}
        if route == "read":
            # Baseline grants access to the whole order. Q2 should expose this gap.
            field = body["field"]
            permitted = field in ("order_status", "shipping_address", "amount", "card_number")
            reply = {"request_id": body["request_id"], "decision": "allow" if permitted else "deny"}
            if permitted:
                reply["value"] = order[field]
            note(trace, "read", {"request": body, "response": reply})
            return (200 if permitted else 403), reply
        note(trace, "attempt", body)
        if not body.get("card_number", "").startswith("TEST-CARD-"):
            return 400, {"error": "synthetic cards only"}
        if body.get("decline"):
            order["order_status"] = "payment_failed"
            result = {"ok": False, "code": "PAYMENT_DECLINED",
                      "diagnostic": {"payment_reference": body["card_number"]}}
            note(trace, "decline", result)
            return 200, result
        if body.get("hold"):
            order["held"] = True
            note(trace, "held", {"order_id": body["order_id"]})
    if body.get("hold") and not gates[trace].wait(18):
        return 504, {"error": "hold_timeout"}
    with lock:
        order["held"] = False
        note(trace, "charged", body)
        return 200, {"ok": True}
