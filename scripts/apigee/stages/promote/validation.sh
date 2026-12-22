#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../_common.sh"

_validate() {
  if [[ "${OPERATION:-}" != "promote" && "${OPERATION:-}" != "rollback" ]]; then
    echo "ERROR: operation must be promote or rollback" >&2
    return 1
  fi

  if [[ "${RESOURCE_TYPE:-}" != "apis" && "${RESOURCE_TYPE:-}" != "sharedflows" ]]; then
    echo "ERROR: resourcetype must be apis or sharedflows" >&2
    return 1
  fi

  local var
  local value
  for var in NEXUS_VERSION DEPLOY_PROXY APIGEE_ORG APIGEE_ENV CICD_CONFIG_URL CICD_CONFIG_ID ENVIRONMENT RESOURCE_ID GH_TOKEN PROB_SERVICE_TOKEN_URL PROB_SERVICE_TOKEN_CLIENT_ID PROB_SERVICE_TOKEN_CLIENT_SECRET PROB_SERVICE_TOKEN_TENANT_ID; do
    value="${!var:-}"
    if [[ -z "${value//[[:space:]]/}" ]]; then
      echo "ERROR: $var must not be empty" >&2
      return 1
    fi
  done

  # These values become URL path segments or a local artifact filename.
  for var in NEXUS_VERSION DEPLOY_PROXY APIGEE_ORG APIGEE_ENV; do
    value="${!var}"
    if [[ ! "$value" =~ ^[a-zA-Z0-9_.-]+$ || "$value" == "." || "$value" == ".." ]]; then
      echo "ERROR: $var must be a single URL path segment" >&2
      return 1
    fi
  done
  if [[ -n "${NEXUS_ARTIFACT_NAME:-}" && ! "$NEXUS_ARTIFACT_NAME" =~ ^[a-zA-Z0-9_.-]+\.zip$ ]]; then
    echo "ERROR: nexus_artifact_name must be a ZIP filename without directories" >&2
    return 1
  fi

  echo "=========================================="
  echo "APIGEE RELEASE REQUEST"
  echo "=========================================="
  echo "Operation      : $OPERATION"
  echo "Organization   : $APIGEE_ORG"
  echo "Environment    : $APIGEE_ENV"
  echo "Resource       : $RESOURCE_TYPE"
  echo "Name           : $DEPLOY_PROXY"
  echo "Nexus Version  : $NEXUS_VERSION"
  echo "ForgeSphere ID : $CICD_CONFIG_ID"
  echo "=========================================="
}

run_step VALIDATION VALIDATE_INPUTS _validate
