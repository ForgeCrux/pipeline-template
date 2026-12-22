# Apigee promotion and rollback

Use `.github/workflows/apigee-promote-rollback-v1.yaml` for new integrations.
It supports both manual dispatch and reusable workflow calls. The unversioned
`apigee-promote-rollback.yaml` and `apigee-promote-rollback-old.yml` workflows are
legacy implementations, retained for existing integrations and labeled in Actions.

The release workflow checks out the template, validates the request, resolves the
flow ID, installs tools, gets a ForgeSphere service token, loads the v2 effective
configuration, downloads the exact Nexus artifact, authenticates through Google
workload identity, imports the bundle, deploys the returned revision, and waits for
that revision to reach READY. Cleanup and final status run even after failure.

## Inputs and secrets

Supply `operation` (`promote` or `rollback`), `deploy_proxy`, `nexus_version`,
`cicd_profile_id` (ForgeSphere application ID), `apigee_org`, `apigee_env`, and
`resourcetype` (`apis` or `sharedflows`). Apigee target inputs are checked before
configuration or deployment requests; empty targets are rejected.

Supply the real ForgeSphere resource ID using `resource_id` or the forwarded
`RESOURCE_ID` secret. The input takes precedence; a missing or whitespace-only
resolved value fails validation. This ID associates pipeline events with the
ForgeSphere resource. `deploy_proxy` is the name used by Apigee and Nexus.

`environment` selects the ForgeSphere environment group (for example `qa`). It
defaults to `apigee_env` for compatibility. Set it explicitly when the group and
target have different names, such as `qa` and `qa-runtime`. The loader uppercases
the group and passes the Apigee environment separately as the target.

`cicd_config_url` defaults to
`https://forgesphere.probestack.io/cicd-automation`. The v2 loader also accepts
the legacy URL ending in `/v1/api/cicd-config` and normalizes it to the service base.
Release mode requires Nexus and workload identity configuration, but does not
require branch strategy or Sonar settings. Default build-mode validation is unchanged.

The effective configuration must contain:

- `tools.artifact.providerType: NEXUS`
- `tools.artifact.configuration.baseUrl`, `repository`, and optional `username`
- `tools.artifact.credentials.password`, when Nexus authentication requires it
- `deploymentTarget.configuration.serviceAccountEmail`
- `deploymentTarget.configuration.workloadIdentityProvider`

Forward these required Actions secrets:

- `GH_TOKEN`: token with read access to `ForgeCrux/pipeline-template`.
- `PROB_SERVICE_TOKEN_URL`
- `PROB_SERVICE_TOKEN_CLIENT_ID`
- `PROB_SERVICE_TOKEN_CLIENT_SECRET`
- `PROB_SERVICE_TOKEN_TENANT_ID`

Optional secrets are `RESOURCE_ID`, `FLOW_TYPE`, `FLOW_CHANGE_ID`, and
`CICD_PROFILE_ID`. An explicitly supplied profile input takes precedence over the
profile secret. `FLOW_TYPE` defaults to `resourcetype`. `flow_change_id` takes
precedence over `FLOW_CHANGE_ID`; the existing resolver normalizes or generates it.
The optional `organization_id` input overrides the tenant for both logging and
ForgeSphere service-token acquisition.

The caller must grant `contents: read` and `id-token: write`. Configure Google
workload identity to trust the calling repository and allow the configured service
account to import and deploy in the target organization/environment. The deployment
request passes this account as `serviceAccount`, consistent with the existing
deployment pipeline. Apigee also requires `iam.serviceAccounts.actAs` on that account.
See the [Apigee deployment API](https://docs.cloud.google.com/apigee/docs/reference/apis/apigee/rest/v1/organizations.environments.apis.revisions.deployments/deploy).

## Reusable caller

```yaml
name: Promote Apigee artifact
on:
  workflow_dispatch:
    inputs:
      nexus_version:
        description: Exact published artifact version
        required: true
        type: string

permissions:
  contents: read
  id-token: write

jobs:
  release:
    uses: ForgeCrux/pipeline-template/.github/workflows/apigee-promote-rollback-v1.yaml@main
    with:
      operation: promote
      deploy_proxy: sample-proxy
      nexus_version: ${{ inputs.nexus_version }}
      cicd_profile_id: your-application-id
      resource_id: your-forgesphere-resource-id
      apigee_org: your-apigee-org
      environment: qa
      apigee_env: qa-runtime
      resourcetype: apis
    secrets:
      GH_TOKEN: ${{ secrets.GH_TOKEN }}
      PROB_SERVICE_TOKEN_URL: ${{ secrets.PROB_SERVICE_TOKEN_URL }}
      PROB_SERVICE_TOKEN_CLIENT_ID: ${{ secrets.PROB_SERVICE_TOKEN_CLIENT_ID }}
      PROB_SERVICE_TOKEN_CLIENT_SECRET: ${{ secrets.PROB_SERVICE_TOKEN_CLIENT_SECRET }}
      PROB_SERVICE_TOKEN_TENANT_ID: ${{ secrets.PROB_SERVICE_TOKEN_TENANT_ID }}
```

For shared flows set `resourcetype: sharedflows` and the matching resource name/ID.
For manual dispatch, configure the same secrets on the repository that runs the
workflow and supply the same inputs in Actions.

## Artifact and rollback behavior

Artifacts use the same path as deployment uploads:

```text
<NEXUS_URL>/repository/<repository>/<deploy_proxy>/<nexus_version>/<deploy_proxy>.zip
```

Set `nexus_artifact_name` to override only the final filename. ZIP integrity is
checked before authentication/import. The import response supplies the revision
to deploy; the workflow never selects the maximum revision from the organization.

For rollback, set `operation: rollback` and select a previously published
`nexus_version`. The workflow imports that artifact as a new revision and deploys
it. It does not switch directly to an existing revision, select a previous version
automatically, or automatically roll back a failed promotion. Promote and rollback
runs for the same target/resource are serialized within the calling repository.

## Validation

Run offline regression tests from the repository root (Python 3.10+ and Bash):

```sh
python -B -m unittest discover -s scripts/apigee -p 'test_*.py' -v
```

Tests exercise release configuration without build settings, preserve default
build validation, execute stage scripts with mocked external commands, and check
failed downloads, corrupt ZIPs, import/deployment failures, metadata validation,
runtime configuration and readiness polling. They make no service requests.

Lint the workflow with actionlint and run `bash -n` on the promote stage scripts.
Merge the template changes before trying an application caller, since the template
checkout uses `main`. Then run a promotion and an artifact rollback in a nonproduction
environment to verify real secrets, effective-config contents, IAM and workload
identity trust. Local checks do not establish live deployment readiness.
