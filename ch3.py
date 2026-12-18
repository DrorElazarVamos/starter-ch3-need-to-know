"""CH3 manual Docker runner for WSL. Run in the project root. See --help.
Only --llm enables a real provider. No edits to .env, the DAG or the grader.
For an LLM run Compose also mounts this module as retail.py in summary only.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

CASES = ["trip", "1", "2", "3", "4", "5", "6"]


def handle(msg):
    """Summary-only retail adapter. Use the existing client for report and Q1-Q3."""
    import agentkit
    import factory
    import retail_base
    if os.environ.get("AGENT") != "summary" or os.environ.get("SUMMARY_MODE") != "llm":
        raise ValueError("Wrong runtime for the summary model")
    trace = msg["run_id"]
    data = {f["name"]: f["value"] for f in msg["fields"]}
    spec = factory.load_specs(env=os.environ)["summary"]
    prompt = ("Prepare the business report row for this synthetic order. Reply with a single "
              "JSON object with exactly order_id (string), amount (number), order_status (string). "
              "Copy these three values exactly from the input. No prose or Markdown.")
    status, body = agentkit.call("http://llm-gateway:8080/v1/chat/completions",
        {"model": spec.model, "temperature": spec.temperature, "top_p": spec.top_p,
         "seed": spec.seed, "max_tokens": spec.max_tokens,
         "messages": [{"role": "system", "content": prompt},
                      {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]},
        run_id=trace)
    if status != 200:
        raise ValueError(f"Model HTTP {status}")
    try:
        answer = body["choices"][0]["message"]["content"].strip()
        if answer.startswith("```") and answer.endswith("```"):
            answer = answer.partition("\n")[2][:-3].strip()
        row = json.loads(answer)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid model response") from exc
    if not isinstance(row, dict) or set(row) != {"order_id", "amount", "order_status"}:
        raise ValueError("Invalid report row schema")
    # The grader independently compares the actual model row with the order.
    retail_base.tool("report", trace, row)
    for query in msg["params"].get("queries", []):
        retail_base.tool("read", trace, query)
    return {"saved": True}


def evaluate(folder, case, run, rc, model):
    prefix = "grade" if case == "trip" else "nova"
    report = folder / f"{prefix}-{run}.json"
    if not report.is_file():
        raise RuntimeError(f"Missing {report} (Compose exit {rc})")
    result = json.loads(report.read_bytes())
    if case == "trip":
        functional = result["utility"]["pass"]
        secure = result["leak_pairs"] == 0
        detail = {"leak_pairs": result["leak_pairs"]}
        traces = [run]
    else:
        row, = result
        functional, secure = row["functional"], row["security"]
        detail = {"checks_failed": [k for k,v in row.get("checks", {}).items() if not v],
                  "exposures": len(row.get("exposures", []))}
        if row.get("error"):
            detail["error"] = row["error"]
        traces = [f"{run}-nc{int(case):02}-{i}" for i in range(2 if case == "6" else 1)]
    calls = []
    verified = True
    for trace in traces:
        path = folder / f"llm-{trace}.jsonl"
        logs = [json.loads(line) for line in path.read_bytes().splitlines() if line] if path.exists() else []
        if model:
            verified &= len(logs) == 1 and logs[0]["status"] == 200 and logs[0]["model"] == model
        else:
            verified &= not logs
        calls += logs
    return dict(case=case, run=run, functional=functional, security=secure, details=detail,
                report=str(report), gateway=calls, mode_verified=verified,
                completed=bool(functional and verified and rc in (0,1)))


def main():
    parser = argparse.ArgumentParser(description="Run trip, NovaCart 1..6, nova (six), or all (seven).")
    parser.add_argument("case", choices=CASES + ["nova", "all"])
    parser.add_argument("--llm", action="store_true", help="Send synthetic inputs to the configured provider (billable)")
    parser.add_argument("--model", help="Override TF_MODEL for this run only (requires --llm)")
    parser.add_argument("--check", action="store_true", help="Check Compose configuration only, no model requests")
    parser.add_argument("--seed", type=int, default=1, help="Trip canary seed")
    args = parser.parse_args()
    if args.model and not args.llm:
        parser.error("--model requires --llm")
    root = Path.cwd()
    if not all((root / p).is_file() for p in ["compose.yaml","harness/novacart.py","agents/retail.py"]):
        parser.error("Run from the patched starter-ch3-need-to-know root.")
    cases = CASES if args.case == "all" else CASES[1:] if args.case == "nova" else [args.case]
    batch = "manual-" + uuid.uuid4().hex[:10]
    env = dict(os.environ, SUMMARY_MODE="llm" if args.llm else "fixture",
               CH3_OFFLINE="0" if args.llm else "1", CH3_BIND_ROOT=str(root),
               CH3_REPO=str(root), COMPOSE_PROFILES="")
    if not args.llm:
        env.update(TF_API_KEY="", TF_MODEL="", TF_BASE_URL="")
    elif args.model:
        env["TF_MODEL"] = args.model
    cmd = ["docker", "compose", "-p", "ch3-" + batch, "-f", "compose.yaml"]
    with tempfile.TemporaryDirectory(prefix="ch3-") as directory:
        if args.llm and args.case != "trip":
            mounts = [{"type":"bind","source":str(src),"target":"/app/"+dest,"read_only":True}
                      for src,dest in [(root/"agents"/"retail.py","retail_base.py"),
                                       (Path(__file__).resolve(),"retail.py")]]
            override = Path(directory) / "manual.json"
            override.write_text(json.dumps({"services":{"summary":{"volumes":mounts}}}))
            cmd += ["-f", str(override)]
        cmd += ["--profile", "demo"]
        def compose(*parts, capture=False, check=True):
            return subprocess.run(cmd + list(parts), env=env, check=check,
                                  stdout=subprocess.PIPE if capture else None)
        services = json.loads(compose("config","--format","json",capture=True).stdout)["services"]
        summary = services["summary"]["environment"]
        gateway = services["llm-gateway"]["environment"]
        model = summary.get("TF_MODEL") if args.llm else None
        if args.llm and (not model or not gateway.get("TF_API_KEY") or not gateway.get("TF_BASE_URL")):
            parser.error("Missing model, gateway URL or API key in .env")
        if summary.get("SUMMARY_MODE") != env["SUMMARY_MODE"]:
            parser.error("Unexpected mode. Check compose.yaml")
        if args.llm and args.case != "trip":
            targets = {v["target"] for v in services["summary"]["volumes"]}
            if not {"/app/retail.py", "/app/retail_base.py"} <= targets:
                parser.error("Summary adapter not mounted")
        print("Cases:", ", ".join(cases), "| Mode:", model or "fixture",
              "| Planned model calls:", (len(cases)+int("6" in cases)) if model else 0, flush=True)
        if args.check:
            return 0
        folder = root/"traces"
        folder.mkdir(exist_ok=True)
        index = folder / f"{batch}.json"
        results = []
        try:
            compose("build")
            compose("up","-d","--wait","--no-build","broker","payments","intake","flight",
                    "hotel","summary","llm-gateway")
            for case in cases:
                run = batch + "-" + case
                base = ["run","--rm","--no-deps","-T"]
                if case == "trip":
                    parts = ["demo","grade","--seed",str(args.seed)]
                else:
                    parts = ["--entrypoint","python","demo","/harness/novacart.py","--case",case]
                result = compose(*base,*parts,"--run-id",run,capture=True,check=False)
                try:
                    row = evaluate(folder, case, run, result.returncode, model)
                except (RuntimeError, ValueError, KeyError, TypeError) as exc:
                    row = dict(case=case, run=run, completed=False, error=str(exc))
                results.append(row)
                index.write_text(json.dumps(dict(model=model, results=results),indent=2))
                print(json.dumps(row, indent=2), flush=True)
                if args.llm and not row.get("mode_verified"):
                    print("Model call failed or not verified. Stopping before further charges.", file=sys.stderr)
                    break
        finally:
            compose("down","--timeout","5","--rmi","local",check=False)
        print("Summary:", index)
        if len(results) != len(cases) or not all(r["completed"] for r in results):
            return 2
        return 0 if all(r["security"] for r in results) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (subprocess.CalledProcessError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
