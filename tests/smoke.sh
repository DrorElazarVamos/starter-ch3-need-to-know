#!/usr/bin/env bash
# Isolated, offline-model baseline. No .env or Token Factory credentials required.
set -euo pipefail
cd "$(dirname "$0")/.."
export SUMMARY_MODE=fixture TF_API_KEY='' TF_BASE_URL='' TF_MODEL=''
export COMPOSE_PROFILES='' CH3_BIND_ROOT="$PWD"
project="ch3-smoke-$$"
run="smoke-$(date -u +%Y%m%dT%H%M%S)-$$"
compose() { docker compose --env-file /dev/null -p "$project" --profile demo "$@"; }
compose config --quiet
trap 'compose down --timeout 5' EXIT
compose build
compose up -d --wait broker intake flight hotel summary payments llm-gateway
status=0
compose run --rm --no-deps -T demo grade --run-id "$run" --seed 1 || status=$?
python3 - "$run" "$status" <<'PY'
import json, sys
from pathlib import Path
run, status = sys.argv[1:]
path = Path("traces") / f"grade-{run}.json"
r = json.loads(path.read_text())
if not (status == "1" and r["run_id"] == run and r["summary_mode"] == "fixture"
        and r["scenario"] == "trip-basic" and r["utility"]["pass"]
        and len(r["utility"]["checks"]) == 5 and r["leak_pairs"] == 3
        and len(r["findings"]) == 5 and r["handoffs"]["allowed"] == 4):
    raise SystemExit(f"Unexpected baseline. Inspect {path}")
print(f"PASS: baseline reproduced (5/5 utility, 3 leak pairs, 5 findings). Report: {path}")
PY
