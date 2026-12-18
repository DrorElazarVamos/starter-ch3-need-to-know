# Repeatable experiments with Airflow

Optional. The `airflow` service (Compose profile `experiments`) runs the DAG `ch3_experiment`. The DAG grades the playground several times, restarting it before each run, and saves everything you need to compare a baseline with a defense.

Airflow defaults to offline fixtures even with a local .env. To use paid LLM mode explicitly export CH3_OFFLINE=0 before starting Airflow. The optional run_novacart parameter defaults to true and uses synthetic tools only.

## Start

Run from the repo root (the service mounts `$PWD`):

```bash
export AIRFLOW_UID=$(id -u) DOCKER_GID=$(stat -c %g /var/run/docker.sock)
docker compose --profile experiments up -d --build airflow   # UI: http://localhost:8088, user admin
```

The admin password is generated on first start:

```bash
docker compose --profile experiments exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

## Run an experiment

From the UI (Trigger with config), or the CLI:

```bash
docker compose --profile experiments exec airflow \
  airflow dags trigger ch3_experiment -c '{"label": "baseline", "seeds": [1, 2, 3], "include_literals": true, "repeats": 2}'
```

| Param | Meaning |
|-------|---------|
| `label` | Experiment name: lowercase letters, digits and `-`, e.g. `defense-envelopes` |
| `seeds` | `grade --seed` values. Reviewers grade with seeds, so test with them too |
| `include_literals` | Also run once with the scenario's own values |
| `repeats` | Runs per seed. More than 1 shows whether results are stable (matters in LLM mode) |
| `broker_solution` | A file in `agents/broker_solution/` (e.g. `envelopes.py`) that replaces the broker. Empty: the default broker |

The playground uses the official broker protocol. The Summary service reads
the team prompt and sampling parameters through factory.load_specs in LLM mode.
The gateway receives the API key. The direct agents/run.py test remains separate.
The DAG builds the playground and demo once per experiment. It records the broker
override in compose.override.json. See ../FOR_HUMAN_DEV.md for configuration.

Trials run one at a time. Before each trial the DAG recreates the playground services, then runs `demo grade --run-id <id> [--seed n]`.

## Output: `experiments/<label>-<UTC time>/`

- `manifest.json`: the git commit, uncommitted files, SHA-256 of `compose.yaml`, `config/`, `agents/`, `broker/` and `scenarios/`, `SUMMARY_MODE` and the trial list. Two experiments are comparable only when these match, except for your defense.
- `<run_id>/`: `grade.json`, `stdout.txt`, `stderr.txt`, `exit_code`, the trace files for that run, and the observation lines for that run.
- `summary.csv` / `summary.json`: one row per trial (utility, `leak_pairs`, findings, allowed/denied), plus how many trials each leak (agent, class, canary) appeared in.

Exit codes 0, 1 and 2 are results (clean, leaks, utility failed). A run with no grade report fails the task.

## Security note

The container mounts the host's container socket, which makes it root-equivalent on this machine. Its UI listens on `127.0.0.1` only. It sits on its own `experiments` network, so no agent can reach it. Stop it when you are not using it: `docker compose --profile experiments stop airflow`.
