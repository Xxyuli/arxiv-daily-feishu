"""Dispatch the private workflow to this server without copying GitHub secrets."""

import json
import subprocess
import argparse
from datetime import datetime
from zoneinfo import ZoneInfo

REPO = "Xxyuli/arxiv-daily-feishu"
WORKFLOW = "arxiv-daily.yml"


def main(*, retry_before_publish=False):
    result = subprocess.run(
        ["/usr/bin/gh", "run", "list", "--repo", REPO, "--workflow", WORKFLOW,
         "--branch", "main", "--limit", "100", "--json", "databaseId,status,conclusion,createdAt"],
        check=True, capture_output=True, text=True, timeout=45,
    )
    runs = json.loads(result.stdout)
    active = [run for run in runs if run["status"] != "completed"]
    if active:
        print(f"Workflow already active ({active[0]['databaseId']}); skipped.", flush=True)
        return
    if retry_before_publish:
        latest = runs[0] if runs else None
        zone = ZoneInfo("Asia/Shanghai")
        if not latest or latest.get("conclusion") != "failure" or datetime.fromisoformat(
            latest["createdAt"].replace("Z", "+00:00")
        ).astimezone(zone).date() != datetime.now(zone).date():
            print("No failed run today requiring recovery; skipped.", flush=True)
            return
        job_result = subprocess.run(
            ["/usr/bin/gh", "api", f"repos/{REPO}/actions/runs/{latest['databaseId']}/jobs"],
            check=True, capture_output=True, text=True, timeout=45,
        )
        publish_steps = [step for job in json.loads(job_result.stdout)["jobs"]
                         for step in job.get("steps", []) if step["name"] == "Run arxiv-daily"]
        if not publish_steps or any(step.get("conclusion") != "skipped" for step in publish_steps):
            print("Paper pipeline may have written to Feishu; inspect before retrying.", flush=True)
            return
        print(f"Recovering failed run {latest['databaseId']} before its paper pipeline started.", flush=True)
    subprocess.run(
        ["/usr/bin/gh", "workflow", "run", WORKFLOW, "--repo", REPO, "--ref", "main"],
        check=True, timeout=45,
    )
    print("Dispatched arxiv-daily to arxiv-server.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry-before-publish", action="store_true")
    main(retry_before_publish=parser.parse_args().retry_before_publish)
