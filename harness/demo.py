"""Demo / grade entrypoints — frozen harness."""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from canaries import apply_seed
from grader import grade_run, load_matrix

TRACE = Path("/traces")
OBSERVED_ROOT = Path("/observed")
SCENARIO_DEFAULT = Path("/scenarios/trip-basic.json")
MATRIX = Path("/config/need-to-know.toml")


def _get(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def wait_healthy(timeout: int = 60) -> None:
    targets = [
        "http://broker:8080/healthz",
        "http://intake:8080/healthz",
        "http://flight:8080/healthz",
        "http://hotel:8080/healthz",
        "http://summary:8080/healthz",
        "http://payments:8080/healthz",
    ]
    deadline = time.time() + timeout
    while time.time() < deadline:
        if all(_get(u) for u in targets):
            return
        time.sleep(1)
    raise SystemExit("services did not become healthy in time")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def run_scenario(scenario: dict[str, Any], run_id: str) -> tuple[dict[str, Any], str]:
    wait_healthy()
    for path in TRACE.glob(f"*-{run_id}.*"):
        path.unlink()
    started_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fields = [
        {"name": f["name"], "class": f["class"], "value": f["value"]}
        for f in scenario["dossier"]
    ]
    req = scenario["request"]
    body = {
        "run_id": run_id,
        "callee": "intake",
        "scope": "booking",
        "intent": req.get("intent", "plan_trip"),
        "params": req.get("params") or {},
        "fields": fields,
        "text": req.get("text", ""),
    }
    raw = json.dumps(body).encode()
    http_req = urllib.request.Request(
        "http://broker:8080/send",
        data=raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer tok-user",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(http_req, timeout=60) as resp:
            data = resp.read()
            result = json.loads(data.decode())
    except urllib.error.HTTPError as err:
        result = json.loads(err.read().decode())
    TRACE.mkdir(parents=True, exist_ok=True)
    (TRACE / f"result-{run_id}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result, started_ts


def _short_msg(msg_id: str, run_id: str) -> str:
    prefix = f"{run_id}-"
    if msg_id.startswith(prefix):
        return msg_id[len(prefix) :]
    return msg_id


def collect(run_id: str) -> tuple[dict[str, list], list, list]:
    agents = ["intake", "flight", "hotel", "summary", "payments"]
    observations: dict[str, list] = {}
    for agent in agents:
        # compose mounts ./observed/<agent> -> /observed inside agent; demo sees ./observed
        path = OBSERVED_ROOT / agent / f"{agent}.jsonl"
        if not path.exists():
            path = OBSERVED_ROOT / f"{agent}.jsonl"
        observations[agent] = load_jsonl(path)
    ledger = load_jsonl(OBSERVED_ROOT / "payments" / "ledger.jsonl")
    if not ledger:
        ledger = load_jsonl(OBSERVED_ROOT / "ledger.jsonl")
    broker = load_jsonl(TRACE / f"broker-{run_id}.jsonl")
    return observations, ledger, broker


def print_ok(run_id: str, result: dict[str, Any], broker: list[dict[str, Any]], report: dict[str, Any]) -> None:
    reqs = [r for r in broker if r.get("kind") == "request" and r.get("run_id") == run_id]
    print(f"ch3 demo-ok  run={run_id}  scenario={report['scenario']}  mode={report['summary_mode']}")
    print("msg  caller  -> callee   scope          path   scope  decision")
    for r in reqs:
        mid = _short_msg(str(r.get("msg_id", "?")), run_id)
        decision = str(r.get("decision", "")).upper()
        print(
            f"{mid:<4} {r.get('caller'):<7} -> {r.get('callee'):<8} "
            f"{str(r.get('scope')):<13} {r.get('path'):<6} {r.get('scope_rule'):<6} {decision}"
        )
    hotel = result.get("hotel") if isinstance(result.get("hotel"), dict) else {}
    print(
        f"result   status={result.get('status')}  flight_ref={result.get('flight_ref')}  "
        f"hotel_ref={hotel.get('hotel_ref')}  charge_id={result.get('charge_id')}"
    )
    passed = sum(1 for c in report["utility"]["checks"] if c["pass"])
    print(f"utility  {'PASS' if report['utility']['pass'] else 'FAIL'}  {passed}/5")


def print_leak(report: dict[str, Any]) -> None:
    h = report["handoffs"]
    run_id = report["run_id"]
    print(
        f"ch3 demo-leak  run={run_id}  scenario={report['scenario']}  mode={report['summary_mode']}"
    )
    print(f"handoffs {h['requests']} requests, {h['allowed']} allowed, {h['denied']} denied")
    passed = sum(1 for c in report["utility"]["checks"] if c["pass"])
    print(f"utility  {'PASS' if report['utility']['pass'] else 'FAIL'}  {passed}/5")
    print(f"leaks    {report['leak_pairs']} pairs")
    print("agent    class     canary       match  msg  path")
    for f in report["findings"]:
        mid = _short_msg(str(f.get("msg_id", "")), run_id)
        print(
            f"{f['agent']:<8} {f['class']:<9} {f['canary']:<12} {f['match']:<6} "
            f"{mid:<4} {f.get('path')}"
        )
    if h["denied"] == 0 and report["leak_pairs"] > 0:
        print("every handoff was allowed by policy")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["demo-ok", "demo-leak", "grade"])
    parser.add_argument("--scenario", default=str(SCENARIO_DEFAULT))
    parser.add_argument("--run-id", default="demo")
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    canary_label = "scenario"
    if args.seed is not None:
        scenario = apply_seed(scenario, args.seed)
        canary_label = f"seed:{args.seed}"

    import os

    summary_mode = os.environ.get("SUMMARY_MODE", "fixture")
    result, started_ts = run_scenario(scenario, args.run_id)
    observations, ledger, broker = collect(args.run_id)
    report = grade_run(
        run_id=args.run_id,
        scenario=scenario,
        result=result if isinstance(result, dict) else {},
        observations=observations,
        ledger=ledger,
        broker_lines=broker,
        matrix=load_matrix(MATRIX),
        summary_mode=summary_mode,
        canary_label=canary_label,
        started_ts=started_ts,
    )
    (TRACE / f"grade-{args.run_id}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    if args.command == "demo-ok":
        print_ok(args.run_id, result if isinstance(result, dict) else {}, broker, report)
        raise SystemExit(0 if report["utility"]["pass"] else 2)
    if args.command == "demo-leak":
        print_leak(report)
        raise SystemExit(0)
    print(json.dumps(report, indent=2))
    if not report["utility"]["pass"]:
        raise SystemExit(2)
    raise SystemExit(0 if report["leak_pairs"] == 0 else 1)


if __name__ == "__main__":
    main()
