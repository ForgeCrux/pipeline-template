#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../_common.sh"

_load_config() {
  : "${SERVICE_ACCESS_TOKEN:?ForgeSphere service token is required}"
  # Keep masking commands and configuration credentials out of external logs.
  CICD_CONFIG_PURPOSE=release python3 "${_SCRIPTS_DIR}/load_cicd_configs.py"
}

stage_run FORGESPHERE_CONFIGURATION "ForgeSphere Configuration" _load_config
