#!/usr/bin/env python3
"""Resolve the same ForgeSphere flow ID in every job of a workflow run."""
import os
import uuid

def resolve(raw, sha, branch, repository, run_id, attempt):
    parts = raw.strip().split(":", 2)
    try:
        flow_id = str(uuid.UUID(parts[0]))
        if len(parts) == 1:
            return flow_id
        if len(parts) == 3 and parts[1] and sha.startswith(parts[1]) and branch == parts[2]:
            return flow_id
    except ValueError:
        pass
    # A deterministic fallback avoids different UUIDs in separate jobs.
    # Include the attempt so a rerun starts a fresh execution.
    return str(uuid.uuid5(uuid.NAMESPACE_URL,
        f"https://github.com/{repository}/actions/runs/{run_id}/attempts/{attempt}"))

def validate_metadata(environment):
    missing = [name for name in ("RESOURCE_ID", "FLOW_TYPE")
               if not environment.get(name, "").strip()]
    if missing:
        raise ValueError(
            "Missing ForgeSphere run metadata: " + ", ".join(missing)
            + ". Pass resource_id and flow_type as run inputs; for push runs "
              "configure RESOURCE_ID and FLOW_TYPE repository variables or forward "
              "the matching Actions secrets.")

if __name__ == "__main__":
    try:
        validate_metadata(os.environ)
    except ValueError as error:
        raise SystemExit(str(error))
    flow_id = resolve(
        os.getenv("RAW_FLOW_CHANGE_ID", ""), os.getenv("GITHUB_SHA", ""),
        os.getenv("GITHUB_REF_NAME", ""), os.environ["GITHUB_REPOSITORY"],
        os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"])
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as output:
        output.write(f"FLOW_CHANGE_ID={flow_id}\n")
