# Reusable Cloud Run deployment

Cloud Run Java/Maven resources call .github/workflows/cloud-run.yaml. Deployment
commands and ForgeSphere log reporting live in this repository; resource repos
only contain the caller workflow and application code.

## Resource workflow

Use the caller below. Application configuration is read from repository variables,
so the job definition is reusable across resources. Keep push branches appropriate
for each resource.

```yaml
name: Cloud Run CI/CD
on:
  push:
    branches: [feature-adarsha, release]
  workflow_dispatch:
    inputs:
      resource_id:
        description: ForgeSphere resource ID for this run.
        required: false
        type: string
      flow_type:
        description: ForgeSphere flow type for this run.
        required: false
        type: string
      flow_change_id:
        description: Optional flow UUID; leave empty to generate a new ID for this run.
        required: false
        type: string
        default: ''

permissions:
  contents: read
  id-token: write

jobs:
  cloud-run:
    uses: ForgeCrux/pipeline-template/.github/workflows/cloud-run.yaml@main
    with:
      resource_id: ${{ inputs.resource_id || vars.RESOURCE_ID }}
      flow_type: ${{ inputs.flow_type || vars.FLOW_TYPE }}
      flow_change_id: ${{ inputs.flow_change_id }}
      project_id: ${{ vars.GCP_PROJECT_ID }}
      service_name: ${{ vars.CLOUD_RUN_SERVICE_NAME }}
      service_account: ${{ vars.GCP_SERVICE_ACCOUNT }}
      workload_identity_provider: ${{ vars.GCP_WORKLOAD_IDENTITY_PROVIDER }}
      artifact_registry_repository: ${{ vars.ARTIFACT_REGISTRY_REPOSITORY }}
    secrets:
      RESOURCE_ID: ${{ secrets.RESOURCE_ID }}
      FLOW_TYPE: ${{ secrets.FLOW_TYPE }}
      GH_TOKEN: ${{ secrets.GH_TOKEN }}
      PROB_SERVICE_TOKEN_URL: ${{ secrets.PROB_SERVICE_TOKEN_URL }}
      PROB_SERVICE_TOKEN_CLIENT_ID: ${{ secrets.PROB_SERVICE_TOKEN_CLIENT_ID }}
      PROB_SERVICE_TOKEN_CLIENT_SECRET: ${{ secrets.PROB_SERVICE_TOKEN_CLIENT_SECRET }}
      PROB_SERVICE_TOKEN_TENANT_ID: ${{ secrets.PROB_SERVICE_TOKEN_TENANT_ID }}
```

Configure these repository variables for review-load-balancer:

| Variable | Value |
| --- | --- |
| GCP_PROJECT_ID | probestack-prod |
| CLOUD_RUN_SERVICE_NAME | review-load-balancer |
| GCP_SERVICE_ACCOUNT | github-actions-forgecrux@probestack-prod.iam.gserviceaccount.com |
| GCP_WORKLOAD_IDENTITY_PROVIDER | projects/861433193200/locations/global/workloadIdentityPools/github-pool/providers/github-provider |
| ARTIFACT_REGISTRY_REPOSITORY | probestack-prod/probestack-prod-apps |

RESOURCE_ID and FLOW_TYPE identify the ForgeSphere resource and flow. Resolution
order is explicit workflow_dispatch input, caller repository/organization variable,
then caller repository/organization secret. The caller forwards secrets explicitly,
matching the Apigee workflow's metadata source. Secrets belonging only to the
pipeline-template repository are not automatically available to the caller.
Environment-scoped secrets are not supported by this caller; use repository or
organization Actions secrets shared with the resource repository.

ForgeSphere can still pass resource_id and flow_type as run inputs. Manual inputs
may be omitted when configured variables or secrets provide the values. Optional
flow_change_id accepts a new UUID for that run. If omitted, all jobs derive the
same unique ID for the run attempt. Do not store a persistent FLOW_CHANGE_ID
variable or secret. PL_PIPELINE_TYPE stays fixed to MICROSERVICE_CLOUDRUN inside the template.

Set RESOURCE_ID to this resource's real ForgeSphere ID and FLOW_TYPE to its expected
flow type. These values cannot be inferred from the Google Cloud service name or
project; do not copy another resource's ID. GitHub does not expose stored secret
values for inspection.

The declared OAuth logging secrets must be available to the caller. GH_TOKEN must have
read access to ForgeCrux/pipeline-template because GITHUB_TOKEN from the caller
cannot check out a different private repository. Also allow this reusable workflow
in the template repository's Actions access settings for the calling repository.
Those access settings and secret availability are prerequisites; this change
does not create service credentials or broaden repository access.

## Inputs and deployment

Required deployment inputs are project_id, service_name, service_account,
workload_identity_provider and artifact_registry_repository. RESOURCE_ID and
FLOW_TYPE must resolve from inputs/variables or the forwarded metadata secrets.

Defaults preserve the supplied deployment: us-central1, us-central1-docker.pkg.dev,
Java 21, root pom.xml, root Dockerfile and build context, port 8080, memory 512Mi,
CPU 1, min/max instances 1, request timeout 300 seconds, concurrency 80, public
access and Spring profile cloud. Optional inputs allow overriding these settings,
the health endpoint (default /actuator/health) and Maven test continuation
(default true, matching the original workflow).

Application and template checkouts are siblings. Maven and Docker run in the
application directory, so shared scripts are outside the Docker build context.
The image is tagged with the caller commit SHA. Cloud Run uses Workload Identity
Federation and the caller service account.

For a private Cloud Run service, supply an appropriate authenticated health-check
implementation before opting out of public access; the current health probe is
the original unauthenticated HTTP check.

The shared scripts checkout defaults to main, matching the caller's workflow ref.
When testing another workflow branch/tag/SHA, set template_ref to that same ref
so the scripts and workflow use the same version.

## ForgeSphere logging

The existing scripts/pipeline_logs.py reporter is reused unchanged, with the
same OAuth secrets and /pipeline-logs/v1/api/events API as Apigee. The pipeline
type is MICROSERVICE_CLOUDRUN; RESOURCE_ID and FLOW_TYPE associate it with the resource.

VALIDATION, BUILD, TEST, PACKAGE, DOCKER_CONFIG, DOCKER_BUILD, DOCKER_PUSH, DEPLOY
and VERIFY stream command output and publish stage statuses. Every job resolves
the same flow ID, reusing a supplied bare UUID or matching UUID:sha:branch.
Otherwise, a stable UUID per GitHub run attempt correlates the jobs.
An always-running final job publishes EXECUTION status, including build failures
that skip deployment. Existing nonfatal Maven test behavior remains unchanged:
a failed TEST stage can be followed by a successful deployment and execution.

Action-internal logs (checkout, setup-java and Google authentication) stay in
GitHub Actions. Failures there are reflected in final execution status. API
reporting errors remain visible in the console and do not replace command
exit codes. Missing credentials disable API reporting with diagnostics.

## Validation and rollout

Run:

    python3 scripts/cloud-run/test_pipeline_logging.py
    bash -n scripts/cloud-run/run_logged.sh
    bash -n scripts/cloud-run/validate.sh

Merge the template PR first, then the resource caller PR. The resource merge
triggers the existing Cloud Run deployment. Confirm log ingestion and pipeline
status in ForgeSphere on that first run; offline tests do not establish service
credential validity.

## ForgeSphere dispatch example

Dispatch the resource's existing workflow with metadata as inputs:

```json
{
  "ref": "feature-adarsha",
  "inputs": {
    "resource_id": "<ForgeSphere resource ID>",
    "flow_type": "<ForgeSphere flow type>",
    "flow_change_id": "<new UUID for this run, or omit this field>"
  }
}
```

Use POST /repos/{owner}/{repo}/actions/workflows/ci-cd.yml/dispatches.
The workflow must also be present on the repository's default branch for manual/API
dispatch. The optional UUID is reused across build, deploy and final-status jobs;
when omitted, the resolver includes the GitHub run ID and attempt to avoid reuse
between runs. No caller PL_PIPELINE_TYPE field is accepted.

Migration: merge the template update first, then the caller update. Existing input-based callers remain supported; callers can additionally forward RESOURCE_ID and FLOW_TYPE under secrets, as in the example above.

Missing or whitespace-only RESOURCE_ID/FLOW_TYPE values stop the resolver before any log event is sent. Configure the matching run inputs, repository variables, or forwarded Actions secrets.

Cloud Run logging uses the registered `MICROSERVICE_CLOUDRUN` pipeline definition and stages. The former `MICROSERVICE` identifier is rejected by this flow. Docker build arguments use `BUILD_CONTEXT` internally; `DOCKER_CONTEXT` is reserved by Docker for selecting a daemon context and must not hold the build directory.
