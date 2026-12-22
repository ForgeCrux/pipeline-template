#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../_common.sh"

_resolve() {
  local var value
  for var in NEXUS_URL NEXUS_REPOSITORY APIGEE_WORKLOAD_IDENTITY_PROVIDER APIGEE_SERVICE_ACCOUNT_EMAIL; do
    value="${!var:-}"
    if [[ -z "${value//[[:space:]]/}" ]]; then
      echo "ERROR: $var is required in the effective release configuration" >&2
      return 1
    fi
  done

  # Outputs use the single-line Actions format; reject newline injection.
  for var in NEXUS_URL NEXUS_REPOSITORY NEXUS_USERNAME NEXUS_PASSWORD APIGEE_WORKLOAD_IDENTITY_PROVIDER APIGEE_SERVICE_ACCOUNT_EMAIL; do
    value="${!var:-}"
    if [[ "$value" == *$'\n'* || "$value" == *$'\r'* ]]; then
      echo "ERROR: $var must be a single line" >&2
      return 1
    fi
  done
  if [[ -n "${NEXUS_PASSWORD:-}" ]]; then
    echo "::add-mask::$NEXUS_PASSWORD"
  fi
  append_output nexus_url "$NEXUS_URL"
  append_output nexus_repository "$NEXUS_REPOSITORY"
  append_output nexus_username "${NEXUS_USERNAME:-}"
  append_output nexus_password "${NEXUS_PASSWORD:-}"
  append_output apigee_workload_identity_provider "$APIGEE_WORKLOAD_IDENTITY_PROVIDER"
  append_output apigee_service_account_email "$APIGEE_SERVICE_ACCOUNT_EMAIL"
}

stage_run CONFIGURATION "Resolve Runtime Configuration" _resolve
