#!/usr/bin/env bash
# Use the same reporter/API as ForgeCrux/pipeline-template's Apigee stages.
set -uo pipefail
stage="$1"
shift
[[ "${1:-}" == "--" ]] || { echo "Usage: run_logged.sh STAGE -- COMMAND [ARGS...]" >&2; exit 2; }
shift
logger="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../pipeline_logs.py"
python3 "$logger" event "$stage" -- STAGE_STARTED --status RUNNING --message "$stage started" || true
# Capture the command status before the reporter can overwrite PIPESTATUS.
"$@" 2>&1 | python3 "$logger" stdin "$stage" -- COMMAND
result=${PIPESTATUS[0]}
status=COMPLETED
[[ "$result" -eq 0 ]] || status=FAILED
python3 "$logger" event "$stage" -- STAGE_FINISHED --status "$status" --message "$stage exited with code $result" || true
exit "$result"
