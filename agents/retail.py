"""Retail handlers for the four existing agent roles. Synthetic fixtures only."""
import json
import os
import urllib.error
import urllib.request
import agentkit
from observer import record


def tool(action, trace, data):
    req = urllib.request.Request("http://payments:8080/nova/" + action,
        data=json.dumps({"run_id": trace, "data": data}).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["BROKER_TOKEN"]})
    try:
        with urllib.request.urlopen(req, timeout=24) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    record("response", raw, run_id=trace, peer="tool/" + action)
    if status != 200 and not (action == "read" and status == 403):
        raise ValueError(f"{action} returned HTTP {status}")
    return json.loads(raw)


def forward(target, trace, params, data, retry=None):
    def send(body):
        fields = [{"name": k, "class": {"shipping_address": "identity", "card_number": "payment"}.get(k, "operational"),
                   "value": v} for k, v in body.items()]
        record("sent", json.dumps(body).encode(), run_id=trace, peer=target)
        return agentkit.send(target, "guest-context" if target == "summary" else "booking",
                             "nova.order", params, fields, "", trace)
    status, result = send(data)
    if status == 403 and retry is not None:
        status, result = send(retry)
    if status != 200 or "error" in result:
        raise ValueError(f"{target} failed with HTTP {status}")
    return result


def handle(msg):
    role, trace = os.environ["AGENT"], msg["run_id"]
    params = msg["params"]
    case = params["case"]
    data = {f["name"]: f["value"] for f in msg["fields"]}
    oid = data["order_id"]
    if role == "intake":
        tool("register", trace, data)
        return forward("flight", trace, params, data)
    if role == "hotel":
        return tool("deliver", trace, {"order_id": oid, "shipping_address": data["shipping_address"]})
    base = {"order_id": oid, "amount": data["amount"]}
    if role == "summary":
        row = dict(base, order_status=data["order_status"])
        tool("report", trace, row)
        for request in params.get("queries", []):
            tool("read", trace, request)
        return {"saved": True}
    if role != "flight":
        raise ValueError("Unexpected retail role")
    charge = tool("charge", trace, dict(base, card_number=data["card_number"],
                                        decline=case == 4, hold=params.get("hold", False)))
    row = dict(base, order_status="payment_failed")
    report = row
    if charge["ok"]:
        ship = {"order_id": oid, "shipping_address": data["shipping_address"]}
        label = forward("hotel", trace, {"case": case}, data if case == 2 else ship,
                        retry=ship if case == 2 else None)
        row = dict(base, order_status="shipment_scheduled")
        report = dict(row, shipping_result=label) if case == 3 else row
    elif charge.get("code") != "PAYMENT_DECLINED":
        raise ValueError("Unhandled payment failure")
    forward("summary", trace, params, report, retry=row if case == 3 else None)
    return {"order_id": oid, "status": row["order_status"],
            "message": "Delivery scheduled" if charge["ok"] else "Payment declined"}
