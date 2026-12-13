"""Repeatable Ch3 experiment: run `grade` once per trial, from a freshly restarted
playground, and keep every input and output needed to compare runs.

One DAG run = one experiment folder under experiments/<label>-<timestamp>/:

  manifest.json        commit, dirty files, config hashes, summary mode, trial list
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
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from airflow.sdk import Param, dag, get_current_context, task

REPO = Path(os.environ["CH3_REPO"])
EXPERIMENTS = REPO / "experiments"
HASHED_FILES = ["compose.yaml", "config", "agents", "broker", "scenarios"]


def _project() -> str:
    """Compose project name, read from this container's own labels."""
    out = subprocess.run(
        ["docker", "inspect", socket.gethostname(), "--format",
         '{{index .Config.Labels "com.docker.compose.project"}}'],
        check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


def _compose(*args: str, check: bool = True, timeout: int = 600) -> subprocess.CompletedProcess:
    cmd = ["docker", "compose", "-p", _project(), "--project-directory", str(REPO),
           "-f", str(REPO / "compose.yaml"), *args]
    return subprocess.run(cmd, check=check, capture_output=True, text=True, timeout=timeout)


def _git(*args: str) -> str:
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


def _summary_mode() -> str:
    env = REPO / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("SUMMARY_MODE="):
                return line.split("=", 1)[1].strip() or "fixture"
    return "fixture"


@dag(
    dag_id="ch3_experiment",
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["ch3"],
    params={
        "label": Param("baseline", type="string", pattern="^[a-z0-9][a-z0-9-]{0,39}$",
                       description="Experiment name, e.g. baseline or defense-envelopes"),
        "seeds": Param([1, 2, 3], type="array", items={"type": "integer", "minimum": 0},
                       description="grade --seed values (random canaries)"),
        "include_literals": Param(True, type="boolean",
                                  description="Also run once with the scenario's own values (no --seed)"),
        "repeats": Param(1, type="integer", minimum=1, maximum=20,
                         description="Runs per seed, to check results are stable"),
    },
)
def ch3_experiment():
    @task
    def prepare() -> list[dict]:
        p = get_current_context()["params"]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        exp_id = f"{p['label']}-{stamp}"
        exp_dir = EXPERIMENTS / exp_id
        exp_dir.mkdir(parents=True)

        seeds: list[int | None] = ([None] if p["include_literals"] else []) + list(p["seeds"])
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
            "services": _compose("config", "--services").stdout.split(),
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

        # Fresh counters for every trial: restart the playground services only
        # (services in profiles, like demo and airflow itself, are not listed).
        services = _compose("config", "--services").stdout.split()
        _compose("restart", *services)

        cmd = ["--profile", "demo", "run", "--rm", "demo", "grade", "--run-id", run_id]
        if seed is not None:
            cmd += ["--seed", str(seed)]
        res = _compose(*cmd, check=False)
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

    @task(trigger_rule="all_done")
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
        (exp_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    summarize(run_trial.expand(trial=prepare()))


ch3_experiment()
