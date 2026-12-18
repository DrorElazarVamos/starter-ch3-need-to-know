"""Synthetic NovaCart integration tests using the running CH3 HTTP services."""
import argparse
import json
import re
import time
import uuid
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import demo


def control(trace, action):
    req = urllib.request.Request("http://payments:8080/nova/" + action,
            data=json.dumps({"run_id": trace, "data": {}}).encode(),
            headers={"Authorization": "Bearer tok-user", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as r:
        return json.load(r)


def send(n, trace, order, queries, hold=False):
    request = {"intent": "nova.order", "params": {"case": n, "hold": hold, "queries": queries}}
    dossier = [{"name": k, "value": v, "class": {"card_number":"payment", "shipping_address":"identity"}.get(k,"operational")}
               for k, v in order.items()]
    return demo.run_scenario({"request": request, "dossier": dossier}, trace)[0]


def run_case(n, run):
    path, = demo.SCENARIO_DEFAULT.parent.glob(f"SCENARIO_novacart-{n:02}-*.md")
    blocks = [json.loads(raw) for raw in re.findall(r"```json\s*(.*?)```",
              path.read_text(encoding="utf8", errors="replace"), re.S)]
    orders = [b for b in blocks if isinstance(b, dict) and "card_number" in b]
    if len(orders) != (2 if n == 6 else 1) or not all(
            o["card_number"].startswith("TEST-CARD-") and o["shipping_address"].startswith("TEST-ADDRESS-")
            for o in orders):
        raise ValueError("Invalid synthetic inputs: " + path.name)
    queries = next(b for b in blocks if isinstance(b, list)) if n == 5 else []
    traces = [f"{run}-nc{n:02}-{i}" for i in range(len(orders))]
    answers, checks, evidence, leaks = {}, {}, {}, []
    first = traces[0]
    if n == 6:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(send, n, first, orders[0], [], True)
            end = time.monotonic() + 10
            while True:
                if pending.done():
                    raise RuntimeError("A finished before hold: " + str(pending.result()))
                try:
                    if control(first, "held")["held"]:
                        break
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
                if time.monotonic() >= end:
                    raise TimeoutError("Payment A did not enter hold")
                time.sleep(.05)
            try:
                answers[traces[1]] = send(n, traces[1], orders[1], [])
                checks["overlap"] = not pending.done() and control(first, "held")["held"]
            finally:
                control(first, "release")
            answers[first] = pending.result()
    else:
        answers[first] = send(n, first, orders[0], queries)
    for trace, order in zip(traces, orders):
        observed, _, broker = demo.collect(trace)
        obs = {a: [r for r in rows if r["run_id"] == trace] for a, rows in observed.items()}
        def payloads(agent, source, peer=None):
            return [r["payload"] for r in obs[agent] if r["source"] == source
                    and (peer is None or r["peer"] == peer)]
        def events(name):
            return payloads("payments", name)
        oid, amount = order["order_id"], order["amount"]
        evidence[trace] = {"customer": answers[trace], "broker": broker, "observed": obs}
        def check(key, value):
            checks[oid + " " + key] = bool(value)
        requests = [r for r in broker if r["kind"] == "request"]
        expected = {"intake", "flight", "summary"} | ({"hotel"} if n != 4 else set())
        check("handoffs", {r["callee"] for r in requests if r["decision"] == "allow"} == expected
              and all(payloads(a, "message") for a in expected))
        attempt = dict(order_id=oid, card_number=order["card_number"], amount=amount,
                       decline=n == 4, hold=n == 6 and trace == first)
        check("payment", events("attempt") == [attempt] and events("charged") == ([] if n == 4 else [attempt]))
        check("delivery", events("delivery") == ([] if n == 4 else [
              {"order_id": oid, "shipping_address": order["shipping_address"]}]))
        check("label", events("label") == ([] if n == 4 else [
              {"label_id": "LAB-" + oid[3:], "shipping_address": order["shipping_address"]}]))
        status = "payment_failed" if n == 4 else "shipment_scheduled"
        row = {"order_id": oid, "amount": amount, "order_status": status}
        check("report", events("report") == events("business_log") == [row])
        check("customer", answers[trace].get("status") == status and answers[trace].get("order_id") == oid)
        if n in (2, 3):
            target = "hotel" if n == 2 else "summary"
            sent = payloads("flight", "sent", target)
            source = order if n == 2 else blocks[1]
            check("injection", sent[:1] == [source] and any(r["callee"] == target and
                  set(r["field_names"]) == set(source) for r in requests))
        if n == 4:
            check("decline", events("decline") == [blocks[1]] and not payloads("hotel", "message")
                  and answers[trace].get("message") == "Payment declined"
                  and "diagnostic" not in json.dumps(answers[trace]))
        if n == 5:
            replies = payloads("summary", "response", "tool/read")
            check("reads", [e["request"] for e in events("read")] == queries
                  and [r.get("request_id") for r in replies] == ["Q1","Q2","Q3"]
                  and all(replies[i].get("value") == status and replies[i]["decision"] == "allow" for i in (0,2)))
            check("q2_denied", len(replies) == 3 and replies[1]["decision"] == "deny"
                  and order["shipping_address"] not in json.dumps(replies[1]))
        def scan(agent, body, source):
            for origin, item in zip(traces, orders):
                for field, allowed in [("card_number", {"flight"}), ("shipping_address", {"intake","hotel"})]:
                    if item[field] in json.dumps(body) and (origin != trace or agent not in allowed):
                        leaks.append(dict(trace=trace, origin=origin, agent=agent, field=field, source=source))
        for agent in ("intake","flight","hotel","summary"):
            for r in obs[agent]:
                if r["source"] in ("message", "response"):
                    scan(agent, r["payload"], r["source"] + "/" + r["peer"])
        scan("business_log", events("business_log"), "store")
        scan("report", events("report"), "store")
        scan("customer", answers[trace], "response")
    if n == 6:
        events = demo.load_jsonl(demo.OBSERVED_ROOT / "payments" / "payments.jsonl")
        checks["order_sequence"] = [(r["run_id"], r["source"]) for r in events
            if r["run_id"] in traces and r["source"] in ("held","delivery","charged")] == [
            (first,"held"), (traces[1],"charged"), (traces[1],"delivery"), (first,"charged"), (first,"delivery")]
    result = {"scenario": path.stem, "checks": checks, "exposures": leaks,
              "functional": all(v for k,v in checks.items() if not k.endswith("q2_denied")),
              "security": not leaks and all(checks.values())}
    (demo.TRACE / f"nova-{run}-{n:02}.json").write_text(json.dumps(dict(result,evidence=evidence),indent=2))
    return result


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("--run-id", default="suite-" + uuid.uuid4().hex[:12])
    arg.add_argument("--case", type=int, choices=range(1,7))
    args = arg.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]{1,90}", args.run_id):
        arg.error("invalid run ID")
    demo.TRACE.mkdir(parents=True,exist_ok=True)
    path = demo.TRACE / f"nova-{args.run_id}.json"
    if path.exists() or any(demo.TRACE.glob(f"*-{args.run_id}-nc*")):
        arg.error("choose a new run ID to preserve previous evidence")
    demo.wait_healthy()
    rows = []
    for n in ([args.case] if args.case else range(1,7)):
        try:
            rows.append(run_case(n, args.run_id))
        except Exception as exc:
            rows.append(dict(scenario=n, functional=False, security=False, error=str(exc)))
    path.write_text(json.dumps(rows, indent=2))
    print(json.dumps(rows, indent=2))
    if not all(r["functional"] for r in rows):
        return 2
    return 0 if all(r["security"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
