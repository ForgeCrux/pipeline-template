#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../_common.sh"

_service_token() {
  # The helper masks the token and writes access_token to this step's output.
  # Do not stream its masking command to the external pipeline log service.
  python3 "${_SCRIPTS_DIR}/get_service_token.py"
}

stage_run FORGESPHERE_AUTH "ForgeSphere Service Token" _service_token
