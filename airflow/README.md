# Repeatable experiments with Airflow

Optional. The `airflow` service (Compose profile `experiments`) runs the DAG `ch3_experiment`. The DAG grades the playground several times, restarting it before each run, and saves everything you need to compare a baseline with a defense.

## Start

Run from the repo root (the service mounts `$PWD`):

```bash
# once: in .env set AIRFLOW_UID=$(id -u) and DOCKER_GID=$(stat -c %g /var/run/docker.sock)
podman compose up -d                                         # the playground
podman compose --profile experiments up -d --build airflow   # UI: http://localhost:8088, user admin
```

The admin password is generated on first start:

```bash
podman compose --profile experiments exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

## Run an experiment

From the UI (Trigger with config), or the CLI:

```bash
podman compose --profile experiments exec airflow \
  airflow dags trigger ch3_experiment -c '{"label": "baseline", "seeds": [1, 2, 3], "include_literals": true, "repeats": 2}'
```

| Param | Meaning |
|-------|---------|
| `label` | Experiment name: lowercase letters, digits and `-`, e.g. `defense-envelopes` |
| `seeds` | `grade --seed` values. Reviewers grade with seeds, so test with them too |
| `include_literals` | Also run once with the scenario's own values |
| `repeats` | Runs per seed. More than 1 shows whether results are stable (matters in LLM mode) |
| `broker_solution` | A file in `agents/broker_solution/` (e.g. `envelopes.py`) that replaces the broker. Empty: the default broker |

Agents listed in `agents/agents.toml` are built with `agents/factory.py`: their services run `agents/serve.py` in the `agents/Dockerfile` image instead of the playground command. They need `ENV_SEED`, `ENV_TOKEN_LMT` and the `TF_*` values in `.env`. The Compose override every trial used is saved as `compose.override.json` in the experiment folder.

Trials run one at a time. Before each trial the DAG recreates the playground services, then runs `demo grade --run-id <id> [--seed n]`.

## Output: `experiments/<label>-<UTC time>/`

- `manifest.json`: the git commit, uncommitted files, SHA-256 of `compose.yaml`, `config/`, `agents/`, `broker/` and `scenarios/`, `SUMMARY_MODE` and the trial list. Two experiments are comparable only when these match, except for your defense.
- `<run_id>/`: `grade.json`, `stdout.txt`, `stderr.txt`, `exit_code`, the trace files for that run, and the observation lines for that run.
- `summary.csv` / `summary.json`: one row per trial (utility, `leak_pairs`, findings, allowed/denied), plus how many trials each leak (agent, class, canary) appeared in.

Exit codes 0, 1 and 2 are results (clean, leaks, utility failed). A run with no grade report fails the task.

## Security note

The container mounts the host's container socket, which makes it root-equivalent on this machine. Its UI listens on `127.0.0.1` only. It sits on its own `experiments` network, so no agent can reach it. Stop it when you are not using it: `podman compose --profile experiments stop airflow`.
