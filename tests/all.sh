#!/usr/bin/env bash
# Run from Ubuntu/WSL with Docker integration. No API key or .env required.
set -euo pipefail
cd "$(dirname "$0")/.."
export SUMMARY_MODE=fixture TF_API_KEY='' TF_BASE_URL='' TF_MODEL=''
export COMPOSE_PROFILES='' CH3_OFFLINE=1 CH3_BIND_ROOT="$PWD" CH3_REPO="$PWD"
project="ch3-all-$$"
run="all-$(date -u +%Y%m%dT%H%M%S)-$$"
compose() { docker compose --env-file /dev/null -p "$project" --profile demo "$@"; }
compose config --quiet
trap 'compose down --timeout 5' EXIT
compose build
compose up -d --wait broker intake flight hotel summary payments llm-gateway
trip=0
nova=0
compose run --rm --no-deps -T demo grade --run-id "$run" --seed 1 || trip=$?
compose run --rm --no-deps -T --entrypoint python demo /harness/novacart.py --run-id "$run" || nova=$?
python3 check_baseline.py traces "$run" "$trip" "$nova"
