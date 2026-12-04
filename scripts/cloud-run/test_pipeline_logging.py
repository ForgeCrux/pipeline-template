"""Offline regression checks; no cloud credentials or deployment required."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import pipeline_logs
import resolve_flow_change_id as flow

class LoggingTests(unittest.TestCase):
    def test_cloud_run_workflow_matches_registered_contract(self):
        workflow = (HERE.parents[1] / ".github/workflows/cloud-run.yaml").read_text()
        self.assertIn("PL_PIPELINE_TYPE: MICROSERVICE_CLOUDRUN", workflow)
        self.assertNotIn("  DOCKER_CONTEXT:", workflow)
        self.assertIn("BUILD_CONTEXT: ${{ inputs.docker_context }}", workflow)
        self.assertIn('"$BUILD_CONTEXT"', workflow)

    def test_new_runs_get_different_flow_ids(self):
        args = ("", "abcdef", "feature-adarsha", "owner/repo")
        self.assertNotEqual(flow.resolve(*args, "123", "1"),
                            flow.resolve(*args, "124", "1"))

    def test_missing_metadata_fails_before_log_events(self):
        for metadata in ({}, {"RESOURCE_ID": "resource", "FLOW_TYPE": "  "}):
            with self.assertRaisesRegex(ValueError, "Missing ForgeSphere run metadata"):
                flow.validate_metadata(metadata)

    def test_run_metadata_is_accepted(self):
        flow.validate_metadata({"RESOURCE_ID": "resource", "FLOW_TYPE": "DEPLOY"})

    def test_flow_id_shared_between_jobs_and_changes_on_rerun(self):
        args = ("", "abcdef", "feature-adarsha", "owner/repo", "123")
        first = flow.resolve(*args, "1")
        self.assertEqual(first, flow.resolve(*args, "1"))
        self.assertNotEqual(first, flow.resolve(*args, "2"))

    def test_supplied_and_commit_bound_flow_ids(self):
        supplied = "12345678-1234-5678-1234-567812345678"
        args = ("abcdef", "feature-adarsha", "owner/repo", "123", "1")
        self.assertEqual(supplied, flow.resolve(supplied, *args))
        self.assertEqual(supplied, flow.resolve(supplied + ":abc:feature-adarsha", *args))
        self.assertNotEqual(supplied, flow.resolve(supplied + ":bad:feature-adarsha", *args))

    def test_output_and_status_use_same_forgesphere_envelope(self):
        env = dict(PIPELINE_LOGS_URL="https://example.test/pipeline-logs",
                   TOKEN_ISSUER_URL="https://example.test/token",
                   CLIENT_ID="client", CLIENT_SECRET="secret", ORGANIZATION_ID="tenant",
                   FLOW_CHANGE_ID="flow", RESOURCE_ID="resource", FLOW_TYPE="DEPLOY",
                   PL_PIPELINE_TYPE="MICROSERVICE_CLOUDRUN", GITHUB_RUN_ID="123")
        with patch.dict(os.environ, env, clear=True):
            logger = pipeline_logs.PipelineLogger()
        events = []
        with patch.object(logger, "get_token", return_value=True), \
             patch.object(logger, "event", side_effect=lambda body: events.append(body) or True), \
             patch("sys.stdin", io.StringIO("build output\n")), \
             contextlib.redirect_stdout(io.StringIO()) as console:
            pipeline_logs.handle_stdin(logger, "BUILD", "COMMAND")
            pipeline_logs.handle_event(logger, "BUILD", "FINISH", ["--status", "failure"])
        self.assertIn("build output", console.getvalue())
        self.assertEqual(events[0]["lines"][0]["message"], "build output")
        self.assertEqual(events[1]["status"], "FAILED")
        for event in events:
            self.assertEqual(event["flowChangeId"], "flow")
            self.assertEqual(event["pipelineType"], "MICROSERVICE_CLOUDRUN")
            self.assertEqual(event["flow"]["resourceId"], "resource")
            self.assertEqual(event["trigger"]["githubRunId"], "123")

    def test_command_failure_survives_nonfatal_reporting(self):
        bash = os.getenv("TEST_BASH", "bash")
        runner = str(HERE / "run_logged.sh").replace("\\", "/")
        script = """
python3() {
  if [[ "$2" == stdin ]]; then cat; else return 1; fi
}
export -f python3
bash "$1" BUILD -- bash -c 'echo build-output; exit 7'
"""
        result = subprocess.run([bash, "-c", script, "test", runner],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("build-output", result.stdout)

if __name__ == "__main__":
    unittest.main()
