#!/usr/bin/env bash
set -euo pipefail
for key in PROJECT_ID SERVICE_NAME SERVICE_ACCOUNT_EMAIL ARTIFACT_REGISTRY_REPOSITORY WORKLOAD_IDENTITY_PROVIDER RESOURCE_ID FLOW_TYPE; do
  if [[ -z "${!key:-}" ]]; then
    echo "Missing required pipeline configuration: $key" >&2
    exit 1
  fi
done
test -f pom.xml || { echo "Cloud Run Maven workflow requires pom.xml in the repository root" >&2; exit 1; }
test -f "$DOCKERFILE" || { echo "Dockerfile not found: $DOCKERFILE" >&2; exit 1; }
