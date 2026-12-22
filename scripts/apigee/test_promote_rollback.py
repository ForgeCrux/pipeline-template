"""Offline release regression tests. Run with python -m unittest discover -s scripts/apigee."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
STAGES = ROOT / "scripts/apigee/stages/promote"
spec = importlib.util.spec_from_file_location("release_config", ROOT / "scripts/load_cicd_configs.py")
loader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loader)
BASH = shutil.which("bash")
if os.name == "nt" and Path("C:/Program Files/Git/bin/bash.exe").exists():
    BASH = "C:/Program Files/Git/bin/bash.exe"


class ConfigTests(unittest.TestCase):
    def run_loader(self, purpose="release", config=None):
        if config is None:
            config = {
                "tools": {"artifact": {"providerType": "NEXUS", "configuration": {
                    "baseUrl": "https://nexus.example.test", "repository": "releases"},
                    "credentials": {"password": "dummy-password"}}},
                "deploymentTarget": {"configuration": {
                    "serviceAccountEmail": "release@example.iam.gserviceaccount.com",
                    "workloadIdentityProvider": "projects/1/locations/global/workloadIdentityPools/p/providers/p"}},
            }
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "output"
            env = dict(CICD_CONFIG_URL="https://config.example.test/cicd-automation",
                       CICD_CONFIG_ID="application-id", SERVICE_ACCESS_TOKEN="dummy-token",
                       DEPLOY_PROXY="sample", RESOURCE_TYPE="sharedflows", ENVIRONMENT="qa",
                       APIGEE_ENV="qa-target", RUNNER_TEMP=temp, GITHUB_OUTPUT=str(output))
            if purpose is not None:
                env["CICD_CONFIG_PURPOSE"] = purpose
            with patch.dict(os.environ, env, clear=True), \
                 patch.object(loader, "fetch_config", return_value=config) as fetch, \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                loader.main()
            self.assertEqual(fetch.call_args.kwargs["environment_group"], "QA")
            self.assertEqual(fetch.call_args.kwargs["target"], "qa-target")
            self.assertEqual(fetch.call_args.kwargs["resource_type"], "sharedflows")
            return dict(line.split("=", 1) for line in output.read_text().splitlines())

    def test_release_accepts_config_without_branch_or_sonar(self):
        output = self.run_loader()
        self.assertEqual(output["nexus_repository"], "releases")
        self.assertEqual(output["nexus_password"], "dummy-password")
        self.assertEqual(output["apigee_serviceAccountEmail"], "release@example.iam.gserviceaccount.com")

    def test_default_build_still_requires_branch_config(self):
        with self.assertRaises(SystemExit):
            self.run_loader(None)

    def test_release_still_requires_deployment_target(self):
        with self.assertRaises(SystemExit):
            self.run_loader(config={"tools": {}})

    def test_invalid_purpose_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.run_loader("typo")


# Stub external commands, while executing the real Bash stage scripts and helpers.
# No requests to GitHub, ForgeSphere, Nexus or Apigee are made.
HARNESS = r'''
set -euo pipefail
python3() {
  case "$1" in
    */pipeline_logs.py)
      if [[ "$2" == "stdin" ]]; then cat >> "$EXTERNAL_LOG"; fi ;;
    */get_service_token.py)
      echo service-token >> "$TRACE_FILE"
      echo '::add-mask::dummy-token'
      echo 'access_token=dummy-token' >> "$GITHUB_OUTPUT" ;;
    */load_cicd_configs.py)
      [[ "$SERVICE_ACCESS_TOKEN" == dummy-token && "$CICD_CONFIG_PURPOSE" == release ]] || return 1
      echo load-config >> "$TRACE_FILE" ;;
    *) echo 'Unexpected Python invocation' >&2; return 1 ;;
  esac
}
curl() {
  printf '%s\n' "$@" >> "$TRACE_FILE"
  local output='' format=''
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --output) output="$2"; shift 2 ;;
      --write-out) format="$2"; shift 2 ;;
      *) shift ;;
    esac
  done
  [[ "${MOCK_CURL_EXIT:-0}" == 0 ]] || return "$MOCK_CURL_EXIT"
  if [[ -n "$output" ]]; then
    printf '%s' "$MOCK_BODY" > "$output"
  else
    printf '%s' "$MOCK_BODY"
  fi
  if [[ "$format" == $'\n'* ]]; then printf '\n'; fi
  printf '%s' "${MOCK_HTTP_STATUS:-200}"
}
jq() {
  case "$1:$2" in
    '-sRr:@uri') local input; input="$(cat)"; printf '%s' "${input//@/%40}" ;;
    '-r:.revision // empty') printf '%s' "${MOCK_REVISION:-42}" ;;
    '-r:.state // empty') cat >/dev/null; printf '%s' "${MOCK_STATE:-READY}" ;;
    *) return 1 ;;
  esac
}
unzip() { return "${MOCK_UNZIP_EXIT:-0}"; }
sleep() { :; }
export -f python3 curl jq unzip sleep
source "$STAGE_FILE"
'''


@unittest.skipUnless(BASH, "Bash is required for stage integration tests")
class StageTests(unittest.TestCase):
    def run_stage(self, stage, **overrides):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            env = dict(os.environ)
            env.update(OPERATION="promote", RESOURCE_TYPE="apis", APIGEE_ORG="org",
                       APIGEE_ENV="qa-target", ENVIRONMENT="qa", DEPLOY_PROXY="sample",
                       NEXUS_VERSION="1.2.3", NEXUS_URL="https://nexus.example.test",
                       NEXUS_REPOSITORY="releases", NEXUS_USERNAME="user", NEXUS_PASSWORD="dummy-password",
                       CICD_CONFIG_URL="https://config.example.test", CICD_CONFIG_ID="app",
                       RESOURCE_ID="resource-id", GH_TOKEN="dummy-gh-token",
                       PROB_SERVICE_TOKEN_URL="https://token.example.test", PROB_SERVICE_TOKEN_CLIENT_ID="client",
                       PROB_SERVICE_TOKEN_CLIENT_SECRET="dummy-secret", PROB_SERVICE_TOKEN_TENANT_ID="tenant",
                       APIGEE_WORKLOAD_IDENTITY_PROVIDER="projects/1/locations/global/workloadIdentityPools/p/providers/p",
                       APIGEE_SERVICE_ACCOUNT_EMAIL="release@example.iam.gserviceaccount.com",
                       ACCESS_TOKEN="dummy-apigee-token", TOKEN="dummy-apigee-token", REVISION="42",
                       SERVICE_ACCESS_TOKEN="dummy-token", ARTIFACT_FILE="deployment-package.zip",
                       MOCK_BODY=json.dumps({"revision": "42", "state": "READY"}),
                       STAGE_FILE=STAGES.joinpath(stage).as_posix(),
                       GITHUB_OUTPUT=work.joinpath("output").as_posix(),
                       TRACE_FILE=work.joinpath("trace").as_posix(),
                       EXTERNAL_LOG=work.joinpath("external-log").as_posix())
            env.update(overrides)
            for name in ("output", "trace", "external-log"):
                work.joinpath(name).touch()
            script = work / "harness.sh"
            script.write_text(HARNESS, encoding="utf-8", newline="\n")
            result = subprocess.run([BASH, script.as_posix()], cwd=work, env=env,
                                    capture_output=True, text=True, timeout=15)
            return result, work.joinpath("output").read_text(), work.joinpath("trace").read_text(), work.joinpath("external-log").read_text()

    def test_required_resource_metadata_fails(self):
        result, *_ = self.run_stage("validation.sh", RESOURCE_ID="  ")
        self.assertNotEqual(result.returncode, 0)

    def test_both_operations_and_resource_types_validate(self):
        for operation in ("promote", "rollback"):
            for resource in ("apis", "sharedflows"):
                result, *_ = self.run_stage("validation.sh", OPERATION=operation, RESOURCE_TYPE=resource)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_operation_and_path_are_rejected(self):
        for override in ({"OPERATION": "delete"}, {"NEXUS_VERSION": "../latest"},
                         {"NEXUS_ARTIFACT_NAME": "../sample.zip"}, {"RESOURCE_TYPE": "other"}):
            result, *_ = self.run_stage("validation.sh", **override)
            self.assertNotEqual(result.returncode, 0)

    def test_token_is_returned_without_forwarding_mask_command(self):
        result, output, trace, logs = self.run_stage("service_token.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("access_token=dummy-token", output)
        self.assertEqual(trace.count("service-token"), 1)
        self.assertNotIn("dummy-token", logs)

    def test_config_consumes_existing_token_and_uses_v2_release_mode(self):
        result, _, trace, _ = self.run_stage("forgesphere_config.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(trace.strip(), "load-config")

    def test_runtime_config_writes_nexus_and_wif_outputs(self):
        result, output, _, logs = self.run_stage("resolve_runtime_config.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("nexus_password=dummy-password", output)
        self.assertIn("apigee_service_account_email=release@example.iam.gserviceaccount.com", output)
        self.assertNotIn("dummy-password", logs)

    def test_runtime_config_rejects_missing_wif_and_multiline_outputs(self):
        for override in ({"APIGEE_WORKLOAD_IDENTITY_PROVIDER": ""}, {"NEXUS_PASSWORD": "a\nb"}):
            result, output, *_ = self.run_stage("resolve_runtime_config.sh", **override)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output, "")

    def test_download_uses_exact_version_and_filename(self):
        result, output, trace, _ = self.run_stage("nexus_download.sh", NEXUS_ARTIFACT_NAME="custom.zip")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("/repository/releases/sample/1.2.3/custom.zip", trace)
        self.assertIn("artifact_file=deployment-package.zip", output)

    def test_failed_download_or_corrupt_zip_does_not_emit_artifact(self):
        for override in ({"MOCK_CURL_EXIT": "7"}, {"MOCK_HTTP_STATUS": "404"}, {"MOCK_UNZIP_EXIT": "9"}):
            result, output, *_ = self.run_stage("nexus_download.sh", **override)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output, "")

    def test_import_uses_response_revision_for_each_resource_type(self):
        for resource in ("apis", "sharedflows"):
            result, output, trace, _ = self.run_stage("import.sh", RESOURCE_TYPE=resource)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(output.strip(), "revision=42")
            self.assertIn(f"/organizations/org/{resource}?action=import&name=sample", trace)

    def test_failed_import_never_emits_revision(self):
        for override in ({"MOCK_CURL_EXIT": "7"}, {"MOCK_HTTP_STATUS": "403"}, {"MOCK_REVISION": "null"}):
            result, output, *_ = self.run_stage("import.sh", **override)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output, "")

    def test_rollback_deploys_imported_revision_with_runtime_identity(self):
        result, _, trace, _ = self.run_stage("deploy.sh", OPERATION="rollback", RESOURCE_TYPE="sharedflows")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("/sharedflows/sample/revisions/42/deployments?override=true&serviceAccount=release%40", trace)

    def test_deployment_failures_are_fatal(self):
        for override in ({"MOCK_CURL_EXIT": "7"}, {"MOCK_HTTP_STATUS": "403"}):
            result, *_ = self.run_stage("deploy.sh", **override)
            self.assertNotEqual(result.returncode, 0)

    def test_verify_requires_ready_and_successful_http(self):
        result, *_ = self.run_stage("verify.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for override in ({"MOCK_STATE": "ERROR"}, {"MOCK_STATE": "PROGRESSING"},
                         {"MOCK_HTTP_STATUS": "401"}, {"MOCK_HTTP_STATUS": "503"}):
            result, *_ = self.run_stage("verify.sh", **override)
            self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
