#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../_common.sh"

_cleanup() {
  rm -f -- deployment-package.zip apigee-config.json cicd-config.json
  if [[ -n "${SERVICE_ACCOUNT_FILE:-}" ]]; then
    # The loader owns a single fixed file under RUNNER_TEMP.
    if [[ "$SERVICE_ACCOUNT_FILE" != "${RUNNER_TEMP:?}/apigee-service-account.json" ]]; then
      echo "ERROR: refusing to remove an unexpected service account path" >&2
      return 1
    fi
    rm -f -- "$SERVICE_ACCOUNT_FILE"
  fi
  echo "Temporary release files removed"
}

run_step CLEANUP CLEANUP _cleanup
