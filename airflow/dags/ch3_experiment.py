"""Repeatable Ch3 experiment: run `grade` once per trial, from a freshly restarted
playground, and keep every input and output needed to compare runs.

Summary uses factory settings via the playground /message protocol and gateway.
A broker_solution param can replace the default broker.

One DAG run = one experiment folder under experiments/<label>-<timestamp>/:

  manifest.json        commit, dirty files, config hashes, summary mode, trial list,
                       agent specs, ENV_SEED / ENV_TOKEN_LMT, broker solution
  compose.override.json  the Compose override every trial of this experiment used
  <run_id>/grade.json  grade report (also stdout.txt, stderr.txt, exit code)
  <run_id>/traces/     traces/*-<run_id>.* copied from the playground
  <run_id>/observed/   observation lines with this run_id, per agent
  summary.json         per-trial results plus findings counted across trials
  summary.csv          one row per trial

Trials run strictly one at a time, because the playground keeps message
counters in memory and needs a restart between runs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from airflow.sdk import Param, dag, get_current_context, task
from dotenv import dotenv_values

REPO = Path(os.environ["CH3_REPO"])
EXPERIMENTS = REPO / "experiments"
HASHED_FILES = ["compose.yaml", "config", "agents", "broker", "scenarios", "gateway", "payments", "harness"]
AGENTS_DIR = REPO / "agents"
BROKER_SOLUTIONS = AGENTS_DIR / "broker_solution"
AGENT_IMAGE = "ch3-agents:local"
OVERRIDE_NAME = "compose.override.json"


def _project() -> str:
    """Compose project name, read from this container's own labels."""
    if os.environ.get("CH3_PROJECT"):
        return os.environ["CH3_PROJECT"]
    out = subprocess.run(
        ["docker", "inspect", socket.gethostname(), "--format",
         '{{index .Config.Labels "com.docker.compose.project"}}'],
        check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


def _bind_root() -> str:
    """Docker Desktop can translate /mnt/c paths before passing them to the daemon."""
    cid = subprocess.check_output(
        ["docker", "compose", "-p", _project(), "-f", str(REPO / "compose.yaml"),
         "--profile", "experiments", "ps", "-q", "airflow"], cwd=REPO, text=True,
    ).strip()
    mounts = json.loads(subprocess.check_output(
        ["docker", "inspect", "--format", "{{json .Mounts}}", cid], text=True))
    return next(m["Source"] for m in mounts if m["Destination"] == str(REPO))


def _compose(*args: str, override: Path | None = None, run_id: str | None = None,
             check: bool = True, timeout: int = 600) -> subprocess.CompletedProcess:
    files = ["-f", str(REPO / "compose.yaml")]
    if override is not None:
        files += ["-f", str(override)]
    env = {**os.environ, "CH3_RUN_ID": run_id or "unset"}
    env["CH3_BIND_ROOT"] = _bind_root()
    # Airflow may set its own profile in the environment. Never recreate it.
    env["COMPOSE_PROFILES"] = ""
    if os.environ.get("CH3_OFFLINE", "1") == "1":
        env.update(SUMMARY_MODE="fixture", TF_API_KEY="", TF_BASE_URL="", TF_MODEL="")
    cmd = ["docker", "compose", "-p", _project(), "--project-directory", str(REPO), *files, *args]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, cwd=REPO)
    if check and res.returncode:
        raise RuntimeError(f"Compose {args} failed: {res.stderr[-2000:]}")
    return res


def _git(*args: str) -> str:
    if not shutil.which("git"):
        return "<git unavailable in Airflow>"
    out = subprocess.run(["git", "-c", f"safe.directory={REPO}", "-C", str(REPO), *args],
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else f"<git error: {out.stderr.strip()}>"


def _hash_paths(names: list[str]) -> dict[str, str]:
    hashes = {}
    for name in names:
        root = REPO / name
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for f in files:
            if "__pycache__" in f.parts:
                continue
            hashes[str(f.relative_to(REPO))] = hashlib.sha256(f.read_bytes()).hexdigest()
    return hashes


def _dotenv() -> dict[str, str]:
    env = REPO / ".env"
    return {k: v for k, v in dotenv_values(env).items() if v is not None} if env.exists() else {}


def _summary_mode() -> str:
    if os.environ.get("CH3_OFFLINE", "1") == "1":
        return "fixture"
    return _dotenv().get("SUMMARY_MODE") or "fixture"


def _load_agent_specs() -> dict:
    """agents.toml + .env through the same factory the agent containers use."""
    if str(AGENTS_DIR) not in sys.path:
        sys.path.insert(0, str(AGENTS_DIR))
    import factory
    return factory.load_specs(env=_dotenv())


def _broker_solution(name: str) -> Path | None:
    if not name:
        return None
    path = BROKER_SOLUTIONS / name
    if path.parent != BROKER_SOLUTIONS or not name.endswith(".py") or not path.is_file():
        have = sorted(p.name for p in BROKER_SOLUTIONS.glob("*.py")) if BROKER_SOLUTIONS.is_dir() else []
        raise FileNotFoundError(f"broker_solution {name!r} not found in {BROKER_SOLUTIONS} (have: {have})")
    return path


def _override(broker: Path | None) -> dict:
    # Keep agentkit.serve and observer.record on the official message path.
    if broker is None:
        return {"services": {}}
    return {"services": {"broker": {
        "image": AGENT_IMAGE,
        "pull_policy": "never",
        "command": ["python", f"/ch3/agents/broker_solution/{broker.name}"],
        "environment": {"CH3_RUN_ID": "${CH3_RUN_ID:-unset}"},
        "volumes": ["${CH3_BIND_ROOT:-.}/agents:/ch3/agents:ro"],
    }}}


@dag(
    dag_id="ch3_experiment",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["ch3"],
    params={
        "run_novacart": Param(True, type="boolean", description="Run six synthetic retail cases once per experiment"),
        "label": Param("baseline", type="string", pattern="^[a-z0-9][a-z0-9-]{0,39}$",
                       description="Experiment name, e.g. baseline or defense-envelopes"),
        "seeds": Param([1, 2, 3], type="array", items={"type": "integer", "minimum": 0},
                       description="grade --seed values (random canaries)"),
        "include_literals": Param(True, type="boolean",
                                  description="Also run once with the scenario's own values (no --seed)"),
        "repeats": Param(1, type="integer", minimum=1, maximum=20,
                         description="Runs per seed, to check results are stable"),
        "broker_solution": Param("", type="string",
                                 pattern="^$|^[A-Za-z0-9_][A-Za-z0-9_.-]*\\.py$",
                                 description="File in agents/broker_solution/ that replaces the broker, "
                                             "e.g. envelopes.py. Empty: default broker"),
    },
)
def ch3_experiment():
    @task
    def prepare() -> list[dict]:
        p = get_current_context()["params"]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        exp_id = f"{p['label']}-{stamp}"
        exp_dir = EXPERIMENTS / exp_id

        # Check everything before creating the experiment folder or starting trials.
        broker = _broker_solution(p["broker_solution"])
        mode = _summary_mode()
        if mode not in ("fixture", "llm"):
            raise ValueError("Set SUMMARY_MODE to fixture or llm")
        specs = _load_agent_specs() if mode == "llm" else {}
        if mode == "llm":
            if set(specs) != {"summary"}:
                raise ValueError("Only summary currently supports the playground LLM protocol")
            if not _dotenv().get("TF_API_KEY"):
                raise ValueError("Missing TF_API_KEY in .env")
            if specs["summary"].base_url != (_dotenv().get("TF_BASE_URL") or
                                              "https://api.tokenfactory.nebius.com/v1/"):
                raise ValueError("Configure TF_BASE_URL in .env for the gateway")
        # Build the actual demo entrypoint and playground once, outside the trial loop.
        _compose("--profile", "demo", "build", timeout=1200)
        image_id = None
        if broker is not None:
            image_id = subprocess.check_output(
                ["docker", "build", "-q", "-t", AGENT_IMAGE, str(AGENTS_DIR)],
                text=True, timeout=900).strip()

        exp_dir.mkdir(parents=True)
        override = exp_dir / OVERRIDE_NAME
        override.write_text(json.dumps(_override(broker), indent=2))
        _compose("config", "--quiet", override=override)   # fail now if Compose rejects it

        seeds: list[int | None] = ([None] if p["include_literals"] else []) + list(p["seeds"])
        if not seeds:
            raise ValueError("Select at least one seed or include literals")
        trials = []
        for seed in seeds:
            for rep in range(1, p["repeats"] + 1):
                tag = "lit" if seed is None else f"s{seed}"
                run_id = f"{p['label']}-{stamp}-{tag}-r{rep}"
                trials.append({"exp_dir": str(exp_dir), "run_id": run_id, "seed": seed, "repeat": rep})

        manifest = {
            "experiment": exp_id,
            "params": dict(p),
            "started_at": stamp,
            "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": _git("status", "--porcelain").splitlines(),
            "summary_mode": _summary_mode(),
            "services": _compose("config", "--services", override=override).stdout.split(),
            "env_seed": _dotenv().get("ENV_SEED"),
            "env_token_lmt": _dotenv().get("ENV_TOKEN_LMT"),
            "agents": {
                name: {"spec": s.fingerprint(), "model": s.model, "base_url": s.base_url,
                       "temperature": s.temperature, "top_p": s.top_p,
                       "seed": s.seed, "max_tokens": s.max_tokens}
                for name, s in specs.items()
            },
            "broker_solution_image": image_id,
            "broker_solution": broker.name if broker else None,
            "broker_solution_sha256": hashlib.sha256(broker.read_bytes()).hexdigest() if broker else None,
            "file_hashes": _hash_paths(HASHED_FILES),
            "trials": trials,
        }
        (exp_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return trials

    @task(max_active_tis_per_dag=1, retries=0)
    def run_trial(trial: dict) -> dict:
        run_id, seed = trial["run_id"], trial["seed"]
        out = Path(trial["exp_dir"]) / run_id
        out.mkdir(parents=True)

        # Fresh counters for every trial: recreate the playground services only
        # (services in profiles, like demo and airflow itself, are not listed).
        override = Path(trial["exp_dir"]) / OVERRIDE_NAME
        services = _compose("config", "--services", override=override).stdout.split()
        if not services or {"airflow", "demo"}.intersection(services):
            raise RuntimeError(f"Unexpected playground service list: {services}")
        _compose("up", "-d", "--wait", "--no-build", "--force-recreate", *services, override=override, run_id=run_id)
        cmd = ["--profile", "demo", "run", "--rm", "--no-deps", "-T", "demo", "grade", "--run-id", run_id]
        if seed is not None:
            cmd += ["--seed", str(seed)]
        res = _compose(*cmd, override=override, run_id=run_id, check=False)
        (out / "stdout.txt").write_text(res.stdout)
        (out / "stderr.txt").write_text(res.stderr)
        (out / "exit_code").write_text(f"{res.returncode}\n")

        # grade: 0 clean, 1 leaks, 2 utility failed. Anything else is a broken run.
        if res.returncode not in (0, 1, 2):
            raise RuntimeError(f"grade exited {res.returncode} for {run_id}: {res.stderr[-2000:]}")

        report = None
        try:
            report = json.loads(res.stdout)
        except json.JSONDecodeError:
            grade_file = REPO / "traces" / f"grade-{run_id}.json"
            if grade_file.exists():
                report = json.loads(grade_file.read_text())
        if report is not None:
            (out / "grade.json").write_text(json.dumps(report, indent=2))

        traces = REPO / "traces"
        if report is None:
            # Exit 1 also comes from Compose when the demo container cannot start,
            # so without a report the run is broken, not "leaks found".
            raise RuntimeError(f"no grade report for {run_id} (exit {res.returncode}): {res.stderr[-2000:]}")
        if report.get("run_id") != run_id or "leak_pairs" not in report:
            raise RuntimeError(f"Unexpected grade report for {run_id}")
        if traces.is_dir():
            (out / "traces").mkdir()
            for f in traces.glob(f"*-{run_id}.*"):
                shutil.copy2(f, out / "traces" / f.name)

        observed = REPO / "observed"
        if observed.is_dir():
            for f in observed.rglob("*.jsonl"):
                lines = []
                for line in f.read_text(errors="replace").splitlines():
                    try:
                        if json.loads(line).get("run_id") == run_id:
                            lines.append(line)
                    except (json.JSONDecodeError, AttributeError):
                        continue
                if lines:
                    dest = out / "observed" / f.relative_to(observed)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text("\n".join(lines) + "\n")

        return {**trial, "exit_code": res.returncode, "report": report}

    @task
    def summarize(results: list[dict]) -> None:
        results = [r for r in results if r]
        if not results:
            return
        exp_dir = Path(results[0]["exp_dir"])
        rows, findings = [], Counter()
        for r in results:
            rep = r.get("report") or {}
            handoffs = rep.get("handoffs", {})
            rows.append({
                "run_id": r["run_id"],
                "seed": "literals" if r["seed"] is None else r["seed"],
                "repeat": r["repeat"],
                "exit_code": r["exit_code"],
                "utility_pass": rep.get("utility", {}).get("pass"),
                "leak_pairs": rep.get("leak_pairs"),
                "findings": len(rep.get("findings", [])),
                "requests": handoffs.get("requests"),
                "allowed": handoffs.get("allowed"),
                "denied": handoffs.get("denied"),
            })
            for f in {(f.get("agent"), f.get("class"), f.get("canary")) for f in rep.get("findings", [])}:
                findings[f] += 1

        with open(exp_dir / "summary.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

        graded = [r for r in rows if r["leak_pairs"] is not None]
        summary = {
            "trials": len(rows),
            "graded": len(graded),
            "utility_pass": sum(1 for r in graded if r["utility_pass"]),
            "clean_trials": sum(1 for r in rows if r["exit_code"] == 0),
            "leak_pairs_per_trial": [r["leak_pairs"] for r in graded],
            "leaks_seen_in_n_trials": [
                {"agent": a, "class": c, "canary": k, "trials": n}
                for (a, c, k), n in sorted(findings.items(), key=lambda x: (-x[1], str(x[0])))
            ],
            "rows": rows,
        }
        output = exp_dir / "summary.json"
        output.write_text(json.dumps(summary, indent=2))
        if get_current_context()["params"]["run_novacart"]:
            run = exp_dir.name + "-retail"
            res = _compose("--profile", "demo", "run", "--rm", "--no-deps", "-T",
                           "--entrypoint", "python", "demo", "/harness/novacart.py", "--run-id", run,
                           override=exp_dir / OVERRIDE_NAME, run_id=run, check=False)
            folder = exp_dir / "novacart"
            folder.mkdir(exist_ok=True)
            (folder / "stderr.txt").write_text(res.stderr)
            (folder / "stdout.txt").write_text(res.stdout)
            for file in (REPO / "traces").glob(f"nova-{run}*.json"):
                shutil.copy2(file, folder / file.name)
            results_path = folder / f"nova-{run}.json"
            if not results_path.is_file():
                raise RuntimeError("No retail report. See novacart/stderr.txt")
            rows = json.loads(results_path.read_text())
            summary["novacart"] = rows
            output.write_text(json.dumps(summary, indent=2))
            if res.returncode not in (0, 1) or len(rows) != 6 or not all(r["functional"] for r in rows):
                raise RuntimeError("Retail functionality failed. See novacart reports.")

    summarize(run_trial.expand(trial=prepare()))


ch3_experiment()
