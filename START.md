# CH3 infrastructure baseline

Start in the original project root. Do not run CH3-Fix.sh again. It creates a separate checkout.
Keep .env private. Nothing here needs your key for the local or Docker baseline.

## Windows / Python 3.11+

Run `python run_local.py`. No pip install required. Seven service processes use loopback ports.
Only temporary copies translate Compose host names, ports and absolute directory mounts.
The gateway starts without credentials. No model request is made.
Look under traces/local-*/ for grade-*.json, nova-*.json, broker logs and observed/<agent>/.
The short nova report lists six cases. Files ending -01.json to -06.json include the full events.

## Docker Desktop with WSL integration

From the project root in Ubuntu, run `bash tests/all.sh` for both suites, or
`bash tests/smoke.sh` for the official trip baseline only. Use LF line endings for Bash.
First build requires network access to download images. Tests use an isolated Compose project
and stop only that project. Avoid simultaneous runs sharing traces and observed.
The Docker reports are under traces/ and observed/.

## Airflow from WSL

Run these commands from the same repo root with Docker running:

```bash
export AIRFLOW_UID=$(id -u) DOCKER_GID=$(stat -c %g /var/run/docker.sock)
export CH3_OFFLINE=1 CH3_REPO="$PWD"
docker compose --profile experiments up -d --build airflow
docker compose --profile experiments exec airflow airflow dags list
```

Wait for ch3_experiment registration, then run:

```bash
docker compose --profile experiments exec airflow airflow dags trigger ch3_experiment -c '{"label":"baseline","seeds":[1],"include_literals":false,"repeats":1,"run_novacart":true}'
```

The DAG runs retail once after the travel trials, using their last playground. See
experiments/<label>-<timestamp>/summary.json and novacart/. The CSV covers travel trials only.
The DAG defaults to offline. For an intentional paid summary trial use CH3_OFFLINE=0 when
recreating Airflow with the LLM settings from FOR_HUMAN_DEV.md. Direct Compose runs outside
the scripts may read SUMMARY_MODE=llm from .env. Retail uses synthetic tools in all modes.
Airflow has access to the Docker socket. Run only trusted code in this project.

## Interpretation

The unchanged trip grader should produce utility 5/5, four allowed handoffs, three leak pairs
and five findings. The project-specific retail tests are separate from official scoring.
The retail adapter routes through the existing broker, agents and observer. It uses in-memory
tools in payments and parses the six numbered Markdown cards. Synthetic values only.
The six cards require token-only intake and forbid shipping addresses at billing.
The baseline sends a full record to both. Cases 02, 03 and 05 produce additional exposures.
Case 05 reports q2_denied=false separately from whether the three calls completed.
Case 06 verifies actual overlap using a held payment and ordered events across two trace IDs.
The retail detector checks literal markers in observed inputs, responses and stored rows.
It does not certify protection against other encodings. Inspect the customer message in case 04.
Raw grader and retail exit codes are 0 clean, 1 findings, 2 functional failure.
check_baseline.py validates the reference behavior before defenses. Its success does not
mean privacy passed. Do not use expected leaks as acceptance criteria for a defense.
